# Novità: vedere gli ordini bloccati a mano

È stato aggiunto un comando per vedere **tutti gli ordini che aspettano l'ok di Titolare** in un colpo solo.

Finora gli ordini fermi con la scritta `BLOCCATO-FINO-OK-TITOLARE` restavano nascosti nella fila. Ora basta lanciare:

```bash
python -m tools.elenco_bloccate
```

e il comando stampa l'elenco (uno per riga) oppure `nessun ordine bloccato a mano`.

## Cosa non fa

- Non sblocca nulla: è solo lettura.
- Non cambia la fila né i file degli ordini.
- Non serve per lanciare gli ordini: serve solo per non dimenticare quali sono fermi per tua decisione.

## Quando usarlo

Quando vuoi fare il punto prima di dare l'ok, o quando hai molti ordini in coda e temi di perderne qualcuno tra quelli bloccati a mano.
