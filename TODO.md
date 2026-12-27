# Priorità di Filegnos

Valutazione delle quattro proposte del [rapporto Linux del 27 dicembre 2026](docs/prova-linux-spazio-e-ia.md)
aggiunto in `6ea2265`. Il voto da 0 a 999 esprime la priorità di implementazione.
Ho considerato l'impatto misurato, l'affidabilità delle evidenze e il costo
di ottenere un risultato verificabile. La soglia di intervento è 800.

| Proposta | Voto | Esito | Motivazione |
| --- | ---: | --- | --- |
| 1. Misure di spazio ed export | 970 | [Implementata](docs/guide.md#dimensioni-e-terminale) | Gli hard link incidono per 13,29 GiB. Il checkpoint contiene già i metadati per confrontare le tre misure. |
| 2. Depositi, contenitori e motori di IA | 925 | [Implementata](docs/guide.md#depositi-e-formati-ia) | I 20 GGUF sfuggiti alla classificazione iniziale valgono 163,46 GiB. Firme e manifest forniscono indizi verificabili con letture limitate. |
| 3. Sorgenti e dipendenze | 875 | [Implementata](docs/guide.md#sorgenti-e-dipendenze) | Fra i sorgenti, 65.203 percorsi attraversano `node_modules` e 150.930 attraversano `site-packages`. Il contesto si può filtrare sull'indice. |
| 4. Copie identiche e spazio recuperabile | 740 | Da fare | Il confronto ha letto 203,16 GiB. In tre coppie su quattro entrambi i file hanno zero byte esclusivi secondo Btrfs. |

## Da fare sotto gli 800 punti

- [ ] **4 · 740/999 — Verifica facoltativa delle copie identiche.**
  Conservare il conteggio economico per inode. Su richiesta, raggruppare
  gli inode distinti per lunghezza, calcolare SHA-256 solo per i gruppi
  candidati e verificare identità, dimensione e timestamp prima e dopo
  la lettura. Riutilizzare i digest finché i metadati restano validi.
  Riportare separatamente byte logici duplicati ed extent condivisi, dove
  osservabili. Lasciare lo spazio recuperabile sconosciuto quando mancano
  prove sufficienti. Verificare hard link, copie indipendenti, file modificati
  durante il confronto e reflink o snapshot su filesystem compatibili.
