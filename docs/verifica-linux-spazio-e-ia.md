# Filegnos su Linux — seconda prova del 27 dicembre 2026

La [terza prova con symlink concatenati](#terza-prova-con-symlink-concatenati)
ha confermato il riconoscimento automatico di tutti i 40 contenitori attesi.
Di seguito restano le misure precedenti alla correzione.

Filegnos ha riconosciuto **38 contenitori per 261,29 GiB**, tre Safetensors
in più rispetto ai 35 del [rapporto iniziale](prova-linux-spazio-e-ia.md).
Sui file regolari i tre strumenti concordano al byte sul contributo degli
hard link. Lo scarto fra Filegnos e gli altri due sullo spazio allocato
è di 1,34 MiB con ncdu e 4,89 MiB con GNU du, su circa 435 GiB.

## Come è stata eseguita la prova

Linux 7.2.15, Btrfs, Python 3.14.8, ncdu 2.9.2 e GNU du 9.12. La copia
di lavoro include le modifiche locali successive a `6ea2265`, con estrattore
v2. La prova ha usato un nuovo database nella stessa directory privata
esclusa dalla prima prova. Il checkpoint storico è stato aperto in sola
lettura per confrontare i risultati.

Tutti i comandi sono stati eseguiti come utente normale a partire da `/`,
includendo i sottovolumi montati e `/home` su un device distinto. Le sei
esclusioni erano `/proc`, `/sys`, `/dev`, `/run`, `/tmp` e la directory
privata della prova. Filegnos ha usato direttamente `Index.scan` con
`exclude`. Le misure sono state raccolte fra le 15:02 e le 15:07, ora
locale, su un filesystem attivo.

In 161,65 secondi la scansione ha censito **1.345.503 percorsi** senza
leggere contenuti. Ha enumerato 118.758 directory su 118.814. I 56 accessi
negati coincidono per percorso con gli errori dell'export esteso di ncdu.
Il checkpoint ha quindi `complete=false`. I 65.457 symlink e i 13 oggetti
speciali sono esclusi dai totali dei file regolari.

## Spazio dei soli file regolari

| Misura in byte | Filegnos | ncdu | GNU du |
| --- | ---: | ---: | ---: |
| Logici per percorso | 478 790 396 496 | 478 791 807 444 | 478 795 533 886 |
| Logici per inode | 464 520 384 226 | 464 521 795 174 | 464 525 521 616 |
| Hard link aggiuntivi | 14 270 012 270 | 14 270 012 270 | 14 270 012 270 |
| Allocati per inode | 466 660 802 560 | 466 662 207 488 | 466 665 930 752 |

- **Filegnos** ha trovato 1.161.219 nomi per 1.075.404 inode. I 72.478
  gruppi con più nomi spiegano gli 85.815 nomi aggiuntivi. Per ciascuna
  metrica di `Index.usage("/", metric, limit=1)` la somma delle categorie
  coincide con il totale e con `status`. Nessuna identità ignota, nessun
  blocco mancante e nessuna misura discordante per lo stesso inode.
- **ncdu** ha esportato 1.161.218 file con `--ignore-config -0 -o -`.
  L'aggregazione usa `asize` e `dsize`, eredita il device dalla directory
  e deduplica i record `hlnkc` per device e inode.
- **GNU du** ha ricevuto da `find` l'elenco dei file regolari delimitato
  da NUL. Tre processi hanno usato lo stesso elenco con `-B1 --total
  --files0-from=-`, aggiungendo `--apparent-size` per i byte logici e
  `--count-links` per il conteggio per nome. Dopo la scomparsa di un
  percorso nelle prime prove, l'ultima ripetizione ha misurato 1.161.218
  nomi e 1.075.403 inode senza errori di lettura dell'elenco. La ricerca
  iniziale dei nomi ha riportato 56 accessi negati.

**Includendo anche directory e altri oggetti**, ncdu totalizza
466.930.323.456 byte allocati e `du -B1 --max-depth=1` ne riporta
466.930.462.720. Lo scarto è di 139.264 byte. Questa esecuzione di
`du` ha restituito codice 1 per i 56 accessi negati.

### Controllo delle differenze per percorso

Un secondo export ncdu con `-e` ha misurato 478.795.546.852 byte logici
per percorso. Per 1.161.191 file comuni coincidono lunghezza e blocchi.
Tutti i 24 file comuni con misure diverse hanno anche un `mtime` diverso.
Di questi, 23 sono in `/home`. Quattro percorsi compaiono solo in Filegnos
e tre solo nel secondo export. I file cambiati spiegano 2.680.724 byte
di differenza logica, quelli presenti in una sola scansione altri 2.469.632.
La somma coincide con lo scarto di 5.150.356 byte del secondo export.
Questa verifica documenta attività concorrente durante la prova.

## Riconoscimento dei modelli IA

| Formato | Prima | Adesso | Con tensori dichiarati | Analisi header completa | Analisi parziale |
| --- | ---: | ---: | ---: | ---: | ---: |
| GGUF | 30 | 30 | 28 | 3 | 27 |
| Safetensors | 5 | 8 | 8 | 8 | 0 |
| **Totale** | **35** | **38** | **36** | **11** | **27** |

I 38 file classificati `model` hanno inode distinti. Tutti i 35 precedenti
ricompaiono con lo stesso percorso e la stessa dimensione. Due GGUF sono
vocabolari senza tensori. Uno dei 36 file con tensori dichiarati porta
un indicatore di download interrotto. **Restano 35 candidati con tensori
senza un indicatore esplicito di download incompleto**, incluso un
proiettore Ollama. I soli header non certificano la completezza dei pesi,
l'unicità del contenuto o la possibilità di eseguire un modello.

**Alias Safetensors.** Dei sei symlink, tre puntano direttamente a file
regolari riconosciuti automaticamente, per 6.691.867.278 byte in più.
Gli altri tre passano per un secondo symlink. Una catena termina su un
percorso assente, due raggiungono file regolari ancora classificati `file`.
Verificati separatamente per identità e perimetro, i due header risultano
validi e descrivono 396 tensori in 379.610.456 byte complessivi di file.
Il controllo ha letto 45.400 byte e ha lasciato invariato il checkpoint.
Includendo questi due casi si arriva a 40 contenitori osservati, di cui
38 riconosciuti direttamente da Filegnos.

**Ollama.** Gli 11 manifest dichiarano 40 riferimenti, tutti risolti,
verso 34 blob distinti. Dodici blob classificati `model` valgono 95,91 GiB
e sono già inclusi nei 38. Undici hanno ruolo `model` e uno `projector`.
Gli altri blob contengono configurazioni o livelli accessori.

**Copertura.** Con 1 MiB per file, il primo lotto di 985 file in ordine
di priorità nativo ha già individuato tutti i 38 contenitori. Il secondo
lotto ha completato la selezione del rapporto precedente. In totale sono
stati analizzati 24.380 file, con 14.777.985 byte letti, 24.346 esiti
`ready`, 27 `skipped`, 7 `error` e nessun `stale`. I 27 GGUF parziali hanno
raggiunto il limite degli array in 26 casi e quello di lettura in uno.
Restano 1.136.839 file con sola classificazione rapida. La prova non
comprende il confronto integrale dei contenuti tramite hash.

Tra i 336 candidati ONNX, 298 sono in directory di test. Dei 16 file
`.pth` nelle directory dei pacchetti Python, 13 sono configurazioni e
tre restano candidati checkpoint. Questi gruppi sono esclusi dai 38.

## Terza prova con symlink concatenati

Il 27 dicembre 2026, dopo la correzione degli alias nella copia di lavoro
basata su `eb6ca96`, Filegnos ha riconosciuto **40 contenitori su 40**
nel primo lotto di 985 file, con un limite di 1 MiB per file. La categoria
`model` comprende 40 inode distinti per 280.940.290.568 byte logici
(261,65 GiB). Tutti i 38 file della seconda prova coincidono per percorso,
dimensione, device e inode.

| Formato | Seconda prova | Terza prova | Con tensori dichiarati |
| --- | ---: | ---: | ---: |
| GGUF | 30 | 30 | 28 |
| Safetensors | 8 | 10 | 10 |
| **Totale** | **38** | **40** | **38** |

Dei sei alias Safetensors, tre puntano direttamente al file e due passano
per un secondo symlink. Il sesto ha una destinazione assente e non produce
alcuna relazione. I due nuovi file coincidono con quelli classificati come
`file` nel checkpoint precedente. Filegnos ha letto 45.400 byte di header
su 379.610.456 byte di file e ha rilevato 396 tensori dichiarati, gli stessi
del controllo esterno. Il conteggio proviene da `Index.search` e
`Index.usage` senza integrazioni manuali.

Due GGUF sono vocabolari senza tensori e un terzo ha un indicatore di
download incompleto. Restano 37 candidati con tensori senza tale indicatore,
incluso un proiettore Ollama. La prova verifica i formati e non certifica
che i pesi siano completi o eseguibili. Per 27 GGUF l'analisi dei metadati
è parziale. Nei due lotti Filegnos ha analizzato 24.382 file, letto
14.839.150 byte e registrato 24.348 esiti `ready`, 27 `skipped` e 7 `error`.

### Controllo della scansione

Un nuovo indice ha censito 1.346.123 percorsi in 156,53 secondi, partendo
da `/` come utente normale con le stesse sei esclusioni della seconda
prova. Le 56 directory inaccessibili coincidono con quelle di ncdu.
La tabella confronta i soli file regolari con l'export esteso di ncdu 2.9.2
e le tre misure simultanee di GNU du 9.12 sullo stesso elenco di `find`.

| Misura in byte | Filegnos | ncdu `-e` | GNU du |
| --- | ---: | ---: | ---: |
| Logici per percorso | 478 885 396 507 | 478 885 888 580 | 478 885 881 326 |
| Logici per inode | 464 615 384 237 | 464 615 876 310 | 464 615 869 056 |
| Allocati per inode | 466 758 471 680 | 466 758 983 680 | 466 758 975 488 |

I tre strumenti concordano sui 14.270.012.270 byte logici attribuiti ai
nomi aggiuntivi degli hard link. Rispetto all'export esteso, 1.161.686
file coincidono per lunghezza e blocchi. Gli altri 15 file comuni hanno
anche un timestamp diverso. Sei percorsi compaiono solo nell'export
successivo di ncdu. Questi cambiamenti spiegano l'intero scarto logico
di 492.073 byte per percorso.
