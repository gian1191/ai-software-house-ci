"""S33: una prova che cade non lascia mai una password vera in un registro, in un avviso o in una richiesta.

Due ripari, provati ognuno da solo: le prove partono senza i segreti nell'ambiente (`ambiente_pulito.per_prove`), e quello
che scrivono passa da `ambiente_pulito.copri` prima di finire da qualche parte. Le prove figlie sono vere e cadono apposta."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tools import (ambiente_pulito, copertura_js, exit_criteria, mutazioni_tutte, non_rompere, notifica_mac, promozione_pr,
                   promozione_verifica, pubblico_scanner, qa_tools, revisore_controlli, safe_shell, suite_a_pezzi,
                   telegram_notifica, test_mirati_land, workspace)

FINTA = "segnale-" + "riconoscibile"  # la password finta: non deve comparire da nessuna parte
TAGLIATO = "postgresql://casa:" + "segn[12 chars]bile@localhost/casa"
GETTONE = f"gettone-{FINTA}"
INDIRIZZO = f"postgresql://casa:{FINTA}@localhost:5432/casa"
CASA = {"DATABASE_URL": INDIRIZZO, "HOUSE_PROVA_TOKEN": GETTONE, "LOAD_GUARD_OFF": "1"}
CADE = '''import os, unittest
class Cade(unittest.TestCase):
    def test_indirizzo(self):
        self.assertEqual(os.environ.get("DATABASE_URL", "manca"), "un altro indirizzo")
'''
STAMPA = f"print('trovato {INDIRIZZO} nella riga')"


def senza_ambiente_pulito():
    """Toglie solo il primo riparo: le prove figlie ricevono tutto l'ambiente della casa."""
    return mock.patch.object(ambiente_pulito, "per_prove", side_effect=lambda env=None: dict(os.environ if env is None else env))


def senza_coprire():
    """Toglie solo il secondo riparo: quello che scrivono le prove resta com'è."""
    return mock.patch.object(ambiente_pulito, "copri", side_effect=lambda testo, env=None: testo or "")


class ConLaCasa(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.copia = Path(cartella.name).resolve()
        (self.copia / "tests").mkdir()
        (self.copia / "tests" / "__init__.py").write_text("", encoding="utf-8")
        (self.copia / "tests" / "test_cade.py").write_text(CADE, encoding="utf-8")
        ambiente = mock.patch.dict(os.environ, CASA)
        ambiente.start()
        self.addCleanup(ambiente.stop)

    def coperto(self, testo):
        self.assertNotIn(FINTA, testo)
        self.assertIn("****", testo)


class AmbienteDelleProveTest(ConLaCasa):
    def test_via_i_nomi_sensibili_e_resta_il_resto(self):
        env = ambiente_pulito.per_prove({**CASA, "POSTGRES_PASSWORD": "x", "TELEGRAM_CHAT_ID": "1", "PATH": "/bin", "HOME": "/h"})
        self.assertEqual(env, {"LOAD_GUARD_OFF": "1", "PATH": "/bin", "HOME": "/h", "PYTHON_DOTENV_DISABLED": "1"})

    def test_senza_dire_niente_si_parte_dall_ambiente_della_casa(self):
        env = ambiente_pulito.per_prove()
        self.assertNotIn("DATABASE_URL", env)
        self.assertEqual(env["PATH"], os.environ["PATH"])
        self.assertIn("DATABASE_URL", os.environ)  # la casa tiene le sue chiavi

    def test_la_prova_figlia_non_rilegge_il_foglio_delle_chiavi(self):
        """La casa carica `.env` quando si importano certi suoi pezzi: la prova figlia non deve riprendere le chiavi da lì."""
        (self.copia / "foglio").write_text(f"HOUSE_PROVA_TOKEN={GETTONE}\n", encoding="utf-8")
        codice = ("import os; from dotenv import load_dotenv; load_dotenv('foglio'); "
                  "print(os.environ.get('HOUSE_PROVA_TOKEN', 'manca'))")
        letto = subprocess.run([sys.executable, "-c", codice], cwd=self.copia, env=ambiente_pulito.per_prove(),
                               capture_output=True, text=True, check=True)
        self.assertEqual(letto.stdout.strip(), "manca")

    def test_stessi_nomi_dello_scanner(self):
        self.assertEqual(ambiente_pulito.SENSIBILI, pubblico_scanner.SENSIBILI)


class CopriTest(unittest.TestCase):
    def copri(self, testo, **env):
        return ambiente_pulito.copri(testo, env)

    def test_valore_vero_coperto_e_riga_leggibile(self):
        self.assertEqual(self.copri(f"AssertionError: '{INDIRIZZO}' != 'altro'", DATABASE_URL=INDIRIZZO),
                         "AssertionError: '********' != 'altro'")

    def test_password_di_un_indirizzo_che_la_casa_non_conosce(self):
        self.assertEqual(self.copri(f"no {INDIRIZZO} no"), f"no postgresql://casa:{ambiente_pulito.COPERTO}@localhost:5432/casa no")
        self.assertEqual(self.copri(f"redis://:{FINTA}@cache"), "redis://:********@cache")

    def test_password_da_sola_anche_scritta_con_i_segni_cambiati(self):
        strana = "pa%40ro" + "la%2Flunga"
        testo = self.copri("pa@ro" + "la/lunga e " + strana, DATABASE_URL=f"postgresql://casa:{strana}@h/d")
        self.assertEqual(testo, "******** e ********")

    def test_password_corta_di_un_indirizzo(self):
        corta = "zq7x"
        self.assertEqual(self.copri(f"password={corta}!", DATABASE_URL=f"postgresql://casa:{corta}@h/d"), "password=********!")

    def test_valore_tagliato_da_unittest(self):
        lungo = f"postgresql://casa:{FINTA}@" + "h" * 90
        with self.assertRaises(AssertionError) as caduta:
            self.assertEqual(lungo, lungo.replace(FINTA, "altra") + "x")
        detto = str(caduta.exception)
        for env in ({}, {"DATABASE_URL": lungo}):
            coperto = ambiente_pulito.copri(detto, env)
            for inizio in range(len(FINTA) - 7):
                self.assertNotIn(FINTA[inizio:inizio + 8], coperto)
        self.assertNotIn("segn", self.copri(TAGLIATO))
        self.assertNotIn("bile", self.copri(TAGLIATO))

    def test_valore_con_segni_scritti_con_le_barre(self):
        valore = 'riga"uno\\due\ntre-quattro-cinque'
        for scritto in (repr(valore), json.dumps(valore), valore):
            with self.subTest(scritto):
                coperto = self.copri(scritto, CASA_SECRET=valore)
                self.assertNotIn("uno", coperto)
                self.assertNotIn("quattro", coperto)

    def test_quello_che_non_e_un_segreto_non_cambia(self):
        for testo in ("http://localhost:8080/a", "vedi https://github.com/a/b", "f'postgresql://{user}:{password}@{host}'",
                      "https://nome:<chiave>@sito", "git@github.com:a/b.git", "ore 10:30 a@b", "", "già ://u:********@h"):
            with self.subTest(testo):
                self.assertEqual(self.copri(testo, GATEWAY_HOST="localhost:8080", CORTO_TOKEN="1", SSH_AUTH_SOCK="/private/tmp/presa"), testo)

    def test_i_percorsi_non_si_coprono_a_pezzi(self):
        self.assertEqual(self.copri("File /private/tmp/altro.py", SSH_AUTH_SOCK="/private/tmp/presa"), "File /private/tmp/altro.py")

    def test_niente_testo(self):
        self.assertEqual(ambiente_pulito.copri(None), "")

    def test_un_registro_grande_non_ferma_la_casa(self):
        testo = ("://" + "a" * 90 + ":" + "b" * 250 + " ") * 2000
        self.assertEqual(len(self.copri(testo, CASA_TOKEN="c" * 40)), len(testo))


class RegistriTest(ConLaCasa):
    """Chi lancia le prove e chi ne scrive l'uscita: ogni riparo basta da solo, senza tutti e due il segreto si vede."""

    def strade(self):
        def scritto(funzione):
            uscita = io.StringIO()
            with contextlib.redirect_stdout(uscita):
                self.assertNotEqual(funzione(), 0)
            return uscita.getvalue()

        def mirate():
            scelte = SimpleNamespace(moduli=["test_cade"], bloccanti=[], righe=lambda: [])
            with mock.patch.object(test_mirati_land, "scelta", return_value=scelte), \
                    mock.patch.object(test_mirati_land.Path, "cwd", return_value=self.copia):
                return scritto(lambda: test_mirati_land.main([]))

        def dipendenti():
            qui = os.getcwd()
            os.chdir(self.copia)
            try:
                with mock.patch.object(non_rompere, "problemi", return_value=[]), \
                        mock.patch.object(non_rompere, "prove_dipendenti", return_value=["test_cade"]):
                    return scritto(non_rompere.main)
            finally:
                os.chdir(qui)

        def promozione():
            def esegui(cmd, **opzioni):
                if "tools.load_guard" not in cmd:
                    return subprocess.CompletedProcess(cmd, 0, "", "")
                return subprocess.run([sys.executable, "-m", "unittest", "tests.test_cade"], **{**opzioni, "cwd": self.copia})
            with mock.patch.object(promozione_verifica.Path, "is_dir", return_value=True):
                return promozione_verifica.verifica("albero", esegui=esegui, mirati=False)

        def notte():
            fatto = suite_a_pezzi._lancia(["-m", "unittest", "tests.test_cade"], self.copia)
            return fatto.stdout + fatto.stderr

        return {"mirate": mirate, "dipendenti": dipendenti, "promozione": promozione, "notte": notte}

    def test_con_i_due_ripari(self):
        for nome, strada in self.strade().items():
            with self.subTest(nome):
                testo = strada()
                self.assertIn("manca", testo)  # alla prova figlia il valore non arriva
                self.assertNotIn(FINTA, testo)

    def test_senza_il_primo_il_secondo_copre(self):
        for nome, strada in self.strade().items():
            with self.subTest(nome), senza_ambiente_pulito():
                testo = strada()
                self.coperto(testo)
                self.assertIn("un altro indirizzo", testo)  # l'errore resta leggibile

    def test_senza_il_secondo_il_primo_basta(self):
        for nome, strada in self.strade().items():
            with self.subTest(nome), senza_coprire():
                self.assertNotIn(FINTA, strada())

    def test_senza_tutti_e_due_si_vede(self):
        """La prova che queste prove guardano davvero qualcosa."""
        for nome, strada in self.strade().items():
            with self.subTest(nome), senza_ambiente_pulito(), senza_coprire():
                self.assertIn(FINTA, strada())

    def test_le_altre_prove_lanciate_senza_segreti(self):
        viste = []

        def finto(argv, **opzioni):
            viste.append(opzioni["env"])
            return subprocess.CompletedProcess(argv, 1, STAMPA, "")
        with mock.patch.object(mutazioni_tutte.subprocess, "run", side_effect=finto):
            mutazioni_tutte.lancia(["x"], self.copia, 5)
        (self.copia / "tests" / "js").mkdir()
        (self.copia / "tests" / "js" / "a.test.js").write_text("", encoding="utf-8")
        with mock.patch.object(copertura_js.subprocess, "run", side_effect=finto), self.assertRaises(RuntimeError) as caduta:
            copertura_js.misura(self.copia)
        self.coperto(str(caduta.exception))
        self.assertEqual(len(viste), 2)
        for env in viste:
            self.assertNotIn("DATABASE_URL", env)
            self.assertIn("PATH", env)


class NelRecintoTest(ConLaCasa):
    """Qui l'ambiente era già pulito: si controlla che l'uscita sia coperta lo stesso."""

    def setUp(self):
        super().setUp()

        @contextlib.contextmanager
        def chiuso(comando, *_, **__):
            yield SimpleNamespace(argv=[sys.executable, "-c", STAMPA + "; raise SystemExit(1)"], casa_finta=self.copia,
                                  provvisoria=self.copia)
        finto = mock.patch.object(workspace.recinto, "chiuso", chiuso)
        finto.start()
        self.addCleanup(finto.stop)

    def test_le_prove_del_progetto(self):
        rapporto = workspace.run_tests(self.copia, "prova")
        self.coperto(rapporto["output"])
        self.assertNotIn(FINTA, rapporto["failures"])

    def test_i_criteri_dell_ordine(self):
        with mock.patch.object(exit_criteria.recinto, "chiuso", workspace.recinto.chiuso):
            self.coperto(exit_criteria.run_exit_criteria(str(self.copia), ["prova"])[1])

    def test_il_revisore(self):
        self.coperto(revisore_controlli.esegui(["prova"], str(self.copia))[1])

    def test_il_comando_chiesto_da_un_aiutante(self):
        self.coperto(safe_shell.run_allowed(self.copia, "python -m unittest tests.test_cade")["output"])


class AvvisiERichiesteTest(ConLaCasa):
    def test_avviso_del_mac(self):
        visti = []
        notifica_mac.manda(["osascript", "-e", f"display notification \"{INDIRIZZO}\" with title \"Casa\""],
                           lambda comando, **_: visti.append(comando))
        self.coperto(" ".join(visti[0]))

    def test_avviso_dove_non_c_e_il_mac(self):
        visti = []
        with mock.patch.object(notifica_mac, "_programma_telegram", return_value=["telegram"]), \
                contextlib.redirect_stderr(io.StringIO()):
            notifica_mac._solo_telegram("Casa", INDIRIZZO, lambda comando, **_: visti.append(comando), {})
        self.coperto(" ".join(visti[0]))

    def test_telegram(self):
        visti = []

        def apri(richiesta, timeout):
            visti.append(json.loads(richiesta.data)["text"])
            return io.BytesIO(b'{"ok": true}')
        ambiente = {"TELEGRAM_BOT_TOKEN": "1" * 9 + ":" + "a" * 30, "TELEGRAM_CHAT_ID": "12345"}
        self.assertEqual(telegram_notifica.invia("Casa", f"rossa: {INDIRIZZO}", ambiente, apri), "")
        self.coperto(visti[0])

    def test_corpo_di_una_richiesta_della_casa(self):
        corpo = qa_tools._pr_body_sezioni("Fa una cosa", None, {"passed": False, "output": f"rossa: {INDIRIZZO}"}, None,
                                          "ordine", "ramo")
        self.coperto(corpo)
        self.assertIn("rossa: ", corpo)

    def test_corpo_della_promozione(self):
        visti = []

        def esegui(cmd, **_):
            visti.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, "[]", "")
        with mock.patch.object(promozione_pr.promozione_elenco, "modifiche", return_value=[f"Per: {INDIRIZZO}"]):
            promozione_pr.assicura(self.copia, esegui)
        self.coperto(" ".join(visti[-1]))


if __name__ == "__main__":
    unittest.main()
