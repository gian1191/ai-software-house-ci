# Come si usa la Ai-Software-House (guida per principianti)

## 1. Avviare la casa
Prima serve far partire i servizi locali (Postgres, ChromaDB, FreeLLMAPI):
```bash
docker compose -f ~/Ai-Software-House/databases/docker-compose.yml up -d
```
Poi installare le dipendenze Python (una volta sola):
```bash
python3 -m venv ~/Ai-Software-House/.venv && ~/Ai-Software-House/.venv/bin/pip install -r ~/Ai-Software-House/requirements.txt
```
`requirements.txt` fissa la versione solo dei pacchetti principali: quelli che loro tirano dentro
possono cambiare a ogni installazione. L'elenco intero, con versioni e impronte di tutti i pacchetti,
è `requirements-ci.txt` (lo usa il giro della copia pubblica).

I servizi di `databases/docker-compose.yml` (Postgres, la memoria ChromaDB, FreeLLMAPI) rispondono
solo alla macchina stessa (`127.0.0.1`): da fuori non ci si arriva. La stessa regola vale sulla
macchina Oracle, che sta su internet: le porte 5432, 8000 e 3001 non si aprono verso l'esterno,
né nel foglio né nel firewall. La prova `tests/test_pacchetti_difetti.py` diventa rossa se una porta
del foglio esce da `127.0.0.1`. Il perché: alcuni pacchetti hanno difetti di sicurezza noti senza
ancora una versione riparata. Il giro della copia pubblica li cerca a ogni invio
(`python -m tools.pacchetti_difetti`); quelli accettati per un po' sono scritti in
`tools/pacchetti_difetti_noti.txt` e dopo 60 giorni tornano a far diventare rosso il giro.
La configurazione `house-config.json` nel progetto viene creata automaticamente al primo avvio
(da `house-config.example.json`, deducendo nome, repo, branch, comandi test/lint/typecheck, chiave Sonar).

**Il tuo sì al foglio di un progetto.** Quel foglio può averlo scritto un altro. Per questo la casa non segue da sola le
richieste delicate: pubblicare, usare Claude, spegnere un controllo, usare il simulatore. All'avvio ti dice quali sono e ti dà
una riga da incollare nel Terminale. La riga ti mostra che cosa chiede il foglio: se ti va bene scrivi «sì». Lo fai una
volta per progetto. Se il foglio cambia, la casa te lo richiede. Se il progetto non
aveva un foglio e lo crea la casa, il sì c'è già: la casa lo copia dal suo foglio di esempio, che non chiede niente di delicato.
L'esempio è come il modulo in bianco di un ufficio: una sessione di Claude non lo può ritoccare di nascosto. Se un giorno il
modulo cambia, o se fai rifare da capo il foglio di un progetto con `--force`, la casa aspetta il tuo sì prima di seguire le
richieste delicate.
Il tuo sì serve per accendere, non per spegnere. Se il foglio di un progetto spegne Claude o il simulatore del telefono, o mette
un tetto di spesa più basso, vale da subito. Se toglie il tuo abbonamento Claude, si ferma anche Claude a pagamento: così il
lavoro non passa da quello che hai già a quello che costa. Spegnere un controllo invece aspetta sempre il tuo sì.
Quali aiutanti usano Claude lo decidi tu, nel foglio della casa. Il foglio di un progetto può aggiungerne altri solo dopo il tuo sì.
Lo stesso vale per quanto lavorano: quanti giri fanno, quanto leggono, quanto scrivono. Prima del tuo sì il foglio di un progetto
può solo abbassare quei numeri. Se prova ad alzarli, la casa tiene i suoi e te lo dice.
Vale anche per gli interruttori del lavoro, come le immagini o i ricordi delle altre sessioni. Prima del tuo sì il foglio di un
progetto li può girare solo nel verso che fa lavorare di meno. Se prova nell'altro verso, la casa tiene i suoi e te lo dice.
Un progetto nuovo, ancora senza codice, riceve anche altri due file: le impostazioni di Claude e il controllo su GitHub. Anche
questi nascono da moduli in bianco protetti. Se uno dei due moduli è cambiato e tu non l'hai ancora approvato, la casa non crea
il progetto: si ferma, non scrive niente e ti dice quale modulo è cambiato.
La casa ti chiede il sì solo per cose scritte in quel foglio. Il suo nome, il suo posto su GitHub e la sua chiave di Sonar
non li presta a un altro progetto. Per pubblicare un progetto, scrivilo nel foglio di quel
progetto: accenderlo nel foglio della casa non basta. Un progetto senza foglio non pubblica.
Se il foglio chiede di pubblicare, la domanda ti dice sempre anche dove, cioè in quale deposito di GitHub. Il tuo sì vale
per quel posto: se il posto cambia, la casa te lo richiede. Se il posto è un deposito della casa, o se non si trova, la casa
non te lo chiede nemmeno: si ferma e ti dice che cosa scrivere nel foglio.
Un deposito può anche cambiare nome su GitHub. Quando la casa bussa, controlla che si sia aperto proprio il deposito
chiesto. Se se ne apre un altro, non scrive niente e ti dice i due nomi. Se è ancora quello del tuo progetto, scrivi il
nome nuovo nel foglio, alla voce `github.repo`, e ridai il sì. Se non lo riconosci, non scriverlo.
Esempio: se nel foglio di «Pianificatore» non c'è scritto di pubblicare, la casa ci lavora ma non manda niente su GitHub,
anche se per sé stessa pubblica.

Per crearla a mano senza lanciare nulla:
```bash
python3 ~/Ai-Software-House/tools/project_config.py <percorso-progetto>
```

**Portare nella casa un progetto scritto da altri.** Il comando è questo:
```bash
~/Ai-Software-House/scripts/import_project.sh <percorso-progetto>
```
Un progetto può avere con sé dei programmi che partono da soli. La casa non li fa partire: li mette da parte, in una cartella
dentro `.git` del progetto, e ti dice quali sono. Non cancella niente: se il progetto è tuo e ti fidi, li rimetti a posto tu.
La storia dei salvataggi resta uguale.

A volte la casa si ferma prima di cominciare e ti dice perché. Succede quando il progetto usa cose che non si possono
togliere senza rovinare i file, per esempio i file cifrati. Succede anche se una sua sottocartella è a sua volta un progetto
con impostazioni che la casa non conosce, o se c'è una cartella dove la casa non riesce a guardare dentro.
Non ha toccato niente: leggi il messaggio, fai quello che dice e rilancia.

Se dentro il progetto c'è un altro progetto, in una sottocartella, la casa non ci entra. Di quello salva solo
«a che punto è», come fa git di suo. I suoi file restano dove sono.

La casa pubblica solo in rete, per esempio su GitHub: mai in un'altra cartella del tuo computer, nemmeno se il progetto
lo chiede. Un indirizzo di rete che riporta al tuo computer vale come una cartella: la casa si ferma e te lo dice, con
qualunque nome sia scritto. Se vuoi una copia su un disco, importalo con `--no-github` e poi fai tu la copia a mano.

Se il progetto usa i file grandi (git-lfs), importalo con `--no-github` e poi mandalo tu su GitHub.

**E dopo, quando la casa ci lavora?** Vale la stessa regola: i programmi scritti nelle impostazioni di git del progetto non
partono. La casa non cambia quelle impostazioni, semplicemente non le usa. Le tue, quelle del tuo computer, valgono come sempre.

In un caso la casa si ferma e te lo dice: quando i file del progetto devono passare da un programma suo.
- Se sono i file grandi (git-lfs): scrivi `git lfs install` nel Terminale, poi togli le voci «filter» dal file `.git/config`
  del progetto. Da lì in poi la casa lavora su tutto il resto, e dei file grandi vede solo il segnaposto.
- Se sono file cifrati: su quel progetto la casa non può lavorare.

La stessa regola vale per i controlli che la casa fa sul lavoro: quando guarda che cosa è cambiato, e quando rimette a posto
un file che le avevi detto di non toccare. Se git non le sa rispondere, la casa si ferma e te lo dice. Non tira a indovinare.

E vale in ogni altro momento: quando la casa rifà una cartella di lavoro, quando mette in archivio un lavoro vecchio, quando
ti mostra le differenze nell'ufficio. Prima di togliere una cartella controlla che sia tutto salvato, anche nei progetti
dentro le sottocartelle. Se non riesce a saperlo, la cartella resta dov'è.

## 2. Scrivere un ordine (--task)
Ogni `--task` apre una sessione nuova. Sintassi:
```bash
~/Ai-Software-House/.venv/bin/python ~/Ai-Software-House/start_house.py \
  --project-path ~/progetti/mio-progetto \
  --task "Aggiungi l'esportazione in CSV"
```
Alla fine stampa: cartella della sessione (`runs/<sessione>/worktree`), eventuale PR draft,
token gratuiti usati. Per riprendere una sessione interrotta:
```bash
... start_house.py --project-path ... --thread-id Pianificatore-20261021-1048
```
Per pulire i worktree delle sessioni concluse:
```bash
... start_house.py --clean
```

## 3. Modalità di esecuzione
- `--ricerca` &nbsp; Tratta il task come ricerca su YouTube (di solito la casa la capisce da sola).
- `--sviluppo` &nbsp; Forza modalità sviluppo anche se il task parla di video/canali.
- `--free` &nbsp; Usa **solo** modelli gratuiti per questa sessione (ignora Claude se acceso in config).
- `--claude opus|sonnet|haiku` &nbsp; Usa il tuo abbonamento Anthropic (vince su config); `--claude-ruoli`
  limita a certi agenti (default: tutti `*`).
- `--claude-login` &nbsp; Collega una volta Claude Code al tuo abbonamento (si apre il browser).
- `--thread-claude <nome>` &nbsp; Dice quale thread di Claude ha lanciato il lavoro: l'ufficio lo mostra.
- `--sfondo` &nbsp; Lavora in processo staccato che sopravvive alla chiusura del terminale; log in `runs/house-<ora>.log`.

## 4. Ufficio virtuale (porta 3002)
L'interfaccia web dell'ufficio virtuale (dashboard, log, stato agenti) è servita sulla **porta 3002**
del Mac. Apri `http://localhost:3002` nel browser per vedere l'avanzamento in tempo reale.

### Il pulsante «Ferma tutto»
In cima all'ufficio, anche dal telefono, c'è un pulsante rosso: **Ferma tutto**. È il freno a mano della casa.
- **Cosa succede quando lo premi**: ti chiede se sei sicuro. Poi i lavori della casa in corso si fermano in pochi secondi, la fila non fa partire niente e la casa non pubblica. Le sessioni di Claude già aperte non vengono chiuse. Il lavoro già fatto non si perde.
- **Si fermano anche i programmi che partono da soli**: le pulizie, i giri di prova, le prove di notte, le unioni e il programma che apre le sessioni di Claude. Chi sta già facendo un pezzo di lavoro lo finisce, ma non ne comincia un altro. Due controlli di sicurezza restano sempre accesi.
- **Vale per il computer dove lo premi**: se lo premi sul Mac, la macchina Oracle va avanti.
- **Come vedi che è ferma**: in cima resta una striscia rossa, «Casa ferma dalle …». Ti arriva anche un avviso.
- **Come la riaccendi**: premi **Riaccendi** nella striscia e conferma. Puoi farlo solo tu: Claude viene bloccato.
- **Se l'ufficio non risponde**, dal Terminale, nella cartella della casa: `.venv/bin/python -m tools.ferma_tutto ferma`. Per riaccendere: `.venv/bin/python -m tools.ferma_tutto riaccendi --conferma RIACCENDI`. Per sapere com'è: `.venv/bin/python -m tools.ferma_tutto stato`.
- **Se il foglio dell'interruttore si rovina**, la casa resta ferma: è la scelta più sicura.

## 5. Dove finiscono i risultati
Tutto atterra nella cartella **`runs/`** della house:
- `runs/<sessione>/worktree/` &nbsp; codice della sessione (git worktree isolato, branch `ai-house/<sessione>`).
- `runs/house-<ora>.log` &nbsp; log del processo in background (`--sfondo`).
- Eventuali build iOS o pagine web servite al simulatore arrivano qui dentro.

## 6. «Approvata» vs «Non approvata»
- **Approvata**: il QA_Agent ha letto diff, test e SonarCloud e non ha trovato problemi CRITICO/ALTO
  (MEDIO/BASSO finiscono solo nelle note della PR). La PR draft su GitHub viene promossa dal
  GitHub_Publisher.
- **Non approvata**: il lavoro si ferma senza il sì del QA. Succede dopo `max_cycles` giri a vuoto, quando lo stesso
  errore si ripete troppo, al tetto totale di giri, oppure se si supera `workflow.recursion_limit` (di base 60 passi).
  La sessione si chiude senza promuovere la PR; si può riprendere con `--thread-id`.

## 7. Rilascio su GitHub e squadra Product Manager
Nel `house-config.json` del progetto (o in `~/Ai-Software-House/house-config.json`):
- **GitHub** (solo nel foglio del progetto): attiva `workflow.apply_patches: true` + `github.enabled: true` → pubblica i commit,
  apre **draft PR**, aspetta SonarCloud sul codice nuovo.
- **Product Manager**: le skill si configurano nel foglio della casa: `skills.enabled: true`, `skills.dirs` (cartelle),
  `skills.k` (quante skill per agente), `skills.max_chars`. Il foglio del progetto può solo aggiungere cartelle sue. A parità di `name` vince
  sempre la skill della casa; quelle del progetto si aggiungono, e l'agente le riceve come testo da leggere. Il PM riceve anche lezioni brevi dagli errori passati (`memory.lessons`, attive di default, frasi di circa 200 caratteri).

**File da non toccare.** Se in un ordine scrivi «Non modificare altri file: solo tale file», la casa capisce che quel
file si può cambiare. Restano protetti solo i file elencati come divieto, prima di parole come «solo» o «tranne». Il divieto vale solo per la frase in cui è scritto.

**Documentazione mancante.** Se una PR della casa cambia il codice senza i documenti, l'unione resta bloccata e la casa
rimette in fila il lavoro con un passaggio di consegne: cosa manca e in quali file nuovi scriverlo.

**Design dei siti e delle pagine.** La casa non copia più lo stile di un marchio: anche se nel task c'è scritto «in stile» un nome noto, il design si decide dallo scopo del progetto (per chi è, cosa deve far fare, con che tono) usando le skill frontend. Se il progetto non ha un DESIGN.md lo scrive il Developer prima della pagina, con colori, font e spaziature adatti a quello scopo.

Se la promozione si ferma per «segnalazioni nuove su Sonar», il messaggio ora dice in quale file, a quale riga e con quale regola: si corregge quella e si rilancia.

Quando Sonar trova problemi nuovi su sviluppo, la casa ti avvisa su Mac e Telegram con file, riga e regola, e ferma le altre pubblicazioni finché non si correggono (passano le correzioni). L'avviso dice «main fermo per Sonar» e arriva una volta sola per blocco, anche quando il motivo sono righe senza prova o una copertura più bassa. Per i problemi nuovi trovati da Sonar, se dopo un'ora è ancora fermo arriva anche un promemoria, una volta sola, con scritto da quante ore. I rapporti stanno in al massimo 3 file (`runs/sonar-segnalazioni-*.txt`): il più vecchio viene sovrascritto.

**Questo computer è pronto?** Prima di accendere la casa su un Mac o su Oracle scrivi `python -m tools.pronto_per`.
Risponde «Questo computer è pronto», oppure elenca cosa manca, una riga per volta, con cosa fare. Le righe che
cominciano con «Avviso:» sono solo da sapere. Delle chiavi guarda se ci sono, senza mai mostrarle. Su Oracle le due
chiavi di Telegram devono stare nel file `~/.config/ai-software-house/ambiente.env`: altrove non valgono, perché la
casa accesa da sola legge solo quello.

**Il browser per guardare le pagine.** La casa apre le pagine in un browser vero: sul Mac il Chrome del Mac, sulla macchina Oracle un browser che si installa una volta. Se manca, quelle prove si saltano e `pronto_per` lo scrive. Fuori dal Mac il browser non va su internet, nemmeno per la via delle videochiamate, quindi le pagine che prendono foto o pezzi da internet lì vengono controllate solo in parte e non vengono mai corrette da sole.

**Come si vede sul telefono.** Sul Mac, se è scelto un iPhone finto, la casa guarda le pagine lì dentro. L'iPhone finto però
esiste solo sul Mac. Dove non c'è, per esempio su Oracle, la casa apre la pagina in un browser stretto come un telefono e fa la foto.
Non è uguale a un iPhone vero, e lì la casa guarda ma non tocca i pulsanti. Per questo nel rapporto trovi sempre scritto
«provato nel browser, non sull'iPhone finto». Se manca anche il browser, trovi scritto «NON PROVATO» e il perché.
Il browser usato è Chrome sul Mac. Su Linux è quello che somiglia a Safari, se c'è; altrimenti Chromium.
