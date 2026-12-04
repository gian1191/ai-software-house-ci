---
name: taste-frontend
description: Frontend, landing page, interfaccia, pagina, portfolio, stile e redesign senza look da modello generico: leggi il brief, scegli una direzione, evita i segni tipici dell'IA (hero, tipografia, palette, layout).
roles: [Developer_Agent, QA_Agent]
---
Adattata da Taste Skill (design-taste-frontend). Non vale per dashboard né tabelle dati.

- Prima leggi il brief e scrivi una riga "Design Read"; se è ambiguo fai UNA domanda, non indovinare.
- Un solo accento per pagina, saturazione <80%, base neutra (zinc, slate, stone). Niente viola/blu neon generico, niente nero #000, niente alone luminoso, niente testo sfumato nei titoli grandi.
- Non usare per i brand "premium" il solito beige/crema + ottone/argilla + marrone scuro: scegli un'altra famiglia (freddo con cromo, verde foresta, nero e tan, cobalto, terracotta e ardesia).
- Font: evita Inter come predefinito (meglio Geist, Satoshi, Outfit); il serif solo se il brief lo chiede o l'estetica è davvero editoriale. Enfasi in un titolo con corsivo o grassetto dello STESSO font.
- Una sola scala di raggi per pagina; card solo se l'elevazione comunica gerarchia, altrimenti linee o spazio; ombre tinte sul fondo.
- Hero nella prima schermata: titolo massimo 2 righe, sottotitolo massimo 20 parole, 1 CTA primaria + 1 secondaria, niente striscia di fiducia nell'hero. Padding superiore massimo pt-24; navigazione su una riga, alta 64-72px.
- Layout vario: non più di 2 sezioni consecutive con immagine+testo a zigzag, niente tre card uguali affiancate, una famiglia di layout non più di una volta, un eyebrow ogni 3 sezioni al massimo.
- Dichiara il comportamento sotto i 768px per ogni layout a più colonne.
- Stati completi: caricamento con scheletro, vuoto, errore; etichetta sopra il campo, mai placeholder al posto dell'etichetta; contrasto dei pulsanti e dei form verificato; un solo testo per la stessa azione (CTA).
- Contenuti realistici: niente "John Doe", "Acme", numeri perfetti (99,99%), verbi vuoti ("elevate", "seamless"); niente falsi screenshot fatti di div.
- Tema chiaro/scuro coerente su tutta la pagina; rispetta prefers-reduced-motion.
Fonte: tag git archivio/skills-sorgenti-2026-11-24, design-taste-frontend
