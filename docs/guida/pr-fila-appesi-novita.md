# PR Fila Appesi — Guida rapida

## Il problema

Se il Mac si riavvia (aggiornamento di sistema, blackout, crash) mentre la casa sta lavorando a un ordine, nel file `fila-stato.txt` resta una riga tipo:

```
mio-ordine: avviato 2026-12-03 10:15:00
```

ma **manca** la riga `finito`. La fila crede che l'ordine sia ancora in corso e non lo rilancia più. L'ordine resta bloccato per sempre.

## La soluzione (automatica)

Ora, **ogni volta che la fila viene interrogata per scegliere il prossimo ordine**, fa questo controllo:

1. Guarda se c'è un processo `start_house.py --project` in esecuzione (`pgrep`).
2. Se **non c'è** (casa ferma), cerca l'ultimo `avviato` nel file di stato.
3. Se quell'ordine **non ha nessun `finito` dopo**, scrive in coda al file:

```
mio-ordine: finito 2026-12-03 15:30:00 ❌ Interrotta: la casa si è fermata a metà, si rilancia
```

4. L'ordine torna in coda e verrà rilanciato al giro dopo.

Non devi fare nulla: è tutto automatico dentro `python -m tools.fila_prossimo`.

## Cosa vedrai nel file di stato

Prima (bloccato):
```
mio-ordine: avviato 2026-12-03 10:15:00
```

Dopo il passaggio della fila (casa ferma):
```
mio-ordine: avviato 2026-12-03 10:15:00
mio-ordine: finito 2026-12-03 15:30:00 ❌ Interrotta: la casa si è fermata a metà, si rilancia
```

Al giro dopo l'ordine viene rilanciato e vedrai un nuovo `avviato` seguito (si spera) da un `finito` normale.

## Casi che NON toccano

- La casa è viva (`pgrep` trova il processo) → niente da fare, l'ordine sta ancora girando.
- L'ultimo `avviato` ha già un `finito` dopo → già chiuso, non si tocca.
- File di stato mancante → niente da fare.
- `avviato` vecchi (non l'ultimo) → ignorati, si assume siano già stati gestiti.

## Verifica manuale

Se vuoi controllare a mano:

```bash
# Stato attuale
cat runs/cotti-ordini/fila-stato.txt

# Forza la chiusura (simula casa ferma)
python -c "
from tools import fila_appesi
from pathlib import Path
from datetime import datetime
p = Path('runs/cotti-ordini/fila-stato.txt')
print(fila_appesi.chiudi(p, viva=lambda: False, adesso=datetime.now()))
"
```

## Nota per sviluppatori

Le funzioni nuove stanno in `tools/fila_appesi.py`:
- `casa_viva()` — vero se `pgrep -f "start_house.py --project"` trova qualcosa
- `riga_di_chiusura(righe, adesso)` — genera la riga `❌ Interrotta` se serve
- `chiudi(stato_path, viva, adesso)` — orchestratore, scrive sul file

I test sono in `tests/test_fila_appesi.py` e usano `viva` finta (niente `pgrep` vero).
