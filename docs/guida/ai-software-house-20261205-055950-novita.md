# Novità 2026-12-05 — Agente Skeptic (guida semplice)

## Cosa cambia per chi usa la casa

Da ora la Ai-Software-House ha un **nuovo controllore automatico** chiamato *Skeptic*. Il suo compito è fare da "avvocato del diavolo": controlla quello che dicono e producono gli altri agenti per scovare affermazioni non provate, rischi nascosti o decisioni prese senza alternative valide.

In pratica:
- Quando un agente sviluppatore finisce un pezzo di lavoro, Skeptic lo rilegge e cerca frasi troppo sicure senza prove.
- Se trova qualcosa di debole (es. "questo codice è perfetto" senza test che lo dimostrino), lo segnala.
- I segnali finiscono nel report della sessione e possono bloccare la promozione in `main` se sono gravi.

Per te che usi la casa **non cambia nulla nei comandi**: l'agente parte da solo quando serve. Vedrai solo che le pull request hanno un controllo in più prima di essere approvate.
