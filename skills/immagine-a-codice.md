---
name: immagine-a-codice
description: Quando c'è un'immagine o mockup da riprodurre: analisi, DESIGN.md, implementazione fedele e verifica pixel.
roles: [Developer_Agent, QA_Agent]
---
- Fase 1 Analisi immagine: estrarre palette HEX, tipografia (font, size, weight, line-height), spacing griglia base, componenti ricorrenti, layout (griglia, container, breakpoint), pattern interazione (hover, focus, stati)
- Fase 2 DESIGN.md: usare skill design-md-stitch per creare DESIGN.md completo da analisi; validare con stakeholder prima di codificare
- Fase 3 Implementazione: HTML semantico (landmark, heading hierarchy, button/input nativi); CSS solo token da DESIGN.md (niente hardcoded); componenti riutilizzabili; mobile-first; accessibilità nativa
- Fase 4 Verifica pixel-perfect: screenshot render vs originale; tolleranza ±2px spacing, ±1px font-size, colori identici Delta E <2; verificare stati hover/focus/disabled; testare breakpoint definiti
- Divieti: niente interpretazione libera; niente valori inventati non nell'immagine; niente componenti non visti; niente CSS framework se non in DESIGN.md
- Ordine obbligatorio: analisi → DESIGN.md → implementazione → verifica; saltare una fase invalida il risultato
Fonte: tag git archivio/skills-sorgenti-2026-11-24, image-to-code
