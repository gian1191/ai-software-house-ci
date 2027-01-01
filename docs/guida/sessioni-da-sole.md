# Le sessioni che partono da sole

Prima era Claude a scegliere il prossimo lavoro, ad aprire la sessione e a guardare se andava avanti. Adesso lo fa un
programmino sul Mac, ogni 10 minuti. Claude si chiama solo se una sessione si blocca.

**Che cosa fa.**

1. Guarda la sessione che ha aperto: lavora, ha finito o è ferma?
2. Se c'è posto, apre la prossima della lista. Sul Mac ne lavora **una alla volta**.
3. Ti scrive su Telegram. Quando un avviso parla di una sessione dice sempre ordine e sessione.

**Gli avvisi che ricevi.**

- ✋ Ci sono lavori pronti che aspettano il tuo sì.
- ▶️ Una sessione è partita.
- ✅ Ha finito. Se manca ancora il giro pubblico verde, l'avviso dice il ramo e la richiesta si apre dopo. Il controllo tocca a un'altra sessione.
- ❓ Ha una domanda per te. Nell'avviso c'è la riga per risponderle.
- ⚠️ Si è bloccata. Claude legge le ultime righe una volta sola e ti dice il perché.
- ⛔ Tre bloccate di fila: non ne apre altre finché non lo dici tu.

**Il tuo sì.** Ogni lavoro ha un foglio che dice a Claude che cosa fare. Parte solo se l'hai approvato. Ne approvi tanti
insieme, con una riga. Se poi un foglio cambia, il tuo sì non vale più e te lo richiede. Il sì lo dai tu dal
Terminale: se ci prova una sessione di Claude, il programma si rifiuta.

**Quando una sessione è «bloccata».** Il programma si è fermato, un permesso negato l'ha fermata, ha finito senza consegnare,
oppure non scrive niente da 30 minuti. Nessuno la chiude al posto tuo e il lavoro fatto resta dov'è.

**Che cosa non fa.** Non unisce niente. Non tocca `main`. Non toglie nessuna protezione: se una ferma il lavoro, la sessione si
ferma. Non apre i lavori riservati. Sulla VPS per ora non si accende: arriva col trasloco.

**Comandi**, dalla cartella della casa:

- dare il tuo sì: `.venv/bin/python -m tools.apri_sessioni approva`
- vedere che cosa aprirebbe, senza aprire: `.venv/bin/python -m tools.apri_sessioni --mostra`
- accendere: `tools/servizi_installa.sh installa sessioni`
- spegnere: `tools/servizi_installa.sh togli sessioni`
- fermare subito le aperture: `touch runs/sessioni-ferme` (per ripartire: `rm runs/sessioni-ferme`)
- ripartire dopo tre bloccate: `.venv/bin/python -m tools.apri_sessioni riparti`

Con il foglio `sessioni-ferme`, o con il pulsante «Ferma tutto», non parte più niente. Una sessione già partita finisce il suo lavoro.
