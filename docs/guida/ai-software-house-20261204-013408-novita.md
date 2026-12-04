# Novità: segnalazione ordini doppioni in coda

Ora la casa riconosce da sola se in coda c'è un ordine che ripete l'inizio di uno già approvato (per esempio una versione "v2" dello stesso testo). Quando apri la vista della fila, i doppioni vengono evidenziati con la scritta "doppione di <nome>, già approvato".

Non succede nulla in automatico: la casa **non cancella** e **non sposta** l'ordine. Sta a te decidere se tenerlo o toglierlo a mano.

Vengono ignorati:
- le righe commentate (che iniziano con `#`)
- le righe vuote
- gli ordini marcati "IN ATTESA"
- le rilavorazioni (nomi che iniziano con `rilavora-`)
- gli ordini non ancora approvati (stato "finito" ma senza ✅)
