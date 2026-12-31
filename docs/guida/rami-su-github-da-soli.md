# Pochi rami su GitHub: fa tutto la pulizia

La pulizia automatica tiene in ordine i rami da sola.

## I rami vecchi e fermi

Un ramo è una copia di lavoro su GitHub. Quando nessuno la usa più, la casa la toglie da sola.

- **La prima settimana guarda e basta.** Scrive l'elenco dei rami che toglierebbe. Non toglie niente.
- **Poi ti arriva un avviso.** Chiedi a Claude di guardare l'elenco. Se è tutto giusto, la pulizia si accende. Se c'è anche un solo errore, resta solo l'elenco e Claude te lo dice.
- **Quali toglie:** i rami fermi da più di 7 giorni e senza una richiesta aperta.
- **Quali non tocca mai:** `main`, `sviluppo`, `cervello` e i rami di un lavoro ancora aperto.
- **Niente si perde.** Se il lavoro non è in `main`, prima lo salva con un'etichetta. Nel foglio `runs/rami-tolti.log` c'è scritto quale ramo ha tolto e la riga per rifarlo.
- **Se GitHub dice di no,** la casa si ferma e ti avvisa.
