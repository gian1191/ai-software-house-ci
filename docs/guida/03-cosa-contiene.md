# Guida: Cosa contiene il repository

Questa pagina elenca le cartelle di primo livello e i file principali. Per l'elenco di tutti i pezzi di `tools/`, uno per uno, c'è la pagina tecnica [08-elenco-moduli.md](../architettura/08-elenco-moduli.md): si scrive da sola partendo dal codice.

## Cartelle di primo livello

| Cartella | A cosa serve |
|---|---|
| `tools/` | I pezzi della casa: lavoro sui progetti (`workspace`, `qa_tools`), coda dei lavori pesanti (`load_guard`, che aspetta anche se il disco è quasi pieno), memoria, ricerca YouTube, ufficio virtuale (`visual_office.py`), revisione e unione in main (la promozione si ferma se i controlli di GitHub sono rossi; con controllo della codifica dei file; i numeri nei documenti si confrontano solo dove i documenti ci sono), controlli sulle regole (`tools/hooks/`). |
| `skills/` | Regole in Markdown che gli agenti ricevono quando servono (sicurezza web, frontend, testi in italiano…). |
| `templates/office/` | Pagina web dell'ufficio virtuale: HTML, stile e script. |
| `templates/progetto_nuovo/` | I moduli in bianco per un progetto nuovo. |
| `tests/` | Le prove automatiche della casa. |
| `runs/` | Archivio locale delle sessioni e dello stato della casa (log, eventi, revisioni, fila degli ordini). Non va in Git. |
| `work/` | Le cartelle di lavoro dei thread (una per tema). Non va in Git. |
| `docs/` | Questa documentazione, più analisi e proposte. |
| `databases/` | Il file per far partire Postgres, ChromaDB e FreeLLMAPI sul Mac (`docker-compose.yml`). I dati restano sul computer (`databases/data/`) e non vanno in Git. |
| `youtube_tool/` | Ricerca su YouTube e trascrizioni per le richieste di ricerca. |
| `scripts/` | Due programmi di servizio: importare un progetto (`import_project.sh`) e controllare il simulatore iPhone (`check_ios_simulator.py`). |
| `agenti/` | Le schede degli agenti di Claude che lavorano sulla casa: che cosa fa ognuno e con quale modello. |
| `mods/` | Le modifiche di Claude e le loro regole scritte per il cloud. |
| `riferimenti/` | Progetti di riferimento clonati sul Mac (non in Git). |

## File principali alla radice

| File | A cosa serve |
|---|---|
| `orchestrator.py` | Coordina la squadra di agenti (Product Manager, Context Builder, Developer, Controlli, Pentest, QA, Publisher, più Rilascio, Sonar e Ricercatore; Pentest, Rilascio e Sonar lavorano solo se accesi) e gestisce il flusso di un ordine dall'inizio alla fine. |
| `model_gateway.py` | Chiama i modelli: la catena gratuita passa dal router locale FreeLLMAPI. Claude si usa solo se acceso, e allora è il primo a essere provato per gli aiutanti scelti. |
| `start_house.py` | Punto di ingresso: controlla i servizi, carica la configurazione e lancia un ordine. |
| `scripts/import_project.sh` | Importa un progetto esistente (backup, git, segreti nel `.gitignore`, `house-config.json`) senza far partire i programmi che ha con sé. |
| `house-config.example.json` | Esempio di configurazione. |
| `.github/` | Il controllo automatico su GitHub: stile (ruff), tipi (mypy: controlla che ogni pezzo riceva il genere di cosa che si aspetta; gli errori devono essere 0, uno solo ferma il giro), test con misura della copertura e, se c'è il segreto `SONAR_TOKEN`, l'invio del rapporto a SonarCloud su main, su sviluppo (come richiesta verso main) e sulle PR (la casa poi mostra la percentuale di copertura e sa dire quali righe nuove non sono provate). |
| `CLAUDE.md`, `AGENTS.md` | Le regole per chi lavora sul repo in parallelo (un worktree per tema; le sessioni consegnano con una richiesta di unione, `land` è solo della casa). |

## I controlli sulle regole (`tools/hooks/`)

Sono piccoli guardiani che partono prima o dopo un'azione di Claude, a fine turno o quando scrivi. La configurazione è in `.claude/settings.json`; nei thread del progetto nel cloud non partono. Riconoscono solo i casi che conoscono. Fra le altre cose: fermano le modifiche alla cartella condivisa e le scritture dirette su `main` e `sviluppo`; chiedono conferma se un comando usa `--claude` o ferma il server dell'ufficio; fermano una volta la chiusura del turno se ci sono file non salvati e avvisano dei rami già uniti (uno di loro cancella da solo quelli già entrati nel ramo base); dicono quando un ordine non sembra in italiano; fermano chi scrive codice con gli strumenti di Claude senza permesso; fermano la pubblicazione se mancano le guide o la riga nel registro delle novità; fermano le attese troppo ravvicinate e, oltre il limite, le conversazioni troppo lunghe; fermano i lavori pesanti che riconoscono se il computer è troppo occupato, e un secondo lancio della casa. L'elenco di tutte, con cosa fa ognuna, è in [Le guardie della casa](guardiani.md). Il dettaglio tecnico è nella pagina 03.

## La coda e la stima dell'attesa

Quando il Mac è occupato, i lavori pesanti aspettano il loro turno: una ricerca alla volta, al massimo due sviluppi, una suite di test alla volta. La casa ricorda quanto sono durati i lavori precedenti e scrive «parte tra circa N min» invece di «è in coda» (appena ha visto almeno due lavori dello stesso tipo finire).

Prima di far partire un lavoro pesante, la fila chiede al Mac di tenerlo in secondo piano, così il computer resta veloce. In qualche posto chiuso, come la stanza in cui lavora Claude, il Mac non lo permette: la fila lo dice in una riga e il lavoro parte lo stesso.

## Revisione firmata e unione in main

Il Revisore raccoglie le prove, le fa leggere a Claude e salva la revisione, firmata e legata al cambiamento di quel momento (se il codice cambia dopo, va rifatta); si lancia con `python -m tools.revisore_cli <tema> --richiesta "..."`. `land` si ferma se la firma non c'è solo quando il file `runs/revisione-land.txt` dice «acceso»; altrimenti scrive un avviso e va avanti.

Il giro delle unioni (`tools/unioni_automatiche.sh`) lo lancia un servizio ogni 25 minuti, senza thread di Claude: non parte se la casa è ferma, se qualcuno sta già pubblicando, se la casa sta lavorando o se `gh` non è collegato. Usa anche attrezzi che stanno in `runs/cotti-ordini/` (non in Git); i rami `ai/<tema>` della casa passano dal Revisore e poi da `land`. Se un passo si ferma scrive il motivo in `runs/cotti-ordini/STOP-UNIONI.txt`: dopo un'ora lo script toglie da sé il blocco e riprova, al massimo tre volte in tutto (il conto sta in `stop-tentativi.txt` e lo script non lo azzera), poi resta fermo. Il server dell'ufficio sa dire lo stato (`/api/unioni`: libero, in attesa, sta unendo, fermo), ma nessuna pagina lo mostra. Un secondo servizio, sul Mac (`tools/unisci_pronte.py`), porta in `sviluppo` le richieste già pronte e già provate.

## L'ufficio virtuale: pagine e pulsanti

L'ufficio mostra la cronaca in parole semplici (con «Mostra originale»), la scheda «Claude al lavoro» con lo stato di pubblicazione, la fila degli ordini con il pulsante «Passa per primo», la campanella delle notifiche e il nome del thread di Claude che ha lanciato ogni lavoro. Girare il telefono o stringere la finestra non svuota la pagina: gli omini tornano alla scrivania ma cronaca, schede e compito restano. Le revisioni in attesa si leggono da `/api/revisioni`; il pulsante «Conferma revisione» è pronto (`tools/revisioni_rotte.py`) ma non è ancora collegato al server.

## Altri pezzi utili

- La casa riconosce i file nuovi che ha creato lei in una sessione e può riscriverli per intero senza girare a vuoto.
- Gli avvisi di lint e tipi già presenti prima del lavoro non bloccano se stanno solo in file non toccati; quelli nei file toccati la casa li fa correggere.

## L'inventario delle protezioni

Prima di spostare la casa su un altro computer si conta che cosa manca. Il comando è `python -m tools.conta_protezioni`.
Prova a fare le cose vietate, per finta, e guarda se qualcosa lo ferma. Per ogni protezione scrive «c'è», «manca» o «non provata», con il perché.
Non tocca il progetto vero. Se gli dai il registro di un giro di prove (`--giro < registro`), elenca anche le prove saltate.
Funziona anche nella stanza chiusa dove il Mac prova il codice: il progetto finto nasce anche lì. Se non riesce a nascere, il conto lo dice invece di far finta di niente.

## La documentazione si controlla da sola

Quando la casa unisce una richiesta (`tools/unione_pr.py`), un piccolo controllo guarda se ci sono pezzi di codice che nessun documento nomina e lo scrive in una nota (non ferma nulla). Una volta al giorno la casa guarda anche se le pagine nominano file che non esistono più, e in quel caso ti avvisa. Un solo comando, `python -m tools.doc_allineata --scrivi`, riscrive l'elenco di tutti i pezzi e il blocco dei moduli principali partendo dal codice, così quelle liste in `docs/architettura/08-elenco-moduli.md` e `03-moduli-tools.md` tornano uguali al codice.

## La coda «Pubblicazione in main» mostra solo ciò che è aperto

L'ufficio parte da solo all'accensione del Mac e prima non trovava il comando `gh`, quindi non sapeva quali PR erano chiuse e le elencava tutte. Ora all'avvio completa il suo percorso (`tools/percorso_gh.py`) e la coda mostra solo le PR ancora aperte su GitHub.

## Le PR aperte su GitHub si vedono in «Claude al lavoro»

Sotto la coda di pubblicazione c'è l'elenco «PR aperte su GitHub, verso sviluppo e verso main (di Claude e della casa)». Ogni riga dice il numero, il titolo e chi l'ha aperta: «casa» se il ramo inizia con `ai-house/`, altrimenti «Claude». Se la PR è in conflitto o ferma da giorni, lo scrive accanto.

## Pulizia dei file che non servivano

Sono stati tolti i file che nessuno usava: il vecchio servizio di unione, i doppioni di moduli già vivi, le skill archiviate e `fila_interrotto`, `fila_gruppi` e `pr_ferme` (già coperti da `fila_casa`, `sblocca_attese` e `pr_da_seguire`), insieme alle loro prove. Le analisi non stanno in main: sono nel ramo di sviluppo `sviluppo/analisi-2026-11-26`.

Sono stati tolti da main anche 21 moduli di `tools/` scritti ma mai collegati (idee non usate, pagine dell'ufficio senza aggancio, strumenti personali). Restano nel ramo di sviluppo `sviluppo/gruppo-b-2026-11-26`.

## Dallo sviluppo alla produzione

`tools/promuovi.py` porta in `main` solo i file che servono a chi clona il repo, scelti da `tools/produzione_manifesto.txt`. Senza `--pubblica` mostra soltanto cosa cambierebbe. Con `--pubblica` prova solo i test dei file cambiati tra main e sviluppo, mai tutta la suite sul Mac (quella la fa GitHub su sviluppo). Anche la pubblicazione con `session_sync.sh land` fa così. Per ogni file partono le prove che lo nominano, più i controlli rapidi; un file non Python senza prove viene solo segnalato; un file Python senza prove ferma tutto; oltre 60 prove ne parte una parte. A schermo si legge quali sono state scelte. Solo chiedendolo con `--suite-intera` si prova tutta la suite. CI e Sonar sulla PR restano come prima. Il ramo `sviluppo` tiene tutto il lavoro; `main` resta pulito.

Con `RAMO_BASE=sviluppo` lo strumento di pubblicazione (`tools/session_sync.sh`) crea i temi da `sviluppo`, fa i controlli e la pubblicazione su `sviluppo` e non tocca main. Senza la variabile vale il file `runs/ramo-base.txt`; se non c'è, main. È provato con un repository finto in `tests/test_session_sync_ramo_base.py`.

Il ramo dove si pubblica ora si legge da un solo posto (`tools/ramo_base.py`): le unioni automatiche delle PR e il revisore lo seguono, così al passaggio a `sviluppo` basta cambiare quella variabile o quel file.

Anche le pulizie dei rami, delle PR superate e delle sessioni controllano «già unito» sul ramo dove la casa pubblica, non più scritto a mano come main.

Prima di togliere una sessione vecchia, la casa ci guarda dentro. Due ordini che cominciano con la stessa frase non sono più presi per lo stesso ordine. Quando archivia una sessione, prima ne fa una copia su GitHub, con il nome `archivio/…`, salvando anche le modifiche non salvate. Se la copia non riesce, non toglie niente. Una sessione accesa resta sempre, anche se tace da un po'. Un ramo con lavoro nuovo resta, anche se la sua vecchia richiesta è chiusa.

I controlli di qualità sulle righe nuove e i promemoria automatici (documentazione, revisione prima della pubblicazione) guardano anch'essi il ramo dove si pubblica.

Per chi clona il progetto (main) restano il README e questa guida; la documentazione tecnica completa vive solo nel ramo di sviluppo.

Passaggio a sviluppo: un solo interruttore, il file `runs/ramo-base.txt`. Con `sviluppo` la casa pubblica lì e, al massimo una volta ogni 10 minuti, porta in main solo i file di produzione. Per tornare come prima basta cancellare quel file. Se main avesse lavoro che sviluppo non ha, la promozione si ferma da sola e lo dice.

Prima di portare qualcosa in main la casa prova i file che ci andrebbero (lettura del codice e le prove dei file cambiati, non tutta la suite). Se qualcosa non va, main resta com'è e lo dice. Con i controlli sulla copia pubblica, Sonar si legge lì prima di promuovere; senza, dopo la promozione la casa rilegge Sonar su main e, se è peggiorato, ferma le altre unioni.

Il controllo di GitHub (stile, tipi, prove) è scritto per partire su ogni richiesta e su ogni pubblicazione, sia in `main` sia in `sviluppo`. Il verde che conta per aprire una richiesta si legge sulla copia pubblica.

Se il file dell'interruttore non c'è, la pubblicazione va su main senza messaggi d'errore.

Pulizia interna degli ordini fermi riordinata, senza cambiare cosa fa.

Le prove della casa ora passano anche su GitHub: non dipendono più dall'interruttore e creano i repository finti con il ramo `main`.

Nell'ufficio virtuale, in «Claude al lavoro», ogni PR aperta dice anche verso quale ramo va («→ sviluppo» o «→ main»), così si vedono insieme le PR in sviluppo e quelle in main.

- I file che scrivi nell'ordine (per esempio `tools/load_guard.py`) la casa li legge sempre prima di lavorare, anche in un progetto con tanti file.

- Le PR che la casa apre hanno sempre le tre sezioni «Cosa cambia», «Perché», «Test» e un testo in italiano: se «Cosa cambia» non va bene la casa la riscrive una volta; se restano difetti, la PR non si apre.

- La fila non dà più per «provati» gli ordini che non sono mai partiti perché i servizi non erano pronti: tornano in coda da soli, uno alla volta.
- Nell'ufficio virtuale la pagina /git mostra le PR aperte e chiuse e l'esito dei controlli, e si aggiorna da sola.
- Le PR della casa con il nome dell'ordine nel titolo non vengono più rifiutate per un titolo un po' lungo: il tetto è più largo, ma c'è sempre.
- La pulizia della fila riconosce anche gli ordini che servivano a togliere codice, quando il codice non c'è più.
- La pulizia della fila toglie da sola, con copia in archivio, gli ordini vecchi che hanno già una versione nuova approvata.
- Una «versione nuova approvata» è quella con la lettera: per esempio, approvato il 22c, il 22 esce dalla fila.
- Dopo ogni promozione la casa porta main dentro sviluppo senza cambiare nessun file, così la richiesta di controllo sviluppo→main non risulta più «in conflitto».
- Il collegamento è attivo: a ogni promozione riuscita la cronaca dice se main è stato portato in sviluppo.
- Per una sessione interrotta a metà c'è un programma (`tools/esito_interrotta.py`) che dal registro ricava un esito chiaro e il numero della sessione da riprendere.
- Se un ordine si era fermato e lo finisci con «Rilancia», la fila se ne accorge e non lo rifà.
- Quando il modello che scrive il codice sbaglia il formato della risposta, il tentativo dopo lo fa un altro modello della catena.

Corretto il controllo automatico rosso del 2/12: un file nuovo nominava a mano la cartella degli ordini.
Corretta anche la segnalazione di sicurezza sullo stesso file: ora scrive solo negli ordini dentro la cartella della casa.

## Aggiornamento del 23/12: importare un progetto
Quando importi un progetto (`scripts/import_project.sh`):
- lo script riconosce i file delle chiavi dal nome (per esempio `.env`), li lascia fuori dal salvataggio e te lo dice (lavoro 982);
- se il progetto non è su un ramo, dà un solo comando per tenere il lavoro al sicuro (1043);
- nei casi strani si ferma con una frase in italiano che dice che cosa fare (1030);
- se si accorge che qualcosa è rimasto fuori, non scrive solo «Fatto»: ti dice che cosa (1079).
- se dentro il progetto c'è un altro progetto, in una sottocartella, non ci entra: salva solo a che punto è (1099).

Poi c'è il foglio del progetto (`house-config.json`). Può averlo scritto un altro, quindi le richieste delicate aspettano il tuo sì (1078).

Esempio: se importi un progetto con un file `.env` sul disco, lo script scrive «l'ho trovata sul disco: non la salvo».
