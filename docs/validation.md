# Verifica multipiattaforma

La suite usa solo la libreria standard di Python. Il workflow
[`tests.yml`](../.github/workflows/tests.yml) configura Linux, macOS e Windows
con Python 3.11 e 3.14, su push, pull request e avvio manuale. Ogni job esegue
la suite e un benchmark funzionale con 100 file, quindi conserva i due report
JSON per 14 giorni, anche se il controllo dei test fallisce. Se la suite fallisce,
il benchmark non viene eseguito. La configurazione non dimostra che un runner
abbia già completato i controlli: servono i risultati della sua esecuzione.

## Esecuzione locale

```sh
python -B -m unittest discover -v -p 'test_filegnos*.py'
python -B tools/check_filegnos.py --output .filegnos/test-report.json
python -B tools/check_filegnos.py --require-platform-capabilities
python -B tools/benchmark_filegnos.py --files 100 --output .filegnos/benchmark-smoke.json
```

I primi due comandi consentono gli skip motivati. Il terzo è il controllo CI:
restituisce un codice diverso da zero se fallisce un test, la suite è vuota,
oppure una capacità richiesta non è verificata. Per richiedere capacità singole:

```sh
python -B tools/check_filegnos.py --require unix_stream --require unix_datagram
```

| Capacità | Evidenza richiesta | Linux/macOS | Windows |
|---|---|---|---|
| `unix_stream` | Richieste reali, framing, query SQLite e mappa di contesto | Obbligatoria | Obbligatoria |
| `unix_datagram` | Scambio reale, JSON malformato e metodo vietato | Obbligatoria | Rilevata |
| `posix_permissions` | Directory illeggibile reale, conservazione del checkpoint, directory socket privata e modi dei socket | Obbligatoria | Non applicabile |
| `symlinks` | Link reali a file e directory, senza lettura o attraversamento del target | Obbligatoria | Rilevata secondo i privilegi |
| `hardlinks` | Link reale e distinzione tra byte apparenti e unici | Obbligatoria | Obbligatoria |
| `filesystem_races` | Modifica durante lettura, sostituzione prima dell'apertura e scomparsa prima dell'analisi | Obbligatoria | Obbligatoria |

Il report contiene ambiente, versione SQLite, conteggi, esiti dei test, motivi
degli skip e test che giustificano ciascuna capacità. `verified: true` richiede
il successo di tutti i test associati: un test rinominato, rimosso o saltato non
vale come verifica. Le simulazioni di reparse point e degli errori di enumerazione
restano nella suite, ma non sostituiscono le prove con link e permessi reali.
Le modifiche concorrenti sono provocate in punti deterministici dell'I/O, senza
affidarsi a ritardi casuali; non costituiscono una prova contro tutte le race
possibili o filesystem ostili.

Su POSIX eseguire il controllo rigoroso con un utente ordinario: un processo
che può leggere directory con modo `000` salta la prova dei permessi e non
verifica quella capacità. I socket usano una directory temporanea privata e
breve sotto `/tmp`; i percorsi delle fixture vengono risolti per evitare gli
alias di sistema nelle directory temporanee macOS. Su Windows i socket usano
una directory temporanea nel checkout, che deve quindi avere un percorso breve.

Un sandbox che nega bind locali o creazione di link deve produrre capacità non
verificate. Non interpretare `OK (skipped=...)` come conferma del trasporto.
I report locali sotto `.filegnos/` sono esclusi da Git; non sostituire il benchmark
storico con uno smoke test.

## Stato della verifica iniziale

Nella ripresa del 26 dicembre 2026 la suite aggiornata ha eseguito **73 test su
Windows con CPython 3.13.4: 67 superati e 6 esclusi**, con controllo rigoroso
superato. Verificati stream reali (anche con SQLite), hard link e cambiamenti
del filesystem. I sei esclusi sono due prove di symlink senza privilegi,
datagrammi Unix non disponibili e tre prove riservate ai permessi POSIX.
Superato anche lo smoke benchmark con 100 file, senza riletture di contenuto
nel giro invariato. I report di questa esecuzione sono locali sotto `.filegnos/`;
non sono risultati di GitHub Actions.

Il tentativo locale con Debian WSL non ha avviato Linux perché la virtualizzazione
non è abilitata sul computer (`HCS_E_HYPERV_NOT_INSTALLED`). Questa limitazione
non è un risultato della suite Linux.

## Verifica su GitHub Actions

L'[esecuzione del 26 dicembre 2026](https://github.com/chirale/filegnos/actions/runs/52004180739)
verifica il commit `f7a3fa2` su runner nativi Linux, macOS e Windows. I risultati
locali sopra restano distinti da quelli della CI. Le capacità POSIX, compresi
datagrammi Unix, permessi reali e symlink, sono state verificate su Linux e macOS;
i runner Windows hanno verificato anche i symlink che il computer locale non
poteva creare. Tutti e sei i job sono terminati con successo:

| Runner | Python effettivo | Test superati | Test esclusi | Benchmark 100 file |
|---|---|---:|---:|---|
| Linux | 3.11.18 | 73 | 0 | Superato |
| Linux | 3.14.11 | 73 | 0 | Superato |
| macOS ARM64 | 3.11.9 | 73 | 0 | Superato |
| macOS ARM64 | 3.14.11 | 73 | 0 | Superato |
| Windows | 3.11.9 | 69 | 4 | Superato |
| Windows | 3.14.11 | 69 | 4 | Superato |

Le quattro esclusioni Windows riguardano il datagramma Unix non supportato e
tre test POSIX. Nessuna capacità obbligatoria è stata saltata. Ogni job ha
pubblicato l'artefatto `validation-<runner>-python-<versione>` con i report dei
test e del benchmark; per i limiti di conservazione, fare riferimento ai log
e agli artefatti ancora disponibili nell'esecuzione collegata.

Questi risultati verificano la suite su tali runner e versioni, senza estendere
le conclusioni a tutti i filesystem o a ogni possibile modifica concorrente.

La [seconda esecuzione](https://github.com/chirale/filegnos/actions/runs/52004965010)
ha rilevato un errore intermittente nel client del test di framing su macOS 3.11:
`shutdown(SHUT_WR)` poteva arrivare dopo la risposta e la chiusura del server,
sollevando `ENOTCONN`. Il test ora invia EOF soltanto per la richiesta senza
newline, che ne ha bisogno, e legge la risposta fino alla newline entro il
limite del protocollo. Le verifiche sui tre input e sui codici di errore restano
attive; il server non richiedeva modifiche.
