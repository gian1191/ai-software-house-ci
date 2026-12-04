---
name: design-md-stitch
description: Come scrivere un DESIGN.md completo (token, palette, tipografia, componenti) che il CSS deve seguire.
roles: [Developer_Agent, QA_Agent]
---
- DESIGN.md deve contenere: panoramica, palette colori (primary, secondary, accent, background, surface, text, border, error, success, warning con HEX e variabili CSS), tipografia (max 2 font, scale modulare 1.25, line-height 1.5, pesi 400/500/600/700), spacing (scala base 4/8px, token space-xs..space-3xl), componenti (nome, scopo, varianti, stati, markup, classi, a11y), pattern interazione (transizioni 150-300ms micro, 300-500ms pagina, easing), regole a11y (contrasto 4.5:1/3:1, focus visibile, ARIA minimo, landmark corretti), responsive (mobile-first breakpoint 640/1024/1280, container max-width, griglia fluida, no scroll orizzontale)
- DESIGN.md è fonte unica verità: niente valori hardcoded in CSS/HTML fuori dai token definiti
- Aggiornare DESIGN.md prima di cambiare lo stile; CSS segue DESIGN, non viceversa
Fonte: tag git archivio/skills-sorgenti-2026-11-24, stitch-design-taste
