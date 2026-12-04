---
name: immagini-per-frontend
description: Immagini per un frontend (hero, sezioni, foto prodotto, sfondi): come chiederle alla casa con IMMAGINE: e come scrivere prompt fotografici coerenti con il sito.
roles: [Developer_Agent, QA_Agent]
---
Adattata da imagegen-frontend-web e imagegen-frontend-mobile.

- Per creare un'immagine scrivi una riga: IMMAGINE: assets/nome.jpg | descrizione in inglese. Il percorso è sotto assets/, images/, public/ o static/ (.jpg, .png, .webp); massimo 4 per sessione, un file esistente non si sovrascrive. Poi usa quel percorso nel codice (img con alt vero, width e height, loading=lazy fuori dalla prima schermata).
- Una sola immagine per sezione, mai un collage; orizzontale 16:9 o 21:9 per hero e fasce, 4:5 o 1:1 per schede e prodotti.
- Un solo mondo visivo per tutto il sito: stessa palette e tono, stessa luce e color grade, stesso taglio; i colori dell'immagine devono combaciare con i token del DESIGN.md.
- Il prompt descrive soggetto, luogo, luce, obiettivo e palette ("85mm photo, soft window light, muted olive and bone tones"), in inglese e concreto; aggiungi sempre "no text, no watermark".
- Niente testo scritto dentro l'immagine: i titoli restano HTML.
- Da evitare: gradienti viola/blu da IA, sfere o blob fluttuanti, vetro impilato, mani e volti in primo piano se non servono, foto stock generiche.
- Se un'immagine non arriva (rete assente), il sito deve restare leggibile: sfondo a tinta unita dello stesso colore e alt descrittivo.
- Il QA controlla che ogni percorso usato esista, che l'alt non sia vuoto e che il peso totale delle immagini sia ragionevole.
Fonte: tag git archivio/skills-sorgenti-2026-11-24, non copiato (imagegen-frontend-web nelle skill globali)
