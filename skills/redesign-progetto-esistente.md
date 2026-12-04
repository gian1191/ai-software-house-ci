---
name: redesign-progetto-esistente
description: Rifare l'aspetto di un sito o app già esistente: prima audit, poi miglioramenti incrementali senza rompere.
roles: [Developer_Agent, QA_Agent]
---
- Audit codice (obbligatorio): inventario pagine/componenti/route, grafo dipendenze, hotspot technical debt, copertura test attuale, integrazioni terze
- Audit design: screenshot ogni pagina/stato unico, design system attuale (colori, spacing, tipografia), inconsistenze/violazioni, metriche performance, accessibilità auto+manuale
- Audit UX: flow top 5 task, euristiche Nielsen, analytics (drop-off, rage click), feedback utenti, benchmark competitivo
- Strategia: matrice impatto/sforzo, quick wins prima (alto impatto, basso sforzo), fix foundation (design system, architettura) prima feature, risk assessment per cambio
- Vincoli sicurezza: no cambi logica business fase 1, API contract invariati, schema DB invariato, feature flag per nuova UI, rollback <5 min, canary deploy
- Esecuzione: cambi incrementali dietro flag, test regressione automatizzati, visual regression (Chromatic), monitoraggio errori/performance post-deploy, feedback loop utenti
- Quality gate: tutti test passano, zero regressioni visive, accessibilità ≥pre-redesign, performance ≥baseline, stakeholder sign-off prima rimozione flag

Fonte: tag git archivio/skills-sorgenti-2026-11-24, redesign-existing-projects
