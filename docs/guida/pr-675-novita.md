# PR 675 – Coda più grande per l'ufficio virtuale

## Cosa cambia per te
Quando apri la pagina dell'ufficio virtuale (http://127.0.0.1:3002) insieme ad altri colleghi o con più schede, il server ora accetta molte più connessioni contemporanee senza rifiutarne nessuna.

## In pratica
- Prima: se aprivi tante finestre insieme, qualcuna poteva restare in attesa o ricevere un errore.
- Ora: il server mette in coda fino a 128 richieste in arrivo, così tutte le finestre si caricano senza intoppi.

## Niente da fare tu
La modifica è solo lato server. Non devi cambiare impostazioni né riavviare nulla di speciale: la prossima volta che avvii l'ufficio (`python -m tools.visual_office`), la coda più grande è già attiva.
