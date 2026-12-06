"""Blocchi e code: registro dei temi, avviso di attesa, un solo push per ramo, avviso sovrapposizioni con nomi."""
import json
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from tools import avviso_attesa, push_unico, registro_temi, sovrapposizioni


class RegistroTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.radice = Path(d.name)

    def test_scrive_legge_e_dimentica_i_vecchi(self):
        registro_temi.scrivi("uno", "Nomi chiari", ["a.py", "a.py", "b.py"], self.radice, adesso=1000)
        self.assertEqual(registro_temi.leggi("uno", self.radice, adesso=1100)["file"], ["a.py", "b.py"])
        self.assertIsNone(registro_temi.leggi("uno", self.radice, adesso=1000 + 4 * 86400))
        self.assertIsNone(registro_temi.leggi("manca", self.radice))
        self.assertEqual(registro_temi.dichiarati(self.radice, adesso=1100), {"uno": {"a.py", "b.py"}})

    def test_chi_e_tema_non_valido(self):
        registro_temi.scrivi("uno", "Nomi chiari", ["a.py"], self.radice)
        self.assertEqual(registro_temi.chi("uno", self.radice), "tema uno (thread «Nomi chiari»)")
        self.assertEqual(registro_temi.chi("due", self.radice), "tema due")
        with self.assertRaises(ValueError):
            registro_temi.percorso("../x", self.radice)

    def test_file_rovinato_non_rompe(self):
        voce = registro_temi.percorso("uno", self.radice)
        voce.parent.mkdir(parents=True)
        voce.write_text("non json")
        self.assertIsNone(registro_temi.leggi("uno", self.radice))

    def test_cli(self):
        self.assertEqual(registro_temi.main([]), 2)
        self.assertEqual(registro_temi.main(["chi", "zzz-mai-visto"]), 0)


class AvvisoTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.radice = Path(d.name)

    def test_tre_righe_e_una_volta_sola(self):
        mandati = []
        for _ in range(2):
            avviso_attesa.avvisa("k", "Il land «x»", "il land di «y»", "Riparte da solo.", self.radice,
                                 manda=lambda t, x: mandati.append((t, x)))
        self.assertEqual(len(mandati), 1)
        self.assertEqual(len(mandati[0][1].splitlines()), 3)
        self.assertTrue(mandati[0][1].startswith("Il land «x» aspetta."))

    def test_dopo_mezz_ora_si_rimanda_e_errori_non_escono(self):
        self.assertTrue(avviso_attesa.da_mandare("k", self.radice, adesso=10_000_000))
        self.assertFalse(avviso_attesa.da_mandare("k", self.radice, adesso=10_000_100))
        self.assertTrue(avviso_attesa.da_mandare("k", self.radice, adesso=10_000_000 + 31 * 60))
        def rotto(t, x):
            raise RuntimeError("no")
        self.assertFalse(avviso_attesa.avvisa("nuova", "a", "b", "c", self.radice, manda=rotto))
        self.assertEqual(avviso_attesa.main([]), 2)


def gh_finto(giri):
    def esegui(comando, **kw):
        return subprocess.CompletedProcess(comando, 0, stdout=json.dumps(giri), stderr="")
    return esegui


class PushUnicoTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.radice = Path(d.name)
        self.lanci = []
        self.avvisi = []

    def script(self, comando, **kw):
        self.lanci.append(comando)
        return subprocess.CompletedProcess(comando, 0, stdout="candidata: " + "a" * 40 + "\npr: 5\nok", stderr="")

    def proteggi(self, albero, giri):
        return push_unico.proteggi(self.script, ["script"], albero, "casa/x", self.radice, gh=gh_finto(giri),
                                   avvisa=lambda *a, **k: self.avvisi.append(a))

    def adesso(self):
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    def test_senza_giri_in_corso_invia_e_ricorda(self):
        r = self.proteggi("t1", [])
        self.assertEqual(r.returncode, 0)
        self.assertEqual(len(self.lanci), 1)

    def test_giro_in_corso_e_albero_nuovo_aspetta_senza_inviare(self):
        giri = [{"status": "in_progress", "headSha": "abcdef123456", "createdAt": self.adesso()}]
        r = self.proteggi("t1", giri)
        self.assertEqual(r.returncode, push_unico.IN_ATTESA)
        self.assertEqual(self.lanci, [])
        self.assertIn("abcdef12", r.stderr)
        self.assertEqual(len(self.avvisi), 1)

    def test_stesso_albero_gia_inviato_si_legge_anche_con_giro_in_corso(self):
        self.proteggi("t1", [])
        giri = [{"status": "in_progress", "headSha": "abcdef123456", "createdAt": self.adesso()}]
        r = self.proteggi("t1", giri)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(len(self.lanci), 2)

    def test_giro_vecchio_o_finito_non_blocca(self):
        vecchio = [{"status": "in_progress", "headSha": "a", "createdAt": "2020-01-01T00:00:00Z"}]
        finito = [{"status": "completed", "headSha": "a", "createdAt": self.adesso()}]
        self.assertEqual(self.proteggi("t1", vecchio).returncode, 0)
        self.assertEqual(self.proteggi("t2", finito).returncode, 0)

    def test_github_che_tace_non_blocca(self):
        def rotto(comando, **kw):
            raise OSError("gh manca")
        self.assertIsNone(push_unico.giro_in_corso("casa/x", rotto))
        self.assertIsNone(push_unico.giro_in_corso("casa/x", lambda c, **k: subprocess.CompletedProcess(c, 1, stdout="", stderr="")))
        self.assertIsNone(push_unico.giro_in_corso("casa/x", lambda c, **k: subprocess.CompletedProcess(c, 0, stdout="boh", stderr="")))

    def test_script_senza_candidata_non_segna_inviato(self):
        def vuoto(comando, **kw):
            self.lanci.append(comando)
            return subprocess.CompletedProcess(comando, 1, stdout="", stderr="no")
        push_unico.proteggi(vuoto, ["s"], "t1", "casa/x", self.radice, gh=gh_finto([]), avvisa=lambda *a, **k: None)
        giri = [{"status": "queued", "headSha": "bbbbbbbb", "createdAt": self.adesso()}]
        r = self.proteggi("t1", giri)
        self.assertEqual(r.returncode, push_unico.IN_ATTESA)


class SovrapposizioniNomiTest(unittest.TestCase):
    def test_file_dichiarati_si_uniscono_e_i_nomi_compaiono(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        radice = Path(d.name)
        registro_temi.scrivi("uno", "Nomi chiari", ["comune.py"], radice)
        registro_temi.scrivi("due", "Altro", ["comune.py", "solo.py"], radice)
        lavori = sovrapposizioni.con_dichiarati({}, registro_temi.dichiarati(radice))
        righe = sovrapposizioni.con_nomi(sovrapposizioni.avvisi(lavori, "due"), radice)
        self.assertEqual(righe, ["attenzione: comune.py lo tocca anche tema uno (thread «Nomi chiari»)"])
        unito = sovrapposizioni.con_dichiarati({"tema uno": ("ai/uno", {"x.py"})}, {"uno": {"y.py"}})
        self.assertEqual(unito["tema uno"][1], {"x.py", "y.py"})


if __name__ == "__main__":
    unittest.main()
