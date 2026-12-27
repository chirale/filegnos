# Filegnos: API locale v1

Il prototipo espone il checkpoint SQLite attraverso socket Unix locali, senza
HTTP o porte TCP. Le chiamate dell'API sono di sola lettura. Il comando `serve`
può arricchire l'indice in background e, con `--watch`, aggiornarne i metadati.
Le risposte descrivono il checkpoint osservato; non certificano che il filesystem
sia rimasto immutato dopo la scansione.

## Avvio

Eseguire dalla directory del checkout Filegnos con Python 3.11 o successivo:

```sh
python -m filegnos --db .filegnos/index.sqlite scan /percorso/progetto
python -m filegnos --db .filegnos/index.sqlite serve --socket .filegnos/run/index.sock --datagram
```

Su Windows sostituire `/percorso/progetto` con un percorso Windows. Il trasporto
stream usa Winsock AF_UNIX anche quando il runtime Python non espone
`socket.AF_UNIX`: un adattatore `ctypes` converte gli indirizzi e accetta le
connessioni; letture, scritture e selezione usano i socket Python. Richiede un
sistema Windows che supporti AF_UNIX. È stato verificato con connessioni reali
su Windows 11 build 26300 e CPython 3.14.11 durante la verifica iniziale del prototipo.

`--datagram` tenta un secondo endpoint `SOCKET.dgram`. Se il sistema non supporta
SOCK_DGRAM, il servizio stream continua e `capabilities` restituisce
`transports.datagram=false` con il motivo. L’ambiente Windows della verifica iniziale non supportava tale
trasporto; nessuna conversione silenziosa in UDP/TCP.

I percorsi socket Windows devono essere più corti di 108 byte codificati,
terminatore escluso. I limiti dei percorsi Unix dipendono dal sistema: usare un
percorso breve. Su POSIX la directory finale deve appartenere all'utente ed
essere privata (`0700`); i socket vengono impostati a `0600`. Su Windows vale
l'ACL della directory. Il servizio non rimuove endpoint preesistenti. All'uscita
rimuove soltanto quelli creati da quella istanza e con identità invariata.

```sh
python -m filegnos serve --watch /progetto --watch /modelli --interval 30 --enrich-batch 10
```

`--watch` effettua una scansione iniziale e ripete una riconciliazione portabile
O(N) dopo ogni intervallo, calcolato dalla fine del giro precedente. È polling,
non un journal nativo. Il servizio sospende le risposte durante queste scansioni.
Ogni secondo elabora al massimo `--enrich-batch` file pendenti, 10 per default;
zero disabilita questo lavoro. Anche l'arricchimento è sincrono: i budget limitano
il lavoro, senza garantire una latenza massima. Per indici grandi utilizzare un
processo separato per scansioni/arricchimento e `serve --enrich-batch 0`.

## Messaggi

Sottoinsieme documentato di [JSON-RPC 2.0](https://www.jsonrpc.org/specification):
un oggetto UTF-8 per richiesta, parametri nominati, nessun batch o parametro
posizionale. Su SOCK_STREAM aprire una connessione per richiesta, inviare un
oggetto JSON seguito da `\n`, ricevere un oggetto JSON seguito da `\n`; il server
chiude la connessione. Il limite è 65.536 byte per frame. Il timeout di ricezione
del server è un secondo per richiesta, compresi eventuali invii parziali.

Su SOCK_DGRAM inviare un oggetto per datagramma, con newline facoltativo. Il client
deve collegare un proprio endpoint locale per ricevere la risposta. Il limite
effettivo può essere inferiore a 65.536 byte secondo il sistema; usare richieste
e pagine piccole. Il protocollo non aggiunge ritrasmissioni o frammentazione.

L'`id` può essere un intero, una stringa di al massimo 512 caratteri o `null`.
Le notifiche senza `id` non ricevono risposta. `NaN` e altri numeri non JSON
vengono rifiutati.

```json
{"jsonrpc":"2.0","id":1,"method":"search","params":{"category":"model","limit":20,"offset":0}}
```

```json
{"jsonrpc":"2.0","id":1,"result":[]}
```

Client Python, compreso l'adattatore Windows:

```python
from filegnos.ipc import request

response = request(".filegnos/run/index.sock", {
    "jsonrpc": "2.0", "id": 1, "method": "status"
})
print(response)
```

Client CLI, quoting per shell POSIX o PowerShell:

```sh
python -m filegnos request --socket .filegnos/run/index.sock '{"jsonrpc":"2.0","id":1,"method":"capabilities"}'
```

## Metodi

| Metodo | Parametri | Risultato |
| --- | --- | --- |
| `capabilities` | nessuno | Versione, trasporti attivi, limiti, endpoint e metodi |
| `status` | nessuno | Radici/checkpoint, copertura, errori, conteggi e lavoro pendente |
| `get` | `path` | Nodo con metadati, evidenze, dettagli semantici, oppure `null` |
| `children` | `path`, `metric="logical-paths"`, `limit=100`, `offset=0` | Figli ordinati per `usage_bytes` nella metrica richiesta |
| `usage` | `path`, `metric="logical-paths"`, `limit=100`, `offset=0` | Misura completa del sottoalbero con dettagli paginati |
| `search` | `query=""`, `category=null`, filtri facoltativi, `summary=false`, `limit=100`, `offset=0` | Lista di nodi o oggetto con `nodes` e `summary` |
| `relations` | `path`, `limit=100`, `offset=0` | Relazioni statiche osservate con evidenze |
| `context` | `path`, `max_bytes=8192`, `limit=100` | Mappa compatta con simboli, evidenze, relazioni e troncamento |

Per l'API, `limit` è compreso fra 1 e 200, `offset` fra 0 e 1.000.000.000;
`context.max_bytes` è compreso fra 512 e 60.000, lasciando spazio alla busta RPC.
Il budget si applica al JSON compatto restituito dalla mappa. Query: massimo 4096
caratteri; categoria: 128; percorso: 32768, senza NUL. I percorsi relativi sono
risolti rispetto alla directory del server: i client dovrebbero usare percorsi
assoluti.

`capabilities.metrics` elenca `logical-paths`, `logical-unique` e
`allocated-unique`. `tree_size` mantiene il valore logico per percorso.
`usage` conta solo i file regolari e deduplica all'interno del percorso
richiesto per le due misure uniche. I parametri di pagina si applicano
separatamente a `branches`, `aliases` e `gaps`. I relativi conteggi sono
`branch_count`, `alias_count` e `gap_count`. `total_bytes` e `categories`
coprono l'intera selezione. Verificare sia `coverage_complete` sia
`measurement_complete` prima di interpretare i subtotali disponibili.
La [guida alle misure](guide.md#dimensioni-e-terminale) spiega l'attribuzione.

```json
{"jsonrpc":"2.0","id":2,"method":"usage","params":{"path":"/progetto","metric":"allocated-unique","limit":10}}
```

`search` accetta `language`, `repository` e `manifest` come stringhe, con
percorsi esatti per la radice Git e il manifest più vicini. I booleani
`venv`, `cache` e `dependency` selezionano la presenza o l'assenza del
contesto. Omettere il filtro per includere entrambi i casi. Con
`summary=true`, `summary.matches`, `summary.sources` e `summary.ast`
riguardano tutti i percorsi selezionati prima della paginazione.

```json
{"jsonrpc":"2.0","id":3,"method":"search","params":{"language":"python","dependency":false,"venv":false,"cache":false,"summary":true,"limit":5}}
```

In `relations`, un arco `safetensors_alias` collega il nome `.safetensors`
al file regolare finale in `target`. Se la catena contiene altri symlink,
`evidence.via` elenca in ordine i percorsi intermedi. Per un collegamento
diretto, `evidence` mantiene la stringa originale. La relazione suggerisce
il parser da usare. Il risultato della verifica si legge con `get` sul file.

Un arco `ollama_blob` espone il digest dichiarato in
`target`, il ruolo in `evidence.role` e il file indicizzato in `file`
oppure `null`. `status.ollama` riassume i riferimenti e i byte unici.
`get` e `search` possono includere `engine_context` con evidenze
e compatibilità a runtime sconosciuta.

La paginazione usa offset e limite; non mantiene uno snapshot fra chiamate.
Durante un aggiornamento l'ordine può cambiare. Per ricostruire un inventario
completo verificare lo stato/generazione e ripetere se cambia, oppure interrogare
un checkpoint fermo. Ridurre `limit` se una pagina supera il limite del frame.

Codici d'errore: `-32700` JSON invalido; `-32600` richiesta invalida o troppo
grande; `-32601` metodo sconosciuto; `-32602` parametri invalidi; `-32603` errore
interno; `-32000` errore dell'indice; `-32001` risposta troppo grande. Nessuna
risposta viene troncata in un JSON incompleto. Il client CLI restituisce exit 1
per errori RPC, 2 per errori locali/argomenti, 130 per interruzione.

## Mappa e terminale

```sh
python -m filegnos map /progetto --max-bytes 8192 --limit 100
python -m filegnos tree /progetto
python -m filegnos browse /progetto
python -m filegnos enrich --limit 100 --max-bytes 262144 --retry
```

`map` stampa JSON compatto senza newline finale, così l'intero stdout rispetta il
budget. `browse` naviga pagine di 30 elementi con numeri, `u` (su), `n/p` (pagine),
`i` (dettagli), `s` (stato), `q` (uscita). `e` dà priorità alla sottodirectory
aperta ed elabora 25 file. I nomi visualizzati sono neutralizzati per evitare
sequenze di controllo nel terminale. Anche `tree` e `browse` supportano
`--metric` e segnalano le lacune di copertura.

Non ci sono comandi API per eseguire, modificare o cancellare i file indicizzati.
Le relazioni sono evidenze statiche e non una risoluzione completa delle
dipendenze o una verifica della compatibilità dei modelli.
