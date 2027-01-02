# Mac o Oracle: il confronto e il piano del cambio

> **La tua scelta (Titolare, 31 dicembre 2026):** «Oracle di solito, Mac come riserva».
>
> Vuol dire: si va avanti con le tappe. Questa pagina resta un piano, non il trasloco. Il cambio vero è un altro
> lavoro (ordine O08b): arriva solo dopo le tappe da 1 a 9, con voto di sicurezza almeno 9, e con un tuo sì apposta
> per le chiavi.

Scritta il 31 dicembre 2026 (ordine O08). Dove un fatto ha una data, vale per quel giorno: prima del cambio si ricontrolla.

## In una frase

La casa può lavorare su Oracle con la stessa sicurezza di oggi, ma solo se prima passano **undici tappe**, in fila.
Ogni tappa dice che cosa si sposta, come si prova e come si torna indietro. Se una tappa non passa, ci si ferma lì e la
casa resta sul Mac.

- **Com'è oggi.** La casa lavora sul Mac. Oracle è una copia che dorme, senza le chiavi della casa. Dalla fine di
  dicembre Oracle fa già le prove pesanti e i giri pubblici.
- **Il problema.** Tu non vuoi tenere il Mac acceso. Ma un trasloco di fretta rompe tutto, e la sicurezza non deve
  scendere: voto 9, chiunque scriva il codice.
- **La domanda.** Come si passa da Mac a Oracle senza perdere niente e senza aprire porte?
- **La risposta.** A tappe piccole. Ognuna si può disfare. L'ultima è un comando solo, che funziona anche al contrario.

## 1. Il confronto

| | Mac | Oracle |
| --- | --- | --- |
| Dove gira il codice degli aiutanti | Sul computer dove tieni le tue cose | In un capannone lontano, senza le tue cose |
| Potenza | Più forte, ma serve anche a te | 4 processori e 24 GB, sempre liberi per la casa |
| Costo | Zero (la corrente la paghi tu) | Zero, finché resta una macchina sola (vedi capitolo 6) |
| Sempre acceso | No: devi lasciarlo acceso tu | Sì |
| Se si spegne | La casa si ferma finché lo riaccendi | Riparte da sola; se Oracle la riprende, si torna sul Mac |
| Coda dei lavori pesanti | A posti per tipo (2 sviluppi, 1 ricerca, 1 suite, 1 lavoro pesante) | Gli stessi posti |
| Recinto per il codice degli aiutanti | C'è | C'è, provato lì |
| iPhone finto di Apple | C'è | Non esiste: lì il telefono si prova nel browser |
| Chi può toccarlo | Chi ha in mano il Mac | Solo dalla tua rete privata; nessuna porta aperta su internet |
| Le tue cose personali | Sono lì accanto | Non ci sono, e non ci devono mai arrivare |

**Il vantaggio grande:** gli operai lavorano in un capannone e non nel tuo salotto.
**I tre svantaggi:** la macchina è di Oracle e può riprendersela; l'iPhone finto lì non c'è; le chiavi della casa
devono stare anche lì, e vanno protette bene (capitolo 4).

## 2. Che cosa resta sul Mac, sempre

- **L'iPhone finto di Apple** e le sue prove. Lo hai deciso il 28 dicembre: restano sul Mac. La prova nel browser di
  Oracle non le sostituisce.
- **`tools/keep-awake`**, che tiene sveglio il Mac: serve solo lì.
- **Il Mac come riserva.** Deve poter riprendere il lavoro quando vuoi tu.

Vuol dire che il Mac non si spegne per sempre. **Quando si accende:** prima di ogni lavoro sull'ufficio che cambia
quello che si vede sul telefono, e almeno una volta al mese per provare che la riserva funziona.
**Chi se ne accorge se non è stato fatto:** un controllo della casa su Oracle. Se un lavoro tocca le pagine dell'ufficio e
manca la prova sull'iPhone finto di quella versione, il lavoro non va in `main` e ti arriva un avviso con scritto
«accendi il Mac». Il controllo si chiama `tools/manca_iphone.py` (tappa 9, ordine O49). Su un lavoro dell'ufficio puoi
leggere «iPhone finto: provato» oppure «iPhone finto: da provare sul Mac»:

- `python3 -m tools.manca_iphone stato` dice come siamo;
- `python3 -m tools.manca_iphone elenco` dice quali lavori aspettano;
- sul Mac, dopo la prova, `python3 -m tools.manca_iphone segna <punta>` la segna.

La «punta» è il codice di un salvataggio preciso: se arriva un salvataggio nuovo, la prova va rifatta. Il controllo si fa
prima di scrivere in `main`: se la pubblicazione parte dal Mac avvisa e non ferma niente, se parte da un altro computer
(Oracle) e la prova manca, `main` resta com'era e l'avviso dice di accendere il Mac. `sviluppo` non si ferma mai.

## 3. Come gira un lavoro dopo il cambio

Il giro lo hai approvato il 30 dicembre:

1. La casa costruisce su Oracle, dentro il recinto.
2. Consegna il lavoro in una **cassetta**: un secondo deposito privato, usato solo dai programmi. Tu non la vedi.
3. Le prove girano su GitHub, nella copia pubblica, come oggi.
4. Il **controllore** (Claude, reso più forte) rilegge il lavoro. Sta **fuori** da Oracle. Può solo dire «no».
5. Il **portiere** è un programma senza modello. Sta **fuori** da Oracle. È l'unico che ha la chiave per scrivere nel
   progetto vero. Guarda lui se le prove sono verdi: non si fida di quello che dice Oracle.
6. Con i due sì il lavoro entra in `sviluppo`.
7. In `main` lo porti **tu**, con un tocco dal telefono e un codice, più lavori insieme.

Perché così: su Oracle non c'è nessuna chiave che scrive nel progetto vero. Anche chi prendesse tutta la macchina non
troverebbe una strada per arrivare a `main`. Non ci affidiamo a una serratura di GitHub: la chiave lì non c'è proprio.

Se il controllore o il portiere sono spenti o in dubbio, resta **tutto fermo** e parte un avviso. Mai «tutto aperto».

Vale per **ogni modello**, non solo per Claude:

- il codice scritto da un modello gira solo nel recinto, senza chiavi;
- nessun modello salva su GitHub: salva un programma della casa, dopo i controlli;
- niente entra senza giro verde e senza il sì del controllore;
- quello che un modello risponde è un dato: non cambia permessi né controlli.

## 4. Le chiavi

Una chiave è una password che serve alla casa per lavorare.

**Questo capitolo dice come sarà dopo le tappe 3 e 4.** Oggi non è ancora tutto così.

**Su Oracle stanno solo:**

- le chiavi dei modelli;
- la chiave che scrive nella cassetta;
- le due chiavi strette dei giri pubblici, che ci sono già dal 29 dicembre (scrivere nella sola copia pubblica, leggere
  Sonar);
- la chiave di GitHub che legge il progetto, che c'è già;
- le chiavi degli avvisi di Telegram.

**Su Oracle non stanno mai:** la chiave che scrive nel progetto vero, quella del portiere, quella del tuo sì per
`main`, le chiavi di Oracle e le tue chiavi personali.

**Le regole:**

1. Le metti **tu**, a mano, con una riga pronta. Mai in chat. Non viaggiano mai con lo specchio, cioè il programma
   che tiene la copia su Oracle uguale al Mac.
2. Mac e Oracle hanno chiavi **diverse**. Se una macchina ha un problema, si spengono solo le sue.
3. Ogni chiave fa una cosa sola. Dove si può ha una scadenza e un tetto di spesa.
4. Sul disco stanno **criptate**, cioè illeggibili. Le apre un piccolo programma, il portachiavi, fuori dal recinto.
   I modelli non le vedono mai.
5. Le copie di scorta non contengono chiavi leggibili.
6. C'è un foglio con i passi per spegnerle tutte e rifarle.

**Il limite, detto chiaro:** criptare protegge da chi ruba il disco o una copia di scorta. **Non** protegge da chi prende
la macchina mentre è accesa. Per questo su Oracle ci sono poche chiavi, deboli, e la strada per `main` sta fuori.

**Una scelta dentro questa tappa** (la prova l'ordine O39 e poi te la chiede):

| Strada | Vantaggio | Svantaggio |
| --- | --- | --- |
| La parola che apre le chiavi la scrivi tu a ogni riavvio | Chi ruba il disco non apre niente | Dopo un riavvio la casa aspetta te |
| La parola sta sulla macchina | La casa riparte da sola | Chi ruba il disco intero trova anche la parola |

Consiglio: la prima. Oracle si riavvia di rado, e scrivere una parola dal telefono costa un minuto.

**Il portachiavi, com'è fatto** (ordine O39, 1 gennaio 2027). Il programma c'è ed è provato con chiavi finte. Su
Oracle non è ancora acceso: si accende con una riga lanciata da te.

- La casa non riceve le chiavi dei modelli e degli avvisi. Chiede un **biglietto** e con quello fa una domanda sola.
  Il biglietto vale una volta, per una cosa, per cinque minuti. Poi non funziona più.
- La casa lo usa già: dove c'è il portachiavi chiede un biglietto per **ogni** domanda ai modelli (ordine O51). Se il
  portachiavi è spento o chiuso, la domanda non parte e la casa ti dice il perché. Non usa mai la chiave fissa al suo posto.
- Su Oracle la chiave `FREELLMAPI_API_KEY` non va scritta nel file `.env`. Se c'è, la casa non parte e ti dice di toglierla.
- Prima di mandare la chiave, il portachiavi controlla che dall'altra parte ci sia il programma giusto. Se c'è qualcun
  altro, la chiave resta al sicuro e ti arriva un avviso.
- Sul Mac non cambia niente.
- Ci sono un elenco fisso di domande permesse e un tetto al giorno. Oltre il tetto si ferma e ti avvisa una volta.
- Per GitHub arriva un gettone che dura al massimo un'ora. Finito il lavoro si spegne subito. Chi fa i gettoni sta fuori
  da Oracle, ed è ancora da costruire.
- «Ferma tutto» chiude anche le chiavi. Per riaprirle serve di nuovo la tua parola.
- C'è una chiave finta che fa da esca: se qualcuno la usa o ne apre il file, ti arriva un avviso.

**I comandi, su Oracle** (davanti ci va `sudo python3 -I /opt/portachiavi/portachiavi.py`):

| Scrivi | Che cosa fa |
| --- | --- |
| `stato` | dice quali chiavi ci sono, solo i nomi, e quando scadono |
| `apri` | dopo un riavvio: chiede la tua parola e apre |
| `metti modelli --scade 2027-06-30` | mette o cambia una chiave; non si vede mentre la scrivi |
| `spegni` | le spegne tutte, in pochi secondi. Va bene anche dal telefono, con Termius |
| `riaccendi`, poi `apri` | le rimette in funzione |

**Se pensi che qualcuno le abbia prese:** 1. `spegni`. 2. Sul sito di ogni servizio cancella la chiave di Oracle: solo
così smette di valere anche per chi l'ha copiata. 3. Fai una chiave nuova. 4. `riaccendi`, `apri`, `metti`. 5. Guarda
`stato`. Il Mac ha chiavi sue e continua a lavorare.

**Che cosa NON è protetto:**

- chi comanda **tutta** la macchina mentre le chiavi sono aperte può leggerle;
- chi entra come la casa non legge le chiavi, ma può fare domande fino al tetto, finché non premi `spegni`;
- se la parola è facile, chi ruba il disco può indovinarla: servono cinque parole a caso;
- se perdi la parola, le chiavi si rimettono da capo. Tienine una copia in un posto tuo;
- dopo un riavvio, finché non scrivi la parola, il portachiavi non può mandarti avvisi: anche quella chiave è
  chiusa. Se intanto qualcuno tocca l'esca, te lo dice appena apri.

**La porta d'uscita** (ordine O52, 1 gennaio 2027). Da Oracle si parla solo con i siti che servono: GitHub, Claude, i
modelli, gli aggiornamenti. Verso gli altri la porta è chiusa. Così chi entra non manda il codice verso un sito suo. Il
programma c'è ed è provato con siti finti. Su Oracle non è ancora acceso: si accende con una riga lanciata da te.

Il 1/1/2027 è stata accesa per la prima volta e spenta dopo pochi minuti: Oracle non trovava più i siti per nome. Il
programma rispondeva, ma dall'indirizzo sbagliato, e Ubuntu buttava via la risposta. Ora è riparato e va riaccesa.

1. **Prima solo avviso.** Per qualche giorno non ferma niente. Ti dice quali siti fuori elenco vengono chiamati.
2. **Poi si chiude, per prova.** Se entro cinque minuti nessuno conferma, torna da sola come prima. Così non resti fuori.
3. **Poi confermi** da un collegamento nuovo. Da quel momento resta chiusa, anche dopo un riavvio.

Entrare non cambia mai: la porta riguarda solo chi esce. I comandi vogliono davanti
`sudo python3 -I /opt/siti-permessi/siti_permessi.py`:

| Scrivi | Che cosa fa |
| --- | --- |
| `stato` | dice se è chiusa e quali siti fuori elenco sono stati chiamati nell'ultimo giorno |
| `chiudi`, poi `conferma` | chiude la porta; la conferma vale solo da un collegamento nuovo |
| `metti nome.del.sito perché serve` | aggiunge un sito. Il perché è obbligatorio |
| `togli nome.del.sito` | lo toglie |
| `avviso` | riapre, ma continua a segnare |

Per ogni sito fermato arriva **un avviso solo** al giorno, e mai più di un messaggio all'ora. Gli avvisi passano dal
portachiavi: se le chiavi sono chiuse, aspettano. Se l'elenco manca o è rovinato, non esce più niente, ma tu entri.

**Che cosa la porta NON ferma:**

- chi comanda **tutta** la macchina: può togliere le regole;
- chi usa un sito dell'elenco con un conto **suo**. GitHub e Telegram accettano file da chiunque: la porta vede il nome
  del sito, non quale conto si usa;
- Claude, lì, non può più leggere una pagina qualunque di internet. È voluto: se un sito serve, si aggiunge.

**Chiavi con scadenza o tetto: che cosa offrono i servizi** (pagine ufficiali lette il 1 gennaio 2027):

| Servizio | Scadenza | Tetto o limite sulla chiave |
| --- | --- | --- |
| [GitHub](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app) (gettoni di un aiutante) | sì, un'ora | solo i progetti e i permessi scelti; si spegne con un comando |
| [OpenRouter](https://openrouter.ai/docs/api/api-reference/api-keys/create-keys) | sì | sì, tetto di spesa al giorno, settimana o mese |
| [Cloudflare](https://developers.cloudflare.com/fundamentals/api/how-to/restrict-tokens/) | sì | si può usare solo dall'indirizzo di Oracle |
| [Google Gemini](https://ai.google.dev/gemini-api/docs/api-key) | la pagina non ne parla | si può usare solo dall'indirizzo di Oracle |
| [Groq](https://console.groq.com/docs/spend-limits) | la pagina non ne parla | tetto solo per i conti a pagamento, non per chiave |
| NVIDIA, Cohere | non ancora verificato | non ancora verificato |

Dove la scadenza non c'è, la metti tu con `--scade`: da quel giorno il portachiavi non usa più la chiave.

**I segreti verso i modelli.** Dopo la tappa 3, prima che un testo parta verso un modello, la casa toglierà sempre i
segreti. Ci sarà una prova che diventa rossa se qualcuno toglie questo passaggio.

**Il codice di un cliente.** Va solo ai modelli **ammessi**. La casa sceglie da sola, come sempre, ma pesca solo fra
quelli. Regola scelta da te il 31 dicembre: è ammesso solo un servizio che nelle sue condizioni ufficiali, lette e
segnate con la data, promette di non usare i testi per addestrare e di non farli leggere ad altri. Un servizio nuovo o
non controllato non è ammesso. Se nessun modello ammesso è libero, il lavoro aspetta. Anche Claude deve essere
nell'elenco. Dall'1 gennaio 2027 la regola è nel programma: ogni progetto vale «di un cliente», finché non dici tu che è tuo.

## 5. L'ufficio

Uguale a oggi. Su Oracle l'ufficio si apre con `tailscale serve`: lo stesso tunnel privato, lo vedi solo tu dai tuoi
dispositivi. Nella rete di Oracle la porta 3002 resta **chiusa**, come tutte le altre. Si prova così: da un telefono
fuori dalla tua rete privata l'ufficio **non** deve aprirsi.

## 6. I limiti del gratuito e le copie di scorta

- **La macchina.** Resta a 4 processori e 24 GB, come hai deciso il 27 dicembre. Sul tuo conto è gratis **una**
  macchina così. Tutto il resto si paga: seconda macchina, dischi oltre 200 GB, più di 5 copie. Nessuno crea niente
  sul tuo conto senza il tuo sì. Il tuo allarme dei costi resta acceso (tetto 1 €, avviso a 0,10 €).
- **Un dubbio aperto, detto com'è.** Il 29 dicembre due pagine ufficiali di Oracle dicevano numeri diversi sul gratuito.
  La prova vera è il tuo allarme: se un giorno suona, ci si ferma e si guarda. Il 31 dicembre non ho potuto rileggere
  quelle pagine da qui.
- **Oracle può riprendersi una macchina gratuita quasi ferma per 7 giorni.** Con i giri e le prove la nostra lavora
  ogni giorno. Se la riprendesse lo stesso: si torna sul Mac in dieci minuti (tappa 10) e si usa l'ultima copia.
- **Quanti lavori insieme.** La coda dei lavori pesanti ha gli stessi posti del Mac, per tipo. Il limite di 3 insieme
  riguarda i giri pubblici, contando anche quelli del Mac. Nella prova
  generale si parte con **una** sessione della casa alla volta, e si alza solo dopo aver misurato.

**Le copie di scorta. Scelta tua del 31 dicembre («sì va bene»):**

| Che cosa | Dove va | Chi la lancia |
| --- | --- | --- |
| Il codice | GitHub | C'è già, a ogni salvataggio |
| La macchina intera | Dentro Oracle, una a settimana, al massimo 4 tenute | Il Mac, con un orario che accendi tu una volta |
| I dati della casa (`runs/` e simili) | Sul Mac | Il Mac, ogni volta che si accende: lo specchio gira al contrario |

Così su Oracle non serve nessuna chiave di Oracle, e nessuna chiave verso il Mac: è sempre il Mac che apre la strada.
Il punto debole: se il Mac resta spento un mese, la copia dei dati fuori da Oracle ha un mese. Per questo il Mac si
accende almeno una volta al mese, e se la copia è più vecchia di due settimane arriva un avviso.

**Perché le lancia il Mac e non Oracle da sola.** Il 1° gennaio hai detto: «deve essere sempre gratuito». La pagina
ufficiale di Oracle sul gratuito (aggiornata il 12 giugno 2026, riletta il 1° gennaio 2027) dice: cinque copie in tutto,
anche per i conti a pagamento. Non scrive se valga anche per le copie con l'orario di Oracle. Nel dubbio vale «no»:
quell'orario non si usa. Il Mac ne fa una a settimana e ne tiene quattro. La quinta gratuita resta libera.

**Come si accende.** Sul Mac, una volta sola. La riga da incollare la dice `python -m tools.oracle_posto --help`. Parte ogni
giorno alle 12:30, se il Mac è acceso, ma la copia la fa una volta a settimana. Nel sito di Oracle le vedi in **Boot Volume
Backups**, con la data nel nome. Non accendere «Backup policy» sul disco: è l'orario di Oracle.

**Quando ti avvisa.** Se l'ultima copia buona ha più di 14 giorni, o se non riesce a guardare o a copiare. In quel caso dice
«non so», mai che va tutto bene. Lo stesso avviso torna dopo 7 giorni, se il problema c'è ancora. Con il Mac spento non
parte nessuna copia e nessun avviso.

**Come si rimette in piedi una copia, se la VPS si rompe.** Da una copia nasce un disco nuovo, grande almeno come il vecchio.
Il disco della VPS è da 200 GB: sono già tutti quelli gratuiti. Due dischi insieme si pagano. Quindi, per non spendere:

1. Guarda in **Boot Volume Backups** che ci sia una copia buona (**Available**). Le copie non si toccano.
2. Togli la macchina rotta e il suo disco. **Da qui non si torna indietro**: va bene solo se è rotta davvero.
3. Dalla copia scegli **Restore Boot Volume**, senza cambiare la grandezza e senza scegliere una «Backup policy».
4. Dal disco nuovo crea la macchina, con la stessa forma e lo stesso nome `casa-oracle`. Se Oracle dice «posti esauriti»,
   si riprova più tardi: intanto la casa lavora sul Mac.

Provarlo prima, con la VPS sana, vorrebbe dire avere due dischi: si paga. Quindi **non è stato provato**. Lo sappiamo solo
dalle pagine di Oracle.

**Le chiavi.** La copia è una foto del disco: quello che sul disco si legge, si legge anche lì. Oracle cripta le copie, ma
chi entra nel tuo conto le può aprire. Per questo le chiavi vere arrivano su Oracle solo dentro il portachiavi (tappa 4).

## 7. Le protezioni: sul Mac, su Oracle, e come si sono provate lì

Regola tua del 30 dicembre: **nel dubbio vale «no»**. Il cambio non parte se una protezione che c'è sul Mac manca su
Oracle. L'unica differenza ammessa è l'iPhone finto.

Questa tabella oggi è un punto di partenza. La riempie la tappa 1, con una prova vera per ogni riga.

| Protezione | Sul Mac | Su Oracle | Come si è provata lì |
| --- | --- | --- | --- |
| Recinto per il codice degli aiutanti | sì | sì | Prove del recinto e prove di regola sulla macchina vera (27/12 e dopo) |
| Guardiani dei comandi di Claude (40) | sì | da provare | Il 27/12 tutte le prove sono girate lì; manca la prova di ogni «no» dal vero |
| Coda dei lavori pesanti | sì | da provare | Legge la memoria anche su Linux; manca la prova sotto carico |
| Utente senza poteri, cartella vuota | non serve allo stesso modo | sì | Visto il 27/12: niente `sudo`, niente file personali |
| Si esce solo verso i siti di un elenco | no | da accendere | Provata con una rete finta il 1/1/2027; su Oracle si accende con una riga tua |
| Nessuna porta aperta su internet | sì | sì | Visto il 27/12; da riprovare da fuori alla tappa 1 |
| Lo specchio si ferma se vede una chiave | sì | sì | Acceso dal 27/12, con i suoi avvisi |
| Cerca chiavi e dati privati prima di pubblicare | sì | sì | È lo stesso programma; i giri pubblici partono già da lì |
| Giro verde e «pronta» prima di unire | sì | sì | Giri e prove di unione girano già lì da soli |
| Pulsante «Ferma tutto» | in arrivo | no | Si prova alla tappa 2, dal telefono |
| Avvisi su Telegram | sì | no | Oggi li manda il Mac; le chiavi arrivano il giorno del cambio |
| Revisore con la firma | non ancora acceso | no | Non è una differenza: non è acceso da nessuna parte. Dopo il cambio fa il suo lavoro il controllore fuori da Oracle |
| Allarme se un ramo cambia in modo strano | sì | da provare | Tappa 1 |
| Segreti tolti prima di parlare a un modello | da provare | da provare | Tappa 3 |
| Codice dei clienti solo ai modelli ammessi | no | no | Tappa 3 |
| Chiavi criptate sul disco | no | no | Tappa 4. Sul Mac oggi le protegge il disco del Mac |
| Nessuna strada verso `main` da quella macchina | no: il Mac ha la chiave | no | Tappe 5 e 8: si tenta e non deve riuscire |
| Prove con l'iPhone finto | sì | **non esiste** | Differenza ammessa: nel browser, e non vale come iPhone |

**Le prove saltate.** Il 27 dicembre su Oracle erano 129 su 8.894: 72 per il recinto, 34 per il browser, 23 per altri
motivi. Da allora recinto e browser sono arrivati. La tappa 1 le riconta. Il Mac non si spegne finché ne resta una
senza un motivo scritto e accettato da te.

## 8. Le tappe

Per ogni tappa: **che cosa si sposta**, **come si prova**, **come si torna indietro**, e il **primo ordine piccolo**.
Fino alla tappa 9 la casa vera resta sul Mac: tornare indietro vuol dire solo spegnere il pezzo nuovo.

### Tappa 0. Quello che c'è già
Fatto: la macchina, l'utente a parte, il recinto, il browser, lo specchio senza chiavi, le prove pesanti, i giri
pubblici, la prova di unione, il comando «questo computer è pronto?». Non si rifà.

### Tappa 1. Contare: prove saltate e protezioni
- **Si sposta:** niente.
- **Si prova:** su Oracle si lanciano tutte le prove, con il tuo sì. Si scrive l'elenco delle saltate, ognuna con il
  suo motivo. Per ogni riga della tabella del capitolo 7 si tenta la cosa vietata e si vede che non riesce.
- **Indietro:** non serve, è solo una lettura.
- **Primo ordine:** uno script che riempie la tabella e l'elenco delle saltate, uguale su Mac e Oracle.

### Tappa 2. Il pulsante «Ferma tutto» (ordine O15)
- **Si sposta:** niente.
- **Si prova:** dal telefono premi «Ferma» e poi «Riaccendi». La casa si ferma e riparte. Deve fermare anche le
  sessioni aperte dallo script e i programmi che oggi non lo leggono.
- **Indietro:** il pulsante si toglie da solo togliendo un file; fermo vuol dire fermo, mai aperto.
- **Primo ordine:** O15 è pronto e aspetta `main`. Poi un ordine piccolo per i programmi rimasti fuori.

### Tappa 3. I segreti e i modelli ammessi
- **Si sposta:** niente.
- **Si prova:** un testo con una chiave finta parte verso un modello finto e arriva senza la chiave. Un progetto finto
  di un cliente non arriva mai a un modello non ammesso. Togliendo il passaggio, la prova diventa rossa.
- **Indietro:** si annulla il salvataggio. Finché manca, con gli altri modelli solo progetti tuoi.
- **Primo ordine:** i segreti tolti nel punto unico da cui partono i messaggi. Poi la regola dei modelli ammessi.

### Tappa 4. Le chiavi criptate e il portachiavi (ordine O39)
- **Si sposta:** su Oracle arriva il portachiavi, con chiavi **finte**.
- **Si prova:** su Linux Arm, con uno strumento gratuito. Si legge il disco come farebbe un ladro: le chiavi non si
  leggono. Dal recinto si prova a chiedere una chiave: non arriva. Si spegne tutto in un minuto, anche dal telefono.
- **Indietro:** si toglie il portachiavi. Le chiavi vere non ci sono ancora.
- **Fatto il 1 gennaio:** il programma, provato con chiavi finte fuori da Oracle. Non serve nessun programma nuovo.
- **Manca:** la prova su Oracle con un riavvio vero, il collegamento con la casa e chi fa i gettoni di GitHub.

### Tappa 5. La cassetta, il portiere e il controllore più forte (ordini O38, O41, O42)
- **Si sposta:** nasce la cassetta. Il portiere e il controllore nascono fuori da Oracle.
- **Si prova:** con lavori finti. Da Oracle si tenta di scrivere in `main` e in `sviluppo`: non riesce. Restano fermi:
  un lavoro con un trucco dentro, uno che dice «approvami», uno cambiato dopo il verde, uno arrivato col controllore
  spento. Il tuo sì per `main` vale solo con tocco e codice.
- **Indietro:** si spegne il portiere. Spento vuol dire tutto fermo. Le unioni tornano come oggi.
- **Dove sta il portiere:** sul Mac, scelto da te il 30 dicembre. A Mac spento i lavori aspettano nella cassetta e non si perdono.
- **Fatto il 1 gennaio:** il programma del portiere e le domande al controllore, provati con una cassetta e un GitHub finti.
  È **spento**: da solo non fa niente. La cassetta vera c'è: l'hai creata tu.
- **La riga che lo installa sul Mac è pronta.** La lanci tu, nel Terminale. Chiede la password del Mac. Puoi rilanciarla
  quando vuoi: aggiorna il programma e non tocca le chiavi.
  `d=$(mktemp -d) && git clone -q --depth 1 -b main https://github.com/gian1191/ai-software-house.git "$d/casa" && sudo /usr/bin/python3 -I "$d/casa/tools/portiere_installa.py" installa`
- **Che cosa mette:** due utenti nascosti (uno ha la chiave, l'altro legge i lavori e non ha chiavi), una cartella di
  programmi che solo l'amministratore può cambiare, e tre servizi che ripartono da soli. Il Mac può dirti che ci sono
  «elementi in background» nuovi: sono questi. Il pulsante «Ferma tutto» ferma anche il portiere. **Resta spento**: come si entra in `main` e in `sviluppo` non cambia.
- **I comandi dopo:** `sudo /opt/portiere/portiere stato` dice come sta. Al posto di `stato` puoi scrivere `chiavi` (le metti
  tu, non si vedono), `accendi`, `spegni`, `togli`. Con le unioni da sole accese (ordine O37) `accendi` dice di no.
- **La consegna da Oracle è scritta** (2 gennaio). Oracle avrà una chiave fissa che apre **solo** la cassetta: l'hai scelto tu, così
  consegna anche a Mac spento. Chi prendesse Oracle arriverebbe alla cassetta, non al progetto. La chiave la crei tu, mai in chat.
- **L'allarme dei rami** sa riconoscere i lavori portati dal portiere. Guarda chi li ha spinti, scritto da GitHub: un titolo
  copiato non basta.
- **Manca:** le chiavi, le prove da Oracle e il voto del controllo di sicurezza. Solo dopo lo accendi tu.
- **Il tuo sì, come funzionerà:** un bot fatto solo per questo ti scrive che cosa entra. Guardi il **numero corto**: deve
  essere uguale a quello scritto su GitHub. Tocchi il tasto e scrivi il codice a 6 cifre della tua app, entro 5 minuti.
  Il sì vale solo per quella versione. Se non rispondi non entra niente in `main`, e il resto va avanti. Dopo 5 codici
  sbagliati il bot si ferma per un giorno.
- **Se il numero è diverso, non toccare e non scrivere il codice:** vuol dire che il messaggio può essere finto.
- **L'app dei codici** deve capire il calcolo «SHA-256». La tua lo capisce: provato con te il 1 gennaio. Altre app possono dare
  codici sbagliati. Se un giorno la cambi, lo scopri subito: l'app nuova vale solo dopo un primo codice giusto.
- **Il tuo sì, a che punto è:** il 1 gennaio è pronto il programma, provato con Telegram e GitHub finti. Non è ancora acceso.
  C'è anche la riga che lo accende, con il QR e i codici di riserva. C'è anche il cambio dell'app. Mancano la prova vera con te e il
  collegamento con il portiere: finché non c'è, in `main` si entra come oggi.
- **Accendere il bot dei sì** (una volta sola, solo quando questa pagina è in `main`). Le chiavi si incollano nel Terminale, mai in chat:
  1. **Il bot nuovo.** In Telegram apri `@BotFather`, scrivi `/newbot`, scegli un nome. Ti dà la chiave del bot.
  2. **La chiave di GitHub, che può solo leggere.** Apri [questa pagina](https://github.com/settings/personal-access-tokens/new?name=si-per-main&expires_in=366&contents=read).
     Alla voce «Repository access» scegli «Only select repositories» e poi solo `ai-software-house`. Dura un anno.
  3. **La chiave di Cloudflare.** Apri [questa pagina](https://dash.cloudflare.com/profile/api-tokens?permissionGroupKeys=%5B%7B%22key%22%3A%22workers_scripts%22%2C%22type%22%3A%22edit%22%7D%2C%7B%22key%22%3A%22account_settings%22%2C%22type%22%3A%22read%22%7D%5D&accountId=*&zoneId=all&name=si-per-main),
     guarda che ci siano solo «Workers Scripts: Edit» e «Account Settings: Read», e creala. Alla fine la togli: serve solo per accendere.
  4. **La riga nel Terminale del Mac:**
     `d=$(mktemp -d) && git clone -q --depth 1 -b main https://github.com/gian1191/ai-software-house.git "$d/casa" && ~/Ai-Software-House/.venv/bin/python -I "$d/casa/tools/portiere_si_installa.py"`
  5. La riga ti guida: scrivi un numero al bot, inquadri il QR, salvi i codici di riserva (una copia su carta), e fai la prova con un
     codice sbagliato e uno giusto. In `main` non entra niente.
- **Cambiare l'app dei codici, o il telefono:** si fa davanti al Mac che ha acceso il bot.
  1. Nel bot dei sì tocca «Cambia app dei codici». Se il tasto non si vede, scrivi quelle parole.
  2. Scrivi il codice a 6 cifre dell'app di adesso. Se non ce l'hai più, scrivi un codice di riserva (comincia con R): vale una volta sola.
  3. Il bot ti manda una riga. Incollala nel Terminale del Mac entro 5 minuti. Deve essere identica a questa, se no non incollarla:
     `~/Ai-Software-House/.venv/bin/python -I ~/Ai-Software-House/tools/portiere_si_installa.py cambia`
  4. Si apre la pagina con il QR: inquadralo con l'app nuova e scrivi al bot il suo codice. Da quel momento la vecchia non vale più.
     Salva i codici di riserva nuovi e butta quelli di prima. Se ti fermi a metà, vale ancora l'app vecchia.
- **Il telefono:** chiudi l'app dei codici con il volto o il dito, perché Telegram e i codici stanno sullo stesso telefono.
- **Se perdi il telefono, o pensi che qualcuno abbia il bot:** apri Telegram sul computer con il tuo account, cerca `@BotFather`, scrivi `/revoke` e scegli il bot:
  la sua chiave vecchia non vale più. Poi rilancia la riga che accende il bot (il punto 4 di «Accendere il bot dei sì»): rifà tutto, e l'app e i codici di prima non valgono più.
- **Su Oracle** il programma che accende funziona uguale, ma non va usato lì: le chiavi dei sì devono stare lontane da Oracle.
- **Il sì obbligatorio** (ordine O53) è pronto a metà ed è **spento**. Quando sarà acceso, il Mac e Oracle useranno una versione nuova di
  `main` solo se c'è il tuo sì. Se manca, tengono quella di prima e ti arriva un avviso. Da te adesso non serve niente: non accenderlo,
  manca ancora il pezzo che ti chiede il sì.
- **Il diario dei sì:** il portiere scrive che cosa è entrato e chi ha detto sì. Ogni riga è legata a quella prima, come gli anelli di
  una catena. Se qualcuno cambia o toglie una riga si vede, e il comando dice quale. Se il diario è rotto non entra più niente.
- **Il rimedio da solo:** se in `main` c'è una versione senza il tuo sì, un programma rimette l'ultima che hai approvato e ti avvisa.
  Lo fa **una volta sola**. Se succede ancora non rimette niente: ti avvisa e spegne tutto. I lavori restano salvati.
  Solo tu puoi azzerare il conto e riaccendere. Se non è sicuro, non tocca niente e ti chiede.
- **Il diario e il rimedio, a che punto sono:** il 1 gennaio i programmi sono pronti e provati con un progetto finto. Sono **spenti**.
  Prima si accendono solo gli avvisi. Il rimedio vero lo accendi tu, dopo una prova fatta insieme.
- **Che cosa non promette:** il portiere ha la chiave più forte, quindi va protetto più di tutto. Il tuo sì dice che sei tu,
  non che il codice è buono. Il controllore è un modello e può sbagliare: per questo può solo dire «no», e gli altri
  controlli restano.

### Tappa 6. Il testimone (ordine O08b, prima parte)
- **Si sposta:** niente ancora. Nasce il comando che passa il lavoro, e si prova con una casa finta.
- **Si prova:** lavora solo chi ha il testimone. Il comando ferma di qua, porta le ultime cose, controlla che siano
  arrivate tutte, e solo allora accende di là. Se un passo non riesce, il testimone resta dov'era. Si prova anche al
  contrario, e si prova a togliere la rete a metà.
- **Indietro:** lo stesso comando, al contrario.
- **Primo ordine:** il comando che dice soltanto chi ha il testimone. Poi lo specchio nei due versi, aperto sempre
  dal Mac. Poi le prove che il Mac lancia da solo a ogni accensione, prima di poter prendere il testimone.

### Tappa 7. Le copie di scorta
- **Si sposta:** niente: le copie della VPS le lancia il Mac. Si aggiunge la copia dei dati verso il Mac.
- **Si prova:** le copie ci sono, con la data, e non sono mai più di quattro. Dentro la copia non ci sono chiavi leggibili.
- **Indietro:** si toglie la riga dal Mac. Le copie vecchie restano.
- **Primo ordine:** le copie a orario dal Mac (ordine O50, capitolo 6). Poi lo specchio al contrario, aperto dal Mac.

### Tappa 8. Il finto ladro e il voto (ordine O43)
- **Si sposta:** niente.
- **Si prova:** facciamo finta che un ladro sia già dentro Oracle. Prova tutte le strade: scrivere in `main`, rubare
  le chiavi, far passare un lavoro cattivo, fingersi te. Poi un controllore di sicurezza dà un voto alla casa su
  Oracle.
- **Regola:** una strada aperta, o un voto **sotto 9**: il cambio non parte.
- **Indietro:** non serve, la casa vera è ancora sul Mac.

### Tappa 9. La prova generale, in doppio
- **Si sposta:** su Oracle arrivano chiavi **vere ma solo di prova**, messe da te. La casa lì lavora per una settimana
  su **ordini finti**, mentre il Mac continua il lavoro vero.
- **Si prova:** `python -m tools.pronto_per` verde su Oracle. Sette giorni senza un blocco non spiegato. Si misura
  quanti lavori insieme regge.
- **Attenzione:** nel periodo in doppio su Oracle **non** si accendono la pulizia e le unioni automatiche. La pulizia
  cancella rami e chiude richieste, e guarda solo le sessioni del suo computer. Le unioni le fa un posto solo: il Mac.
  n8n non gira mai in due posti. Il comando su Oracle accende solo i servizi che scrivi per nome
  (`tools/servizi_installa.sh installa ufficio`), e rifiuta pulizia e unioni finché la casa lavora sul Mac.
- **Nasce qui** anche il controllo che ferma un lavoro dell'ufficio senza la prova sull'iPhone finto (capitolo 2).
- **Indietro:** si spengono i servizi su Oracle e tu spegni le chiavi di prova.
- **Primo ordine:** poter scegliere quali servizi accendere (fatto, ordine O48). Poi il controllo dell'iPhone finto.

### Tappa 10. Il giorno del cambio (ordine O08b, seconda parte)
Lo decidi tu, con un sì apposta per le chiavi. In fila:

1. Si aspetta che la casa sul Mac abbia finito il lavoro che ha in mano. Niente a metà.
2. Tu metti le chiavi su Oracle, con le righe pronte. Password e chiave di n8n comprese.
3. Un comando solo passa il testimone: spegne la casa sul Mac, fa l'ultimo allineamento, controlla, accende Oracle.
4. Su Oracle si accendono i servizi, scritti per nome (`ufficio pulizia unioni`), pulizia compresa: adesso sì, perché il Mac è spento.
5. Un ordine vero, piccolo, fa tutto il giro del capitolo 3 fino al tuo tocco.
6. Arriva un avviso di prova su Telegram da Oracle. L'ufficio si apre dal tuo telefono.

**Come si torna indietro in dieci minuti:** lo stesso comando, al contrario. Ferma Oracle, porta le ultime cose sul
Mac, il Mac fa le sue prove e dice «pronto», poi prende il testimone. Le chiavi del Mac sono ancora le sue: non serve
rimetterle. Se Oracle non risponde più: il Mac parte dall'ultima copia arrivata e dice da quando è. Le chiavi di Oracle
le spegni tu dal telefono, con il foglio del capitolo 4.

### Tappa 11. Dopo il cambio
- Il Mac resta spento, ma è la riserva: si accende almeno una volta al mese e prima dei lavori che cambiano il telefono.
- Il controllo dell'iPhone finto (capitolo 2) è già acceso dalla tappa 9: da qui lavora per davvero.
- Lo script che apre le sessioni si accende anche su Oracle.
- Si propone a te quanti lavori insieme, con i numeri misurati.

## 9. Che cosa aspetta te

1. **La scelta in cima a questa pagina:** fatta il 31 dicembre.
2. **Le copie di scorta** (capitolo 6): scelte il 31 dicembre. Da te resta solo accendere l'orario, una volta, con una riga pronta.
3. **La regola dei modelli ammessi** (capitolo 4): scelta il 31 dicembre. Da te non serve altro.
4. **Dove sta il portiere** e **come si aprono le chiavi**: scelti il 30 dicembre (sul Mac) e il 1 gennaio (le apri tu, con una parola).
5. **Le chiavi vere su Oracle:** un sì apposta, il giorno del cambio. Nessun sì di oggi vale per quello.

## 10. Che cosa non è scritto qui

Un lavoro dell'ufficio (ordine C11) non è ancora fatto: il piano non lo aspetta.
I dettagli delicati delle protezioni non stanno in questa pagina, perché la leggono tutti: stanno negli ordini.
