import contextlib
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import doc_obbligatoria, file_vietati, handover_documentazione as h


class HandoverDocumentazioneTest(unittest.TestCase):
    def test_senza_codice_o_con_documenti_non_scrive_niente(self):
        self.assertEqual(h.testo(7, ["skills/n8n.md"]), "")
        self.assertEqual(h.testo(7, ["tools/a.py", "docs/guida/x.md", "docs/architettura/x.md"]), "")

    def test_dice_cosa_manca_e_dove_metterlo(self):
        t = h.testo(666, ["tools/a.py", "tests/test_a.py"])
        self.assertIn("- tools/a.py", t)
        self.assertNotIn("test_a.py", t)
        self.assertIn("docs/architettura/pr-666-novita.md", t)
        self.assertIn("docs/guida/pr-666-novita.md", t)
        self.assertEqual(file_vietati.file_vietati(t), [])

    def test_chiede_solo_il_documento_che_manca(self):
        t = h.testo(5, ["tools/a.py", "docs/guida/02-come-si-usa.md"])
        self.assertIn("docs/architettura/pr-5-novita.md", t)
        self.assertNotIn("docs/guida/pr-5-novita.md", t)

    def test_i_file_proposti_bastano_a_sbloccare(self):
        proposti = [percorso.format(numero=5) for _, percorso, _ in h.DOCUMENTI]
        self.assertEqual(doc_obbligatoria.manca_documentazione(["tools/a.py", *proposti]), [])

    def test_aggiunge_dopo_il_primo_paragrafo_una_sola_volta(self):
        with tempfile.TemporaryDirectory() as tmp:
            ordine = Path(tmp) / "o.txt"
            ordine.write_text("SPIEGAZIONE SEMPLICE: x\n\nORDINE ORIGINALE", encoding="utf-8")
            self.assertTrue(h.aggiungi(ordine, 9, ["tools/a.py"]))
            self.assertFalse(h.aggiungi(ordine, 9, ["tools/a.py"]))
            t = ordine.read_text(encoding="utf-8")
            self.assertTrue(t.startswith("SPIEGAZIONE SEMPLICE: x\n\nPASSAGGIO DI CONSEGNE"))
            self.assertTrue(t.endswith("ORDINE ORIGINALE"))

    def test_da_riga_di_comando_legge_i_file_da_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)

            def git(*args):
                subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@t", *args],
                               cwd=repo, check=True, capture_output=True)

            git("init")
            git("commit", "--allow-empty", "-m", "base")
            git("branch", "base")
            (repo / "a.py").write_text("x = 1\n")
            git("add", "a.py")
            git("commit", "-m", "codice")
            ordine = repo / "o.txt"
            ordine.write_text("SPIEGAZIONE SEMPLICE: x\n\nfine", encoding="utf-8")
            with contextlib.chdir(tmp):
                self.assertEqual(h.main(["h", "scrivi", "3", "base", tmp, str(ordine)]), 0)
            self.assertIn("pr-3-novita.md", ordine.read_text(encoding="utf-8"))

    def test_rifiuta_un_ordine_fuori_dalla_cartella_di_lavoro(self):
        with tempfile.TemporaryDirectory() as tmp:
            ordine = Path(tmp) / "o.txt"
            ordine.write_text("intatto", encoding="utf-8")
            self.assertEqual(h.main(["h", "scrivi", "3", "base", tmp, str(ordine)]), 2)
            self.assertEqual(ordine.read_text(encoding="utf-8"), "intatto")

    def test_argomenti_sbagliati(self):
        self.assertEqual(h.main(["h"]), 2)


if __name__ == "__main__":
    unittest.main()
