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

## Se una prova accende un piccolo server

Dentro il recinto quella prova fallisce. Hai due scelte.

1. **La migliore: usa un finto.** La prova non chiama un server vero, ma un pezzo di codice che risponde al suo posto.
2. **Saltala nel recinto.** La prova prova ad accendere un server. Se non può, si salta e dice perché:

```python
import socket
import unittest

def server_locale_possibile():
    try:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
        return True
    except OSError:
        return False

class ProvaConServer(unittest.TestCase):
    @unittest.skipUnless(server_locale_possibile(), "qui non si può accendere un server (recinto)")
    def test_il_server_risponde(self):
        ...
```

Una prova saltata **non ha controllato niente**. Va lanciata anche fuori dal recinto, da una persona.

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
