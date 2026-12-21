"""Il blocco sulle righe scoperte: al land misura in locale, alla promozione legge Sonar."""
import contextlib
import io
import os
import subprocess
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from tests.test_sonar_copertura_ambiente import con_recinto_finto
from tools import promuovi
from tools import sonar_copertura as sc


# K07: --senza-prove, --senza-ci e --accetto-peggioramento valgono solo con il foglio di emergenza recente:
# queste prove guardano cosa fanno le opzioni, quindi il foglio c'è (finto).
_EMERGENZA = mock.patch.object(promuovi, "emergenza_recente", return_value=True)


def setUpModule():
    _EMERGENZA.start()


def tearDownModule():
    _EMERGENZA.stop()

PROVA = ("import unittest\nfrom tools import conto\n\n\nclass T(unittest.TestCase):\n"
         "    def test_positivo(self):\n        self.assertEqual(conto.segno(2), 1)\n")
CODICE = "def segno(n):\n    if n > 0:\n        return 1\n    return -1\n"


class LandDaVero(unittest.TestCase):
    """Un repository vero con git, unittest e coverage veri: il blocco deve scattare sulla riga scoperta."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.radice = Path(tmp.name).resolve()
        ambiente = mock.patch.dict(os.environ, {"LOAD_GUARD_OFF": "1"})
        ambiente.start()
        self.addCleanup(ambiente.stop)
        con_recinto_finto(self, vero=True)  # B42: la misura passa dal recinto, che non c'è dappertutto
        self.git("init", "-q", "-b", "main")
        self.scrivi("tools/__init__.py", "")
        self.scrivi("tests/__init__.py", "")
        self.scrivi(promuovi.MANIFESTO, "tools/\ntests/\n")  # si misura nella copia pubblica (G21)
        self.salva("base")
        self.git("tag", "base")

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=p", "-c", "user.email=p@example.com", "-c", "commit.gpgsign=false",
                        *args], cwd=self.radice, check=True, capture_output=True)

    def scrivi(self, nome, testo):
        file = self.radice / nome
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(testo, encoding="utf-8")

    def salva(self, messaggio):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", messaggio)

    def motivo(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return sc.motivo_righe_nuove(self.radice, "base")

    def test_una_riga_scoperta_blocca_e_con_la_prova_passa(self):
        self.scrivi("tools/conto.py", CODICE)
        self.scrivi("tests/test_conto.py", PROVA)
        self.salva("con un buco")
        motivo = self.motivo()
        self.assertIn("tools/conto.py:4", motivo)
        self.assertNotIn("tools/conto.py:3", motivo)
        self.scrivi("tests/test_conto.py", PROVA + "\n    def test_negativo(self):\n"
                    "        self.assertEqual(conto.segno(-2), -1)\n")
        self.salva("buco chiuso")
        self.assertIsNone(self.motivo())

    def test_file_mai_eseguito_dalle_prove(self):
        self.scrivi("tools/conto.py", CODICE)
        self.scrivi("tools/vuoto.py", '"""Solo presentazione."""\n')
        self.scrivi("tests/test_conto.py", "# conto vuoto\nimport unittest\n\n\nclass T(unittest.TestCase):\n"
                    "    def test_x(self):\n        self.assertTrue(True)\n")
        self.salva("nominato ma non eseguito")
        motivo = self.motivo()
        self.assertIn("tools/conto.py (mai eseguito", motivo)
        self.assertNotIn("vuoto.py", motivo)

    def test_senza_nessuna_prova_blocca(self):
        self.scrivi("tools/conto.py", CODICE)
        self.salva("senza prove")
        self.assertIn("tools/conto.py (mai eseguito", self.motivo())

    def test_prove_rosse_bloccano(self):
        self.scrivi("tools/conto.py", CODICE)
        self.scrivi("tests/test_conto.py", PROVA.replace("(2), 1", "(2), 7"))
        self.salva("rossa")
        self.assertIn("falliscono", self.motivo())

    def test_solo_documenti_o_prove_non_misura_niente(self):
        self.scrivi("docs/a.md", "ciao\n")
        self.scrivi("tests/test_a.py", "x = 1\n")
        self.salva("niente codice")
        self.assertIsNone(sc.motivo_righe_nuove(self.radice, "base", misura=self.fail))

    def test_base_sconosciuta_blocca(self):
        self.assertIn("git non mi dà", sc.motivo_righe_nuove(self.radice, "non-esiste"))


class Misura(unittest.TestCase):
    def setUp(self):
        con_recinto_finto(self)  # B42: la misura passa dal recinto

    def misura(self, *esiti):
        risposte = iter(types.SimpleNamespace(returncode=c, stdout=o, stderr="") if o != "manca"
                        else types.SimpleNamespace(returncode=c, stdout="", stderr="No module named coverage")
                        for c, o in esiti)
        with mock.patch.dict(os.environ, {"LOAD_GUARD_OFF": "1"}):
            return sc.misura_locale(Path("."), ["tests.x"], esegui=lambda *a, **k: next(risposte))

    def test_coverage_mancante(self):
        with self.assertRaisesRegex(sc.CoperturaNonLetta, "manca coverage"):
            self.misura((1, "manca"))

    def test_nessun_dato(self):
        self.assertEqual(self.misura((0, ""), (1, "No data to report.")), {})

    def test_rapporto_non_scritto(self):
        with self.assertRaisesRegex(sc.CoperturaNonLetta, "non ha scritto"):
            self.misura((0, ""), (1, "boh"))

    def test_file_con_errore_di_sintassi_conta(self):
        with tempfile.TemporaryDirectory() as t:
            file = Path(t) / "x.py"
            file.write_text("def (:\n", encoding="utf-8")
            self.assertTrue(sc.ha_istruzioni(file))


class RigaDiComando(unittest.TestCase):
    def test_il_buco_ferma_anche_con_sonar_verde(self):
        with mock.patch.object(sc, "motivo_land", return_value=None), \
                mock.patch.object(sc, "motivo_righe_nuove", return_value="tools/x.py:3"), \
                mock.patch.dict(os.environ, {"SONAR_CORREZIONE": "1"}), \
                contextlib.redirect_stdout(io.StringIO()) as uscita:
            self.assertEqual(sc.main(["land", "origin/sviluppo"]), 1)
        self.assertIn("tools/x.py:3", uscita.getvalue())


def sonar_finto(pagine, righe):
    def chiedi(_token, percorso, **parametri):
        if percorso == "sources/lines":
            return {"sources": righe}
        return pagine[parametri["p"] - 1]
    return chiedi


def pagina(totale, *file):
    return {"paging": {"total": totale}, "components": [
        {"key": f"p:{nome}", "path": nome, "measures": [{"metric": "new_uncovered_lines", "periods": [{"value": str(q)}]}]}
        for nome, q in file]}


class Promozione(unittest.TestCase):
    RIGHE = [{"line": 87, "isNew": True, "lineHits": 0}, {"line": 3, "isNew": False, "lineHits": 0},
             {"line": 4, "isNew": True, "lineHits": 1}]

    def test_elenca_file_e_riga_anche_oltre_la_prima_pagina(self):
        pagine = [pagina(501, ("tools/a.py", 0)), pagina(501, ("tools/b.py", 1))]
        with mock.patch.object(sc, "_chiedi", side_effect=sonar_finto(pagine, self.RIGHE)):
            motivo = sc.righe_scoperte("t", "687")
        self.assertIn("1 righe nuove scoperte", motivo)
        self.assertIn("tools/b.py:87", motivo)
        self.assertNotIn("tools/b.py:3", motivo)

    def test_senza_numeri_di_riga_nomina_il_file(self):
        with mock.patch.object(sc, "_chiedi", side_effect=sonar_finto([pagina(1, ("tools/b.py", 2))], [])):
            self.assertIn("tools/b.py (2 righe)", sc.righe_scoperte("t", "687"))

    def test_nessun_buco(self):
        with mock.patch.object(sc, "_chiedi", side_effect=sonar_finto([pagina(1, ("tools/b.py", 0))], [])):
            self.assertIsNone(sc.righe_scoperte("t", "687"))

    def test_risposta_strana_blocca(self):
        with mock.patch.object(sc, "_chiedi", return_value={}):
            with self.assertRaises(sc.CoperturaNonLetta):
                sc.righe_scoperte("t", "687")

    def test_elenco_lungo_tagliato(self):
        self.assertIn("e altre 5", sc._elenco([str(i) for i in range(sc.ELENCO_MASSIMO + 5)]))

    def test_promuovi_si_ferma_anche_senza_prove(self):
        def git(args, **_):
            return {"rev-parse": "aaa\n", "diff": " 1 file changed\n"}[args[0]]

        with mock.patch.object(sc, "carica_token", return_value="t"), \
                mock.patch.object(sc, "pr_sviluppo", return_value=("687", "aaa")), \
                mock.patch.object(sc, "copertura", return_value=100.0), \
                mock.patch.object(sc, "nuovi_problemi", return_value=None), \
                mock.patch.object(sc, "_chiedi", side_effect=sonar_finto([pagina(1, ("tools/b.py", 1))], self.RIGHE)), \
                mock.patch.object(promuovi, "albero_filtrato", return_value="bbb"), \
                mock.patch.object(promuovi, "_git", side_effect=git), \
                mock.patch.object(promuovi.ramo_cervello, "problema", return_value=None), \
                contextlib.redirect_stdout(io.StringIO()) as uscita:
            self.assertEqual(promuovi.main(["--pubblica", "--senza-prove"]), 0)
        self.assertIn("promozione NON fatta", uscita.getvalue())
        self.assertIn("tools/b.py:87", uscita.getvalue())


if __name__ == "__main__":
    unittest.main()
