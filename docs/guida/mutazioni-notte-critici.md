# Prove sulle prove, ogni notte

In parole semplici: di notte il Mac (se il lavoro notturno è stato installato) prende i moduli più importanti (rami protetti, ramo base, land, promozione, pulizia...), cambia di proposito un confronto su una copia e guarda se qualche prova diventa rossa. Se non succede, le prove lì sono deboli: quando si ripete due notti di fila arriva una notifica.

- Lancio: `tools/mutazioni_critici.py` (`python -m tools.mutazioni_critici --forza` subito; `--installa` lo mette nel Mac alle 02:30).
- Non tocca mai il repo vero: lavora su una copia. I file con le chiavi (`.env` e simili) non ci entrano: le prove girano senza. Il rapporto è in `runs/mutazioni-critici.json`.
- I file della copia hanno la data di adesso: di notte il Mac butta i file provvisori vecchi, e prima ne toglieva alcuni a metà lavoro. Per questo certi moduli non venivano controllati.
- Ogni notte la scelta cambia, così col tempo si provano righe diverse.
- Il comando esce con 1 se qualche modulo critico ha prove deboli, con 0 se va tutto bene: si vede nel registro del lavoro notturno.
- Se le prove si fermano prima di partire, `base_motivo` nel rapporto comincia con «non partite» e riporta l'ultima riga dell'errore.
