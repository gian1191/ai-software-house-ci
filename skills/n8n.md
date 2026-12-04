---
name: n8n
description: Come costruire automazioni n8n affidabili (trigger, nodi, espressioni, codice, errori) e come gestirle da un agente con l'API web o il comando n8n.
roles: [Developer_Agent]
---
Adattata da czlonkowski/n8n-skills (licenza MIT).

- Parti dal pattern giusto: webhook, chiamata API, database, agente AI, elaborazione a lotti o pianificata
- Un workflow = un innesco (Manual, Webhook, Schedule, Gmail) + nodi di azione + nodi di logica (IF, Switch, Merge)
- Le espressioni stanno tra doppie graffe: {{ $json.campo }}; il nodo Code usa JavaScript o Python solo se i nodi nativi non bastano
- Per le API senza nodo nativo usa HTTP Request (metodo, header, autenticazione) e leggi gli errori JSON
- Gestisci errori, rate limit e timeout con un workflow di errore dedicato
- Da un agente usa l'API web di n8n o il comando `n8n` da terminale (l'MCP di n8n non è installato): crea il workflow, poi VALIDALO prima di attivarlo
- I sotto-processi riutilizzabili vanno in workflow separati chiamati con Execute Workflow
