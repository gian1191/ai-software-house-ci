"""Ogni giro della pulizia tutta lascia una riga nel registro, anche quando nessuna fase fa niente."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import pulizia_tutta


class RegistroGiroTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cwd = Path(self.tmp.name)
        subprocess.run(["git", "init", "-q", str(self.cwd)], check=True)

    def registro(self) -> str:
        percorso = self.cwd / "runs" / "pulizia-automatica.log"
        return percorso.read_text(encoding="utf-8") if percorso.exists() else ""

    def test_giro_senza_novita_scrive_una_riga(self):
        fasi = [("a", lambda *_: []), ("b", lambda *_: [])]
        originale = pulizia_tutta.FASI
        pulizia_tutta.FASI = fasi
        self.addCleanup(setattr, pulizia_tutta, "FASI", originale)
        pulizia_tutta.main(["--esegui", "--cwd", str(self.cwd)])
        self.assertIn("giro pulizia: 2 fasi, 0 con novità, 0 non riuscite", self.registro())

    def test_fase_rotta_finisce_nel_registro(self):
        def rotta(*_):
            raise RuntimeError("boom")
        originale = pulizia_tutta.FASI
        pulizia_tutta.FASI = [("a", lambda *_: ["x"]), ("rotta", rotta)]
        self.addCleanup(setattr, pulizia_tutta, "FASI", originale)
        pulizia_tutta.main(["--esegui", "--cwd", str(self.cwd)])
        testo = self.registro()
        self.assertIn("1 con novità, 1 non riuscite", testo)
        self.assertIn("fase rotta non riuscita: boom", testo)

    def test_anteprima_non_scrive_il_registro(self):
        originale = pulizia_tutta.FASI
        pulizia_tutta.FASI = [("a", lambda *_: [])]
        self.addCleanup(setattr, pulizia_tutta, "FASI", originale)
        pulizia_tutta.main(["--cwd", str(self.cwd)])
        self.assertEqual(self.registro(), "")

    def test_fasi_che_c_erano_nella_pulizia_vecchia(self):
        nomi = [nome for nome, _ in pulizia_tutta.FASI]
        for atteso in ("sviluppo rosso", "promozione", "rami locali già in main", "rami locali inutili",
                       "copertura non peggiora", "ordini non pronti", "cartelle runs/ senza ramo", "tetto di runs/"):
            self.assertIn(atteso, nomi)


class FasiRimesseTest(unittest.TestCase):
    """Le due fasi della vecchia pulizia: senza --esegui non fanno niente, con --esegui lanciano il modulo e registrano."""

    def prova(self, fase, modulo):
        self.assertEqual(fase(Path("."), "oggi", False, None), [])
        with mock.patch.object(modulo, "passo", return_value=["riga"]) as passo, \
                mock.patch.object(pulizia_tutta.pulizia_automatica, "registra") as registra, \
                mock.patch.object(pulizia_tutta.pulizia_automatica, "_run", return_value="esito") as run:
            self.assertEqual(fase(Path("."), "oggi", True, None), ["riga"])
            comando = passo.call_args.args[1]
            self.assertEqual(comando(["git", "status"]), "esito")
        run.assert_called_once()
        registra.assert_called_once_with(Path("."), ["riga"])

    def test_fase_sviluppo_rosso(self):
        from tools import sviluppo_rosso
        self.prova(pulizia_tutta._fase_sviluppo_rosso, sviluppo_rosso)

    def test_fase_copertura(self):
        from tools import copertura_non_peggiora
        self.prova(pulizia_tutta._fase_copertura, copertura_non_peggiora)
