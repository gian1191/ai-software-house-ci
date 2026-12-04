---
name: ui-minimalista
description: Interfaccia minimalista in stile editoriale e "documento" (tipo workspace): monocromo caldo, contrasto tipografico, bento piatti, pastelli tenui, nessun gradiente né ombra pesante.
roles: [Developer_Agent, QA_Agent]
---
Adattata da minimalist-ui.

- Vietati: Inter, Roboto, Open Sans; icone sottili tipo Lucide/Feather; ombre Tailwind shadow-md/lg/xl (ombra quasi assente, opacità <0.05); gradienti, neon, glassmorphism; pillole su card e pulsanti principali; emoji; "John Doe", "Acme", Lorem Ipsum; verbi vuoti ("elevate", "seamless").
- Sfondo #FFFFFF o #F7F6F3 / #FBFBFA; testo mai #000 (usa #111111 o #2F3437), secondario #787774, riga 1.6; bordi 1px solid #EAEAEA.
- Font: sans con carattere (Geist, SF Pro, Switzer); serif editoriale solo per titoli grandi e citazioni (Newsreader, Instrument Serif) con tracking da -0.02em a -0.04em e riga 1.1; monospace per codice e metadati.
- Colore scarso: solo pastelli desaturati per tag e badge (rosso #FDEBEC/#9F2F2D, blu #E1F3FE/#1F6C9F, verde #EDF3EC/#346538, giallo #FBF3DB/#956400).
- Bento asimmetrici, bordo 1px, raggio massimo 8-12px, padding 24-40px. Pulsante primario #111111 su testo bianco, raggio 4-6px, senza ombra, hover #333333 o scale(0.98). Accordion senza box, solo bordo inferiore e icone + / -.
- Icone Phosphor (bold o fill) o Radix, tratto uniforme. Foto desaturate e calde; segnaposto picsum.photos.
- Movimento quasi invisibile: entrata dal basso translateY(12px) in 600ms con IntersectionObserver, cascata 80ms, solo transform e opacity; tutto dentro prefers-reduced-motion.
- Ordine di lavoro: prima gli spazi (py-24 / py-32 tra sezioni), testo largo al massimo max-w-4xl, poi font e colori, poi i bordi; nessuna sezione piatta e vuota (immagine tenue, texture o riflesso radiale con opacità 0.03).
Fonte: tag git archivio/skills-sorgenti-2026-11-24, minimalist-ui
