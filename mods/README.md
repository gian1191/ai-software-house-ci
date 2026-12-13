# Mod di Claude

Due mod per Claude Code. Si installano una volta e valgono nelle sessioni dove Claude Code le carica (vedi «Dove girano»).

- **effort-auto**: prima di ogni prompt Haiku sceglie l'effort (low, medium, high, xhigh) e un avviso dice quale e perché. `/effort-auto` passa alla modalità conferma (Parti / Cambia).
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

## effort-auto

In modalità automatica lavora dappertutto dove è caricato: fa una piccola chiamata in più a ogni prompt e cambia l'effort. Può quindi cambiare anche l'effort scelto da chi ha lanciato un comando o aperto un thread.

In modalità conferma la domanda Parti / Cambia compare solo per un prompt scritto alla tastiera nel Terminale. Negli altri casi nessuno potrebbe rispondere: il prompt parte con l'effort proposto.

## Versione di Claude Code

prompt-brief vuole Claude Code **2.1.341 o più nuovo**. Sulle versioni più vecchie il pannello non sa aspettare il clic.

| Claude Code | prompt-brief | effort-auto |
|---|---|---|
| 2.1.346 (Terminale, aggiornato il 13/12/2026) | 42 prove su 42 | 18 su 18 |
| 2.1.345 (app) | 42 su 42 | 18 su 18 |
| 2.1.341 (app) | 42 su 42 | 18 su 18 |
| 2.1.330 (Terminale di prima) | 30 su 42: non usarlo qui | 18 su 18 |

Per vedere la versione: `claude --version` nel Terminale, `/status` nell'app. Per aggiornare il Terminale: `claude update`.

Su un Claude troppo vecchio il mod non blocca i prompt: installato da un negozio non viene caricato (lo dice `plugin.json`), e se viene caricato lo stesso lascia passare i prompt.

## Dove girano

| Dove | Le mod si caricano | prompt-brief | effort-auto |
|---|---|---|---|
| Terminale sul Mac | sì, se installate sul Mac | trattiene i prompt lunghi scritti alla tastiera | sceglie l'effort; la conferma funziona |
| App sul Mac (scheda Code) | sì, se installate sul Mac | lascia passare tutto | sceglie l'effort; niente conferma |
| Thread del progetto che girano sul Mac | sì: prendono i plugin del Mac | lascia passare tutto: vale la regola scritta | sceglie l'effort a ogni messaggio |
| Comandi automatici (`claude -p`) | sì, se installate sul Mac | lascia passare tutto | sceglie l'effort |
| Sessioni normali in cloud | solo se installate sull'account | lascia passare tutto: vale la regola scritta | sceglie l'effort |
| Thread del progetto che girano in cloud | no | non c'è: vale la regola scritta | non c'è: vale la regola scritta |

Le regole scritte sono in [regole-cloud.md](regole-cloud.md). `CLAUDE.md` le richiama, così ogni sessione le legge.

**Cosa è stato provato e cosa no.**

- Provato con il Claude vero (2.1.345 e 2.1.346): nel Terminale il pannello, le domande, la riscrittura, il clic su Invia e la chiusura senza clic. Fuori dal Terminale: 15 prompt lunghi su 15 arrivati interi a Claude, con schermi collegati, staccati, senza pannelli e con messaggi segnati come quelli dell'app.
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
