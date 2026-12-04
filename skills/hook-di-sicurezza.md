---
name: hook-di-sicurezza
description: Regole deterministiche pre/post tool: bloccare scritture su percorsi sensibili (.env, CI, configurazioni), segreti nei prompt, conferma prima di cancellare, backup prima di modificare.
roles: [Developer_Agent, QA_Agent]
---
- Blocca scritture su .env, file CI/CD, configurazioni sensibili senza conferma esplicita
- Rifiuta prompt che contengono segreti (API key, password, token)
- Richiedi conferma esplicita prima di qualsiasi cancellazione
- Crea backup automatico prima di modificare file esistenti
- Valida i percorsi: niente traversal (../), niente percorsi assoluti fuori progetto
- Logga ogni operazione bloccata con motivo e timestamp
