# Filegnos su Linux — spazio, codice e IA locale

Prova del 27 dicembre 2026 sulla revisione `5def1eb`, Python 3.14.8, Btrfs.
La prima modifica che consiglio è rendere disponibile in `tree`, `browse` e
nell'API la stessa scelta di metrica. Su questa macchina il totale logico
cambia di **13,29 GiB** a seconda di come si contano gli hard link.
Per l'IA locale la priorità è riconoscere i pesi anche nei depositi di blob.

## Perimetro e controlli

Ho usato `Index.scan("/")` senza privilegi elevati, con un adattatore locale
di `Index._excluded` per omettere `/proc`, `/sys`, `/dev`, `/run`, `/tmp` e
la directory privata della prova. Stesse esclusioni per ncdu 2.9.2 e GNU
du 9.12. Ho incluso i sottovolumi montati, fra cui `/home`, che ha uno
`st_dev` diverso da `/`. Questa prova misura i percorsi persistenti visibili
all'utente durante la scansione. Non è un'istantanea atomica.

La scansione dei metadati ha richiesto circa 156 secondi. Ha prodotto
1.344.704 percorsi distinti e 57 errori (56 accessi negati e un percorso
scomparso). Il checkpoint segnala correttamente `complete=false`.
Delle 118.758 directory censite, 118.702 sono state enumerate.
Una directory inaccessibile compare in `tree` come 0 B anche quando il suo
contenuto è ignoto.

### Dimensioni dei soli file regolari

| Misura in byte | Filegnos | Export JSON di ncdu | Scarto assoluto |
| --- | ---: | ---: | ---: |
| Logici per percorso | 478 756 647 782 | 478 765 365 556 | 8 717 774 |
| Logici per inode | 464 486 635 512 | 464 495 353 286 | 8 717 774 |
| Contributo degli hard link aggiuntivi | 14 270 012 270 | 14 270 012 270 | 0 |
| Blocchi allocati per inode | 466 626 514 944 | 466 635 243 520 | 8 728 576 |

Le due misure logiche di Filegnos sono `status.apparent_bytes` e
`status.unique_file_bytes`. Per l'ultima riga ho aggregato `nodes.allocated`
(`st_blocks × 512`) una volta per coppia `(dev, ino)`. Questo totale va
calcolato esternamente nella versione provata. Per ncdu ho elaborato
`-0 -o -`, ereditando il device delle directory e contando una volta gli
inode con `hlnkc`. Le grandezze confrontate sono `asize` e `dsize`.

- I 1.160.485 percorsi di file regolari corrispondono a 1.074.670 inode.
  Entrambi gli strumenti rilevano 85.815 nomi aggiuntivi. Filegnos trova
  72.478 gruppi con più nomi. Per esempio, `e2fsck` e i tre `fsck.ext*`
  in `/usr/bin` valgono 356.568 byte una volta e 1.426.272 byte in `tree`.
- I 65.449 symlink hanno peso zero in Filegnos. `/bin` è presente come
  link e nell'indice non esistono discendenti di `/bin/`.
- Includendo directory e altri oggetti, il totale dei blocchi di ncdu
  sale a 466.903.326.720 byte. `du -B1` riporta 466.904.002.560 byte.
  Di conseguenza il confronto diretto fra `tree` e il totale predefinito
  di ncdu mescola tre effetti distinti, ovvero hard link, allocazione e
  tipi di oggetto inclusi.
- Lo scarto fra i file regolari si concentra sotto `/home`. Una seconda
  esportazione ncdu con `-e` ha permesso il confronto per percorso.
  Per 1.160.376 file coincidono sia la lunghezza sia i blocchi. I restanti
  89 file comuni con misure diverse hanno anche un timestamp cambiato.
  Ho rilevato inoltre 31 nuovi percorsi e 20 scomparsi. La seconda passata
  indica attività concorrente, senza ricostruire lo stato della prima.

## Cambiamenti consigliati, in ordine di priorità

### 1. Una misura esplicita e un export completo

Aggiungere un comando `usage` con output JSON aggregato e le stesse opzioni
in `tree` e `browse`. Mantenere il comportamento attuale come
`logical-paths`, affiancandogli `logical-unique` e `allocated-unique`.
Indicare la popolazione inclusa, le identità sconosciute, i blocchi non
disponibili e le lacune di copertura per ramo. Mostrare «inaccessibile»
quando manca la lettura di una directory. Aggiungere esclusioni per
percorso e tipo di mount, salvandole nel checkpoint per i refresh.

Un export deve garantire che la somma delle categorie coincida con il
totale. Su 45.753 inode i nomi hanno perfino categorie diverse. Per la
mappa di questa prova ho attribuito ciascun inode a un solo nome, dando
precedenza a modelli e motori, poi manifest e sorgenti, programmi e
categorie specifiche, infine file generici. A parità vince il percorso
lessicograficamente minore. È una convenzione di visualizzazione. Esporre
anche i nomi alternativi e i byte condivisi fra rami. Deduplicare prima
del raggruppamento ed evitare di sommare le directory ai discendenti.

Con `map / --limit 1000 --max-bytes 1048576` il JSON contiene 868 progetti
e 132 repository, con `truncated=true`. Nessun file entra in questa
selezione. Ho quindi costruito la mappa dai record SQLite di tipo `file`.
Conviene mantenere `map` per il contesto di codice e offrire in `usage`
totali esatti indipendenti dalla paginazione.

**Test da aggiungere alla suite.** Ho ripetuto il confronto in una
directory temporanea con un file sparso di 64 MiB, due nomi in rami
distinti (`.py` e `.bin`) e un symlink di directory. Filegnos e l'export
ncdu concordano sui file regolari prima e dopo la rinomina del secondo
nome in `.py` e il refresh mirato. I risultati sono 128 MiB per percorso,
64 MiB per inode e 4 KiB allocati. Includendo il symlink, `du -B1`
misura 8 KiB. Con `--apparent-size` riporta 64 MiB più un byte, che
diventano 128 MiB più un byte aggiungendo `--count-links`. Estendere il
test a un ramo non leggibile e invertire l'ordine di visita per verificare
la stabilità dell'attribuzione.

### 2. Collegare depositi, contenitori e motori di IA

Ho dato priorità a candidati modello ed eseguibili, manifest,
`config.json`, Python nella cartella di sviluppo, librerie llama/ggml,
file da 64 MiB in su e blob da 1 MiB in su. Con `Index.enrich` e un limite
di 1 MiB per file, 24.235 analisi hanno letto 14.370.833 byte. Risultano
24.202 completate, 27 interrotte dal budget e 6 in errore. Restano
1.136.250 file con sola classificazione rapida. Le verifiche supplementari
descritte sotto sono esterne a questo conteggio.

| Evidenza | Cambiamento proposto |
| --- | --- |
| 15 contenitori con estensione nota, più 20 GGUF inizialmente classificati come `file` (163,46 GiB) | Dare priorità alle firme nei depositi noti e ai file citati dai manifest. La soglia di dimensione serve solo a ordinare il lavoro. |
| 11 manifest Ollama rimandano a 12 blob riconosciuti, 95,91 GiB | Salvare gli archi manifest → digest → file e il ruolo del livello. Contare una volta i blob condivisi fra più riferimenti. |
| 5 target senza estensione di symlink `.safetensors` restano `file` (6,59 GiB) | Usare il nome alternativo come indizio per esaminare il target regolare già indicizzato. Verificare identità e perimetro prima della lettura. Il parser `_safetensors` richiamato direttamente accetta tutti e cinque gli header. |
| Su 30 GGUF, 27 restano `model` con stato `skipped`. Due hanno zero tensori e un nome termina in `.partial` | Distinguere formato, ruolo, completezza del download e stato del parser. Conservare le evidenze con stato parziale. Aggiungere fixture per array grandi, vocabolari e download interrotti. |
| 298 dei 336 candidati ONNX sono sotto una cartella `test`. Almeno 16 file `.pth` sono in `site-packages` | Esporre il contesto dei test e distinguere i file di configurazione Python dai checkpoint con controlli limitati, senza deserializzare pickle. |
| Un `ollama` e due `llama-server` sono candidati ELF, 26,37 MiB allocati in tutto | Separare eseguibile, installazione, librerie e pesi. Collegare i componenti con evidenze di percorso e manifest, mantenendo la compatibilità a runtime come sconosciuta. |

L'etichetta `model` copre 35 file per 255,06 GiB, compresi 5 Safetensors.
Un'intestazione riconosciuta da sola non garantisce un modello utilizzabile.
Il peso attribuito ai motori riguarda solo tre eseguibili. Nelle directory
delle librerie di Ollama e della build locale di llama.cpp risultano anche
60 file `program` per 1,37 GiB logici. Un secondo asse di contesto permette
di mostrarli senza riclassificare ogni programma come motore.

### 3. Separare i sorgenti dalle dipendenze nell'esplorazione del codice

La scansione ha trovato 148 repository, 3.134 directory `project`, 3.148
manifest e 492.964 percorsi `source`. Questi ultimi valgono 6,90 GiB di
blocchi per inode. Fra loro 65.203 percorsi attraversano `node_modules` e
150.930 attraversano `site-packages`. Un filtro per estensione mescola
codice del progetto, librerie installate e cache.

Mantenere linguaggio e appartenenza al progetto come dimensioni separate.
Aggiungere filtri per radice Git, manifest più vicino, ambienti virtuali,
cache e dipendenze. Mostrare la copertura AST accanto ai conteggi.
Nel sottoinsieme analizzato, i 516 sorgenti Python hanno restituito
5.318 simboli e 3.649 relazioni. Questi numeri riguardano il campione.
Per verificare la funzionalità, usare un monorepo con progetto annidato,
ambiente virtuale e pacchetto collegato tramite hard link. Il filtro deve
cambiare i risultati della ricerca senza alterare l'inventario complessivo.

### 4. Distinguere copie identiche e spazio recuperabile

I 35 file della categoria `model` hanno inode distinti. Fra questi, 21
condividono la lunghezza con almeno un altro file. Ho confrontato il
contenuto di questi 21 file con SHA-256, verificando identità, dimensioni
e timestamp prima e dopo la lettura. Il controllo esterno ha richiesto
203,16 GiB di letture logiche e ha trovato **quattro coppie identiche**.
Contando una sola copia per coppia si sottraggono 39.374.225.276 byte
logici (36,67 GiB).

Per tre delle quattro coppie, `btrfs filesystem du --raw` riporta zero
byte esclusivi per entrambi i membri. Nella quarta coppia un membro ha
6,81 GiB esclusivi e l'altro zero. Gli altri riferimenti possono trovarsi
anche fuori dal gruppo di file confrontati, per esempio in uno snapshot.
Queste misure non garantiscono quanto spazio libererebbe una cancellazione.

Consiglio di mantenere il conteggio per inode come operazione economica.
Aggiungere un controllo del contenuto solo su richiesta, raggruppando prima
per lunghezza e riusando i digest finché l'identità e i metadati restano
validi. Esporre separatamente la condivisione degli extent quando il
filesystem permette di osservarla. In assenza di questa informazione,
lasciare lo spazio recuperabile come sconosciuto.
