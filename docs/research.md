# Un indice semantico locale del filesystem

Ricerca e proposta: 26 dicembre 2026. Le fonti sono documentazione dei progetti e dei sistemi operativi; i punteggi sono una valutazione progettuale esplicita, non un benchmark né una validazione di mercato. Il prototipo Filegnos ora ha un repository autonomo: i comandi e le capacità effettivamente implementate sono descritti nella [guida operativa](guide.md). Le sezioni architetturali seguenti includono sviluppi proposti, non soltanto funzionalità già presenti.

## Verdetto

L'idea risolve un problema reale di SMoA e depkiller: entrambi scoprono file e ricavano significati, ma ripetono parte del lavoro e conservano evidenze differenti. Il prodotto utile è un **indice locale persistente, interrogabile e verificabile**, con una vista da terminale. La parte distintiva è collegare oggetti e significati — progetto, sorgente, ambiente, modello, runtime — indicando origine, freschezza e limiti di ogni conclusione.

La velocità da sola non basta a differenziarlo. Everything, plocate, ncdu e gdu coprono già molto bene inventario, ricerca di nomi e spazio occupato. Spotlight offre già estrazione estensibile di metadati. L'opportunità è un contratto comune per programmi e agenti: «quali modelli sono qui?», «a quale progetto appartiene questo file?», «quale evidenza suggerisce che questo sia un runtime?», «quali simboli sono cambiati?». Non serve un LLM per il primo livello.

## Cosa esiste già

| Soluzione | Capacità rilevante documentata | Cosa riusare come principio | Spazio per questo progetto |
|---|---|---|---|
| [Everything](https://www.voidtools.com/support/everything/indexes/) | Indice di nomi, percorsi e proprietà opzionali; USN per cambiamenti NTFS | Inventario economico e aggiornamento dal journal | Evidenze semantiche di progetto, modello e codice condivise fra consumatori |
| [plocate](https://plocate.sesse.net/) | Indice invertito a trigrammi per restringere le ricerche; risultati filtrati secondo visibilità dei percorsi | Query indicizzate e rispetto dei permessi | Classificazione, relazioni e aggiornamenti oltre il nome |
| [ncdu](https://dev.yorhel.nl/ncdu/man) | Navigazione terminale, import/export, dimensione apparente e uso disco, gestione degli hard link | UI semplice, conteggi definiti, snapshot riapribile | Servizio persistente e analisi semantica |
| [gdu](https://github.com/dundee/gdu) | Analizzatore di spazio con interfaccia console, scritto in Go | Baseline prestazionale da misurare sullo stesso dataset | Grafo ed evidenze condivisi fra applicazioni |
| [Watchman](https://facebook.github.io/watchman/docs/troubleshooting.html) | Monitoraggio dei cambiamenti e ricostruzione quando perde sincronizzazione | Overflow e perdita di eventi devono invalidare la fiducia nel delta | Classificazione e API di inventario sopra il monitoraggio |
| [Spotlight](https://developer.apple.com/library/archive/documentation/Carbon/Conceptual/MetadataIntro/MetadataIntro.html) | Ricerca per metadati e importatori estensibili | Estrattori specializzati separati dall'indice | Contratto portabile, locale, esplicito su copertura e relazioni di sviluppo |
| [Aider repo map](https://aider.chat/docs/repomap.html) | Simboli e firme, grafo di dipendenze, selezione entro un budget | Restituire contesto rilevante e limitato | Estendere il perimetro ai file non sorgente senza promettere comprensione universale |
| [TreeMap Disk Visualizer](https://github.com/Prithvi-Web/TreeMap-Disk-Visualizer) | Visualizzazione spazio, storia, proprietà applicative; interfaccia web/desktop e nucleo Rust | Separare scansione, aggregati e presentazione | Interfaccia terminale e API come prodotto principale |

Queste righe confrontano le capacità documentate pertinenti, non affermano che ogni concorrente sia privo di tutte le altre funzioni.

## Correzioni alle ipotesi iniziali

**Non esiste una FAT universale consultabile.** NTFS usa la MFT; Microsoft espone `FSCTL_ENUM_USN_DATA` per enumerare dati relativi ai record MFT e `FSCTL_READ_USN_JOURNAL` per i cambiamenti. Il journal è un'ottimizzazione concreta rispetto alla scansione completa. Accesso, filesystem supportato e privilegi vanno rilevati. Le strutture restituite non sono un indice semantico né sostituiscono necessariamente tutte le letture di metadati. [Enumerazione NTFS](https://learn.microsoft.com/en-us/windows/win32/api/winioctl/ni-winioctl-fsctl_enum_usn_data), [change journal](https://learn.microsoft.com/en-us/windows/win32/fileio/change-journals).

**Un repository non contiene necessariamente solo codice.** `.git` può essere anche un file, come nei worktree; esistono repository bare. Il marcatore stabilisce una relazione `belongs_to_project`, senza trasformare immagini, pesi e database in sorgenti. La documentazione Git descrive queste forme. [Repository layout](https://git-scm.com/docs/gitrepository-layout).

**Dimensione, estensione e bit eseguibile sono indizi distinti.** Un grande file può essere un video o un'immagine disco; uno script eseguibile non certifica un motore funzionante. Salvare `mime_guess`, `format`, `role`, `evidence` e `confidence` separatamente. La specifica Shared MIME-info combina nomi e contenuti; conviene adottare la sua terminologia e poter integrare un database MIME, senza chiamare conforme un semplice dizionario di estensioni. [Shared MIME-info](https://specifications.freedesktop.org/shared-mime-info/latest/).

**GGUF e MLX appartengono a livelli diversi.** GGUF è un formato; MLX è un framework, e MLX-LM usa modelli organizzati con configurazioni e pesi. Un `.safetensors` non dimostra da solo compatibilità MLX. Identificare prima il contenitore, poi cercare metadati e struttura del pacchetto; compatibilità e corretta esecuzione restano una verifica separata. [GGUF](https://huggingface.co/docs/hub/gguf), [MLX-LM](https://github.com/ml-explore/mlx-lm).

**Le date non sono una prova di rilevanza.** La creazione può non essere disponibile, `ctime` su Unix significa cambiamento di stato, e `atime` dipende dal filesystem e dalle politiche di montaggio. Il programma stesso può influenzare gli accessi. Conservare valori mancanti e provenienza, usare domanda dell'utente e modifiche recenti come priorità, accesso/creazione come segnali secondari. [Campi e disponibilità di statx](https://man7.org/linux/man-pages/man2/statx.2.html).

## Architettura proposta

```text
backend metadati / journal / scansione portabile
                     |
       inventario persistente + stato di copertura
                     |
          coda di approfondimento con budget
             /              |              \
       MIME/formati    progetti/modelli    simboli/import
             \              |              /
                fatti ed archi con evidenza
                     |
            query/API locale + navigatore TUI
                     |
                 SMoA / depkiller
```

La prima passata acquisisce percorsi, tipo filesystem, identità disponibile, dimensioni e date. Deve poter rispondere prima che finisca l'analisi dei contenuti. La seconda fase legge soltanto file selezionati con limiti espliciti di byte e numero di elementi. La terza approfondisce manifest, configurazioni e sorgenti supportati. Le richieste dei client aumentano la priorità di un sottoalbero; un meccanismo di invecchiamento evita di ignorare per sempre i file vecchi.

Ogni osservazione dovrebbe contenere almeno origine, versione dell'estrattore, fingerprint dei metadati, data dell'osservazione, stato completo/parziale/errore e motivazione. I punteggi di confidenza sono ordinali, non probabilità calibrate. Una query deve poter distinguere «assente» da «non ancora analizzato» e «ultima scansione incompleta».

### Persistenza e checkpoint corretti

SQLite è una scelta adatta al prototipo: schema versionato, indici su parent, tipo e priorità, transazioni per lotti e un solo writer. WAL permette lettori concorrenti al writer, ma non elimina il vincolo di un writer alla volta e richiede database locale; evitare un database WAL condiviso su rete. Il checkpoint SQLite del WAL è diverso dal checkpoint applicativo che identifica fino a quale evento l'inventario è aggiornato. [SQLite WAL](https://sqlite.org/wal.html).

Per un backend con journal durabile: conservare insieme identità del volume, identità/generazione del journal e cursore; applicare mutazioni e avanzamento del cursore nella stessa transazione. Enumerare e riprodurre gli eventi intercorsi prima di dichiarare il bootstrap completato. Un evento suggerisce cosa ricontrollare: rename, sostituzione atomica e aggiornamenti multipli richiedono riconciliazione dell'oggetto e dei suoi percorsi. Identità e nome sono entità distinte; un hard link è un altro nome dello stesso oggetto.

Per il fallback portabile: ripetere l'enumerazione dei metadati e riusare analisi dei file invariati. Questo è **approfondimento incrementale**, non una scansione di soli delta: il costo dell'enumerazione resta proporzionale agli oggetti visitati. Non saltare ricorsivamente una directory solo perché il suo `mtime` è invariato: una modifica al contenuto di un file discendente non richiede una modifica della directory antenata. Dimensione e timestamp riducono le letture ma non costituiscono una prova crittografica dell'identità del contenuto; rendere disponibile una riconciliazione esplicita.

Nessuna cancellazione in massa dell'indice dopo un errore di accesso: rimuovere i record non più presenti soltanto per porzioni enumerate con successo. In caso di scansione interrotta conservare l'ultima generazione valida, oppure indicare chiaramente la copertura parziale. Un cursore del journal scaduto, volume sostituito o overflow impone una nuova riconciliazione.

### Backend per piattaforma

| Sistema | Bootstrap e aggiornamento raccomandati | Limite da esporre |
|---|---|---|
| Windows/NTFS | Enumerazione MFT tramite API documentate, metadati aggiuntivi, replay USN | Privilegi, journal rimosso/troncato, volumi non NTFS; fallback esplicito |
| macOS | Enumerazione portabile, FSEvents per volume con UUID/event ID; Spotlight come fonte facoltativa | Eventi aggregati o persi, storia indisponibile, copertura Spotlight non coincidente con inventario |
| Linux | Enumerazione, inotify per radici selezionate; fanotify come backend separato dove supportato | inotify non è ricorsivo né un journal durabile; riavvio/offline e overflow richiedono riconciliazione |
| Rete/rimovibili/altri FS | Enumerazione e riconciliazione periodica con budget | Latenza, disconnessioni, identità e timestamp differenti; indicare dati obsoleti |

Apple raccomanda stream per disco quando serve persistenza e prevede una nuova scansione dopo perdita degli eventi. Watchman tratta analogamente l'overflow come perdita di sincronizzazione. fanotify può monitorare oggetti di un filesystem montato, ma ha capacità e requisiti propri: non è un sostituto portabile automatico. [FSEvents](https://developer.apple.com/library/archive/documentation/Darwin/Conceptual/FSEvents_ProgGuide/UsingtheFSEventsFramework/UsingtheFSEventsFramework.html), [UUID dello stream](https://developer.apple.com/documentation/coreservices/1444453-fseventscopyuuidfordevice), [inotify](https://man7.org/linux/man-pages/man7/inotify.7.html), [fanotify](https://man7.org/linux/man-pages/man7/fanotify.7.html), [Watchman](https://facebook.github.io/watchman/docs/troubleshooting.html).

### API e terminale

Usare `AF_UNIX/SOCK_STREAM` per query paginate e risposte grandi, con framing documentato, limiti di messaggio, timeout, identificatore richiesta e versione del protocollo. JSON-RPC 2.0 è un'opzione standard indipendente dal trasporto; se si implementa soltanto un sottoinsieme, dichiararlo invece di promettere conformità completa. Il framing dei messaggi è una scelta aggiuntiva rispetto a JSON-RPC. [Specifica JSON-RPC](https://www.jsonrpc.org/specification).

`SOCK_DGRAM` è utile per richieste/notifiche piccole dove disponibile; non è intrinsecamente più veloce per ogni carico. Su Linux i datagrammi Unix preservano confini e ordine e sono affidabili a livello di trasporto; servono comunque gestione delle code, timeout, limiti e freschezza applicativa. Microsoft documenta supporto nativo stream e assenza di datagrammi nella propria introduzione di AF_UNIX: verificare la capacità reale a runtime e non promettere DGRAM su Windows. [Unix sockets](https://man7.org/linux/man-pages/man7/unix.7.html), [AF_UNIX su Windows](https://devblogs.microsoft.com/commandline/af_unix-comes-to-windows/).

Il socket appartiene all'utente, in una directory privata; non va pubblicato un indice ottenuto con privilegi più ampi a client meno privilegiati. Le query espongono generazione e stato di copertura. Il terminale mostra dimensione, ruolo, evidenza e avanzamento, consente entra/esci, ordinamento, ricerca e richiesta di approfondimento. Non occorre una UI web.

Distinguere dimensione logica, blocchi allocati disponibili e byte unici per identità. Sparse file, compressione, hard link, reflink e snapshot rendono scorretto promettere che la somma dei file equivalga esattamente allo spazio recuperabile. ncdu è un buon riferimento per descrivere queste differenze. [Manuale ncdu](https://dev.yorhel.nl/ncdu/man).

## Collegamento ai due progetti

In SMoA, `path_inventory.py` distingue presenza e precedenza in PATH dal funzionamento del runtime; `model_inventory.py` legge metadati GGUF con limiti senza caricare tensori. L'indice comune può fornire candidati ed evidenze già acquisite, lasciando a SMoA la compatibilità e la verifica dell'esecuzione.

depkiller dichiara un'analisi statica di metadati Python e sorgenti, con risultati compatti e snapshot riutilizzabili. Il servizio comune può fornire radici progetto, file cambiati, simboli/import e provenienza; la decisione su una dipendenza resta nel dominio di depkiller. Filegnos è ora un package autonomo con protocollo versionato; deve restare indipendente dall’orchestratore SMoA per evitare dipendenze circolari.

Per la mappa del codice iniziare con AST Python e manifest supportati. In seguito estrattori Tree-sitter per linguaggi selezionati; un indice universale deve ammettere file con sola metadatazione. Aider mostra il valore del grafo e della selezione entro un budget, non una tecnica che risolve automaticamente la semantica di qualunque formato. [Repo map](https://aider.chat/docs/repomap.html).

## Valutazione da 0 a 999

La scala misura attrattiva del progetto definito, non qualità del codice ancora da produrre. I valori esprimono giudizio, con incertezza almeno di alcune decine di punti: 912 non dimostra una superiorità misurata rispetto a 900.

| Criterio | Massimo | Idea iniziale | Prima rifinitura | Proposta finale |
|---|---:|---:|---:|---:|
| Utilità per problemi concreti | 200 | 180 | 185 | 190 |
| Differenziazione rispetto agli strumenti esistenti | 100 | 65 | 75 | 83 |
| Fattibilità e perimetro sostenibile | 150 | 105 | 125 | 135 |
| Correttezza, freschezza e gestione delle lacune | 150 | 90 | 120 | 140 |
| Interoperabilità e integrazione | 100 | 70 | 85 | 95 |
| Strategia prestazionale verificabile | 150 | 105 | 115 | 132 |
| Privacy e controllo dei contenuti | 100 | 90 | 93 | 95 |
| Adozione e manutenzione | 49 | 37 | 40 | 42 |
| **Totale** | **999** | **742** | **838** | **912** |

Il passaggio **742 → 838** deriva da backend per sistema operativo, separazione inventario/semantica, fallback dichiarato, classificazioni con evidenze e riuso persistente. Elimina le ipotesi di FAT universale, modello identificato dalla sola dimensione e aggiornamenti sempre perfetti.

Il passaggio **838 → 912** aggiunge consumatori concreti SMoA/depkiller, invarianti di recupero, API versionata, budget di analisi, priorità su richiesta, test di copertura e criteri prestazionali riproducibili. L'obiettivo commerciale o l'adozione reale non sono ancora validati. La maturità del primo prototipo va valutata separatamente e non eredita automaticamente questo voto.

## Prove necessarie prima di chiamarlo «iperveloce»

1. Dataset riproducibili da 10 mila, 100 mila e 1 milione di entry; includere molti file piccoli, modelli grandi/sparse, alberi profondi e hard link. Annotare hardware, filesystem, versione OS, antivirus, cache calda/fredda e privilegi.
2. Separare tempo al primo risultato, bootstrap completo, riapertura checkpoint, riconciliazione senza modifiche, aggiornamento di 100 file, latenza query p50/p95, RAM, dimensione DB e byte effettivamente letti.
3. Confrontare con `scandir`/`du`, ncdu e gdu a parità di metadati richiesti; Everything soltanto per la parte comparabile di nomi/metadati su Windows. Non confrontare una query su indice caldo con una scansione a freddo.
4. Verificare rename, delete, sostituzioni atomiche, directory negate, interruzione durante commit, volume offline, overflow, link/junction e file che cambiano durante la lettura. Una scansione incompleta non deve produrre falsi «tutto aggiornato».
5. Misurare precisione delle etichette con un corpus annotato: `.git` file, repository con media, `.safetensors` non MLX, file grandi non modelli, eseguibili rinominati. Separare rilevamento formato, ruolo ipotizzato e compatibilità verificata.
6. Obiettivi iniziali da validare, non promesse: query paginate su indice caldo p95 sotto 100 ms; nessuna rilettura di contenuti invariati in una riconciliazione ordinaria; zero perdita di record validi per una directory non leggibile; elaborazione del delta proporzionale alle modifiche soltanto dove il backend garantisce un journal valido.

Un prototipo Python con SQLite è adatto a validare contratto e correttezza, coerentemente con entrambi i progetti. Per milioni di oggetti, decidere se spostare enumerazione e aggregazioni in Rust/Go soltanto dopo profiling. Il principale vantaggio atteso viene dal non ripetere il lavoro e dal controllare l'I/O, prima ancora del linguaggio o del tipo di socket.
