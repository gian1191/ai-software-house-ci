# Il portiere e la sentinella della copia pubblica ora stanno nel progetto

Con i controlli sulla copia pubblica accesi, prima di ogni pubblicazione in `main` il lavoro passa da un **portiere**: lo copia, toglie i dati personali,
controlla che dentro non ci siano chiavi o dati tuoi, lo manda alla copia pubblica e risponde «verde», «rosso»
o «in attesa». Accanto c'è una **sentinella**: ogni 20 minuti guarda se in `sviluppo` è arrivato lavoro nuovo e,
se sì, lo manda al controllo pubblico e ti scrive «Sviluppo verde» oppure «Sviluppo non promuovibile».

La sentinella scrive solo quando c'è una risposta vera. Se i controlli stanno ancora girando, tace e riguarda al
giro dopo. Prima di scriverti controlla anche se quel lavoro è già stato pubblicato in `main`: in quel caso tace.
Esempio: i controlli finiscono alle 14:45 ma il lavoro è uscito alle 14:42, quindi non ti arriva niente.

Mentre la casa sta portando un lavoro in `main`, la sentinella aspetta. Tutte e due usano la copia pubblica: se
mandassero insieme, si annullerebbero i controlli a vicenda e `main` resterebbe fermo. La casa lascia un piccolo
segno finché lavora e lo toglie quando ha finito. Se il programma si spegne di colpo, il segno rimasto non conta.

Fino all'8/12/2026 tutti e due vivevano in una cartella nascosta del Mac (`~/.house-notify`), senza prove.
Adesso stanno nel progetto, con le loro prove:

| Pezzo | Dove sta ora | Prove |
| --- | --- | --- |
| Portiere (era `giro.py`) | `tools/pubblico_giro.py` | `tests/test_pubblico_giro.py` |
| Cerca chiavi e dati privati (era `scanner.py`) | `tools/pubblico_scanner.py` | `tests/test_pubblico_scanner.py` |
| Sentinella di sviluppo (era `sentinella.py`) | `tools/sentinella_sviluppo.py` | `tests/test_sentinella_sviluppo.py` |

Anche il controllo veloce dei dati privati (`tools/dati_privati.py`, usato dai guardiani e dal land) usa lo
scanner del progetto: vale uguale sul Mac, su Linux e nella copia pubblica.

## Cosa resta fuori dal progetto

Le cose tue restano sul Mac e non entrano mai nel progetto (che va anche nella copia pubblica):

- nella cartella del portiere (`PUBBLICO_GIRO_CARTELLA`, di solito `~/.house-notify/pubblico-giro`):
  `privati.txt` (parole da bloccare), `parole-private.txt` (parole da sostituire, una per riga:
  `parola<TAB>sostituto`), `ammessi.txt`, i file di stato (`stato.txt`, `stato-candidata.txt`, `scansione*.txt`,
  `ultimo_*.txt`, `notificato.txt`) e il registro;
- nella cartella della sentinella (`SENTINELLA_CARTELLA`, di solito `~/.house-notify/sentinella-sviluppo`):
  l'interruttore `attivo` (1 = accesa) e il file `ultimo`;
- le chiavi: nessun file del portiere le contiene. Lo scanner legge i valori dei file `.env` solo in memoria,
  per controllare che non escano.

## Senza l'elenco delle parole private il portiere non manda niente

Il programma di prima aveva due tue parole private scritte dentro il codice: le toglieva e le bloccava sempre.
Nel progetto quelle parole non ci sono, perché il progetto va anche nella copia pubblica. Il portiere nuovo le
legge dal file `parole-private.txt`, che sta solo sul Mac.

Se quel file manca, o ha meno di due parole, il portiere **si ferma subito**: non copia e non manda niente.
In `stato.txt` scrive «FERMO, niente invio» e ti arriva un avviso, una volta sola. La sentinella in quel caso
aspetta e riprova al giro dopo, perché il lavoro non ha colpa. Se dopo sei giri è ancora così, ti avvisa (vedi più sotto).
Appena il file c'è, tutto riparte da solo.

Lo stesso vale quando GitHub non risponde: per la sentinella all'inizio è un'attesa, non un rosso.

## Una parola privata scritta in un altro modo si riconosce lo stesso

Il portiere cerca le tue parole private nei file, nei nomi dei file e nei titoli. Le riconosce anche se:

- sono in maiuscolo o in minuscolo;
- l'accento manca, è diverso o è scritto come un segno staccato;
- in mezzo c'è un segno che non si vede;
- al posto dello spazio normale c'è uno spazio speciale;
- è fatta di due o più parole e fra una e l'altra ci sono più spazi, un tab o un a capo (la riga che ti dice è quella
  dove la parola comincia).

Se ne trova una scritta così in un file, non manda niente e ti dice file e riga. Se la trova in un titolo, usa un
titolo generico. Le parole con meno di quattro lettere fanno eccezione: lì l'accento deve esserci, altrimenti
scatterebbero parole comuni. Quelle con meno di tre lettere non si cercano. Restano fuori tre casi: una parola sola spezzata a metà da uno spazio normale, da un tab, da
un a capo o dal trattino di fine riga; due parole separate da un altro segno, per esempio il `>` o il `#` all'inizio
della riga dopo, un `<br>` o gli asterischi del grassetto; e le lettere di un altro alfabeto che sembrano uguali alle
nostre.

### Se il portiere si ferma su una parola comune

Può succedere con una parola privata corta, di quattro lettere o poco più e senza accento. Il portiere non guarda gli
accenti, quindi si ferma anche sulla parola comune che cambia solo per l'accento. Esempio: se in elenco c'è «Meta», si
ferma anche su «metà»; se c'è «Sara», anche su «sarà».

È voluto: meglio fermarsi una volta di troppo che far uscire un tuo dato. Non è un guasto. Guarda file e riga scritti
nell'elenco dei casi: se è davvero la parola comune, la cosa più sicura è cambiare la frase. Si può anche aggiungere quel
caso a `ammessi.txt`, ma da quel momento in quel file il portiere non ferma più nemmeno la parola privata vera.

## Se il portiere resta fermo sullo stesso errore, te lo dice

Un problema di rete passa da solo, e la sentinella aspetta. Ma un errore che non passa da solo non deve
restare un'attesa per sempre. Per questo il portiere, quando si ferma, scrive in `stato.txt` anche da quanti
giri di fila l'errore è sempre lo stesso.

- Fino al quinto giro uguale la sentinella aspetta, come prima.
- Al sesto giro uguale ti arriva «Sviluppo non promuovibile: il portiere è fermo da 6 giri», con l'errore.
  Ti arriva una volta sola per quell'errore, anche quando il pezzo di errore che il portiere si segna finisce
  con uno spazio.
- Un errore diverso, o un giro che va in fondo, fa ripartire il conto da zero.
- Ogni programma che usa il portiere (il giro di `main`, la sentinella, i controlli di un lavoro, la promozione)
  ha il suo conto: un giro che va bene per uno non azzera il conto di un altro.

Quando lo scanner trova dati privati, l'avviso ti dice quanti casi sono, dove sta l'elenco e i primi tre
(file e riga). Il dato trovato non c'è mai nell'avviso.

## Come si usa

- Prova senza invio: `python -m tools.pubblico_giro --prova`
- Un giro della sentinella: `python -m tools.sentinella_sviluppo`
- Installare la sentinella come lavoro programmato: `python -m tools.sentinella_sviluppo installa`
  (sul Mac con launchd; su Linux non si installa ancora: il programma dice cosa manca).

## Il giro lanciato da Oracle, quando il Mac dorme (O22)

Prima il giro pubblico lo lanciava solo il Mac: con il Mac spento ogni lavoro aspettava. Adesso lo sa lanciare anche la
macchina Oracle, che è sempre accesa. La riga è la stessa: `python -m tools.controlli_pubblici pr <ramo> sviluppo`.
Il Mac continua a saperlo fare. Se partono insieme sullo stesso lavoro, uno manda e l'altro aspetta e legge.

Per scrivere nella copia pubblica Oracle non usa una chiave tua. Usa un **aiutante**: un'identità a parte, creata da te
su GitHub, che si può spegnere. Ha quattro limiti:

1. è montato solo sulla copia pubblica: i progetti privati non li vede;
2. una regola di GitHub gli chiude tutti i rami tranne quelli di prova (`casa/…`): non può toccare `main`;
3. ogni volta riceve un permesso che dura un'ora, e a fine giro lo butta;
4. **ha un allarme.** Oracle tiene l'elenco di quello che manda. Ogni 10 minuti, e prima di ogni giro, lo confronta con
   quello che GitHub ha visto. Se c'è una scrittura che non è sua, toglie l'aiutante dalla copia: chi ha rubato la chiave
   resta fuori, e rimetterlo puoi farlo solo tu. Se non riesce a toglierlo, te lo dice: toglilo tu. La frase d'allarme te la manda il Mac, appena è acceso.

Per il voto di Sonar non serve nessuna chiave: quello della copia si legge senza.

Dal Mac arriva anche l'elenco delle tue parole private, il nome del computer e la tua email: così Oracle li nasconde come fa
il Mac. Le chiavi del Mac non viaggiano: di quelle lunghe arriva solo un'impronta, che serve a riconoscerle se finiscono in
un lavoro per sbaglio. Le password corte dalla loro impronta si potrebbero indovinare: quelle le controlla solo il Mac.
Se aggiungi una parola privata sul Mac, rilancia la riga che manda l'elenco: da solo non si aggiorna.

| Che cosa vuoi | Riga, sulla macchina |
| --- | --- |
| Vedere se tutto funziona | `python -m tools.giri_da_oracle stato` |
| Guardare l'allarme adesso | `python -m tools.giri_da_oracle sorveglia` |
| Togliere tutto | `python -m tools.giri_da_oracle togli`, poi cancella l'aiutante anche su GitHub |

**Se suona l'allarme:** nella pagina dell'aiutante su GitHub cancella la chiave vecchia, fanne una nuova, premi «Install» e
scegli solo la copia pubblica. Poi rilancia la riga dal Mac: si riparte, e l'allarme non risuona per la scrittura già
detta, solo per una nuova. Finché non lo fai i giri li fa il Mac.
**Cambia anche la chiave di Sonar della copia pubblica** (`SONAR_TOKEN`): l'estraneo può aver fatto partire i controlli
con un programma suo, e quei controlli usano quella chiave.

### Subito dopo una promozione Oracle va avanti da sola (O23)

Dopo una promozione la pagina principale della copia resta vecchia finché il Mac non la aggiorna. Prima Oracle in quel
momento si fermava. Adesso il giro parte lo stesso, e la pagina principale non la tocca.

Il confronto si fa allora con una pagina un po' vecchia. Per non darti un verde sbagliato Oracle controlla due volte:

- **prima di mandare** guarda che nessuna riga nuova del lavoro sembri già vecchia, e che le regole siano severe uguale. Guarda anche
  che i file escano identici a quelli del Mac: se qui manca una parola privata nuova, non parte niente;
- **dopo un verde** guarda che Sonar non veda nessuna riga nuova senza prova e nessuna riga ripetuta.

Se qualcosa non torna non dice «verde»: dice **«non so»**, spiega perché e aspetta il Mac, come faceva prima.
Un rosso resta rosso.

**Che cosa resta del Mac:** aggiornare la pagina principale della copia, pubblicare in `main`, i lavori che cambiano i
controlli di GitHub, le prove nel recinto del Mac, quelle con il git di Apple e quelle con l'iPhone finto.

**Da sapere:** l'allarme ferma l'estraneo dopo la sua prima scrittura, che può riuscire: finisce in un ramo di prova che si
butta. Quello che gira nel recinto non può leggere la chiave. Un programma lanciato fuori dal recinto con lo stesso utente
della casa invece potrebbe, e potrebbe anche ingannare l'elenco: per questo l'aiutante può fare così poco.

## I giri partono da soli (O24)

Prima una sessione di Claude lanciava il giro, aspettava mezz'ora e leggeva il risultato. Adesso lo fa un programmino sulla
macchina Oracle, ogni 10 minuti. Non aspetta il tuo «vai» (lo hai deciso tu il 29/12/2026).

Che cosa fa, in ordine:

1. guarda le richieste aperte delle sessioni (rami `ai/…`);
2. se c'è un lavoro nuovo, aspetta che il controllore dica «pronta» proprio su quella versione. Poi controlla se qualcuno ha già fatto il suo giro. Se è già verde usa quello e non lo rifà;
3. se no, lancia il giro. Un attimo prima guarda se il ramo è rimasto indietro, e se può lo aggiorna (vedi qui sotto);
4. dopo mezz'ora legge com'è andata, e scrive **un commento** sulla richiesta: verde, oppure rosso con file e riga;
5. se è verde, fa le sei prove che GitHub non può fare. Durano pochi secondi. Scrive in un **secondo commento** quali ha
   fatto e quali no. Le altre non le rifà.

Prima di tutto, su ogni richiesta aperta mette anche il **foglio dei fatti** per il controllore. È un commento che comincia
con `fatti: …`. Dice quali file protetti cambiano, se cambiano i controlli di GitHub, di quanto il ramo è indietro e com'è
andato il giro. Non dà mai un giudizio. Se un fatto cambia, corregge lo stesso commento. Per un lavoro riservato dice solo
quanti sono i file protetti, senza nomi.

Poi mette il **semaforo** in cima alla richiesta: 🟢 verde, 🟡 giallo o 🔴 rosso, con il perché. Il colore dipende dai file
cambiati. Sotto c'è l'elenco dei controlli: ✅ solo se un controllo vero lo ha detto, se no ❌. Se qualcuno cambia a mano il
colore o una ✅, il programmino lo scrive in un commento e rimette tutto a posto. Il colore aiuta a capire: non decide se unire.

Se il lavoro tocca una pagina, nell'elenco c'è anche **«Clic a caso»**. Un robot tocca i pulsanti dell'ufficio a caso, su
dati finti, e guarda se qualcosa si rompe. Parte da solo dopo il giro verde. Gira solo sulla macchina Oracle, perché la copia
pubblica non ha un browser. Se non ha potuto provare, o non ha finito i 120 gesti, non scrive mai ✅.

Le frasi `verde della copia pubblica: sì` e `Sonar: 0 segnalazioni nuove` ci sono solo se sono vere. Se non è sicuro
scrive «non so», mai «verde».

**Quando non parte.** Le protezioni restano tutte. Il giro aspetta, o non parte, se:

- manca l'etichetta `pronta-…` del controllore, o è di una versione vecchia. Così si fa un giro solo, sul lavoro già
  riletto. Finché aspetta, sulla richiesta c'è solo il foglio dei fatti;
- l'allarme dell'aiutante è acceso, o non si riesce a guardarlo;
- ci sono già 3 giri insieme, contando quelli del Mac;
- il lavoro cambia i controlli di GitHub (lo fa solo il Mac);
- la richiesta ha l'etichetta `giro-mac` (la fa il Mac, così non si fa due volte);
- su quel ramo sta già girando un giro.

Se un giro non riesce a partire, dopo un'ora lo scrive sulla richiesta. Se il lavoro è in conflitto, o il portiere ci ha
trovato un dato privato, lo scrive subito.

**Se il ramo è rimasto indietro (O31).** Mentre un lavoro aspetta, in `sviluppo` ne entrano altri. Prima serviva una sessione
di Claude solo per aggiornarlo. Adesso ci pensa il programmino:

- se le modifiche non si toccano, chiede a GitHub di unire `sviluppo` nel ramo. Poi controlla che dentro ci siano solo il
  lavoro già riletto e `sviluppo`. Se è così la «pronta» vale ancora: sposta l'etichetta sulla versione nuova e lancia il giro.
  Se intanto il controllore ha tolto la «pronta», non la rimette;
- se le modifiche si toccano, non cambia niente e scrive sulla richiesta **«Serve Claude»**;
- se c'è stato un salvataggio nell'ultima ora, o c'è l'etichetta «in lavorazione», non tocca il ramo;
- se GitHub dice di no, il giro parte lo stesso com'è. Succede spesso quando due lavori aggiungono righe allo stesso foglio.

Non tocca mai `main` né `sviluppo`, e non cancella mai la storia. Lo fa solo la macchina Oracle, non il Mac.

Per le sei prove usa una cartella per richiesta, `work/prove-<numero>`. Le cartelle restano lì: il programmino non cancella
niente.

Per leggere le richieste e scriverci serve un **secondo aiutante**. È diverso dal primo: vede solo il progetto privato e può
solo le richieste. Non manda codice suo e non può unire in `sviluppo` o in `main`: può solo aggiornare un ramo indietro. I suoi commenti hanno il suo nome, non il tuo. Se qualcuno rubasse
la sua chiave potrebbe scrivere commenti o chiudere richieste: per lui non c'è un allarme, si toglie dalla sua pagina.

| Che cosa vuoi | Riga |
| --- | --- |
| Accendere (solo quando l'ordine O40 è in `main`, non prima) | `tools/servizi_installa.sh installa giri`, sulla macchina |
| Vedere se è acceso | `tools/servizi_installa.sh stato giri`, sulla macchina |
| Spegnere | `tools/servizi_installa.sh togli giri`, sulla macchina |
| Vedere se il secondo aiutante funziona | `python -m tools.aiutante_richieste stato`, sulla macchina |
| Leggere com'è andato un giro | `python -m tools.esito_giro <numero>`, da qualunque computer |

## Anche il Mac fa da solo il suo pezzo (O27)

Due cose Oracle non le può fare. Prima le faceva una sessione di Claude sempre aperta sul Mac. Adesso le fa un programmino
del Mac, ogni 10 minuti, quando il Mac è acceso:

1. **Dopo una promozione** aggiorna il `main` della copia pubblica. Di solito ci mette pochi minuti.
2. **Fa i giri delle richieste con l'etichetta `giro-mac`**, dopo la «pronta» del controllore. L'esito arriva sulla richiesta, scritto come quello di Oracle.
   Se il giro è verde fa anche le prove sul Mac, e scrive com'è andata in un secondo commento.

Lo stesso giro non parte due volte: Oracle non lancia le richieste `giro-mac`. Quando però il loro giro è verde, anche
Oracle fa su di loro le sue sei prove e le scrive in un suo commento. Le prove aspettano se il Mac è occupato, e girano nel recinto.
I commenti del Mac hanno il tuo nome, perché usano il tuo collegamento a GitHub. In fondo c'è scritto «un programmino sul Mac».
Il `main` del progetto vero non lo tocca mai.

| Che cosa vuoi | Riga, sul Mac |
| --- | --- |
| Accendere | `tools/servizi_installa.sh installa giri-mac` |
| Vedere se è acceso | `tools/servizi_installa.sh stato giri-mac` |
| Spegnere | `tools/servizi_installa.sh togli giri-mac` |

## La prova di unione parte da sola (O26)

Prima di unire un lavoro si prova che stia bene insieme a tutto il resto. Dura circa mezz'ora. Prima una sessione di Claude
restava accesa ad aspettare. Adesso lo fa la macchina Oracle.

1. Il controllore dice «pronta». Il giro pubblico è verde, o parte da solo dopo l'etichetta del punto 2.
2. Sulla richiesta si mette l'etichetta `pronta-` seguita dalle prime 8 cifre dell'ultimo salvataggio. Per esempio
   `pronta-e1fc7782`. Se arriva un salvataggio nuovo, quell'etichetta non vale più.
3. La macchina fa la prova. Se ci sono più lavori pronti, ne prova insieme fino a 5 (chi è in conflitto con gli altri o
   porta prove a tempo va da solo). Se insieme sono rossi, li prova uno per uno.
4. Alla fine scrive un commento: `prova di unione: exit 0, albero …` vuol dire che va bene. Sotto ci sono le ultime righe.

**Non unisce mai.** Unisce il thread del file, che prima legge i file protetti, oppure il Mac da solo (O37, più sotto).

Se intanto `sviluppo` cambia, la macchina lo dice e rifà la prova una volta sola. Per rifarla tu: togli l'etichetta, aspetta
dieci minuti e rimettila.

| Che cosa vuoi | Riga, sulla macchina |
| --- | --- |
| Accendere | `tools/servizi_installa.sh installa prove` |
| Vedere se è acceso | `tools/servizi_installa.sh stato prove` |
| Spegnere | `tools/servizi_installa.sh togli prove` |

## I lavori pronti entrano da soli (O37)

Quando un lavoro è pronto e provato, il Mac lo unisce da solo in `sviluppo`. Non serve nessuna sessione di Claude aperta.
Un programmino guarda ogni 10 minuti. Se può unire, unisce. Se no, riprova al giro dopo.

Unisce solo se è tutto vero insieme:

- c'è l'etichetta `pronta-…` dell'ultimo salvataggio. **Con questo programmino acceso l'etichetta vuol dire «si può unire»**:
  va messa solo dopo aver letto i file protetti;
- il giro pubblico è verde, con zero segnalazioni e il 100%;
- la prova di unione è verde, e i file uniti adesso sono proprio quelli provati;
- le prove che GitHub non può fare, se sono state fatte, non sono rosse;
- in `sviluppo` ci sono meno di 3 lavori che aspettano `main`. Se sono 3 o più, aspetta che arrivino.

Nel dubbio non unisce. Se serve qualcuno, scrive il motivo sulla richiesta. I lavori riservati non li tocca, e nemmeno `main`.
Anche quelli senza righe nuove di codice da misurare (per esempio di sole prove o di sole guide) si uniscono a mano. Sta fermo
se hai premuto «Ferma tutto», se c'è il blocco di Sonar o se la casa lavora sull'altra macchina.

Un secondo programmino guarda se il primo è vivo. Se per un'ora non finisce niente, o se tre giri di fila vanno male, ti arriva
**un avviso solo** su Telegram.

Per ora va solo sul Mac. Sulla macchina Oracle si rifiuta di partire: prima serve il trasloco, con il controllo di sicurezza.

| Che cosa vuoi | Riga, sul Mac |
| --- | --- |
| Accendere | `tools/servizi_installa.sh installa unisci` |
| Vedere se è acceso | `tools/servizi_installa.sh stato unisci` |
| Spegnere | `tools/servizi_installa.sh togli unisci` |

## Cosa non è ancora cambiato

Sul Mac girano ancora i programmi vecchi: lo scambio con un richiamo di una riga è l'ordine C74, che aspetta il
tuo sì. Prima dello scambio, e prima di lanciare `installa` della sentinella, va scritto sul Mac il file
`parole-private.txt` con le parole che il vecchio programma aveva scritte dentro il codice. Se ce ne dimentichiamo
non esce niente: il portiere resta fermo e lo dice.

## Aggiornamento del 23/12: giro della copia pubblica
- L'avviso «controlli rossi» non conta i controlli saltati (975, `tools/pubblico_giro.py`). Esempio: uno verde e uno saltato vuol dire verde.
- Nei controlli automatici c'è un passo che cerca i difetti di sicurezza conosciuti nei programmi di altri che la casa usa (1005, `tools/pacchetti_difetti.py`). Esempio: un difetto nuovo fa diventare rosso il controllo. Se la rete manca, scrive «non verificato» e non ferma.
- Il portiere riconosce più modi di scrivere una parola privata (1061, `tools/pubblico_scanner.py`). Esempio: se la trova, non fa uscire niente.
- Il giro dei controlli ha un tempo massimo: 45 minuti (S26, `.github/workflows/ci.yml`). Serve a non lasciare un giro bloccato per ore. Prima erano 20 minuti, ma le prove sono cresciute e un giro sano ci arrivava quasi: veniva fermato poco prima della fine. Esempio: un giro di 22 minuti ora finisce e dà il suo risultato.
