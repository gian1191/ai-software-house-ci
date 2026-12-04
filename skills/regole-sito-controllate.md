---
name: regole-sito-controllate
description: Regole che la casa controlla in automatico su ogni sito (landing, pagina web): niente dati inventati, foto locali su ogni scheda, testo leggibile, mai riscrivere via le parti già fatte.
roles: [Developer_Agent]
---
Dopo ogni ciclo la casa apre la pagina in Chrome e la boccia se non rispetta queste regole. Scrivile giuste subito.

- Niente dati inventati: nessun telefono, P.IVA, anno di fondazione ("dal 1968"), premio, certificazione o cifra se il task non li dà. Se non li hai, non scrivere la riga (niente icone o etichette vuote).
- Ogni scheda (piatto, prodotto, servizio, camera) ha la sua foto: crea con `IMMAGINE: assets/nome.jpg | descrizione in inglese` e metti un `<img>` con alt nella scheda, `width:100%; object-fit:cover`.
- Solo immagini in `assets/`, mai link a Unsplash o altri siti. La foto in cima si deve vedere: se ci metti sopra un velo, leggero (al massimo .55) e testo bianco.
- Il testo deve avere contrasto 4,5:1 sul suo sfondo, footer compreso.
- Non ripetere come etichetta il testo di un pulsante nella stessa sezione.
- Quando correggi, tocca solo ciò che serve: non riscrivere il file da capo, perché si perdono foto e sezioni già fatte.
- Pagina nuova: scrivila in 3-4 blocchi `FILE: index.html` consecutivi, tutti con SEARCH vuoto, ognuno di al massimo 120 righe (per esempio: testata e stile; hero e piatti; orari e footer). La casa li somma in ordine. Un solo blocco da centinaia di righe si interrompe a metà e si perde.
