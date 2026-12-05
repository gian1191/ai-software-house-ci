# La cartella principale ha un nome di ramo tutto suo

La copia principale del progetto sul Mac continua a seguire la versione ufficiale (`main`), ma il suo ramo ora si chiama `cartella-condivisa`. Con il nome `main`, l'app attaccava a ogni conversazione nuova una vecchia richiesta già chiusa (la numero 633), che era partita proprio da `main`.

Il passaggio avviene da solo la prima volta che si aggiorna la cartella con `RAMO_BASE=main tools/session_sync.sh sync-main`. Non cambia nessun file.

Se qualcuno la riporta sul nome `main` (per esempio con `git checkout main`), torna a posto subito da sola; come rete di sicurezza la ricontrolla anche la pulizia automatica. Se dentro ci sono modifiche non salvate non la tocca e lo scrive nel registro della pulizia.
