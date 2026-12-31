# La cartella principale ha un nome di ramo tutto suo

La copia principale del progetto sul Mac continua a seguire la versione ufficiale (`main`), ma il suo ramo ora si chiama `cartella-condivisa`. Con il nome `main`, l'app attaccava a ogni conversazione nuova una vecchia richiesta già chiusa (la numero 633), che era partita proprio da `main`.

Il passaggio avviene da solo la prima volta che si aggiorna la cartella con `RAMO_BASE=main tools/session_sync.sh sync-main`. Il cambio di nome non tocca i file (l'aggiornamento, quello sì, porta le novità di `main`).

Se qualcuno la riporta sul nome `main` (per esempio con `git checkout main`), torna a posto subito da sola; come rete di sicurezza la ricontrolla anche la pulizia automatica. Se dentro ci sono modifiche non salvate, la pulizia non la aggiorna e lo scrive nel suo registro.

La pulizia automatica, che passa ogni dieci minuti, la tiene anche aggiornata. Dopo una pubblicazione in `main` la porta alla versione nuova, così il Mac usa subito il codice nuovo. Non lo fa se la casa sta lavorando a un ordine, se qualcuno sta pubblicando o se dentro ci sono modifiche non salvate: in quel caso scrive nel registro della pulizia perché aspetta e quando la aggiornerà. Anche se l'aggiornamento non riesce, il motivo finisce lì.
