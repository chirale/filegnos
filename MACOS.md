# Prompt per il collaudo di Filegnos su macOS

Agisci come collaudatore di Filegnos. Esegui i controlli qui sotto su un Mac
e restituisci un rapporto in italiano. Verifica soprattutto l'avvio con un
solo comando, l'errore `Cannot query`, la gestione del socket Unix,
l'ingrandimento dei ritratti e l'accesso ai crediti nella Library.
Limitati a test e diagnosi. Non modificare i sorgenti, non fare commit o push e non
usare `sudo`. Non avviare scansioni di cartelle personali e non toccare
l'indice, i socket o i processi Filegnos dell'utente.

## 1. Identifica l'ambiente e prepara una copia isolata

Parti dalla radice del repository. Controlla `uname -s`. Se il risultato
non è `Darwin`, fermati e dichiara che manca un Mac. Annota l'output di
`sw_vers`, `uname -m`, `git rev-parse HEAD`, `git status --short` e
`python3 --version`. Preferisci `uv` e Python 3.14 se disponibili. In alternativa
usa Python 3.11 o successivo con `venv`. Annota anche `TERM_PROGRAM`, `TERM` e
se input e output sono collegati a un terminale. Non installare software di sistema.

Esegui i blocchi in ordine, in una shell dedicata. Usa una copia di
`HEAD` per lasciare intatte le modifiche locali. Interrompi la preparazione
se un comando fallisce. Annota il valore di `LAB` per il secondo terminale.
Il percorso breve evita di superare il limite del socket su macOS.

```sh
LAB=$(mktemp -d /tmp/fgmac.XXXXXXXX) || exit 1
LAB=$(cd "$LAB" && pwd -P) || exit 1
printf 'LAB=%s\n' "$LAB"
printf 'TERM_PROGRAM=%s TERM=%s\n' "${TERM_PROGRAM:-}" "${TERM:-}"
if test -t 0 && test -t 1; then echo 'TTY disponibile'; else echo 'Shell non interattiva'; fi
PY314=
if command -v uv >/dev/null; then
  uv --version
  PY314=$(uv python find --no-project --no-python-downloads 3.14 2>/dev/null || true)
fi
mkdir -m 700 "$LAB/home" "$LAB/Filegnos test"
git archive --format=tar -o "$LAB/src.tar" HEAD
tar -xf "$LAB/src.tar" -C "$LAB/Filegnos test"
export HOME="$LAB/home"
unset PYTHONHOME PYTHONPATH VIRTUAL_ENV UV_PROJECT_ENVIRONMENT
cd "$LAB/Filegnos test" || exit 1
if test -n "$PY314"; then
  uv venv --python "$PY314" .venv
  uv pip install --python .venv/bin/python -e ".[tui]"
else
  python3 -m venv .venv
  .venv/bin/python -m pip install -e ".[tui]"
fi
.venv/bin/python -c 'import platform, sqlite3, textual; print(platform.python_version(), sqlite3.sqlite_version, textual.__version__)'
test -x ./filegnos.sh
/bin/sh -n ./filegnos.sh
./filegnos.sh --help
```

Verifica che l'aiuto elenchi `--offline`, `--socket`, `--images` e
`--timeout` con valore predefinito 30 secondi. Se l'installazione fallisce,
riporta l'errore e distingui problemi di rete o dipendenze da errori del
programma. Non usare l'ambiente dell'utente come ripiego. Mantieni il percorso
fisico stampato da `pwd -P`. Su macOS `/tmp` è un collegamento a `/private/tmp`
e il controllo dei file da analizzare rifiuta i percorsi attraverso collegamenti.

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
print("Recupero socket", report["capabilities"]["socket_recovery"]["verified"])
for name, result in report["tests"].items():
    if result["status"] != "passed":
        print(name, result)
PY
```

Attendi la fine della suite, che può richiedere diversi minuti. Sono attesi
codice 0, `summary.successful` vero e `unmet_capabilities` vuoto.
`linux_uid_isolation` riguarda solo Linux. Verifica nel log che i test di
`test_filegnos_launcher`, `test_filegnos_client` e `test_filegnos_tui` siano
stati eseguiti. `socket_recovery` deve essere verificato. Controlla il riavvio
dopo un arresto forzato, gli avvii simultanei, la protezione del servizio
attivo e dell'indice danneggiato e il mantenimento dell'elenco quando
fallisce il calcolo dello spazio. Se un test fallisce, ripetilo una volta
con `.venv/bin/python -B -m unittest -v ID_COMPLETO` e conserva entrambi
gli esiti. Prosegui con le prove indipendenti.

Controlla anche gli esiti di `test_filegnos_credit_links` e
`test_filegnos_portraits`. Per individuare nel log le prove di apertura
dell'anteprima, accesso ai crediti e ripristino della posizione, esegui

```sh
grep -E 'test_image_opens_preview_but_star_and_footer_open_credits|test_mouse_and_keyboard_preserve_reading_position_at_both_sizes|test_credit_marker_supports_mouse_and_enter_in_all_render_paths|test_shell_recovers_and_renders_portrait_in_apple_terminal_pty|test_macos_preview_requires_an_explicit_action_and_handles_failure' "$LAB/tests.log"
```

Verifica nel JSON che ciascuna delle cinque prove risulti `passed`. Segnala
ogni prova assente o saltata. Il test `apple_terminal_pty` avvia davvero lo
script in uno pseudoterminale e controlla i caratteri emessi. L'apertura di
Anteprima è simulata. Se la shell del modello ha `TERM=dumb` o manca un TTY,
completa comunque la suite. Segna come **non eseguite** le prove visive che
non puoi osservare. Non attribuire la modalità della shell a Terminale di Apple.

## 3. Verifica ingrandimento e crediti offline

Nella shell della preparazione, dalla copia in `$LAB/Filegnos test`,
usa un terminale interattivo con mouse. Annota nome e versione del terminale.
Inizia con una finestra di 120 colonne per 40 righe.

```sh
./filegnos.sh --offline --images unicode --article people/yann-lecun
```

Verifica che la Library mostri **Yann LeCun**. Scorri il testo, se possibile,
e annota la prima riga visibile. Esegui le prove seguenti chiudendo la
finestra di dettaglio dopo ogni apertura.

| Azione | Risultato atteso |
| --- | --- |
| Clic sinistro al centro del ritratto | Si apre direttamente **Image** con lo stesso ritratto ingrandito. Se supera lo spazio disponibile, puoi scorrerlo. |
| In **Image**, clic su **Open PNG in Preview**. Ripeti con Tab e Invio | Il PNG `lecun.png` si apre in Anteprima solo dopo il comando. Verifica che il soggetto corrisponda e che sia possibile ingrandirlo. Chiudi solo la finestra aperta per la prova e torna alla TUI. |
| Clic sull'asterisco alla fine della didascalia | Si apre direttamente **Credits**. Controlla il creatore `EPFL - Alain Herzog`, la dicitura `CC0 1.0` e i riferimenti alla fonte EPFL. |
| Clic su **Image credits & PNG generation** in fondo alla scheda | Si apre **Credits** anche dopo aver visualizzato l'ingrandimento. Passa a **PNG generation** e controlla `lecun.png`, il campo **Source SHA-256** e la voce **Display**. Torna a **Image** e verifica che il ritratto corrisponda. |
| Tab fino alla didascalia, poi Invio. Ripeti sul pulsante dei crediti | Entrambi aprono **Credits**. Dopo la chiusura il focus torna al controllo usato. |
| Chiudi con Esc e, in una prova successiva, con **Close · Esc** | Ritrovi lo stesso articolo alla stessa posizione di lettura. Non si apre alcun browser. |

Ripeti a 80×24 e verifica che l'asterisco e i controlli restino raggiungibili
anche se devi scorrere il pannello. Esci con F10 o Ctrl+Q. Ripeti le prove
con il rilevamento automatico e annota il valore effettivo di **Display**
in **PNG generation** e il motivo indicato accanto alla modalità.

```sh
./filegnos.sh --offline --images auto --article people/yann-lecun
test ! -e "$HOME/.filegnos/run/index.sock"
test ! -e "$HOME/.filegnos/index.sqlite"
```

In Terminale di Apple, senza tmux, `auto` deve indicare Unicode ad alto
contrasto e menzionare Apple Terminal. Con `TERM=xterm-256color` verifica che
il volto sia distinguibile in scala di grigi e che non appaiano sequenze
di controllo. Con `NO_COLOR` sono previsti caratteri ombreggiati.
Se `auto` seleziona Unicode, indica che la grafica nativa non è stata
verificata. Il ripiego è previsto con Python 3.11 o un terminale privo di
supporto grafico. Se manca il mouse, esegui comunque le prove da tastiera
e segna i clic come **non eseguiti**. Senza terminale interattivo, salta
le prove manuali e riferisci solo gli esiti automatici.

## 4. Prova il comando in due terminali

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

Crea una cartella di prova con un solo file. Simula un arresto anomalo
lasciando un socket privato senza processo in ascolto nella sola home di
prova. Se il percorso è occupato, interrompi la prova senza cancellare nulla.
Avvia quindi l'atlante da una directory diversa da quella del progetto.

```sh
mkdir "$LAB/dati prova"
printf 'print("ciao")\n' > "$LAB/dati prova/esempio.py"
.venv/bin/python -m filegnos scan "$LAB/dati prova" --enrich 0
.venv/bin/python - "$LAB" <<'PY' || exit 1
from pathlib import Path
import socket, sys
home = Path(sys.argv[1]) / "home"
if Path.home() != home or home.parent.parent != Path("/private/tmp") or not home.parent.name.startswith("fgmac."):
    raise SystemExit("Home di prova non verificata")
path = home / ".filegnos/run/index.sock"
path.parent.mkdir(mode=0o700, exist_ok=True)
with socket.socket(socket.AF_UNIX) as sock:
    sock.bind(str(path))
    path.chmod(0o600)
print("Socket residuo", path, path.stat().st_ino)
PY
cd "$LAB" || exit 1
/bin/sh "$LAB/Filegnos test/filegnos.sh" --images unicode "$LAB/dati prova"
```

Lascia A aperto. Attendi `CONNECTED`, controlla che F2 mostri `esempio.py`,
F3 i totali e F7 due nodi indicizzati. Registra eventuali errori o attese.

**Terminale B** — Sostituisci il segnaposto con il valore di `LAB` stampato
in A. Usa la stessa home temporanea. Prima di procedere controlla che
il socket esista e appartenga all'utente corrente.

```sh
LAB='/private/tmp/fgmac.SOSTITUISCI'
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
test -f "$HOME/.filegnos/run/index.lock"
.venv/bin/python - <<'PY'
from contextlib import closing
from pathlib import Path
import sqlite3
path = Path.home() / ".filegnos/index.sqlite"
with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
    print(db.execute("PRAGMA integrity_check").fetchone()[0])
PY
.venv/bin/python -m filegnos request '{"jsonrpc":"2.0","id":3,"method":"status"}'
printf 'Codice atteso 2, ottenuto %s\n' "$?"
```

Il controllo SQLite deve restituire `ok`. Usa la stessa libreria SQLite
dell'applicazione per leggere anche le modifiche nel WAL. Il file `index.lock`
resta sul disco dopo la chiusura ed è normale. Se un socket rimane, annota
percorso, permessi ed eventuale processo in ascolto con `lsof "$sock"`.
Non cancellarlo e non ricostruire l'indice per far passare il test.

## 5. Restituisci il rapporto

Chiudi le sole sessioni che hai aperto. Lascia log e JSON nella directory
temporanea e indica i percorsi. Non pubblicare dati personali o log completi.
Organizza il rapporto nell'ordine seguente.

- versione di macOS, architettura, terminale, Python, SQLite, Textual e SHA
- tabella con prova, esito (**OK**, **fallita**, **non eseguita**) ed evidenza
- per i ritratti, indica dimensioni del terminale, modalità richiesta ed
  effettiva, scheda iniziale osservata per ogni controllo e ripristino
  di focus e posizione. Separa le osservazioni manuali dai test automatici
- conteggi della suite, test saltati con motivo e capacità mancanti
- per ogni errore, comando minimo, risultato atteso, risultato osservato,
  codice di uscita, estratto del log e riproducibilità
- verdetto **superato**, **fallito** o **incompleto**. Usa **incompleto** se
  mancano prove essenziali e nessuna prova è fallita. Distingui sempre i
  risultati osservati dalle ipotesi sulle cause.
