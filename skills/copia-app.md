---
name: copia-app
description: Flusso in due fasi per copiare un'app esistente senza violare licenze: analisi esterna (REA) e ricostruzione interna con prove.
roles: [Product_Manager, Developer_Agent, QA_Agent]
---

- **Fase 1 – Analisi esterna (fuori dalla casa)**  
  L'utente fa analizzare l'app target con REA (Claude Code) e salva il rapporto in `docs/analisi/<nome-app>.md`.  
  Il rapporto deve includere: elenco funzioni osservate, prove (screenshot, log, passi riproducibili), limiti/incertezze dichiarati.

- **Fase 2 – Ricostruzione interna (dentro la casa)**  
  1. **Product Manager** legge il rapporto e lo spezza in ordini piccoli, **uno per funzione**.  
     Ogni ordine contiene una riga `prova:` che cita esattamente il passo/paragrafo del rapporto a supporto.  
  2. **Developer_Agent** ricostruisce il comportamento **da zero**: niente codice, testi, immagini o marchi copiati dall'originale.  
  3. **QA_Agent** verifica ogni funzione confrontandola **solo** con la prova citata nell'ordine.  
     Respinge tutto ciò che il rapporto non documenta esplicitamente.

- **Chiusura**  
  - Lista `da verificare:` con i punti non provati dal rapporto (incertezze, limiti dichiarati, funzioni mancanti).  
  - Avviso: «Attenzione: l'app originale è soggetta a licenza e termini d'uso propri. Verifica la compatibilità prima di distribuire o commercializzare la ricostruzione.»
