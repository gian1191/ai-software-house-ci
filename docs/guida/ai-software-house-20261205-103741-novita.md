# Novità per chi usa la casa (2026-12-05)

## Cosa è cambiato
C'era un errore di battitura nel codice che fa partire il lavoro: un `=` dove serviva `:=`. Per questo l'orchestratore non si avviava e il ramo `sviluppo` risultava "rosso" nei controlli automatici.

## Cosa cambia per te
- Ora `python orchestrator.py --project-path ... --task "..."` parte senza errori di sintassi.
- Nessun cambiamento nel comportamento: gli ordini che citano file non ancora in main vengono ancora bloccati come prima.
- Se avevi una sessione bloccata per questo errore, rilanciala: riparte da dove si era fermata.

## Niente da fare da parte tua
Aggiorna il repository e rilancia il comando che usavi. Tutto torna a funzionare.

