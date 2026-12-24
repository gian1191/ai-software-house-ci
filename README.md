# Ai-Software-House

Una piccola software house di agenti che lavora sui tuoi progetti usando solo modelli gratuiti
(Gemini Flash, Qwen su Groq, varianti `:free` di OpenRouter) tramite il router locale FreeLLMAPI.

```
Product_Manager -> Context_Builder -> Developer_Agent -> Controlli_Automatici -> Pentest_Agent -> QA_Agent -> GitHub_Publisher
                                           ^                   |                    |              |
                                           +--- test o Sonar --+--- falle gravi ----+              |
      ^----------------------------------------- correzioni del QA ----------------------------------+
```

Con `workflow.pipeline_separata: true` tra i controlli e il Pentest si inseriscono `Rilascio_Git` e
`Sonar_Agent`. In modalità ricerca il grafo ha un solo agente, il `Ricercatore`.

- **Product_Manager** scrive il task con i criteri di accettazione e riceve dalla memoria le
  sessioni passate simili.
- **Context_Builder** crea un `git worktree` isolato della sessione (`runs/<sessione>/worktree`,
  branch `ai-house/<sessione>` dal ramo base appena scaricato) e sceglie i file da mostrare.
- **Developer_Agent** vede quel codice e risponde con blocchi `SEARCH/REPLACE`, applicati e
  committati nel worktree. La cartella del tuo progetto non viene mai toccata.
- **Controlli_Automatici** esegue i test del progetto e, con GitHub attivo, pubblica i commit,
  apre una **draft PR** e aspetta l'analisi SonarCloud di quella PR (solo codice nuovo).
- **Pentest_Agent** (acceso di default, `workflow.pentest`) attacca in locale il codice appena scritto e, se trova falle gravi con prova, rimanda una volta al Developer.
- **QA_Agent** legge diff, test, Sonar e il rapporto del Pentest; se il simulatore è attivo prova sull'iPhone la pagina
  servita dal worktree o la build appena fatta, non l'app già installata.
- **GitHub_Publisher** toglie la PR dallo stato draft quando il QA approva.

## Avvio

1. Servizi locali (Postgres, ChromaDB, FreeLLMAPI), raggiungibili solo da questo Mac:
   ```bash
   docker compose -f ~/Ai-Software-House/databases/docker-compose.yml up -d
   ```
2. Dipendenze Python (una volta):
   ```bash
   python3 -m venv ~/Ai-Software-House/.venv && ~/Ai-Software-House/.venv/bin/pip install -r ~/Ai-Software-House/requirements.txt
   ```
3. Niente da fare per la configurazione: se nel progetto manca `house-config.json`, `start_house.py`
   lo crea da `house-config.example.json` e deduce dal progetto nome, descrizione, repository e
   branch git, comandi di test, lint e typecheck e chiave Sonar (stampa cosa ha trovato: controllalo).
   Per crearlo senza avviare niente: `python3 ~/Ai-Software-House/tools/project_config.py <progetto>`.
4. Un task:
   ```bash
   ~/Ai-Software-House/.venv/bin/python ~/Ai-Software-House/start_house.py --project-path ~/progetti/mio-progetto --task "Aggiungi l'esportazione in CSV"
   ```
   `start_house.py` controlla prima i servizi. Alla fine stampa dove sta il codice della sessione,
   l'eventuale PR e quanti token gratuiti sono stati usati.

   Modelli solo per questa sessione, senza toccare `house-config.json`: `--claude opus` usa il tuo
   abbonamento Claude tramite Claude Code (anche `sonnet` o `haiku`; `--claude-ruoli Developer_Agent`
   per limitarlo ad alcuni agenti), `--free` usa soltanto i modelli gratuiti. Senza crediti
   Anthropic, o con Claude Code non collegato, la house va avanti comunque con i modelli gratuiti.

Se un servizio cade a metà (modelli, git, GitHub, SonarCloud) il ciclo si ferma senza perdere
niente: si riprende con `--thread-id <sessione>` al posto di `--task`.

Per togliere i worktree delle sessioni concluse:
```bash
~/Ai-Software-House/.venv/bin/python ~/Ai-Software-House/start_house.py --clean
```

## File segreti (mai in git)

| File | Contiene |
|---|---|
| `.env` | `FREELLMAPI_API_KEY`, `SONAR_TOKEN`, `DATABASE_URL`, UDID del simulatore. Permessi 600. |
| `databases/freellmapi.env` | `ENCRYPTION_KEY` delle chiavi dei provider: se la perdi, le chiavi salvate non si leggono più. |

La password di Postgres sta solo in `DATABASE_URL`. `POSTGRES_PASSWORD` nel compose conta
solo alla prima creazione del database e va messa in `databases/.env` (non versionato, niente default).

## Configurazione

Tre livelli, dal più generale al più specifico: `DEFAULTS` in `orchestrator.py`,
`~/Ai-Software-House/house-config.json` (opzionale), `<progetto>/house-config.json`.
Il foglio del progetto può averlo scritto chiunque, quindi non comanda gli aiutanti: `agents` si aggiunge soltanto,
come testo da leggere; `skills.dirs` aggiunge solo cartelle dentro il progetto; il nome del progetto e quelli dei rami
contano solo se sono nomi normali. Pubblicare, usare Claude, spegnere un controllo, il simulatore e il nome del progetto
aspettano il tuo sì, una volta per progetto: `.venv/bin/python orchestrator.py --project-path <cartella> --approva`
(se il foglio cambia, o cambia il deposito in cui pubblica, il sì va ridetto; un foglio creato dalla casa è già approvato).
La domanda dice sempre in quale deposito pubblicherà; in quello della casa un progetto non pubblica mai. Il nome, il deposito, la chiave di Sonar
e il permesso di pubblicare scritti nel foglio della casa valgono solo per lei: un progetto li scrive nel suo. Le altre voci di `skills`, `workflow.qa_checklist`, `workflow.squad_pm`, `memory.url`,
`sonar.host_url` e `models.claude_code.command` valgono solo nel foglio della casa.
Le chiavi più utili:

| Chiave | A cosa serve |
|---|---|
| `tests.command` | Comando di test nel worktree, es. `npm run verifica`. È il gate principale. |
| `checks.lint`, `checks.typecheck` | Comandi veloci eseguiti prima dei test (es. `npx eslint .`). Se fallivano già prima delle modifiche vanno corretti lo stesso: la casa li sistema uno alla volta. |
| `checks.secrets` | Cerca chiavi e password nelle righe aggiunte dal Developer prima dei test (attivo di default). |
| `workflow.apply_patches` + `github.enabled` | Pubblica i commit su GitHub e apre la draft PR. |
| `workflow.qa_checklist` | Checklist di revisione nel prompt del QA (attiva di default): boccia solo con problemi CRITICO o ALTO, i MEDIO e BASSO finiscono nelle note della PR. |
| `workflow.protected_paths` | Percorsi in più vietati al Developer (`.git`, `.github/`, `sonar-project.properties`, `house-config.json`, `.claude/` e `.env` lo sono già; eccezioni: nessuna (dal 7/12/2026); l'elenco completo è `DEFAULT_PROTECTED` in `tools/workspace.py`). |
| `workflow.recursion_limit` | Numero massimo di passi del grafo prima di chiudere la sessione come non approvata (default 60). |
| `models.chain`, `models.vision_chain`, `models.roles` | Cascata dei modelli e limiti di contesto per ruolo. |
| `models.anthropic` | **A pagamento, spento di default.** Con `enabled: true` e `ANTHROPIC_API_KEY` nel `.env`, i ruoli in `roles` (es. `["Developer_Agent"]`, `"*"` = tutti) provano prima `model` (default `claude-opus-5-5`; `claude-sonnet-5-5` e `claude-haiku-5-5` costano meno) e, se fallisce, la cascata gratuita. `budget_usd` (default 2) è la spesa massima per sessione: superata, Claude si spegne da solo. Senza chiave o con `enabled: false` tutto resta gratuito. Un modello `claude-*` si può anche mettere a mano in una `chain`. |
| `models.claude_code` | **Il tuo abbonamento Claude Pro o Max, spento di default.** Usa il Claude Code del Mac (quello installato o quello dentro l'app desktop) collegato una volta al tuo account con `start_house.py --claude-login`, senza chiave API e senza costi in più. Con `enabled: true` i ruoli in `roles` provano prima `model` (`opus`, `sonnet`, `haiku` o un id completo) e poi la cascata gratuita. Consuma i limiti d'uso del piano, gli stessi dell'app: quando finiscono, la house passa da sola ai modelli gratuiti e riprova dopo mezz'ora. I turni con tool o immagini (QA sul simulatore) restano ai modelli gratuiti. Se è acceso anche `models.anthropic`, l'abbonamento viene provato per primo. |
| `models.terse_output` | Se `true`, aggiunge una riga di stile conciso ai prompt di sistema di Product_Manager, Context_Builder, Developer_Agent e QA_Agent (non al Researcher). Default `false`. |
| `context.budget_chars` | Quanto codice vede il Developer per turno. |
| `sonar.wait_seconds` | Attesa massima dell'analisi SonarCloud della PR. |
| `mobile.serve_path` | Progetto web: pagina del worktree da aprire in Safari sul simulatore. |
| `mobile.build_command`, `mobile.build_app_path` | App iOS: build nel worktree e `.app` da installare. |
| `mobile.setup_js` | Web: JavaScript eseguito dopo il caricamento per aprire la schermata da provare (es. compila un campo e preme un pulsante; dopo `value = ...` serve `dispatchEvent(new Event('input', {bubbles: true}))` perché la pagina se ne accorga). Il valore restituito arriva al QA come `setup_result`, insieme al testo della schermata saltata (`skipped_screen`): se il task riguarda quella, il QA riapre la pagina con `skip_setup`. |
| `memory.enabled` | Riassunti delle sessioni su ChromaDB (embedding locali, gratis). |
| `skills.enabled`, `skills.dirs`, `skills.k`, `skills.max_chars` | Regole in Markdown da `skills/` della house e del progetto (a parità di `name` vince sempre quella della house; quelle del progetto si aggiungono e arrivano come testo da leggere, non come regole). Ogni agente riceve al massimo `k` skill della house e `k` del progetto, del suo ruolo e pertinenti al task, entro `max_chars`; se la richiesta è troppo grande le skill spariscono prima del codice. |
| `memory.lessons`, `memory.lessons_k` | Lezioni brevi ricavate dagli errori di ogni sessione e date a Developer e QA (attive di default, frasi di circa 200 caratteri). Una lezione ripetuta sale di confidenza, una smentita scende e sotto 0,3 non si usa più. |

## Test

```bash
cd ~/Ai-Software-House && .venv/bin/python -m unittest discover -s tests -v
```

Non usano rete, modelli né Docker: c'è anche un test del grafo intero con un finto gateway.

## Importare un progetto

```bash
~/Ai-Software-House/scripts/import_project.sh /percorso/del/progetto [nome-repo]
```

Fa un backup sul Desktop, inizializza git se manca, aggiunge al `.gitignore` le righe dei segreti,
crea `house-config.json` dedotto dal progetto come fa `start_house.py` (solo se non esiste) e, senza `--no-github`, crea il
repository privato del progetto.

## Altri script

- `scripts/check_ios_simulator.py`: sceglie e avvia un iPhone simulato, salva l'UDID nel `.env`.
- `model_gateway.py`: lanciato da solo fa una chiamata di prova alla cascata.
