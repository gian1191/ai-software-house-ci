---
name: team-di-agenti
description: Quando usare una squadra di agenti che si scambiano messaggi (compiti dipendenti, contesto condiviso) vs sotto-agenti indipendenti (compiti separati, meno token); prompt sempre con obiettivo, numero agenti, modello, chi parla con chi, output atteso.
roles: [Product_Manager]
---
- Squadra di agenti: compiti dipendenti, serve contesto condiviso, scambio messaggi
- Sotto-agenti indipendenti: compiti separati, meno token, nessuna comunicazione
- Il prompt della squadra deve includere: obiettivo, numero agenti, modello, grafo comunicazione, output atteso
- Definisci ruoli chiari per ogni agente (es. ricercatore, scrittore, revisore)
- Usa memoria condivisa o messaggi strutturati per il contesto
- Limita il numero di agenti al minimo necessario (solitamente 2-4)
