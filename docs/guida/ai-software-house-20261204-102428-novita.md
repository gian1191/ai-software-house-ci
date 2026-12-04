# Novità: messaggi d'errore più chiari nell'allineamento sviluppo-main

Dopo una promozione, il sistema porta automaticamente `main` dentro `sviluppo` così che la pull request non risulti "in conflitto" su GitHub.

**Cosa cambia:** se qualcosa va storto leggendo i riferimenti Git (rami non esistenti, repository corrotto, rete), ora il messaggio dice esattamente quale passo è fallito — ad esempio "impossibile leggere origin/sviluppo" — invece di un generico "commit di unione non creato".

Per chi usa la casa: nessun cambiamento visibile quando tutto funziona; solo diagnostica migliore quando non funziona.
