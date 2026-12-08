# PR 675 – Coda d'attesa più grande per l'ufficio virtuale

## Cosa cambia per te

Quando apri la pagina dell'ufficio virtuale (http://127.0.0.1:3002) in più schede del browser, o quando ricarichi la pagina mentre l'ufficio è sotto carico, ora le connessioni vengono accettate senza errori.

Prima, se troppe schede cercavano di connettersi insieme, alcune ricevevano "Connection refused" e dovevi ricaricare manualmente. Ora il server mette in coda fino a 128 connessioni in attesa, quindi anche con molte aperture simultanee tutto funziona senza interventi.

## In pratica

- Apri quante schede vuoi dell'ufficio: si caricano tutte.
- Se l'ufficio è occupato a elaborare un ordine, le nuove connessioni aspettano in coda invece di essere rifiutate.
- Nessuna configurazione da fare: il miglioramento è automatico.
