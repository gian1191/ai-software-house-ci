---
name: revisione-codice
description: Revisione del codice di una modifica: correttezza, casi limite, gestione degli errori, duplicazioni, test mancanti, coerenza con il resto del file.
roles: [QA_Agent]
---
Adattata da ECC (agents/code-reviewer.md, licenza MIT).

- Ogni funzione o variabile usata nel diff deve esistere nel codice mostrato o essere creata dal diff stesso.
- Una modifica a una funzione condivisa va controllata in tutti i punti che la chiamano.
- Errori: un `catch` vuoto o che nasconde il problema è ALTO se l'utente perde dati, MEDIO altrimenti.
- Codice duplicato o funzioni lunghe sono MEDIO: non bloccano.
- Logica nuova senza test è MEDIO, a meno che il task chieda esplicitamente il test (allora ALTO).
- Non chiedere refactoring fuori dal task.
