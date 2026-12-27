# Filegnos: prototipo di indice semantico locale

Filegnos conserva un inventario del filesystem in SQLite, lo classifica con evidenze esplicite e lo rende consultabile dal terminale e tramite Unix domain socket. È un progetto autonomo, nato da un prototipo sperimentato in SMoA. SMoA e depkiller sono possibili client futuri, non dipendenze del programma.

Il prototipo usa Python 3.11+ e la libreria standard. Non richiede una UI web, servizi cloud o modelli. La [ricerca e valutazione](research.md) spiega le alternative e assegna **912/999 al progetto rifinito**, non alle prestazioni o alla maturità di questa prima implementazione.

## Provarlo dal checkout

Eseguire i comandi dalla radice del checkout Filegnos. Il database predefinito è `.filegnos/index.sqlite`; la directory di stato `.filegnos` viene esclusa dalla scansione.

Negli esempi, `python` indica un interprete Python 3.11+ funzionante. Usare `python3`, il launcher Python oppure il percorso del proprio interprete se il sistema lo richiede. Non serve un checkout di SMoA o depkiller.

```powershell
python -m filegnos scan . --enrich 0
python -m filegnos status
python -m filegnos tree .
python -m filegnos enrich --limit 100
python -m filegnos browse .
```

Il primo comando acquisisce soltanto metadati: `content_reads` è zero. `enrich` elabora al massimo 100 file in attesa, con un budget predefinito di 262.144 byte per file. Senza `--enrich 0`, `scan` esegue automaticamente fino a 100 approfondimenti dopo il commit dell'inventario.

Per indicizzare una seconda radice esistente, per esempio un checkout separato di depkiller:

```powershell
python -m filegnos scan ../depkiller --enrich 100
python -m filegnos find --category repository
python -m filegnos inspect ../depkiller/pyproject.toml
python -m filegnos relations ../depkiller/pyproject.toml
```

Sono ammesse più radici disgiunte. Le radici sovrapposte vengono rifiutate: dopo aver indicizzato `C:/progetti`, non aggiungere separatamente `C:/progetti/app` allo stesso database. Una radice deve essere una directory reale, non un symlink o un reparse point.

`--db` è un'opzione globale e precede il sottocomando:

```powershell
python -m filegnos --db .filegnos/esperimento.sqlite scan ../depkiller
python -m filegnos --db .filegnos/esperimento.sqlite status
```

## Checkpoint e aggiornamenti

Le query leggono il checkpoint senza riaprire i file indicizzati. Anche dopo aver riavviato il programma, `tree`, `find`, `inspect` e l'API possono rispondere dal database. Non osservano automaticamente le modifiche esterne.

Per riconciliare una radice:

```powershell
python -m filegnos scan . --enrich 100
```

La scansione portabile **enumera di nuovo i metadati di tutta la radice**, quindi resta O(N) rispetto alle entry visitate. Il fingerprint comprende dimensione, date di modifica/cambiamento, identità disponibile, modalità e numero di link. Se non cambia, l'analisi semantica già presente viene conservata. Con coda esaurita e file invariati, il secondo giro non rilegge contenuti per l'approfondimento; se esistono ancora file `pending`, può continuare a elaborarli.

Quando il chiamante conosce i percorsi modificati, può restringere la riconciliazione:

```powershell
python -m filegnos scan . --changed ./filegnos/core.py --enrich 25
python -m filegnos scan . --changed ./filegnos/core.py --changed ./docs/guide.md --enrich 25
```

Serve prima una scansione non mirata che registri la radice. I percorsi di `--changed` sono relativi alla directory corrente del terminale, non all'argomento `root`. Viene riconciliato ricorsivamente il genitore del percorso, o il più vicino antenato sopravvissuto: questo rileva anche cancellazioni e variazioni dei marcatori di progetto. Una modifica direttamente sotto la radice può dunque comportare una visita dell'intera radice. Gli aggregati delle directory della radice vengono ricalcolati anche in modalità mirata.

La lista fornita dal chiamante non prova che tutti i cambiamenti siano stati osservati. `complete` descrive la copertura della riconciliazione registrata, non certifica che il disco sia immutato dopo quella data. Un refresh mirato aggiorna le lacune dei rami visitati e conserva quelle degli altri rami. Non c'è ancora un listener del journal che produca automaticamente questa lista.

Le scritture di una scansione sono transazionali: i lettori vedono il checkpoint committato. Il primo inventario diventa visibile al commit, non viene pubblicato directory per directory durante il bootstrap. Gli errori di accesso vengono registrati e i sottoalberi già presenti ma non leggibili vengono conservati; non sono trattati come cancellazioni. Interrompere il processo prima del commit conserva il precedente checkpoint.

### Esclusioni persistenti

```sh
python -m filegnos scan . --exclude ./build --exclude ./dist --enrich 0
python -m filegnos scan . --changed ./filegnos/core.py
python -m filegnos scan . --clear-exclusions
```

`--exclude PATH` esclude un percorso preciso sotto la radice e tutti i suoi
discendenti. I percorsi relativi partono dalla directory corrente. Su Linux
`--exclude-mount-type proc --exclude-mount-type sysfs` esclude i mount dei
tipi indicati secondo `/proc/self/mountinfo`. Gli altri filesystem restano
inclusi, anche con device diverso. Il comando rifiuta l'esclusione della radice.

Ogni opzione ripetibile sostituisce la propria lista. Le liste omesse restano
nel checkpoint della radice e valgono anche per `--changed` e `serve --watch`.
`--clear-exclusions` azzera entrambe prima di applicare nuove opzioni. Se una
regola o l'insieme dei mount esclusi cambia, il refresh diventa completo.
`status` e `usage` riportano le esclusioni, che delimitano la popolazione
osservata e non generano errori di copertura.

## Che cosa contiene l'indice

```mermaid
flowchart LR
    FS[Filesystem] --> S[Scandir e metadati]
    S --> DB[(SQLite WAL)]
    DB --> Q[Coda pending]
    Q --> E[Estrattori con budget]
    E --> DB
    DB --> CLI[CLI e navigatore terminale]
    DB --> IPC[API AF_UNIX]
    IPC -. integrazione futura .-> C[SMoA e depkiller]
```

Ogni nodo conserva percorso, parent, tipo filesystem, dimensioni, date e identità disponibile. La classificazione veloce è in `quick`; i risultati dell'approfondimento sono in `details`, con `extractor_version` e `observed_ns`. `category`, `format`, `confidence` ed `evidence` espongono la classificazione effettiva. Consultare anche `quick.evidence` per gli indizi iniziali: gli estrattori possono sostituire le evidenze del livello successivo.

`confidence` esprime la forza attribuita alla regola, non una probabilità misurata. Una dimensione elevata non genera da sola un'etichetta di modello. `mime_hint` proviene dalla corrispondenza del nome/estensione della libreria standard, mentre i riconoscimenti binari implementati leggono intestazioni specifiche; non è un'integrazione completa con libmagic o Shared MIME-info.

| Oggetto | Rilevamento attuale | Limite |
|---|---|---|
| Repository | Presenza di un figlio chiamato `.git`, anche file | È un indizio strutturale; repository bare non riconosciuti automaticamente |
| Progetto | Marcatori come `pyproject.toml`, `package.json`, `Cargo.toml`, `go.mod`, `pom.xml` | Il marcatore non prova la validità del progetto |
| Sorgente | Estensioni di diversi linguaggi | Estrazione di simboli soltanto per Python |
| Programma/runtime | Bit eseguibile su POSIX, estensioni, intestazioni ELF/PE/Mach-O, shebang e nomi noti | Nessuna esecuzione o verifica della compatibilità del runtime |
| Modello candidato | Estensioni GGUF, safetensors, ONNX, PT/PTH, checkpoint | Non confermato dalla sola estensione o dimensione |
| GGUF | Intestazione v2/v3 e metadati selezionati entro budget | Nessuna lettura dei tensori o verifica completa del modello |
| Safetensors | Header JSON e descrittori entro budget | Un contenitore di tensori non prova che sia un LLM o un modello MLX |
| Configurazione modello | Campi selezionati di `config.json` | Un'eventuale dichiarazione MLX resta una dichiarazione, non compatibilità verificata |
| Dipendenze | `pyproject.toml` e gruppi di dipendenze in `package.json` | Nessuna risoluzione di lockfile, transitive o uso effettivo |
| Documenti/media/archivi | Estensioni e suggerimento MIME | Nessuna estrazione universale del contenuto |

`inspect` aggiunge il repository antenato più vicino, se presente nel checkpoint. È contesto: un'immagine dentro un repository conserva la sua classificazione di immagine. Per il codice, le relazioni persistite sono `imports` per gli import Python e `declares_dependency` per i manifest supportati. I target come `python:json` o `pypi:requests` sono riferimenti nominali: non vengono risolti automaticamente al file o alla distribuzione installata.

L'AST Python estrae nomi, tipo e numero di riga di classi/funzioni, oltre agli import. Non costruisce ancora firme complete, grafo delle chiamate, ranking a grafo del contesto o equivalenza semantica. Il numero di simboli/relazioni è limitato e l'eventuale troncamento è riportato nei metadati.

### Sorgenti e dipendenze

```sh
python -m filegnos find --language python --repository . --no-venv --no-dependency --no-cache --summary
python -m filegnos find --manifest ./pyproject.toml --dependency --limit 10
```

Il linguaggio deriva dall'estensione del sorgente e rimane indipendente
dalla categoria effettiva. Ogni nome ha il proprio contesto, anche quando
due nomi puntano allo stesso inode. `--repository` seleziona la radice Git
più vicina, `--manifest` il file manifest di progetto più vicino. A parità
di directory prevale il primo percorso in ordine lessicografico.
I filtri booleani hanno anche la forma negativa `--no-…` e sono indipendenti.

- `--venv` riconosce `pyvenv.cfg`, `.venv`, `venv`, `.virtualenv` e `.virtualenvs`.
- `--dependency` riconosce `node_modules`, `site-packages`, `dist-packages` e `vendor`.
- `--cache` riconosce directory di cache come `.cache`, `__pycache__` e `.pytest_cache`.

`--summary` affianca alla pagina `nodes` il conteggio di tutti i percorsi
filtrati. In `summary.ast`, `parsed` su `eligible` dà la copertura AST Python.
I conteggi di simboli e import riguardano solo gli AST salvati. `truncated`
conta gli AST con risultati limitati. I filtri consultano il checkpoint
senza escludere file dall'inventario.

### Depositi e formati IA

Su un indice esistente, ripetere `scan` per ricostruire gli alias
Safetensors e `enrich` per analizzare i nuovi candidati. Anche un refresh
mirato del collegamento intermedio aggiorna le relazioni della radice.
La sola correzione degli alias riutilizza le analisi già valide.

Un symlink `.safetensors` può indicare un file regolare senza estensione
attraverso una catena di massimo 40 symlink. Ogni passaggio deve essere
indicizzato nella stessa radice. Filegnos scarta cicli, percorsi esclusi,
destinazioni mancanti e percorsi che attraversano directory collegate.
Controlla la catena prima e dopo la lettura e apre soltanto il file
regolare finale. Il riconoscimento del formato richiede un header valido.

Per un manifest Ollama in `STORE/manifests/REGISTRO/NAMESPACE/MODELLO/TAG`,
`relations` espone il digest dichiarato, il ruolo del livello e il file
regolare corrispondente in `STORE/blobs`, se indicizzato. `status.ollama`
conta separatamente riferimenti, riferimenti irrisolti e byte dei blob
unici. Il controllo riguarda il formato del digest. Il contenuto non viene
riletto per calcolarne l'hash.

`inspect` e `find` mostrano `engine_context` quando nome, posizione o manifest
collegano eseguibili, installazioni, librerie, livelli o pesi candidati.
Le librerie conservano la propria categoria. La compatibilità a runtime
rimane `unknown`. I metadati GGUF separano ruolo, stato del parser e
indizi di download interrotto. Con un budget insufficiente rimangono
disponibili le evidenze già lette. Un header completo può appartenere
a un vocabolario senza tensori o a un download ancora parziale.

I candidati ONNX segnalano la presenza in `test` o `tests`. Per i `.pth`
in `site-packages` o `dist-packages` il controllo del testo arriva a 8 KiB
entro il budget per file. Le firme ZIP o pickle sono solo indizi di
checkpoint. Nessun contenuto viene deserializzato con pickle o eseguito.

## Stati e approfondimento progressivo

| Stato | Significato | Evoluzione |
|---|---|---|
| `pending` | File nuovo o con fingerprint modificato; analisi da svolgere | `enrich` prova a elaborarlo |
| `ready` | Elaborazione completata per gli estrattori disponibili, oppure oggetto non regolare che non richiede contenuti | Una modifica dei metadati rimette un file in coda |
| `skipped` | Lettura esclusa dalla policy o dal budget | Il motivo è nelle evidenze; `--retry` rimette in coda |
| `error` | Lettura o parsing fallito | La classe dell'errore è nelle evidenze; `--retry` rimette in coda |

Un `ready` non significa «compreso completamente»: un file di tipo sconosciuto può essere stato soltanto controllato nei primi byte. Se il file cambia tra scansione e approfondimento, viene contato come `stale` nel risultato dell'operazione e lasciato in attesa; eseguire una nuova scansione per acquisire i metadati correnti.

La coda privilegia i file promossi esplicitamente, poi i percorsi nei depositi di manifest, i riferimenti Ollama e gli alias Safetensors, i candidati modello o motore, i blob e `config.json`. Seguono i file da 64 MiB in su e gli altri file. A parità di priorità prevale il più recente fra accesso, creazione disponibile e modifica. La dimensione influisce solo sull'ordine di analisi.

```powershell
python -m filegnos enrich --limit 25 --max-bytes 524288
python -m filegnos status
```

I file `skipped`/`error` invariati non vengono riprovati a ogni giro. Dopo aver corretto la causa o aumentato il budget, usare:

```powershell
python -m filegnos enrich --retry --limit 25 --max-bytes 1048576
```

`--retry` rimette in coda tutti i file saltati/falliti del database, poi rispetta il limite del lotto; non riapre un file che rimane escluso dalla policy e non riprocessa automaticamente tutti i `ready`. Dopo una modifica esterna eseguire prima `scan`.

Il budget è per file, non per l'intero lotto; l'intervallo ammesso da `enrich` è 64–1.048.576 byte. I parser di sorgenti e manifest richiedono che il file completo rientri nel budget; i formati di pesi leggono header e metadati. I nomi sensibili riconosciuti, fra cui `.env`, chiavi private e percorsi `.ssh`, `.aws`, `.gnupg`, vengono inventariati ma non letti dagli estrattori. Il filtro dei nomi non è un riconoscitore universale di segreti. Il database conserva nomi, simboli e metadati selezionati, non i corpi integrali dei sorgenti.

I symlink e reparse point sono censiti senza seguire i target. L'apertura controlla identità e metadati prima e dopo la lettura; queste verifiche non costituiscono un sandbox contro filesystem ostili o parser sottoposti a input avversari. Nessun programma, modulo indicizzato o modello viene eseguito.

## Dimensioni e terminale

`usage`, `tree` e `browse` accettano la stessa opzione `--metric`.
La popolazione comprende i soli file regolari del sottoalbero richiesto.
Le directory raggruppano i discendenti, i symlink hanno peso zero.

| Metrica | Misura |
| --- | --- |
| `logical-paths` (predefinita) | Lunghezza logica di ogni nome, come `tree_size` e `status.apparent_bytes` |
| `logical-unique` | Lunghezza una volta per device e inode, come `status.unique_file_bytes` |
| `allocated-unique` | `st_blocks × 512` una volta per device e inode, come `status.unique_allocated_bytes` |

`usage` esporta JSON completo. I totali per categoria e per ramo sommano
ciascuno a `total_bytes` per una directory. `--limit` e `--offset` suddividono
solo i dettagli dei rami, dei nomi alternativi e delle lacune. `truncated`
segnala dettagli omessi. L'attribuzione nelle viste uniche precede il
raggruppamento. Prevalgono modelli e motori, poi manifest e sorgenti,
altre categorie specifiche e infine file generici. A parità prevale il
percorso lessicograficamente minore. L'attribuzione riparte da capo quando
si entra in un ramo. `aliases` elenca i nomi alternativi e il nome scelto.
`shared_bytes` conta una volta gli inode con nomi in più rami immediati.
Il dato di ciascun ramo include la propria partecipazione e non va sommato.

Le identità ignote si contano per percorso. I blocchi mancanti restano
fuori dal subtotale allocato. Se due nomi riportano misure diverse dopo un
refresh mirato, prevale il massimo salvato. Controllare `unknown_identities`,
`unavailable_blocks`, `inconsistent_identities` e `measurement_complete`.
La copertura della scansione è distinta. `coverage_complete` e `gaps` segnalano
le lacune anche quando esistono ancora dati precedenti. Il terminale mostra
«inaccessibile» per le directory illeggibili. Reflink, compressione e
snapshot impediscono di dedurre lo spazio recuperabile da questi totali.

```sh
python -m filegnos usage . --metric allocated-unique
python -m filegnos tree . --metric logical-unique
python -m filegnos browse . --metric allocated-unique
```

```powershell
python -m filegnos tree . --limit 30 --offset 0
python -m filegnos find gguf --limit 20
python -m filegnos find --category model_candidate
python -m filegnos inspect ./filegnos/core.py
python -m filegnos relations ./filegnos/core.py
python -m filegnos map . --max-bytes 8192
python -m filegnos browse .
```

Il navigatore è una prima interfaccia a righe, portabile, non ancora un'applicazione curses a schermo intero. Mostra 30 elementi per pagina, ordinati per dimensione: numero per entrare/ispezionare, `u` per risalire, `n`/`p` per pagina, `i` per dettagli della directory, `s` per stato, `e` per promuovere il sottoalbero corrente ed elaborare 25 file in attesa, `q` per uscire. Il lotto può proseguire su altri file della coda se quelli del sottoalbero sono esauriti. Non elimina file. La ricerca è disponibile con `find`; il navigatore non offre ancora ricerca interattiva.

## API locale

Avviare il server in un terminale e interrogarlo da un altro:

```powershell
python -m filegnos serve --socket .filegnos/run/index.sock --datagram
```

```powershell
python -m filegnos request --socket .filegnos/run/index.sock '{"jsonrpc":"2.0","id":1,"method":"status"}'
python -m filegnos request --socket .filegnos/run/index.sock '{"jsonrpc":"2.0","id":2,"method":"search","params":{"category":"repository","limit":20}}'
```

Il server stampa le capacità effettive all'avvio. Il trasporto principale è `AF_UNIX/SOCK_STREAM`; `--datagram` tenta anche `SOCK_DGRAM` a `SOCKET.dgram`. Se non disponibile, lo stream rimane attivo e `datagram_error` ne spiega il motivo. Su Windows è presente un adattatore Winsock per le build Python che non espongono `socket.AF_UNIX`; resta necessario il supporto del sistema operativo. Non presumere supporto DGRAM su Windows. Usare percorsi socket brevi per rispettare i limiti del sistema operativo.

Il protocollo è un sottoinsieme documentato di JSON-RPC 2.0, versione applicativa `api_version: 1`:

- Una richiesta JSON UTF-8 per connessione stream, terminata da newline; una risposta terminata da newline, poi chiusura. Una richiesta per datagramma, con indirizzo client associato per ricevere la risposta.
- `params` deve essere un oggetto con parametri nominati. Batch e parametri posizionali non sono supportati. `id` accetta stringa, intero o null; includerlo per ricevere risposta. Le notifiche senza `id` non ricevono risposta.
- Massimo 65.536 byte per frame, limite applicato anche alla risposta. Se la risposta è troppo grande arriva errore `-32001`: ridurre il limite o restringere la query. Per `get`, che non è paginato, un record troppo grande resta un limite del prototipo.
- Query paginate con `limit` e `offset`; usare `limit` fra 1 e 200 per l'API. Il limite CLI/core è 1–1.000. L'ordine delle pagine può cambiare se viene committata una nuova scansione fra richieste: non esiste ancora un cursore vincolato a una generazione.

| Metodo | Parametri | Risultato |
|---|---|---|
| `capabilities` | Nessuno | Versione, trasporti realmente attivi, limiti e metodi |
| `status` | Nessuno | Radici, generazioni, copertura, errori, conteggi e coda |
| `get` | `path` | Nodo, dettagli e contesto repository; null se assente |
| `children` | `path`, `metric`, `limit`, `offset` | Figli ordinati per la misura scelta |
| `usage` | `path`, `metric`, `limit`, `offset` | Totali, categorie e dettagli paginati |
| `search` | `query`, `category`, filtri di contesto, `summary`, `limit`, `offset` | Ricerca e riepilogo AST facoltativo |
| `relations` | `path`, `limit`, `offset` | Relazioni originate dal file |
| `context` | `path`, `max_bytes`, `limit` | Mappa compatta con evidenze, simboli e import nominali |

Gli endpoint sono di sola lettura rispetto alle operazioni richieste dai client. Il processo server, per impostazione predefinita, completa però fino a 10 file `pending` circa ogni secondo. È lavoro seriale nel ciclo del server: un lotto di parsing può ritardare le query. Impostare `--enrich-batch 0` per disabilitarlo. Senza opzioni aggiuntive, il server non rileva modifiche esterne; usare `scan` separatamente sullo stesso database oppure abilitare la scansione periodica:

```powershell
python -m filegnos serve --watch . --watch ../depkiller --interval 30 --datagram
```

`--watch` è ripetibile e applica una scansione completa iniziale prima di aprire il socket, poi una riconciliazione O(N) a intervalli. `--interval` è espresso in secondi, minimo 1 e predefinito 30; l'intervallo riparte al termine del giro. **Le query si fermano durante ciascuna scansione** in questo prototipo. Questo è polling portabile, non un watcher nativo o un journal; i contenuti invariati continuano a essere riutilizzati.

Su POSIX il socket richiede una directory privata dell'utente con modalità `0700`; su Windows l'accesso dipende dalle ACL della directory. Un endpoint esistente non viene cancellato automaticamente: scegliere un altro percorso oppure verificare manualmente che quello vecchio sia davvero inutilizzato. `Ctrl+C` chiude il server. Non esiste un listener TCP.

## Implementato e sviluppi successivi

| Area | Implementato | Sviluppo successivo |
|---|---|---|
| Inventario | `scandir`, metadati, SQLite WAL, generazioni e più radici disgiunte | Backend nativi e pubblicazione progressiva del bootstrap |
| Incrementalità | Riuso semantico dei file invariati; aggiornamento mirato esplicito; polling opzionale | MFT/USN su NTFS; FSEvents su macOS; inotify/fanotify dove appropriati; recupero overflow/cursori |
| Classificazione | Regole, header limitati, contesto repository, candidati modello/runtime | Database MIME completo e adattatori specializzati |
| Codice | AST Python, import nominali, dipendenze dichiarate Python/npm e mappa entro budget | Risoluzione dei riferimenti, estrattori multilingua, ranking a grafo |
| Query | Indici SQLite su parent/categoria/stato; ricerca sottostringa | Indici di ricerca dedicati e profiling su milioni di entry |
| API | Stream, datagrammi opzionali, capability detection, limiti | Concorrenza, cursori stabili per generazione, notifiche controllate |
| Terminale | Navigazione a righe, pagine e dettagli | TUI a schermo intero con ricerca, filtri e aggiornamenti live |
| Integrazione | Package e protocollo utilizzabili separatamente | Adattatori SMoA/depkiller; nessun collegamento automatico attuale |

Il backend attuale visita anche le directory nascoste e gli ambienti di dipendenze; non implementa ancora `.gitignore` o una modalità «un solo filesystem». Scegliere radici deliberate. Anche `search` usa per ora una ricerca di sottostringa in SQLite, non un indice full-text/trigrammi: latenza su grandi cataloghi ancora da misurare.

Un primo adattatore SMoA dovrebbe chiedere candidati modello/runtime, riportare evidenze e freschezza, poi lasciare a SMoA verifica PATH, compatibilità e configurazione. Un adattatore depkiller dovrebbe chiedere radici progetto e file cambiati, mantenendo in depkiller l'analisi dell'uso delle dipendenze. Entrambi devono distinguere `pending`, lacune di copertura e assenza; nessuno deve trattare il checkpoint come prova di presenza corrente senza riconciliazione.

I benchmark vanno riportati con dataset, hardware e stato della cache. Il piano nella [ricerca](research.md#prove-necessarie-prima-di-chiamarlo-iperveloce) separa costo del bootstrap, riapertura, aggiornamento mirato e analisi dei contenuti. Il prototipo non promette ancora prestazioni equivalenti a Everything né soli delta su ogni filesystem.

## Mappa compatta per agenti

`map PATH --max-bytes 8192 --limit 100` produce un oggetto JSON completo entro il budget, senza newline finale. Include generazione, copertura, indicatore di troncamento e al massimo otto simboli/import per file; le relazioni restano nominali, non un call graph risolto. La selezione privilegia repository, manifest, modelli e sorgenti, poi la dimensione. Non implementa ancora il ranking a grafo di Aider. Le query non leggono i contenuti originali. Il [riferimento API](api.md) documenta anche il metodo `context`, con budget massimo di 60.000 byte sul socket.

## Misure storiche e verifica del prototipo

Misura del prototipo precedente all’estrazione nel repository autonomo, eseguita il 26 dicembre 2026: Windows 11 build 26300, CPython 3.14.11, AMD64, 12 CPU logiche. Fixture con 10.000 piccoli sorgenti Python e 101 directory, appena creata: cache del sistema calda, nessun confronto a freddo o con concorrenti. È una singola esecuzione nel contesto di lavoro, non un benchmark indipendente dell'hardware. I dati completi sono in [benchmark.json](benchmark.json).

| Operazione | Tempo misurato | Lavoro osservato |
|---|---:|---|
| Prima scansione dei metadati | 3,628 s | 10.101 nodi, zero letture di contenuto |
| Primo approfondimento completo | 24,652 s | 10.000 file, 507.780 byte letti |
| Riconciliazione completa senza cambiamenti | 3,791 s | Nuova enumerazione O(N) dei metadati |
| Approfondimento dopo riconciliazione invariata | 0,091 ms | Zero file e zero byte riletti |
| Refresh mirato di dieci file in dieci directory | 384,4 ms + 36,1 ms | Enumerate 1.000 entry; rianalizzati solo 10 file, 510 byte |
| Query figli, 30 elementi | p50 0,949 ms; p95 1,563 ms | 100 campioni sul checkpoint |
| Riapertura database e prima query | 7,494 ms | Nessuna scansione del disco |

Il database finale occupava 23.126.016 byte. Il primo approfondimento è ancora costoso: il profiling ha mostrato prevalenza dei controlli dei metadati e delle aperture. Quattro worker, con al massimo 32 lavori in volo e un solo writer SQLite, riducono la latenza senza eliminare i controlli dell'estrattore. Il server attende comunque la fine del lotto prima di servire altre query. Queste misure convalidano soprattutto il riuso e la consultazione; **non dimostrano ancora un indicizzatore universale iperveloce**.

Riproduzione:

```powershell
python -B tools/benchmark_filegnos.py --files 10000 --output .filegnos/benchmark.json
python -B -m unittest discover -p 'test_filegnos*.py'
```

La fixture viene creata sotto `.filegnos/bench` e rimossa al termine. Lo script fallisce invece di pubblicare tempi validi se l'approfondimento iniziale non completa, se il giro invariato rilegge contenuti o se il delta non corrisponde ai file modificati.

Verifica storica precedente all’estrazione: **63 test del prototipo, 59 superati e 4 esclusi per piattaforma/privilegi**. Ripetere il comando sopra per verificare il checkout e l’ambiente correnti. Sono state provate connessioni AF_UNIX stream reali su Windows, anche contro l'indice SQLite; hard link reali, rollback, errori di accesso, rinomine, aggiornamenti della stessa dimensione, budget e invalidazione della versione dell'estrattore. I quattro esclusi riguardano due creazioni symlink non consentite, DGRAM assente su Windows e permessi POSIX; reparse e no-follow sono coperti anche con simulazioni. Nel sandbox i test socket possono essere esclusi per bind Winsock negato: per validare il trasporto occorre eseguirli in un ambiente che consenta socket locali.

Per riprendere lo sviluppo nel repository autonomo consultare [HANDOFF.md](HANDOFF.md). Le misure conservate in `benchmark.json` non sono state rigenerate dalla sola rinomina.

La [verifica multipiattaforma](validation.md) descrive la matrice CI e il comando
`python -B tools/check_filegnos.py --require-platform-capabilities`, che genera un
report JSON e fallisce se una capacità richiesta viene saltata o non è coperta.
Include nuove prove con permessi reali e modifiche del filesystem durante
l'analisi. I risultati storici sopra restano distinti dalle nuove esecuzioni.
