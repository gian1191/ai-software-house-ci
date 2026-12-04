---
name: output-completo
description: Codice sempre completo: mai file troncati, segnaposto, TODO o corpi omessi.
roles: [Developer_Agent, QA_Agent]
---
- Ogni file completo: niente "// ...", "/* resto */", "// TODO", "[...]", "implementazione omessa", "codice troncato per brevità"
- Funzioni/metodi: corpo intero, tutti rami if/else, gestione errori, return espliciti; niente stub NotImplementedError
- Classi: tutti metodi definiti, costruttore completo, proprietà inizializzate; niente metodi astratti se non interfacce deliberate
- HTML: tutti tag chiusi, attributi completi (alt, aria-label, type), niente placeholder text in produzione; struttura completa head/body
- CSS: tutte regole componenti usati, niente classi non definite usate nel markup; variabili definite prima uso; media query complete
- Test: ogni funzione/logica ha test; coprono happy path, edge case, errori; niente test vuoti o solo pass
- Config: file completi (package.json, tsconfig, .env.example, docker-compose) con campi necessari; niente placeholder
- Se contesto troppo lungo: spezzare in più file/moduli con import/export, non troncare
- Regola d'oro: chi legge il codice deve poterlo eseguire subito senza aggiungere nulla
Fonte: tag git archivio/skills-sorgenti-2026-11-24, full-output-enforcement
