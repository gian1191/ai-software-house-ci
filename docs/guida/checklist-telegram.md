# La checklist dei lavori su Telegram

Prima, per sapere a che punto erano i lavori, Claude doveva svegliarsi, rileggere tutto e scriverlo. Adesso ci pensa un
programmino. Ogni 10 minuti guarda che cosa si sta facendo. **Se c'è una novità** ti manda una checklist corta su Telegram.
Se è tutto come prima, sta zitto.

Un esempio:

```text
✅ Checklist dei lavori, ore 22:40
✓ O24, richiesta 1189 (far partire i giri da soli): in sviluppo, non ancora in main
✱ O25, richiesta 1191 (evitare i giri doppi): giro in corso (GitHub), prova di unione in fila (VPS)
○ O36, sessione L516
Tu: niente
```

- **✓** è finito, **✱** è in corso, **○** viene dopo.
- Le righe dicono **dove** gira: (VPS), cioè la macchina Oracle, o (GitHub) fra parentesi; per il Mac la riga comincia con «Mac:».
- Sono al massimo 12 righe. Se i lavori sono di più, una riga dice quanti altri ce ne sono.

**Che cosa è una novità.** Qualsiasi cambiamento della lista: per esempio un giro finito, una prova finita, un lavoro entrato
in `sviluppo` o in `main`, un lavoro nuovo. E anche un lavoro che resta uguale da più di mezz'ora (non mentre Oracle sta
facendo la sua prova di unione): te lo dice una volta sola. L'ora che passa non è una novità.

**Che cosa trovi in ogni messaggio.** Solo i lavori ancora aperti e le novità. Un lavoro entrato in `sviluppo` resta in lista
finché aspetta di andare in `main`. Quando arriva in `main` te lo dice **una volta**: nel messaggio dopo non c'è più.

**Che cosa non dice.** Se non riesce a leggere GitHub o la VPS scrive «non so»: mai «verde», mai «ferma». Di un lavoro
riservato scrive solo «un lavoro della casa».

**Il segno davanti alla prima riga** lo mette lo script di Telegram che c'è già sul Mac, guardando le parole. Può essere ✅
anche se un giro è rosso: contano le righe sotto.

**Da dove parte.** Dal Mac, con il Telegram che usi già. Non serve nessuna chiave nuova e sulla VPS non c'è nessuna chiave di
Telegram. Se il Mac dorme, la checklist arriva quando si sveglia. Va accesa su un computer solo, se no arriva due volte.

**Comandi**, dalla cartella della casa:

- vedere la checklist senza mandarla: `.venv/bin/python -m tools.checklist_lavori --mostra`
- accendere: `tools/servizi_installa.sh installa checklist`
- spegnere: `tools/servizi_installa.sh togli checklist`
- controllare se è accesa: `tools/servizi_installa.sh stato checklist`
