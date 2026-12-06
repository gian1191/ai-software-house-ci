---
name: design-md-scopo
description: Frontend, landing page, interfaccia o sito: la direzione di design (colori, tipografia, spaziatura, componenti) si sceglie in base allo scopo dell'app e del progetto richiesto, mai copiando lo stile di un marchio.
roles: [Developer_Agent, QA_Agent]
---
- La direzione visiva nasce dallo scopo: a chi serve la pagina, che azione deve compiere, in che tono parla (un ristorante non somiglia a un gestionale).
- Se nella radice del progetto c'è già un DESIGN.md, quello è la fonte unica: colori, font, spaziatura e componenti vengono SOLO da lì, nessun valore scritto a mano nel CSS fuori dai token.
- Se non c'è, la casa ne scrive uno in base allo scopo; se serve crearlo tu, scrivi i token (palette con HEX, scala tipografica, spaziatura, raggi, ombre, componenti) PRIMA di scrivere l'interfaccia, così il QA ha un riferimento.
- Mai scegliere o imitare un marchio, un sito o un prodotto esistente come modello, nemmeno se il task lo nomina: traduci la richiesta in scopo, pubblico e tono. Mai copiare loghi, marchi o testi di altri.
- Il QA controlla che l'interfaccia usi i token del DESIGN.md e che contrasto, stati, tema scuro e mobile a 375 px funzionino.
