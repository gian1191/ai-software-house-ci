---
name: sicurezza-web
description: Sicurezza di pagine web e JavaScript: XSS, testo dell'utente inserito nell'HTML, validazione degli input, dati importati da file, segreti e chiavi nel codice, localStorage.
roles: [Developer_Agent, QA_Agent]
---
Adattata da ECC (security-review, licenza MIT).

- Il testo che viene dall'utente o da un file importato va nel DOM con `textContent` o con una funzione di escape, mai concatenato dentro `innerHTML`.
- Valida ogni input prima di usarlo: tipo, lunghezza, intervallo; per numeri e date rifiuta NaN e valori fuori scala invece di propagarli.
- JSON e CSV importati sono dati non fidati: controlla la forma attesa campo per campo, ignora le chiavi sconosciute, gestisci il file vuoto o rotto con un messaggio chiaro.
- Niente chiavi, token o password nel codice o nei file versionati: variabili d'ambiente o file esclusi da git.
- Niente `eval`, `new Function` o `setTimeout` con stringhe.
- In localStorage solo dati dell'app, mai credenziali; leggili con `try/catch` perché possono essere corrotti o mancare.
- I link esterni con `target="_blank"` hanno `rel="noopener"`.
