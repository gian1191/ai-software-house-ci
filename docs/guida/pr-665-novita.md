# PR 665 – Letture semplici sulle revisioni

## In parole semplici
Prima questa modifica, l'hook di protezione bloccava **tutto** ciò che toccava la cartella `runs/revisioni/`, anche solo guardare un file con `cat` o elencare la cartella con `ls`. Ora le operazioni di **sola lettura semplice** sono permesse.

## Cosa puoi fare ora (senza essere bloccato)
- `ls runs/revisioni` – vedere quali revisioni ci sono
- `ls -l runs/revisioni/` – elenco dettagliato
- `cat runs/revisioni/tema.ok` – leggere il contenuto di una revisione
- `tail -5 runs/revisioni/tema.ok` – vedere le ultime 5 righe
- `head runs/revisioni/tema.ok` – vedere le prime righe
- `stat runs/revisioni/tema.ok` – informazioni sul file

## Cosa resta bloccato (come prima)
- Qualsiasi **scrittura** o **cancellazione** (`rm`, `echo >`, `>`, `>>`)
- Qualsiasi comando che cerca di **uscire dalla cartella** con `..`
- Qualsiasi uso di **caratteri jolly** (`*`, `?`), **virgolette** (`"`, `'`), **backslash** (`\`)
- Qualsiasi **concatenazione di comandi** (`;`, `&&`, `||`, `|`, a capo)
- Qualsiasi **sostituzione di comando** (`$(...)`, `` `...` ``)
- Accesso diretto a `revisore.key` o a `.config/ai-house`
- Modifiche con `Edit`, `Write`, `NotebookEdit` sui file protetti

## Perché questo cambiamento
L'hook serve a proteggere le revisioni e la chiave del Revisore da modifiche accidentali o malevole. Ma bloccare anche la sola lettura rendeva impossibile controllare lo stato delle revisioni durante il lavoro. Questa modifica apre **solo** la lettura semplice e diretta, chiudendo il buco di sicurezza che permetteva di aggirare la protezione con trucchi sui percorsi.
