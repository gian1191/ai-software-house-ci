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
- **I programmi e i servizi del Mac**, per esempio il portachiavi e gli appunti.

## Cosa resta aperto

- Scrivere nella cartella del lavoro (ma non nella sua parte `.git`) e in una cartella provvisoria solo sua.
- Leggere il codice della casa, il sistema e gli strumenti installati che servono per lavorare.

Quando il comando finisce, la casa spegne anche i programmi che ha lasciato accesi.

## Chi passa dal recinto

Tutte le prove scritte da un aiutante girano nel recinto, senza le chiavi del computer:
le prove della casa, le prove di regola e le prove della notte sulle prove.
Se il recinto manca, la prova non parte e la casa scrive «non eseguito» con il motivo.

Per far girare a mano un comando nel recinto:

```bash
python -m tools.recinto --lavoro work/<tema> -- python -m unittest tests.test_esempio
```

Dentro una sessione di Claude il recinto del Mac non parte (Claude ha già il suo):
le prove di regola vanno lanciate fuori da quel recinto.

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
    @serve_fuori_dal_recinto("ps")   # oppure "server", "recinto", "cartella", "chiavi", "utenti"
    def test_vede_il_programma_acceso(self):
        ...
```

Una prova saltata **non ha controllato niente**. Per questo la casa non la conta mai come fatta.

## La bilancia delle righe nuove

Prima di far entrare un lavoro, sul Mac la casa pesa le righe nuove: ognuna deve essere provata.
La bilancia lavora dentro il recinto. Può rispondere tre cose.

- **«SONAR BLOCCA … righe nuove non coperte»**: mancano delle prove. Chi ha fatto il lavoro le aggiunge.
- **«… non pesate qui»**: le prove che forse provano quelle righe nel recinto si saltano. Il lavoro resta fermo:
  serve una prova che giri anche nel recinto.
- **«LA MISURA NON RIESCE A PESARE»**: la bilancia è rotta. Il messaggio dice quale prova è caduta e l'errore.
  Ti arriva anche un avviso sul Mac e su Telegram, **una volta sola** per lo stesso guasto, anche se nel testo
  dell'errore c'è un numero che il computer cambia ogni volta.
  L'ultima riga dice se devi fare qualcosa («Tu: niente…» oppure «Tu: dillo a Claude…»).

**La sentinella.** Ogni giorno la casa prova tutti i fogli di prova nel recinto, pochi per volta e solo quando il Mac
è libero. Se uno cade e non ha il segno, ti avvisa entro un giorno.

- **Prima i fogli nuovi.** Comincia da quelli appena nati o appena cambiati: sono i più a rischio.
- **Poi riprende da dove era arrivata.** Se ieri il Mac era occupato e si è fermata a metà, oggi riparte dal foglio dopo.
  Ha un registro con la data in cui ha guardato ogni foglio: `runs/sentinella-recinto.json`.
- **Un giro intero dura al massimo 7 giorni.** Di solito basta un giorno. Se un foglio aspetta da più di 7 giorni
  ti arriva un avviso: basta lasciare il Mac acceso e senza altri lavori per qualche ora.
- **Ogni foglio ha il suo avviso.** Se ieri è caduto un foglio e oggi ne cade un altro, te lo dice con il nome, anche se
  l'errore è dello stesso tipo. Un foglio che resta rotto per giorni te lo dice una volta sola.
- **Tanti fogli insieme, un avviso solo.** Se ne cadono dieci, leggi i nomi dei primi cinque e quanti sono gli altri.
- **Un foglio che blocca tutto non ferma gli altri.** Dopo due tentativi andati male lo conta come caduto e va avanti.

## I pacchetti del progetto

Nel recinto non c'è rete. I pacchetti li scarica prima la casa, da fuori.
Poi il recinto li installa da quella scorta.

La casa sa preparare:

- i pacchetti Python di `requirements.txt` (solo nomi e versioni);
- i pacchetti Python elencati in `pyproject.toml`, alla maniera standard (`[project]`, `dependencies`);
- i pacchetti di `package.json` (npm).

Con `uv` o `poetry` scritti in `tests.install`, la casa dice «non so preparare i pacchetti per questo progetto» e si ferma.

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

Oggi solo sul Mac. Dove manca, la casa si ferma e non fa girare il codice.
