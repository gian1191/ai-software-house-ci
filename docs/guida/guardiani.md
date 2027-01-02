# Le guardie della casa, una per una

Una guardia è un programma nella cartella `tools/hooks/`. Quasi tutte guardano quello che Claude sta per fare. Alcune
guardano quello che ha appena fatto, o partono a fine turno o quando scrivi.

Ci sono tre modi di intervenire:

- **ferma**: il comando o la modifica non parte;
- **chiede**: parte solo se dici sì;
- **avvisa**: non ferma niente, dà solo un avviso.

Poche guardie fanno anche un lavoro da sole: nella tabella è scritto.

**Che cosa non fanno.** Guardano solo Claude, e riconoscono solo i casi che conoscono. Nessuna vede tutto.

**Dove valgono.** Sul Mac e su Oracle. Nei thread del progetto che girano nel cloud queste guardie non partono: lì
valgono le regole scritte in `CLAUDE.md`.

## Proteggono il progetto e i tuoi dati

| Guardia | Cosa fa |
|---|---|
| `main_protetto` | Ferma i comandi che scrivono direttamente su `main` (la copia buona) e su `sviluppo`, gli invii forzati, e i comandi che cambiano chi può vedere il progetto o aggiungono chiavi ed email al tuo account. |
| `cartella_condivisa` | Ferma le modifiche nella cartella comune, tranne in `work/` e `runs/`. Se un file protetto è cambiato senza permesso, nel terminale lascia passare solo i comandi per guardare e rimettere a posto. |
| `revisione_protetta` | Ferma Claude se cambia i file delle revisioni firmate, il ricordo dei tuoi sì ai fogli dei progetti o la chiave del Revisore. La chiave non si può nemmeno leggere. |
| `revisione_land` | Ferma la pubblicazione (`land`) se manca la revisione firmata, o se non è valida per quel lavoro. |
| `land_verde_pubblico` | Ferma la pubblicazione se il comando non dice quali prove lanciare. Quando i controlli pubblici sono accesi, la ferma anche se manca il verde della copia pubblica. |
| `verde_repo_pubblico` | Ferma l'apertura di una richiesta di unione se nel testo manca la riga «Verde pubblico: True». Guarda solo che la riga ci sia, non se è vera. Non vale se i controlli pubblici sono spenti. |
| `comandi_distruttivi_hook` | Ferma `git reset --hard`. Chiede prima di `git clean` forzato e dei comandi che chiudono programmi (`kill`, `pkill`, `killall`). Gli altri comandi che cancellano non li guarda. |
| `protezioni_accese` | Ferma i modi conosciuti di spegnere o scavalcare una protezione, anche quando il comando è scritto in un modo strano. Per far uscire una prova dal recinto chiede il tuo sì. |
| `dati_privati` | Ferma Claude quando scrive in un file certi dati privati: la cartella vera di un utente, un'email, un indirizzo di rete. Non li riconosce tutti, e non guarda i file scritti da un comando del terminale. |
| `interruttore_casa` | Ferma Claude se prova a riaccendere la casa dopo «Ferma tutto»: quello lo fai solo tu. Spegnerla può. |
| `sonar_falsi_positivi` | Ferma i comandi che chiudono una segnalazione di Sonar senza correggere il codice. |
| `non_peggiorare` | Chiede il tuo sì quando un comando salta il controllo «non peggiorare». Se una promozione salta solo le prove, avvisa e basta. |
| `server_ufficio` | Chiede il tuo sì prima dei comandi che fermano o riavviano il servizio dell'ufficio. |
| `soldi` | Chiede conferma quando un comando usa l'opzione `--claude`, che fa lavorare la casa con il tuo abbonamento Claude. Quando Claude scrive un file con i suoi strumenti, ferma alcuni modi di accendere Claude a pagamento o di scrivere la chiave. Non li prende tutti, e non guarda i file scritti da un comando del terminale. |

## Tengono in ordine il lavoro

| Guardia | Cosa fa |
|---|---|
| `documentazione` | Se cambia il codice e manca una delle due guide, ferma la pubblicazione e i comandi che aprono una richiesta di unione. Al salvataggio (commit) avvisa soltanto. |
| `doc_nei_messaggi` | Ferma un messaggio nel thread che ti dà da incollare una pubblicazione, se al lavoro manca una guida. |
| `registro_novita` | Se cambia il codice e manca la riga nel registro delle novità, ferma la pubblicazione. Al salvataggio avvisa soltanto. |
| `rete_regressioni` | Controlla che una correzione abbia la sua prova e che non spariscano prove, o pezzi di codice ancora usati. Alla pubblicazione ferma, al salvataggio avvisa. |
| `test_mirati_hook` | Ferma i comandi più comuni che lanciano a mano tutte le prove: si lanciano solo quelle che servono. |
| `gia_fatto` | Ferma un controllo già riuscito sullo stesso identico codice. Conosce solo alcuni controlli, e nel dubbio lascia passare. |
| `tetto_pr_aperte` | Ferma una nuova richiesta di unione quando ce ne sono già troppe aperte (5, se non hai scelto un altro numero). Se GitHub non risponde, lascia passare. |
| `codice_a_mano` | Avvisa quando Claude scrive il codice a mano invece di farlo scrivere alla casa. Le prove non contano. |
| `usa_la_casa` | Ferma Claude quando con i suoi strumenti scrive codice, o cambia un file protetto, senza un permesso scritto. Chiede prima di lanciare altri agenti Claude. |
| `ordine_valido` | Ferma un ordine per la casa a cui manca un pezzo obbligatorio, per esempio la spiegazione semplice o la prova. |
| `nomi_ordine` | Ferma un ordine con spazi nei nomi dei file, o che nomina più di 5 file. |
| `testi_italiano` | Se un ordine appena scritto sembra in inglese, o non comincia con la spiegazione, lo dice. L'ordine resta scritto. |
| `copertura_nuovi` | Ferma `gh repo create`, il comando che crea un progetto su GitHub. Un progetto nuovo si crea con lo script della casa, che accende la regola «tutto il codice provato». |
| `rifacimenti_in_testa` | Se Claude tocca la fila dei lavori, rimette davanti quelli da rifare. Lo fa da sola e avvisa. |
| `script_pubblicazione` | Ferma Claude quando scrive uno script fuori dal progetto che pubblica senza le tre sicurezze: verde pubblico, prove scelte, notifica. |

## Badano al computer e ai consumi

| Guardia | Cosa fa |
|---|---|
| `performance` | Ferma i lavori pesanti che riconosce (tutte le prove, `whisper`, `ffmpeg`, la casa) se il computer è troppo occupato. Ferma anche un secondo lancio della casa. |
| `lavori_pesanti` | Chiede prima di un lavoro pesante lanciato fuori dalla coda: `whisper`, `ffmpeg` o `unittest discover` (tutte le prove). |
| `attese_ravvicinate` | Ferma le attese lunghe e i controlli ripetuti a meno di 20 minuti l'uno dall'altro, che consumano. Non riconosce ogni caso. |
| `sessione_troppo_lunga` | Avvisa quando una conversazione è lunga. Oltre il limite ferma i messaggi nuovi e le attese. |
| `casa_al_lavoro` | Avvisa a fine turno se la casa, lanciata da quella conversazione, lavora ancora. |
| `rete_mac_vm` | Ferma i comandi di `git` e `gh` verso GitHub dalla macchina virtuale di Claude sul Mac, dove non funzionano. |

## Aiutano a fine turno o quando scrivi

| Guardia | Cosa fa |
|---|---|
| `lavoro_non_salvato` | Ferma la chiusura del turno, una volta, se ci sono file non salvati (senza commit). |
| `pulizia_rami` | Avvisa quali rami sono già uniti a `main`. Oggi nell'elenco possono comparire anche `sviluppo` e `cervello`: quelli non si cancellano mai. |
| `pulizia_automatica` | Lavora da sola: chiude le richieste e cancella i rami il cui lavoro è già nel ramo base (oggi `sviluppo`), se l'ultimo salvataggio ha più di due ore. Toglie anche le loro cartelle di lavoro pulite. |
| `unioni_ferme` | Avvisa se le unioni in `main` si sono fermate, o se sul Mac manca il programma che le fa da solo. |
| `ci_rossa_notifica` | Quando scrivi «CI rossa», passa a Claude le ultime righe degli esiti salvati sul computer nelle ultime 24 ore. |

## Pezzi di aiuto

Stanno nella stessa cartella ma non sono guardie da sole: nessuno li accende dall'elenco di Claude.

| File | A cosa serve |
|---|---|
| `comune` | Le parti usate da quasi tutte le guardie. |
| `casa_controlli` | Sa lanciare alcune guardie a fine sessione della casa. Oggi lo usano solo le prove. |
| `lucchetto_fuori` | Guarda se la copia esterna del lucchetto dei rami è a posto. Se l'hai scelto tu, la casa lo usa anche per aggiornarla. |
| `copertura_totale`, `copertura_shell`, `copertura_mutazioni`, `copertura_notte` | La regola «tutto il codice provato» nei progetti nuovi. |

L'elenco delle guardie accese è in `.claude/settings.json`.
