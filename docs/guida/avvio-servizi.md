# Far ripartire tutto da solo dopo un riavvio del Mac

Database, ChromaDB e FreeLLMAPI vivono dentro OrbStack: se OrbStack è spento, sono spenti anche loro.

## Via semplice
1. Incolla nel Terminale:
   `/Applications/OrbStack.app/Contents/MacOS/bin/orb config set app.start_at_login true`
2. Fatto: al prossimo accesso OrbStack parte da solo e riaccende i tre servizi.

## Rinforzo facoltativo (riaccende anche un contenitore fermato a mano)
1. `cp ~/Ai-Software-House/docs/avvio-servizi.plist.esempio ~/Library/LaunchAgents/com.ai-software-house.avvio-servizi.plist`
2. `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.ai-software-house.avvio-servizi.plist`
3. L'esito si legge in `runs/avvio-servizi.log`.
4. Per toglierlo: `launchctl bootout gui/$(id -u)/com.ai-software-house.avvio-servizi`

## Aprire FreeLLMAPI come un'app
1. Apri Safari su `http://localhost:3001`.
2. Menu File, poi «Aggiungi al Dock».
3. Da quel momento ha la sua icona nel Dock, come un'app.

## Ufficio, unioni e pulizia sempre accesi, sul Mac o su Oracle

Un solo comando, uguale sui due computer:

- `tools/servizi_installa.sh installa` li accende e li fa ripartire da soli a ogni avvio;
- `tools/servizi_installa.sh stato` dice per ognuno se è «acceso» o «spento»;
- `tools/servizi_installa.sh togli` li spegne e toglie solo le sue istruzioni.

**Scegliere quali.** I servizi sono tre: `ufficio`, `pulizia` e `unioni`. Scrivi in fondo il nome di quello che vuoi,
anche più di uno: `tools/servizi_installa.sh installa ufficio`. Gli altri non si toccano. Alla fine leggi quali sono
accesi e quali spenti. Per spegnerne uno solo: `tools/servizi_installa.sh togli ufficio`.

- **Sul Mac**, se non scrivi nessun nome, si accendono tutti e tre, come sempre.
- **Su Oracle**, se non scrivi nessun nome, non si accende niente: il comando ti chiede di dire quali vuoi.
- **Su Oracle, finché la casa lavora sul Mac**, `pulizia` e `unioni` non si possono accendere. In due posti insieme si
  darebbero fastidio, e si potrebbe perdere un lavoro.

Se accendi l'ufficio su Oracle mentre lavora il Mac, ti arriva l'avviso «La casa risulta accesa in due posti», e Oracle
smette di fare i giri pubblici finché l'ufficio lì resta acceso. È una protezione: oggi non fa eccezioni per la prova.

Se qualcosa non riesce (per esempio manca la cartella `.venv`), il comando non scrive «Fatto»: dice che cosa è andato
storto. Sistema e rilancia.

Prima di accendere puoi chiedere `python -m tools.pronto_per`: dice che cosa manca, anche se Python è troppo vecchio
(serve il 3.14). Se il computer non ha modo di tenerli accesi, il comando lo dice e si ferma. Su Oracle le due chiavi di Telegram vanno
scritte nel file `~/.config/ai-software-house/ambiente.env`, altrimenti dai servizi non arrivano avvisi.
I vecchi comandi del Mac continuano a funzionare. Le unioni automatiche trovano da sole la cartella della casa,
sul Mac e su Oracle. Se manca un pezzo lo scrivono nel registro con una frase semplice.

## La copia della casa su Oracle

La casa su Oracle è una copia di quella sul Mac. Ha le stesse cose, ma **dorme**: la casa lì non lavora finché non lo decidi tu (fa solo prove e giri pubblici).
E non ha **le chiavi della casa**: le password restano sul Mac.

Si tiene aggiornata da sola:

- **Il codice.** Ogni 10 minuti Oracle guarda se c'è un lavoro nuovo già pubblicato e lo prende. Anche le regole che
  fermano i comandi pericolosi sono sempre le ultime.
- **I lavori fatti, gli schemi di n8n e le tue skill.** Li manda il Mac, ogni pochi minuti, dentro la tua rete privata.
- **I programmi** non si aggiornano da soli: ti arriva un avviso quando uno è vecchio, e decidi tu. Le librerie Python
  della casa invece si rifanno da sole quando cambia il loro elenco.

Per sapere se è tutto a posto scrivi: `python -m tools.specchio_casa stato`.
Leggi «Clone aggiornato alle…» oppure che cosa è rimasto indietro.

Quando arriva un avviso:

- **«Lo specchio è FERMO»**: in un file c'è qualcosa che sembra una chiave. Quel file non è partito. Guardalo: se la chiave
  è finta scrivi `python -m tools.specchio_casa visto <file>`, se è vera toglila dal file.
  Al posto di `<file>` copia il nome che leggi nell'avviso, per esempio `n8n/1.json`.
  Se aggiungi una chiave nuova, la casa riguarda anche i file già copiati. Se la trova in uno, svuota la copia su Oracle e
  ti avvisa: il file sul Mac resta com'è, e torna su Oracle quando togli la chiave.
  Se l'avviso dice che ci sono ancora altre copie vecchie, non devi fare niente: le sistema da sola nei giri dopo.
  Attenzione: la casa non vede proprio tutte le chiavi. Una chiave corta, o fatta di sole cifre, scritta a mano dentro uno
  schema di n8n può sfuggire. Le chiavi mettile sempre fra le credenziali di n8n.
- **«La casa risulta accesa in due posti»**: su Oracle si è acceso qualcosa che deve dormire. Va spento.
- **«Oracle non risponde»**: la macchina è spenta o la rete non va.

Se togli un file dal Mac, su Oracle resta: la copia non cancella mai un file (al massimo ne svuota uno, se dentro c'è una chiave).
La cartella di lavoro (`worktree`) di un lavoro non viaggia.
