---
name: ui-brutalista-industriale
description: Interfaccia brutalista industriale: stampa svizzera o terminale militare, griglie rigide, tipografia estrema, colori utilitari. Per dashboard ricche di dati, portfolio, siti editoriali.
roles: [Developer_Agent, QA_Agent]
---
Adattata da industrial-brutalist-ui.

- Scegli UN archetipo e non mescolarli: Swiss Industrial (chiaro) oppure Tactical Telemetry (scuro, CRT).
- Chiaro: sfondo #F4F4F0 o #EAE8E3, testo #050505-#111111. Scuro: sfondo #0A0A0A o #121212 (mai #000), testo #EAEAEA. Unico accento: rosso #E61919 / #FF2A2A. Verde terminale #4AF626 solo per un singolo elemento, altrimenti niente.
- Mai gradienti, ombre morbide o trasparenze moderne. Zero border-radius: angoli a 90 gradi.
- Titoli macro: sans pesante (Archivo Black, Neue Haas Grotesk Black, Monument Extended), tutto maiuscolo, clamp(4rem, 10vw, 15rem), tracking da -0.03em a -0.06em, riga 0.85-0.95.
- Dati e metadati: monospace (JetBrains Mono, IBM Plex Mono, Space Mono), 10-14px, maiuscolo, tracking 0.05-0.1em, riga 1.2-1.4. Serif solo di rado, degradato (halftone, dithering).
- Layout a griglia da progetto: CSS Grid ancorato alle tracce; zone separate da bordi 1-2px e <hr> a tutta larghezza; densità alternata fra dati fitti e grandi vuoti.
- Simboli: parentesi ASCII [ SISTEMA ], < RE-IND >, >>>, ///; ® © ™ come elementi grafici; croci (+) agli incroci, codici a barre, strisce di avvertimento, stringhe tecniche (REV 2.6, UNIT / D-01).
- Effetti analogici: halftone, scanline CRT con repeating-linear-gradient, rumore globale SVG a bassa opacità.
- Tecnica: display:grid; gap:1px con sfondi diversi tra genitore e figli per le linee sottili; tag semantici (<data>, <samp>, <kbd>, <output>, <dl>); clamp() solo per i titoli macro.
Fonte: tag git archivio/skills-sorgenti-2026-11-24, industrial-brutalist-ui
