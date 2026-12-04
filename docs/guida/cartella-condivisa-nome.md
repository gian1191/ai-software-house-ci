# La cartella principale ha un nome di ramo tutto suo

La copia principale del progetto sul Mac continua a seguire la versione ufficiale (`main`), ma il suo ramo ora si chiama `cartella-condivisa`. Con il nome `main`, l'app attaccava a ogni conversazione nuova una vecchia richiesta già chiusa (la numero 633), che era partita proprio da `main`.

Il passaggio avviene da solo la prima volta che si aggiorna la cartella con `RAMO_BASE=main tools/session_sync.sh sync-main`. Non cambia nessun file.
