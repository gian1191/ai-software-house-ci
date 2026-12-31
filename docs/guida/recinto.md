# Il recinto: cosa chiude e cosa fare se una prova ne ha bisogno

Il codice scritto dai modelli viene provato **prima** che qualcuno lo abbia letto.
Per questo gira dentro un recinto: una stanza chiusa, con poche porte aperte.

## Cosa resta chiuso

- **La rete.** Niente internet. Niente nemmeno `localhost`, cioè i programmi accesi sullo stesso computer.
  Sul Mac ci sono servizi locali con le chiavi, per questo anche quella porta è chiusa.
- **La tua cartella personale.** Documenti, cronologia, chiavi.
- **I file `.env`** (quelli con le chiavi).
- **I file delle chiavi della casa:** quelli che finiscono in `.pem`, `.key` o `.p12`.
  Restano leggibili solo i certificati pubblici del Python della casa,
  e nella cartella del lavoro i `.pem` delle librerie Python (sotto `site-packages`):
  servono a `pip` quando il progetto ha il suo `.venv` nel lavoro.
- **Le parti private della casa:** sessioni, impostazioni, banche dati.
  Anche quando la casa parte da una sua copia: allora restano nascoste anche quelle della casa vera.
- **Le cartelle provvisorie in comune** con il resto del computer.
- **I programmi e i servizi del computer.** Sul Mac, per esempio, il portachiavi e gli appunti.
  Su Linux non si vedono gli altri programmi accesi, né l'elenco degli utenti, né il nome vero del computer.

## Cosa resta aperto

- Scrivere nella cartella del lavoro (ma non nella sua parte `.git`) e in una cartella provvisoria solo sua.
  Se la cartella non ha una parte `.git`, da dentro non ne può nascere una.
- Leggere il codice della casa, il sistema e gli strumenti installati che servono per lavorare.

Quando il comando finisce, la casa spegne anche i programmi che ha lasciato accesi.

## Chi passa dal recinto

Quando la casa controlla il lavoro di un aiutante, le prove girano nel recinto, senza le chiavi del computer:
le prove della casa, le prove di regola e le prove della notte sulle prove.
Ci passano anche i comandi che l'aiutante può lanciare da solo e la bilancia delle righe nuove (qui sotto).
Al momento di pubblicare, le prove dei file toccati e quelle della promozione girano invece fuori dal recinto.
Se il recinto manca, la prova non parte e la casa scrive «non eseguito» con il motivo.

Per far girare a mano un comando nel recinto:

```bash
python -m tools.recinto --lavoro work/<tema> -- python -m unittest tests.test_esempio
```

Dentro una sessione di Claude il recinto del Mac non parte (Claude ha già il suo):
le prove di regola vanno lanciate fuori da quel recinto.
Lo stesso vale per Linux: dentro un recinto non se ne accende un altro.

## Se una prova usa una cosa vietata

Dentro il recinto non si possono guardare i programmi accesi (`ps`), né aprire un piccolo server,
né accendere un altro recinto, né leggere un file con un nome da chiave (`.env`, `.key`, `.pem`, `.p12`),
nemmeno se la chiave è finta, né chiedere quali utenti ha il computer. Per le prove della casa ci pensa `tests/nel_recinto.py`:

1. **Di solito non devi fare niente.** Nel recinto le prove trovano da sole due sostituti finti:
   un `ps` che non vede nessun programma e una rete che resta dentro la prova. Fuori usano le cose vere.
2. **Se la prova ha bisogno proprio della cosa vera, metti il segno.** Nel recinto si salta e dice perché.
   Fuori gira come sempre. Se le serve solo un file qualunque, dalle un nome che non sembra una chiave
   (`chiave-finta`, `prova.env.txt`): così gira anche nel recinto.
   Vale anche per le cartelle: una cartella che si chiama `.env` nel recinto si crea ma poi non si apre
   e non si cancella. Metti il segno prima di crearla, se no cadono anche le prove dopo.
   Ogni segno va scritto anche nell'elenco `SEGNATE` di `tests/test_segno_recinto_regola.py`: così, se qualcuno
   ne toglie uno per sbaglio, la casa se ne accorge subito. Se il salto sta in una funzione d'appoggio, le prove che
   la usano con un nome da chiave vanno scritte in `SALTATE_DA_UN_APPOGGIO`, nello stesso foglio.
3. **Non contare sul posto in cui gira la prova.** La cartella provvisoria può stare dentro una cartella `work/`,
   e `/tmp` è chiusa anche per la shell zsh.

```python
from tests.nel_recinto import serve_fuori_dal_recinto

class ProvaDeiProgrammi(unittest.TestCase):
    @serve_fuori_dal_recinto("ps")   # oppure "server", "recinto", "cartella", "chiavi", "utenti", "terminale"
    def test_vede_il_programma_acceso(self):
        ...
```

Una prova saltata **non ha controllato niente**. Per questo la bilancia delle righe nuove non la conta come fatta.

## La bilancia delle righe nuove

Prima di far entrare un lavoro la casa pesa le righe nuove: ognuna deve essere provata.
La bilancia lavora dentro il recinto. Se qualcosa non va può rispondere tre cose.

- **«SONAR BLOCCA … righe nuove o cambiate non coperte»**: mancano delle prove. Chi ha fatto il lavoro le aggiunge.
- **«… non pesate qui»**: le prove che forse provano quelle righe nel recinto si saltano. Il lavoro resta fermo:
  serve una prova che giri anche nel recinto.
- **«LA MISURA NON RIESCE A PESARE»**: la bilancia è rotta. Il messaggio dice quale prova è caduta e l'errore.
  Ti arriva anche un avviso sul Mac e su Telegram, **una volta sola** per lo stesso guasto, anche se nel testo
  dell'errore c'è un numero che il computer cambia ogni volta. Se il guasto sparisce per 7 giorni e poi torna, te lo ridice.
  L'ultima riga dice se devi fare qualcosa («Tu: niente…» oppure «Tu: dillo a Claude…»).

**La sentinella** (solo sul Mac). Ogni giorno la casa comincia un giro di tutti i fogli di prova nel recinto, pochi per
volta e solo quando il Mac è libero. Se uno cade e non ha il segno, ti avvisa: di solito entro un giorno da quando l'ha guardato.

- **Prima i fogli nuovi.** Comincia da quelli appena nati o appena cambiati: sono i più a rischio.
- **Poi riprende da dove era arrivata.** Se ieri il Mac era occupato e si è fermata a metà, oggi riparte dal foglio dopo.
  Ha un registro con la data in cui ha guardato ogni foglio: `runs/sentinella-recinto.json`.
- **Un giro intero deve stare dentro 7 giorni.** Di solito basta un giorno. Se un foglio aspetta da più di 7 giorni
  ti arriva un avviso: basta lasciare il Mac acceso e senza altri lavori per qualche ora.
- **Ogni foglio ha il suo avviso.** Se ieri è caduto un foglio e oggi ne cade un altro, te lo dice con il nome, anche se
  l'errore è dello stesso tipo. Un foglio che resta rotto per giorni te lo dice una volta sola.
- **Se si rompe di nuovo, te lo ridice.** Un foglio aggiustato che dopo un po' ricade è un guasto nuovo: ti arriva un altro
  avviso, anche se era stato aggiustato solo il giorno prima.
- **Tanti fogli insieme, un avviso solo.** Se ne cadono dieci, leggi i nomi dei primi cinque e quanti sono gli altri.
- **Un foglio che blocca tutto non ferma gli altri.** Dopo due tentativi andati male lo conta come caduto e va avanti.

## I pacchetti del progetto

Nel recinto non c'è rete. I pacchetti li scarica prima la casa, da fuori.
Poi il recinto li installa da quella scorta.

La casa sa preparare:

- i pacchetti Python di `requirements.txt` e degli altri `requirements*.txt` (solo nomi e versioni);
- i pacchetti Python elencati in `pyproject.toml`, alla maniera standard (`[project]`, `dependencies`);
- i pacchetti di `package.json` (npm).

Con `uv`, `uvx` o `poetry` scritti in `tests.install`, la casa dice «non so preparare i pacchetti per questo progetto» e si ferma.

## Attenzione a `tests.install`

`tests.install` è un comando di installazione scritto a mano in `house-config.json`.
La casa lo lancia così com'è.
Gira nel recinto, senza rete, e prende i pacchetti dalla scorta.
La casa però non controlla cosa fa quel comando.
**Prima di metterlo, una persona lo legge.**

## Il bollino «Controlli sul nostro computer»

Il bollino verde dice una cosa sola: **le prove del progetto sono verdi**.
Non dice che il progetto è giusto.
Un progetto può sempre scrivere prove che dicono «verde» da sole. Non è un buco del recinto.

## Dove il recinto c'è

Sul Mac e su Linux (per esempio la macchina Oracle). Le regole sono le stesse.
Dove manca, la casa si ferma e non fa girare il codice.

- **Sul Mac** il recinto è un elenco di divieti, scritto per il programma `sandbox-exec` che il Mac ha già.
- **Su Linux** il recinto è una stanza costruita da zero dal programma `bwrap` (si chiama bubblewrap).
  Dentro c'è solo quello che la casa ci mette. Il resto del computer, lì dentro, non esiste.

### Su Linux: cosa serve

1. Il programma `bwrap`. Se manca, si installa così:

   ```bash
   sudo apt-get install bubblewrap
   ```

2. Su Ubuntu 24.04 serve anche **un permesso**. Ubuntu, da solo, non lascia costruire la stanza a un utente normale.
   Per sapere se il permesso c'è già, dalla cartella della casa:

   ```bash
   python3 -m tools.recinto --lavoro "$(mktemp -d)" -- /bin/echo il recinto parte
   ```

   Se risponde «il recinto parte», è tutto a posto.
   Se risponde «non eseguito» e parla di AppArmor, il permesso manca. Si dà una volta sola, con queste due righe:

   ```bash
   printf '%s\n' 'abi <abi/4.0>,' 'include <tunables/global>' '' 'profile bwrap /usr/bin/bwrap flags=(unconfined) {' '  userns,' '  include if exists <local/bwrap>' '}' | sudo tee /etc/apparmor.d/bwrap
   sudo systemctl reload apparmor
   ```

   Il permesso è scritto per `bwrap`, ma da quel momento **ogni programma del computer può lanciare `bwrap`** e farsi
   una stanza sua. Gli altri programmi, da soli, restano come prima.

   Ubuntu ha anche un permesso più stretto, già pronto (si chiama `bwrap-userns-restrict`): chi sta in una stanza
   fatta con `bwrap` lì dentro non riceve nessun potere. **Per la macchina Oracle la scelta di oggi è tenere quello semplice**, per due motivi:
   - per il codice degli aiutanti non cambia niente: nel recinto della casa i poteri sono già zero, e da dentro non si può fare un'altra stanza;
   - quello stretto non è mai stato provato con la casa. Se qualcosa non va, tutti i comandi si fermano.

   Si può cambiare dopo averlo provato sulla macchina, con il comando qui sopra che risponde «il recinto parte».

Finché una di queste due cose manca, la casa su Linux non fa girare nessun comando che deve stare nel recinto, e scrive il motivo.

### Su Linux: le differenze

- **I file chiusi li sceglie quando il comando parte.** Sul Mac un file `.env` è chiuso anche se nasce dopo.
  Su Linux la casa mette un tappo sopra i file con quei nomi che ci sono in quel momento.
  Un `.env` creato dal comando stesso, mentre gira, lui lo può rileggere (lo ha scritto lui).
- **Una cartella che la casa non riesce a guardare si chiude tutta.** Un comando può togliere i permessi a una
  sua cartella, o metterla così in fondo che il percorso non si legge più. La casa allora non vede se dentro
  c'è un `.env`. Per non rischiare, al comando dopo quella cartella appare vuota e ferma.
  Per riaverla basta rimetterle i permessi (`chmod u+rwx`) o riportarla più su, da fuori dal recinto.
- **Un comando alla volta per ogni cartella di lavoro.** Se nella stessa cartella di lavoro gira già un comando,
  il secondo aspetta che il primo finisca (al massimo un'ora, poi rinuncia e lo dice).
  Se aspetta più di 5 secondi lo scrive: «gira già un altro comando. Aspetto che finisca».
  Così nessuno sposta le cartelle mentre la casa sta mettendo i tappi. In cartelle di lavoro diverse si lavora insieme.
- **Troppi file da chiudere.** Se nel lavoro ci sono più di circa 2.600 file con un nome da chiave, la casa
  non fa girare il comando e lo dice: `bwrap` non accetta un elenco così lungo.
- **Se la cartella di lavoro non si apre.** Se un comando toglie i permessi alla cartella di lavoro stessa,
  il comando dopo non parte e la casa scrive «recinto rifiutato».
- **Le maiuscole.** Su Linux `TELEGRAM.ENV` e `telegram.env` sono due file diversi. Il recinto li chiude tutti e due.
- **La macchina di git.** Se la cartella del lavoro è una copia fatta con `git worktree` (così le fa la casa),
  il recinto apre, in sola lettura, anche la cartella `.git` del progetto da cui la copia è nata.
  Serve ai controlli per sapere che cosa è cambiato. I file del progetto restano chiusi.
- **Una chiave nell'indirizzo del progetto.** Git scrive l'indirizzo del progetto in un suo foglio (`.git/config`), e nella
  stanza quel foglio si legge: senza, git non parte. Se nell'indirizzo c'è una chiave (`https://nome:<chiave>@sito…`),
  la casa non fa girare il comando. Il messaggio dice in quale foglio sta, a quale riga e che cos'è, ma non mostra la chiave.
  Per ripartire: `git remote set-url origin <indirizzo senza chiave>`.
  Poi la chiave va cambiata sul sito, perché era scritta in chiaro. La casa, da sola, non ce la scrive mai.
  Lo stesso vale per i fogli che `.git/config` nomina, se nella stanza si leggono: quello dove git salva le password
  (`credential.helper = store --file=…`) e altre impostazioni (`include.path`).
  Un nome utente lungo, una scorciatoia di git che si chiama `token` o una descrizione non fermano niente.
- **Quando il recinto si ferma per niente.** Nel dubbio si ferma, e il messaggio dice in quale riga guardare. Succede con un
  nome utente di venti segni o più tutto attaccato, senza trattini e senza maiuscole (`mariorossisviluppatore2024`): da fuori
  è uguale a una chiave. Succede anche se un nome così lungo comincia con una sigla attaccata (`IBMSoftwareDeveloper2024`) o
  ha numeri in mezzo a una parola (`web2print-servizi-italia`). Basta togliere il nome dall'indirizzo (`https://sito/…`).
  Un nome fatto di parole intere, divise da trattini o da maiuscole (`mario-rossi-sviluppatore-2024`,
  `MarioRossiSviluppatore2024`), passa. Succede anche, ma è raro, con un'intestazione
  `X-Author:`, con un'impostazione che finisce per «pass» (`bypass`) e con `?monkey=` in un indirizzo.
- **Chiavi che il recinto non riconosce.** Da fuori sono uguali a un nome o a una parola qualunque: una chiave con meno
  di venti segni, o spezzata da trattini in pezzi che per caso sembrano parole (`vsjaqw-xvgutj-ypsoml`: circa una o due su
  mille, fra quelle di venti segni con lettere grandi, piccole e numeri), messa al posto del nome (`https://<chiave>@sito…`); una parola
  segreta che comincia con `!`, `$` o `#` (sembra un comando o una nota); una in un commento; una scritta dopo `--password` e uno spazio. Il recinto non apre nemmeno i fogli dei biscotti dei siti
  (`http.cookieFile`) e le chiavi per entrare con `ssh`. La regola resta semplice: nei fogli di git non si scrivono chiavi.
- **I certificati dei siti.** Servono ai programmi per riconoscere i siti veri. Nella stanza si leggono gli stessi di fuori.
  Su Ubuntu il Python della casa li prende da una cartella (`/etc/ssl/certs`), uno alla volta, quando servono.
  Se gli si chiede «quanti ne hai?» prima di usarli, risponde zero: non è un guasto, e non c'è niente da installare.
- **Il Python della casa non può stare in `/tmp`.** Le cartelle provvisorie in comune nella stanza non ci sono.
