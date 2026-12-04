---
name: html-singolo-file
description: App web in un solo file HTML senza dipendenze che funziona senza rete: struttura, stile, script inline, accessibilità e layout su telefono.
roles: [Developer_Agent]
---
- Tutto resta nel file HTML: niente CDN, librerie esterne, font o immagini remote; l'app deve funzionare offline.
- Riusa le funzioni, le classi CSS e le variabili già presenti nel file prima di crearne di nuove; cerca con CERCA se non le vedi.
- Modifiche piccole e localizzate: il file è grande, il blocco SEARCH deve copiare righe esatte e uniche.
- Nuovi controlli dell'interfaccia: `<button>` o `<label>` veri, testo in italiano, raggiungibili da tastiera, area di tocco di almeno 44px.
- Il layout deve reggere a 375px di larghezza senza scroll orizzontale.
- Ogni nuova logica di calcolo ha il suo test nel sistema di test del progetto.
