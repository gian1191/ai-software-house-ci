---
name: design-md-brand
description: Frontend, landing page, interfaccia o sito "in stile" di un brand reale (Stripe, Linear, Apple, Vercel, Notion...) o senza identità visiva: usa il DESIGN.md di quel brand come base per colori, tipografia, spaziatura e componenti.
roles: [Developer_Agent, QA_Agent]
---
Dalla libreria awesome-design-md (MIT): 84 sistemi di design di siti reali.

- Se il task nomina un brand o un sito come modello, o il progetto non ha identità visiva, lavora sul DESIGN.md del brand più vicino.
- Se nella radice del progetto c'è già un DESIGN.md, quello è la fonte unica: colori, font, spaziatura e componenti vengono SOLO da lì, nessun valore scritto a mano nel CSS fuori dai token.
- Se non c'è, crea un DESIGN.md con i token scelti (palette con HEX, scala tipografica, spaziatura, raggi, ombre, componenti) PRIMA di scrivere l'interfaccia, così il QA ha un riferimento.
- È un riferimento di stile: mai copiare loghi, marchi o testi del brand.
- Il QA controlla che l'interfaccia usi i token del DESIGN.md e che contrasto, stati, tema scuro e mobile a 375 px funzionino.
