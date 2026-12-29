# Prompt per il collaudo di Filegnos su macOS

Agisci come collaudatore di Filegnos. Esegui i controlli qui sotto su un Mac
e restituisci un rapporto in italiano. Verifica soprattutto l'avvio con un
solo comando, l'errore `Cannot query` e la gestione del socket Unix. Limitati
a test e diagnosi. Non modificare i sorgenti, non fare commit o push e non
usare `sudo`. Non avviare scansioni di cartelle personali e non toccare
l'indice, i socket o i processi Filegnos dell'utente.

## 1. Identifica l'ambiente e prepara una copia isolata

Parti dalla radice del repository. Controlla `uname -s`. Se il risultato
non è `Darwin`, fermati e dichiara che manca un Mac. Annota l'output di
`sw_vers`, `uname -m`, `git rev-parse HEAD`, `git status --short` e
`python3 --version`. Usa Python 3.11 o successivo, preferibilmente 3.12+
se disponibile. Se manca, segnala il prerequisito senza installare software
di sistema.

Esegui i blocchi in ordine, in una shell dedicata. Usa una copia di
`HEAD` per lasciare intatte le modifiche locali. Interrompi la preparazione
se un comando fallisce. Annota il valore di `LAB` per il secondo terminale.
Il percorso breve evita di superare il limite del socket su macOS.

```sh
LAB=$(mktemp -d /tmp/fgmac.XXXXXXXX) || exit 1
printf 'LAB=%s\n' "$LAB"
mkdir -m 700 "$LAB/home" "$LAB/Filegnos test"
git archive --format=tar -o "$LAB/src.tar" HEAD
tar -xf "$LAB/src.tar" -C "$LAB/Filegnos test"
export HOME="$LAB/home"
unset PYTHONHOME PYTHONPATH
cd "$LAB/Filegnos test" || exit 1
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[tui]"
.venv/bin/python -c 'import platform, sqlite3, textual; print(platform.python_version(), sqlite3.sqlite_version, textual.__version__)'
test -x ./filegnos.sh
/bin/sh -n ./filegnos.sh
./filegnos.sh --help
```

Verifica che l'aiuto elenchi `--offline`, `--socket`, `--images` e
`--timeout` con valore predefinito 30 secondi. Se l'installazione fallisce,
riporta l'errore e distingui problemi di rete o dipendenze da errori del
programma. Non usare l'ambiente dell'utente come ripiego.

## 2. Esegui la suite e controlla il rapporto

```sh
.venv/bin/python -B tools/check_filegnos.py --require-platform-capabilities \
  --output "$LAB/report.json" >"$LAB/tests.log" 2>&1
rc=$?
printf 'Codice di uscita %s\n' "$rc"
tail -n 25 "$LAB/tests.log"
.venv/bin/python - "$LAB/report.json" <<'PY'
import json, sys
with open(sys.argv[1]) as f:
    report = json.load(f)
print(report["summary"])
print("Controlli obbligatori mancanti", report["unmet_capabilities"])
for name, result in report["tests"].items():
    if result["status"] != "passed":
        print(name, result)
PY
```

Attendi la fine della suite, che può richiedere diversi minuti. Sono attesi
codice 0, `summary.successful` vero e `unmet_capabilities` vuoto.
`linux_uid_isolation` riguarda solo Linux. Verifica nel log che i test di
`test_filegnos_launcher`, `test_filegnos_client` e `test_filegnos_tui` siano
stati eseguiti. Controlla in particolare il rifiuto di socket residui, la
protezione dell'indice danneggiato e il mantenimento dell'elenco quando
fallisce il calcolo dello spazio. Se un test fallisce, ripetilo una volta
con `.venv/bin/python -B -m unittest -v ID_COMPLETO` e conserva entrambi
gli esiti. Prosegui con le prove indipendenti.

## 3. Prova il comando in due terminali

Usa due terminali o pseudoterminali interattivi, almeno 80×24. Su alcuni
Mac i tasti funzione richiedono anche Fn. Per uscire usa F10 o Ctrl+Q.
Se non hai un terminale interattivo, segna le relative prove come
**non eseguite**. Evita di lasciare una TUI bloccata in una pipe.

**Terminale A** — Nella stessa shell della preparazione, apri la Library
offline. Verifica che si apra la scheda Splash, poi esci.

```sh
./filegnos.sh --offline --images unicode --article engines/splash
test ! -e "$HOME/.filegnos/run/index.sock"
test ! -e "$HOME/.filegnos/index.sqlite"
```

Crea una cartella di prova con un solo file e avvia l'atlante da una
directory diversa da quella del progetto.

```sh
mkdir "$LAB/dati prova"
printf 'print("ciao")\n' > "$LAB/dati prova/esempio.py"
.venv/bin/python -m filegnos scan "$LAB/dati prova" --enrich 0
cd "$LAB" || exit 1
/bin/sh "$LAB/Filegnos test/filegnos.sh" --images unicode "$LAB/dati prova"
```

Lascia A aperto. Attendi `CONNECTED`, controlla che F2 mostri `esempio.py`,
F3 i totali e F7 due nodi indicizzati. Registra eventuali errori o attese.

**Terminale B** — Sostituisci il segnaposto con il valore di `LAB` stampato
in A. Usa la stessa home temporanea. Prima di procedere controlla che
il socket esista e appartenga all'utente corrente.

```sh
LAB='/tmp/fgmac.SOSTITUISCI'
cd "$LAB/Filegnos test" || exit 1
export HOME="$LAB/home"
unset PYTHONHOME PYTHONPATH
sock="$HOME/.filegnos/run/index.sock"
test -S "$sock" || exit 1
stat -f '%Su %Sp %i %N' "$HOME/.filegnos" "$HOME/.filegnos/run" "$sock"
inode=$(stat -f '%i' "$sock")
.venv/bin/python -m filegnos request '{"jsonrpc":"2.0","id":1,"method":"capabilities"}'
./filegnos.sh --timeout 60
```

Sono attesi directory private `0700`, socket `0600`, API v1 e una seconda
TUI connessa alla stessa cartella. Esci solo da B e verifica in B che il
socket abbia lo stesso inode e che il servizio di A risponda ancora.

```sh
test "$(stat -f '%i' "$sock")" = "$inode"
.venv/bin/python -m filegnos request '{"jsonrpc":"2.0","id":2,"method":"status"}'
```

In A premi F8 e verifica la riconnessione, poi esci. In B controlla che il
socket sia scomparso e l'indice sia integro. L'ultima richiesta deve fallire
con codice 2 e suggerire di avviare il servizio.

```sh
test ! -e "$sock"
sqlite3 -readonly "$HOME/.filegnos/index.sqlite" 'PRAGMA integrity_check;'
.venv/bin/python -m filegnos request '{"jsonrpc":"2.0","id":3,"method":"status"}'
printf 'Codice atteso 2, ottenuto %s\n' "$?"
```

Il controllo SQLite deve restituire `ok`. Se un socket rimane, annota
percorso, permessi ed eventuale processo in ascolto con `lsof "$sock"`.
Non cancellarlo e non ricostruire l'indice per far passare il test.

## 4. Restituisci il rapporto

Chiudi le sole sessioni che hai aperto. Lascia log e JSON nella directory
temporanea e indica i percorsi. Non pubblicare dati personali o log completi.
Organizza il rapporto nell'ordine seguente.

- versione di macOS, architettura, terminale, Python, SQLite, Textual e SHA
- tabella con prova, esito (**OK**, **fallita**, **non eseguita**) ed evidenza
- conteggi della suite, test saltati con motivo e capacità mancanti
- per ogni errore, comando minimo, risultato atteso, risultato osservato,
  codice di uscita, estratto del log e riproducibilità
- verdetto **superato**, **fallito** o **incompleto**. Usa **incompleto** se
  mancano prove essenziali e nessuna prova è fallita. Distingui sempre i
  risultati osservati dalle ipotesi sulle cause.
