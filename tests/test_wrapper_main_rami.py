"""I main() e i rami rari dei piccoli strumenti: pulizia_sessioni_superate, limite_claude_giro, test_mirati_land,
sync_skills_globali, doc_giro_settimanale, main_rosso. Tutto con finti comandi e cartelle temporanee."""
import io
import subprocess
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from tools import (doc_giro_settimanale, limite_claude_giro, main_rosso, pulizia_sessioni_superate,
                   sync_skills_globali, test_mirati_land)
from tools.prove_senza_suite import Scelta


def stampa():
    return mock.patch("sys.stdout", new_callable=io.StringIO)


class SessioniSuperate(unittest.TestCase):
    def test_passo_con_ufficio_e_main(self):
        esito = {"da_togliere": [{"session": "a", "motivo": "m"}, {"session": "b", "motivo": "m"}],
                 "spostate": ["a"], "restano": [{"session": "c", "motivo": "viva"}]}
        ufficio = mock.Mock()
        ufficio.summaries.return_value = []
        with tempfile.TemporaryDirectory() as tmp, mock.patch("tools.visual_office.Office", return_value=ufficio), \
                mock.patch.object(pulizia_sessioni_superate.sessioni_scartate, "elenco", return_value=set()), \
                mock.patch.object(pulizia_sessioni_superate.sessioni_superate_giro, "giro", return_value=esito) as giro, \
                mock.patch.object(pulizia_sessioni_superate.sessioni_superate, "in_main_git", return_value=True):
            registra = mock.Mock()
            righe = pulizia_sessioni_superate.passo(Path(tmp) / "runs", "20260101", applica=True, registra=registra)
            self.assertTrue(giro.call_args.args[2]("x"))
        self.assertEqual([r.split()[0] for r in righe], ["Tolgo", "Non", "Tengo"])
        registra.assert_called_once_with(righe)

    def test_main(self):
        with tempfile.TemporaryDirectory() as tmp, stampa() as out, \
                mock.patch.object(pulizia_sessioni_superate, "passo", return_value=[]):
            self.assertEqual(pulizia_sessioni_superate.main(["--cwd", tmp]), 0)
        self.assertIn("Niente da togliere.", out.getvalue())


class LimiteGiro(unittest.TestCase):
    def test_notifica_senza_osascript(self):
        limite_claude_giro.notifica_mac("ciao", esegui=mock.Mock(side_effect=FileNotFoundError))
        corri = mock.Mock()
        limite_claude_giro.notifica_mac("ciao", esegui=corri)
        self.assertEqual(corri.call_args.args[0][0], "osascript")

    def test_main(self):
        with stampa() as out, mock.patch.object(limite_claude_giro, "giro", return_value="nessuna pausa"):
            self.assertEqual(limite_claude_giro.main(["--esegui"]), 0)
        self.assertEqual(out.getvalue().strip(), "nessuna pausa")


class TestMiratiLand(unittest.TestCase):
    def esegui(self, scelta):
        with stampa() as out, mock.patch.object(test_mirati_land, "scelta", return_value=scelta), \
                mock.patch.object(test_mirati_land.subprocess, "run",
                                  return_value=subprocess.CompletedProcess([], 4)) as run:
            codice = test_mirati_land.main([])
        return codice, out.getvalue(), run

    def test_solo_documenti(self):
        codice, testo, run = self.esegui(None)
        self.assertEqual(codice, 0)
        self.assertIn("Solo documenti", testo)
        run.assert_not_called()

    def test_prove_mirate(self):
        codice, testo, run = self.esegui(Scelta(moduli=["a", "b"]))
        self.assertEqual(codice, 4)
        self.assertIn("tests.a tests.b", testo)
        self.assertNotIn("discover", run.call_args.args[0])

    def test_python_senza_prove_ferma(self):
        codice, testo, run = self.esegui(Scelta(bloccanti=["x.py"]))
        self.assertEqual((codice, "x.py" in testo), (1, True))
        run.assert_not_called()

    def test_niente_da_lanciare(self):
        codice, testo, run = self.esegui(Scelta(senza_prove=["a.txt"]))
        self.assertEqual((codice, "Nessuna prova" in testo), (0, True))
        run.assert_not_called()


class SyncSkill(unittest.TestCase):
    def test_testo_senza_frontmatter_chiuso(self):
        self.assertEqual(sync_skills_globali.render("niente"), "niente")
        # K05: un'intestazione aperta e mai chiusa non è chiara, quindi la skill non si copia
        self.assertIsNone(sync_skills_globali.render("---\nname: x\n"))

    def test_main_con_skill_saltata(self):
        with tempfile.TemporaryDirectory() as tmp, stampa() as out:
            sorg, dest = Path(tmp) / "s", Path(tmp) / "d"
            sorg.mkdir()
            (sorg / "a.md").write_text("---\nname: a\n---\ncorpo")
            (dest / "a").mkdir(parents=True)
            (dest / "a" / "SKILL.md").write_text("altra")
            self.assertEqual(sync_skills_globali.main(["--src", str(sorg), "--dest", str(dest)]), 0)
        self.assertIn("saltata a", out.getvalue())


class DocGiro(unittest.TestCase):
    def test_git_in_errore_e_main(self):
        with mock.patch.object(doc_giro_settimanale, "riferimento", return_value="HEAD"), \
                mock.patch.object(doc_giro_settimanale.subprocess, "run", side_effect=OSError):
            self.assertEqual(doc_giro_settimanale.commit_senza_documenti(Path(".")), [])
        with stampa() as out, mock.patch.object(doc_giro_settimanale, "giro", return_value=["a"] * 5):
            self.assertEqual(doc_giro_settimanale.main([]), 0)
        self.assertIn("vedi", out.getvalue())


class MainRosso(unittest.TestCase):
    def test_sha_di_main(self):
        ok = subprocess.CompletedProcess([], 0, "abc123\n", "")
        with mock.patch.object(main_rosso.subprocess, "run", return_value=ok):
            self.assertEqual(main_rosso.sha_origin_main(), "abc123")
        with mock.patch.object(main_rosso.subprocess, "run", side_effect=OSError):
            self.assertIsNone(main_rosso.sha_origin_main())
        ko = subprocess.CompletedProcess([], 1, "", "")
        with mock.patch.object(main_rosso.subprocess, "run", return_value=ko):
            self.assertIsNone(main_rosso.sha_origin_main())


if __name__ == "__main__":
    unittest.main()
