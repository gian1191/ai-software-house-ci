---
name: humanizer
description: Riscrive testi dall'aria artificiale (copy di pagine, README, messaggi, rapporti) in italiano naturale: toglie i segni tipici delle AI senza cambiare il significato né inventare dati.
roles: [Developer_Agent, Product_Manager, Ricercatore, QA_Agent]
---
Adattata da blader/humanizer (licenza MIT) e rivista per l'italiano.

- Prima di consegnare ogni testo scritto per una persona (copy, README, rapporto, messaggi dell'interfaccia) rileggilo e togli i segni di scrittura automatica.
- Via le frasi di apertura vuote ("In un mondo sempre più digitale…", "È importante sottolineare che…", "Vale la pena notare…") e le chiusure di riepilogo che ripetono quanto già detto.
- Via le parole gonfiate: "fondamentale", "cruciale", "panorama", "sfaccettato", "intricato", "a 360 gradi", "il tuo alleato ideale", "scopri il potere di". Usa il termine semplice.
- Niente tripli elenchi per riflesso ("veloce, semplice e sicuro"): scrivi solo quello che è vero e specifico.
- Niente strutture "non solo X, ma anche Y" e "non è X, è Y" ripetute; niente titoletti con i due punti in ogni paragrafo; usa il trattino lungo con parsimonia.
- Varia la lunghezza delle frasi; scrivi come parlerebbe una persona del mestiere, con verbi attivi e soggetto chiaro.
- Mai inventare nomi, numeri, date, citazioni, anni di fondazione o recensioni: se un dato manca, lascialo fuori o chiedilo.
- Se hai un testo di esempio dell'utente, imita il suo tono.
- Sui file modifica solo la prosa: codice, dati, frontmatter e destinazioni dei link restano com'erano.
- Alla fine, un giro di controllo: "cosa suona ancora da robot?" e correggi.
