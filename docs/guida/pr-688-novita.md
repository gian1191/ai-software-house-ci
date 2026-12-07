# PR 688 – Novità per l'utente: Controllo percorsi più sicuro

## Cosa cambia per chi usa la casa
È stato aggiunto un **controllo di sicurezza automatico** sui percorsi dei file. Ora il sistema riconosce e rifiuta i percorsi pericolosi prima che possano causare problemi.

## In pratica
- **Niente più percorsi assoluti** (es. `/home/user/segreto.txt`) – il sistema li blocca
- **Niente più `..` per uscire dalle cartelle** (es. `../../etc/passwd`) – bloccati
- **Niente percorsi vuoti o solo spazi** – bloccati
- **I nomi normali funzionano come prima** – incluso `a..b/c.txt` (punti nel nome, non traversata)

## Per te
Non cambia nulla nel modo in cui lavori. I tuoi percorsi relativi normali (`docs/guida.md`, `src/main.py`, `../config.json` se dentro la cartella di lavoro) continuano a funzionare. Il controllo agisce solo come rete di sicurezza invisibile.
