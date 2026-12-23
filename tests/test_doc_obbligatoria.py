import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import doc_obbligatoria


class DocObbligatoriaTest(unittest.TestCase):
    def test_solo_codice_manca_tutto(self):
        frasi = doc_obbligatoria.manca_documentazione(["tools/x.py"])
        self.assertEqual(len(frasi), 1)
        self.assertIn("tecnica", frasi[0])
        self.assertIn("parole semplici", frasi[0])

    def test_con_i_due_documenti_va_bene(self):
        self.assertEqual(doc_obbligatoria.manca_documentazione(
            ["tools/x.py", "docs/architettura/05-qualita-e-rilascio.md", "docs/GUIDA_SEMPLICE.md"]), [])

    def test_manca_solo_la_guida(self):
        frasi = doc_obbligatoria.manca_documentazione(["orchestrator.py", "docs/ARCHITETTURA.md"])
        self.assertIn("parole semplici", frasi[0])
        self.assertNotIn("tecnica", frasi[0])

    def test_senza_codice_non_serve_niente(self):
        for file in (["docs/x.md"], ["tests/test_a.py"], ["tools/hooks/h.py"], ["runs/a.py"], []):
            self.assertEqual(doc_obbligatoria.manca_documentazione(file), [])

    def test_stesse_regole_dell_hook(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "hooks"))
        import documentazione
        for file in (["tools/x.py"], ["tools/x.py", "docs/GUIDA_SEMPLICE.md"], ["docs/a.md"], ["tests/t.py"], ["a.sh", "docs/architettura/a.md"]):
            hook = documentazione.decidi("tools/session_sync.sh land x", file)
            self.assertEqual(bool(hook), bool(doc_obbligatoria.manca_documentazione(file)), file)

    def test_base_non_valida_non_arriva_a_git(self):
        with mock.patch("subprocess.run") as run:
            for cattiva in ("--evil; rm", "-p", "a..b", "../x", ""):
                self.assertEqual(doc_obbligatoria.file_cambiati_da(cattiva), [], cattiva)
        run.assert_not_called()

    def main(self, *argomenti):
        with contextlib.redirect_stdout(io.StringIO()) as uscita:
            return doc_obbligatoria.main(["x", *argomenti]), uscita.getvalue()

    def test_esito_senza_modo_avviso(self):
        with mock.patch.object(doc_obbligatoria, "leggi_cambiati", return_value=["tools/x.py"]) as letti:
            for valore in ("", "avviso"):  # S24: la variabile di prima non spegne più niente
                with mock.patch.dict(os.environ, {"DOC_OBBLIGATORIA": valore}):
                    codice, testo = self.main()
                    self.assertEqual(codice, 1)
                    self.assertIn("manca la documentazione", testo)
            letti.assert_called_with("origin/main")
        with mock.patch.object(doc_obbligatoria, "leggi_cambiati", return_value=["docs/a.md"]):
            self.assertEqual(self.main("origin/sviluppo"), (0, ""))

    def test_se_git_non_risponde_e_rosso(self):
        with mock.patch.object(doc_obbligatoria.subprocess, "run", side_effect=OSError("git")):
            self.assertEqual(self.main("origin/sviluppo"), (1, doc_obbligatoria.NON_LETTO + "\n"))
        self.assertEqual(self.main("--richiesta")[0], 1)  # senza base

    def test_il_segno_sta_solo_nell_ultima_riga(self):
        leggi = doc_obbligatoria.leggi_segno
        for mancanti in ([], ["tecnica"], ["semplice"], ["tecnica", "semplice"]):
            segno = doc_obbligatoria.segno(mancanti)
            self.assertIn(segno, doc_obbligatoria.SEGNI)
            self.assertEqual(leggi(f"Verde per: x\n\n{doc_obbligatoria.SEGNO}{segno}\n"), segno)
        for testo in ("", "Verde per: x", "Guide mancanti: nessuna", "x\n\nGuide mancanti: boh", "x\n\nGuide mancanti: nessuna\naltro"):
            self.assertIsNone(leggi(testo), testo)

    def test_richiesta_verso_main_decide_il_segno(self):
        for messaggio, atteso, parola in (("x\n\nGuide mancanti: nessuna", 0, "a posto"), ("Promozione", 0, "non c'è il segno"),
                                          ("x\n\nGuide mancanti: semplice", 1, "parole semplici"), (None, 0, "non c'è il segno")):
            with self.subTest(messaggio=messaggio), mock.patch.dict(os.environ, {"BASE_REF": "main"}), \
                    mock.patch.object(doc_obbligatoria, "_git", return_value=messaggio):
                codice, testo = self.main("--richiesta", "a" * 40)
                self.assertEqual(codice, atteso)
                self.assertIn(parola, testo)

    def test_richiesta_verso_sviluppo_guarda_i_file_e_non_il_segno(self):
        with mock.patch.dict(os.environ, {"BASE_REF": "sviluppo"}), \
                mock.patch.object(doc_obbligatoria, "_git", return_value="tools/x.py\0") as git:
            self.assertEqual(self.main("--richiesta", "a" * 40)[0], 1)
        self.assertEqual(git.call_args.args[0][0], "diff")

    def test_su_un_repo_vero(self):
        with tempfile.TemporaryDirectory() as d:
            def g(*a):
                subprocess.run(["git", "-c", "user.email=a@b.c", "-c", "user.name=t", *a], cwd=d, check=True, capture_output=True)
            g("init", "-b", "main"); Path(d, "a.txt").write_text("1"); g("add", "."); g("commit", "-m", "uno")
            g("checkout", "-b", "x"); Path(d, "tools").mkdir(); Path(d, "tools", "n.py").write_text("x = 1\n")
            g("add", "."); g("commit", "-m", "due")
            self.assertEqual(doc_obbligatoria.file_cambiati_da("main", cwd=d), ["tools/n.py"])
            g("mv", "tools/n.py", "tools/perché.py"); g("commit", "-m", "tre")  # accenti e file spostati: nomi interi
            self.assertEqual(doc_obbligatoria.file_cambiati_da("main", cwd=d), ["tools/perché.py"])
            g("branch", "prima"); g("mv", "tools/perché.py", "nota.txt"); g("commit", "-m", "quattro")
            self.assertEqual(doc_obbligatoria.file_cambiati_da("prima", cwd=d), ["nota.txt", "tools/perché.py"])


if __name__ == "__main__":
    unittest.main()
