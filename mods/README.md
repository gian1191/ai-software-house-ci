# Mod di Claude

Due mod per Claude Code. Si installano una volta e valgono nelle sessioni dove Claude Code le carica (vedi «Dove girano»).

- **effort-auto**: per i messaggi che scrivi tu **alla tastiera nel Terminale** Haiku sceglie l'effort (low, medium, high, xhigh) e un avviso dice quale e perché. Non tocca i comandi automatici, l'app, i thread del progetto e le sessioni aperte con l'effort già scelto. `/effort-auto` passa alla modalità conferma (Parti / Cambia).
- **prompt-brief**: sui prompt lunghi (oltre 120 parole, regolabile) scritti **alla tastiera nel Terminale** fa fino a tre domande in un pannello e riscrive il prompt in quattro parti. Quando trattiene un prompt, quel prompt parte solo con il tuo clic su Invia.

Dove una mod non gira, o si fa da parte, vale la sua regola scritta a parole: [regole-cloud.md](regole-cloud.md).

## prompt-brief trattiene solo nel Terminale

Trattenere un prompt vuol dire: non parte finché qualcuno non fa clic. Quindi il mod trattiene solo quando è sicuro che chi ha scritto è lì davanti e può fare clic.

È sicuro in un caso solo: il prompt è scritto alla tastiera, dentro Claude Code aperto nel Terminale.

In tutti gli altri casi il prompt passa com'è, subito, senza pannello:

- arriva da lontano: telefono, Remote Control, messaggi del progetto, coordinatore, altre sessioni, comandi automatici (`claude -p`, quelli della casa), lavori a orario;
- la sessione non gira in un Terminale: app sul Mac (scheda Code), VS Code, sessioni in cloud;
- ha 120 parole o meno, oppure è un comando (`/qualcosa`);
- lo scrivi mentre Claude sta già lavorando;
- ha già i quattro titoli (per esempio dopo «Modifica»);
- Claude Code è più vecchio della versione 2.1.341: il mod si fa da parte e nel Terminale lo dice una volta con un avviso.

**Perché nell'app no.** L'app passa a Claude Code i messaggi che arrivano dal progetto o dal telefono con lo stesso segno di quelli scritti lì alla tastiera. Il mod non li può distinguere (provato con il Claude vero, il 13/12/2026). Se li trattenesse, un messaggio mandato da lontano resterebbe fermo ad aspettare un clic che nessuno può fare. Era il blocco della versione di prima: con uno schermo collegato e nessuno a fare clic, i prompt lunghi non arrivavano mai a Claude.

Se nel Terminale il pannello si chiude senza clic, o scegli «Modifica», non parte niente: il testo torna nella casella. Se la casella non riesce a riprenderlo, l'avviso lo dice («va riscritto») invece di dire che è tornato.

## effort-auto sceglie solo per i messaggi che scrivi tu

Scelta di Titolare (13/12/2026): «La mod sceglie lo sforzo solo per i messaggi che scrivi tu. Non tocca i comandi automatici della casa né le sessioni aperte con uno sforzo già scelto.»

La mod sceglie in un caso solo: il messaggio è scritto alla tastiera, dentro Claude Code aperto nel Terminale, e nessuno ha già scelto lo sforzo di quella sessione.

In tutti gli altri casi non fa niente: nessuna chiamata in più, nessun avviso, lo sforzo resta quello della sessione.

- Il messaggio non è scritto da una persona lì davanti: comandi automatici (`claude -p`, quelli della casa), fogli d'ordine, coordinatore, altre sessioni, lavori a orario, telefono, Remote Control.
- La sessione non gira in un Terminale: app sul Mac (scheda Code), thread del progetto, VS Code, sessioni in cloud.
- Il Terminale è stato aperto con lo sforzo già scelto: con la variabile `CLAUDE_CODE_EFFORT_LEVEL` o con `--settings` che contiene `effortLevel`. Qui la mod lo dice una volta sola: «questa sessione ha già il suo, non lo cambio».
- È un comando (`/qualcosa`), oppure lo scrivi mentre Claude sta già lavorando.

**Perché nell'app e nei thread no.** Per due motivi, tutti e due provati con il Claude vero il 13/12/2026.

1. Lì lo sforzo lo sceglie chi apre la sessione: l'app lo passa all'avvio (quello del suo menu), i thread del progetto partono con quello chiesto dal progetto («alto»). La mod non riesce a leggerlo. Prima lo abbassava: una sessione aperta con sforzo alto partiva con sforzo basso.
2. L'app passa i messaggi che arrivano dal progetto o dal telefono con lo stesso segno di quelli scritti lì alla tastiera. La mod non può sapere se li hai scritti tu.

Nell'app lo sforzo si sceglie dal menu dell'app.

**Un limite che resta.** Se apri il Terminale con `claude --effort high`, la mod non lo vede e sceglie lo stesso (te lo dice con l'avviso). Per tenere fermo lo sforzo aprilo così: `CLAUDE_CODE_EFFORT_LEVEL=high claude`.

In modalità conferma, prima di partire compare la domanda Parti / Cambia. Vale negli stessi casi in cui la mod sceglie. `/effort-auto`, usato fuori dal Terminale, dice che lì la mod non sceglie.

## Versione di Claude Code

prompt-brief vuole Claude Code **2.1.341 o più nuovo**. Sulle versioni più vecchie il pannello non sa aspettare il clic.

| Claude Code | prompt-brief | effort-auto |
|---|---|---|
| 2.1.346 (Terminale, aggiornato il 13/12/2026) | 42 prove su 42 | 68 su 68 |
| 2.1.345 (app) | 42 su 42 | 68 su 68 |
| 2.1.341 (app) | 42 su 42 | 68 su 68 |
| 2.1.330 (Terminale di prima) | 30 su 42: non usarlo qui | 68 su 68 |

Per vedere la versione: `claude --version` nel Terminale, `/status` nell'app. Per aggiornare il Terminale: `claude update`.

Su un Claude troppo vecchio il mod non blocca i prompt: installato da un negozio non viene caricato (lo dice `plugin.json`), e se viene caricato lo stesso lascia passare i prompt.

## Dove girano

| Dove | Le mod si caricano | prompt-brief | effort-auto |
|---|---|---|---|
| Terminale sul Mac | sì, se installate sul Mac | trattiene i prompt lunghi scritti alla tastiera | sceglie l'effort per i messaggi scritti alla tastiera; la conferma funziona |
| App sul Mac (scheda Code) | sì, se installate sul Mac | lascia passare tutto | non sceglie: resta l'effort del menu dell'app |
| Thread del progetto che girano sul Mac | sì: prendono i plugin del Mac | lascia passare tutto: vale la regola scritta | non sceglie: resta l'effort chiesto dal progetto; vale la regola scritta |
| Comandi automatici (`claude -p`) | sì, se installate sul Mac | lascia passare tutto | non sceglie: resta l'effort del comando |
| Sessioni normali in cloud | solo se installate sull'account | lascia passare tutto: vale la regola scritta | non sceglie: vale la regola scritta |
| Thread del progetto che girano in cloud | no | non c'è: vale la regola scritta | non c'è: vale la regola scritta |

Le regole scritte sono in [regole-cloud.md](regole-cloud.md). `CLAUDE.md` le richiama, così ogni sessione le legge.

**Cosa è stato provato e cosa no.**

- Provato con il Claude vero (2.1.345 e 2.1.346): nel Terminale il pannello, le domande, la riscrittura, il clic su Invia e la chiusura senza clic. Fuori dal Terminale: 15 prompt lunghi su 15 arrivati interi a Claude, con schermi collegati, staccati, senza pannelli e con messaggi segnati come quelli dell'app.
- Provato con il Claude vero (2.1.345 e 2.1.346) e un finto servizio che non costa, per effort-auto: una sessione aperta come fa l'app con sforzo alto, un comando automatico con sforzo alto e un thread del progetto (messaggio del progetto e poi messaggio del coordinatore) partono con il loro sforzo, senza la chiamata in più. Con la mod di prima la sessione dell'app e il comando automatico partivano con sforzo basso. In un Terminale finto il messaggio scritto alla tastiera viene giudicato e parte con lo sforzo scelto; aperto con `CLAUDE_CODE_EFFORT_LEVEL` o con `--settings` resta il suo.
- Visto, non provato a mano: un thread del progetto che gira sul Mac carica i plugin installati sul Mac. Le due mod lì non sono ancora state usate da Titolare.
- Non provato: l'installazione sull'account per le sessioni in cloud. I passi qui sotto vengono dalla guida di Claude.
- Non provato a mano: le mod dentro la finestra dell'app. Le prove sono fatte con il motore dell'app, non facendo clic nell'app.

## Installazione

Le mod si leggono dal ramo principale (`main`) del repository: finché il lavoro non è arrivato lì, non si trovano.

**1. Sul Mac** (Terminale, app, thread che girano sul Mac). Dal prompt di una sessione nel Terminale:

```
/plugin install effort-auto --marketplace gian1191/ai-software-house
/plugin install prompt-brief --marketplace gian1191/ai-software-house
```

**2. Per le sessioni normali in cloud.** Non leggono quello che è installato sul Mac: prendono solo i plugin accesi sull'account.

1. Apri [claude.ai/customize/plugins](https://claude.ai/customize/plugins).
2. **Add**, poi **Add marketplace**, e scrivi `gian1191/ai-software-house`. Il repository è privato: se lo chiede, collega GitHub e dai accesso al repository.
3. Sulle due mod premi **Add**.
4. Apri una sessione nuova: quelle già aperte non le prendono.

**Per provarle senza installarle**, dalla cartella del repository:

```
claude --plugin-dir mods/prompt-brief
```

## Una mod nuova

Ogni mod nuova in `mods/` porta tre cose: la sua cartella con le prove, la sua riga in `.claude-plugin/marketplace.json`, e la sua parte in [regole-cloud.md](regole-cloud.md) con lo stesso nome della cartella. Lo controlla `tests/test_mods_regole_cloud.py`: se manca un pezzo diventa rossa.

## Prove

```
claude plugin test mods/prompt-brief
claude plugin test mods/effort-auto
```

Le prove delle mod si lanciano dal Mac, con Claude Code 2.1.341 o più nuovo. La copia pubblica del progetto non le lancia: lancia solo la prova di guardia in Python.

Dopo una prova con `--plugin-dir` Claude Code lascia nella cartella della mod un `tsconfig.json` e una cartella `.claude-plugin/types/`: non vanno salvati nel repository.
