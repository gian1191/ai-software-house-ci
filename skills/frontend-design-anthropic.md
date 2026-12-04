---
name: frontend-design-anthropic
description: Frontend, landing page, interfaccia, pagina, sito: direzione visiva specifica per il soggetto, piano a token da rivedere prima di scrivere il codice, tipografia, movimento, testi dell'interfaccia.
roles: [Developer_Agent, QA_Agent]
---
Riscritta in piccolo dal plugin frontend-design di Anthropic (Apache 2.0). Non ripete taste-frontend (accento, raggi, card, ombre) né DESIGN.md: vale solo per ciò che manca.

- Parti dal soggetto: chi usa la pagina e a che scopo. Materiali, mestiere e vocabolario del soggetto danno le scelte visive; un giocattolo e una dashboard finanziaria non si somigliano. Se il brief non lo dice, proponi UN soggetto e un pubblico in una riga.
- Prima del codice scrivi un piano breve: 4-6 colori con nome ed esadecimale, font e ruoli, idea di layout (e allineamento), 2-3 principi. Poi rileggilo: se una parte è quella che faresti per qualunque pagina simile, cambiala e dì cosa hai cambiato.
- Primo schermo: apri con la cosa più caratteristica del soggetto (titolo, immagine, demo). "Numero grande + etichetta + sfumatura" è il default: usalo solo se è davvero la scelta migliore.
- Tipografia: una famiglia o due ben distinte; scala chiara, righe sotto gli 80 caratteri, più interlinea per il serif. Evita: una sola parola del titolo in colore o corsivo, etichette TUTTE MAIUSCOLE, scritte sopra ai titoli senza funzione.
- Bordi, numeri, linee, etichette portano informazione: numera (01/02/03) solo una sequenza vera.
- Segni da scelta, non da abitudine: sfondo crema con serif e argilla; nero con un accento acido; schede tutte uguali con la stessa ombra; punti centrali tra le parole; frecce → su ogni link.
- Movimento: un solo momento orchestrato; niente entrate dal basso su ogni sezione né hover su ogni card. Il movimento che risponde a un gesto (apre, conferma) va bene. Rispetta prefers-reduced-motion.
- Una cosa sola deve essere memorabile, il resto resta quieto: togli un accessorio prima di consegnare.
- Testi: parole dell'utente, non del sistema; verbi attivi; il pulsante dice cosa succede ("Salva modifiche", non "Invia") e lo stesso nome vale in tutto il flusso. L'errore dice cosa è successo e come risolvere, senza scuse; la schermata vuota invita ad agire.
