"""workspace.py: i rami rari (ripresa di sessione, finestre di codice, blocchi di modifica, controlli statici)."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import workspace as ws


def g(cwd, *a):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout


def nuovo_repo(radice: Path) -> Path:
    repo = radice / "repo"
    repo.mkdir()
    g(repo, "init", "-q", "-b", "main")
    g(repo, "config", "user.email", "t@t")
    g(repo, "config", "user.name", "t")
    (repo / "a.py").write_text("x = 1\n")
    g(repo, "add", "-A")
    g(repo, "commit", "-qm", "uno")
    return repo


class WorktreeTest(unittest.TestCase):
    def test_ripresa_con_worktree_gia_presente_e_origin(self):
        with tempfile.TemporaryDirectory() as t:
            radice = Path(t)
            repo = nuovo_repo(radice)
            origin = radice / "origin.git"
            g(radice, "clone", "-q", "--bare", str(repo), str(origin))
            g(repo, "remote", "add", "origin", str(origin))
            wt = radice / "wt"
            primo = ws.prepare_worktree(repo, wt, "ai/x", "main")
            self.assertEqual(primo["reused"], False)
            self.assertEqual(primo["base"], "main")
            secondo = ws.prepare_worktree(repo, wt, "ai/x", "main")
            self.assertTrue(secondo["reused"])
            self.assertEqual(secondo["base_sha"], primo["base_sha"])

    def test_cartella_rotta_viene_ricreata(self):
        with tempfile.TemporaryDirectory() as t:
            repo = nuovo_repo(Path(t))
            wt = Path(t) / "wt"
            wt.mkdir()
            (wt / ".git").write_text("gitdir: /non/esiste\n")
            def ricrea_davvero(progetto, cartella, ramo, _lancia):
                (cartella / ".git").unlink()
                cartella.rmdir()
                g(progetto, "worktree", "add", "-q", "-B", ramo, str(cartella))

            with mock.patch.object(ws.ricrea_cartella_lavoro, "sana", return_value=False), \
                    mock.patch.object(ws.ricrea_cartella_lavoro, "ricrea", side_effect=ricrea_davvero) as ricrea:
                risultato = ws.prepare_worktree(repo, wt, "ai/x", "main")
            ricrea.assert_called_once_with(repo, wt, "ai/x", ws._come_lancia_git)
            self.assertTrue(risultato["reused"])


class FinestreTest(unittest.TestCase):
    def test_finestre_vicine_si_fondono(self):
        righe = [f"riga {i}\n" for i in range(30)]
        righe[5], righe[8], righe[25] = "ago\n", "ago\n", "ago\n"
        self.assertEqual(ws._windows(righe, ["ago"], 2), [(3, 11), (23, 28)])

    def test_python_non_valido_non_ha_definizioni(self):
        self.assertEqual(ws.python_definitions("def (:\n"), [])

    def test_finestre_per_definizione_si_fondono(self):
        testo = "def a():\n    ago = 1\n    ago = 2\n\n\ndef b():\n    ago = 3\n"
        righe = testo.splitlines(keepends=True)
        finestre = ws._definition_windows(righe, testo, ["ago"], 1)
        self.assertEqual(finestre[0][0], 0)
        self.assertEqual(len(finestre), 2)
        testo2 = "x = 1\nago = 2\nago = 3\n"
        self.assertEqual(len(ws._definition_windows(testo2.splitlines(keepends=True), testo2, ["ago"], 1)), 1)


class ContestoTest(unittest.TestCase):
    def test_pdf_non_leggibile_pdf_leggibile_e_file_binario(self):
        with tempfile.TemporaryDirectory() as t:
            wt = Path(t)
            (wt / "a.pdf").write_bytes(b"%PDF")
            (wt / "b.pdf").write_bytes(b"%PDF")
            (wt / "c.bin").write_bytes(b"\xff\xfe\x00\x80")
            (wt / "d.txt").write_text("ciao\n")
            with mock.patch("tools.to_markdown.pdf_to_markdown", side_effect=lambda p: None if p.name == "a.pdf" else "testo pdf"):
                testo = ws.build_code_context(wt, ["a.pdf", "b.pdf", "c.bin", "d.txt", "manca.txt"], [])
        self.assertIn("PDF non leggibile", testo)
        self.assertIn("testo pdf", testo)
        self.assertIn("ciao", testo)

    def test_file_grande_a_pezzi_con_budget_stretto(self):
        with tempfile.TemporaryDirectory() as t:
            wt = Path(t)
            (wt / "g.txt").write_text("".join(f"riga {i} ago\n" if i % 40 == 0 else f"riga {i}\n" for i in range(400)))
            (wt / "h.txt").write_text("".join(f"altra {i}\n" for i in range(400)))
            testo = ws.build_code_context(wt, ["g.txt", "h.txt"], ["ago"], budget=1200, whole_file_limit=100, radius=2)
        self.assertIn("righe", testo)
        self.assertLessEqual(len(testo), 1200 + 200)

    def test_contesto_troncato_nel_budget(self):
        with tempfile.TemporaryDirectory() as t:
            wt = Path(t)
            (wt / "g.txt").write_text("x" * 3000 + "\n")
            testo = ws.build_code_context(wt, ["g.txt"], [], budget=1000, whole_file_limit=10000)
        self.assertIn("contesto troncato", testo)


class RichiesteTest(unittest.TestCase):
    def test_leggi_cerca_e_errori(self):
        with tempfile.TemporaryDirectory() as t:
            wt = Path(t)
            (wt / "f.py").write_text("".join(f"riga {i}\n" for i in range(1, 11)))
            testo = ws.fulfil_requests(wt, [("read", "f.py", 3, 5), ("search", "f.py", "riga 7"),
                                            ("search", "f.py", "assente"), ("read", "manca.py", 1, 2),
                                            ("read", "../fuori.py", 1, 2)])
        self.assertIn("righe 3-5", testo)
        self.assertIn("(cerca 'riga 7')", testo)
        self.assertIn("'assente' non compare nel file", testo)
        self.assertIn("manca.py: file non trovato", testo)

    def test_richiesta_run_e_troncamento(self):
        with tempfile.TemporaryDirectory() as t:
            with mock.patch("tools.safe_shell.run_allowed", return_value={"output": "ok" * 100}):
                testo = ws.fulfil_requests(Path(t), [("run", "ls")], budget=50)
        self.assertIn("troncato", testo)

    def test_keyword_fallback(self):
        files = [{"path": "src/login.py"}, {"path": "src/altro.py"}]
        self.assertEqual(ws.keyword_fallback("sistema il login", files, limit=1), ["src/login.py"])


class BlocchiTest(unittest.TestCase):
    def test_ancora_senza_posizione_e_respinta(self):
        scarti = []
        reply = "FILE: a.py\nANCORA: x = 1\nnon una posizione\n>>>>>>> FINE\n"
        self.assertEqual(ws.parse_edits(reply, scarti), [])
        self.assertTrue(any("non ha la riga DOPO" in s for s in scarti))
        scarti2 = []
        ws.parse_edits("FILE: a.py\nANCORA: x = 1\n", scarti2)

    def test_salvataggio_file_nuovo_interrotto(self):
        corpo = "".join(f"riga {i}\n" for i in range(20))
        buono = f"FILE: nuovo.py\n<<<<<<< SEARCH\n=======\n{corpo}"
        chiuso, percorso, coda = ws.salvage_new_file(buono)
        self.assertEqual(percorso, "nuovo.py")
        self.assertTrue(chiuso.endswith(">>>>>>> REPLACE\n"))
        self.assertIn("riga 18", coda)
        self.assertIsNone(ws.salvage_new_file(None))
        self.assertIsNone(ws.salvage_new_file("niente blocchi"))
        self.assertIsNone(ws.salvage_new_file(buono + ">>>>>>> REPLACE\n"))
        self.assertIsNone(ws.salvage_new_file("FILE: a.py\n<<<<<<< SEARCH\nx\n=======\ny\n"))  # SEARCH non vuoto
        self.assertIsNone(ws.salvage_new_file("<<<<<<< SEARCH\n=======\n" + corpo))  # niente riga FILE
        self.assertIsNone(ws.salvage_new_file("FILE: a.py\n<<<<<<< SEARCH\nx"))  # niente separatore
        self.assertIsNone(ws.salvage_new_file("FILE: a.py\n<<<<<<< SEARCH\n=======\npoco\n"))


class SostituzioniTest(unittest.TestCase):
    def test_replace_una_volta(self):
        self.assertEqual(ws._replace_once("a\nb\n", "a\n", "z\n"), "z\nb\n")
        with self.assertRaises(ValueError):
            ws._replace_once("a\na\n", "a", "z")
        self.assertEqual(ws._replace_once("a  \nb\n", "a\nb", "z"), "z\n")  # spazi a fine riga
        self.assertIsNone(ws._replace_once("a  \nb\na  \nb\n", "a\nb\nc", "z"))
        self.assertIsNone(ws._replace_once("a  \nb\na  \nb\n", "a\nb", "z"))  # due corrispondenze
        self.assertEqual(ws._replace_once("    uno\n    due\n", "uno\ndue", "tre"), "    tre\n")  # rientro diverso

    def test_trimmed_e_loose(self):
        self.assertEqual(ws._trimmed("\n  a  \n\n"), ["a"])
        self.assertIsNone(ws._loose_match(["a\n"], "\n\n"))
        self.assertEqual(ws._loose_match(["x\n", "  a\n"], "a"), (1, 2))
        self.assertIsNone(ws._loose_match(["a\n", "a\n"], "a"))

    def test_fuzzy(self):
        codice = ["def calcola(a, b):\n", "    risultato = a + b\n", "    return risultato\n", "altro\n"]
        self.assertEqual(ws._fuzzy_match(codice, "def calcola(a, b):\n    risultato = a + b\n    return risultato!\n"), (0, 3))
        self.assertIsNone(ws._fuzzy_match(codice, ""))
        self.assertIsNone(ws._fuzzy_match(codice, "tutta un'altra cosa\ncompletamente\ndiversa da tutto"))
        doppio = ["identica riga di prova uno\n", "x\n", "identica riga di prova uno\n"]
        self.assertIsNone(ws._fuzzy_match(doppio, "identica riga di prova uno"))  # due candidati uguali: ambiguo

    def test_reindent(self):
        out = ws._reindent("  a\n\n    b\nc\n", "  a\n", "        a")
        self.assertEqual(out, "        a\n\n          b\n        c\n")
        self.assertEqual(ws._reindent("", "x", "x"), "")

    def test_indice_e_pezzo_piu_simile(self):
        self.assertEqual(ws.outline_of("nulla di nulla"), "")
        self.assertIn("1: def f():", ws.outline_of("def f():\n    pass\n"))
        self.assertEqual(ws.closest_snippet("a\nb\n", "   \n"), "")
        testo = "def f():\n    corpo_lungo_qui = 1\n    altro = 2\n"
        self.assertIn("corpo_lungo_qui", ws.closest_snippet(testo, "corpo_lungo_qui = 1\nmanca", python=True))
        self.assertIn("corpo_lungo_qui", ws.closest_snippet(testo, "corpo_lungo_qua = 1"))  # riga quasi uguale
        self.assertIn("Ecco le parti", ws.closest_snippet(testo, "zzzzzzzzzzzzzzzzzzz"))


class ApplicaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.wt = Path(self.tmp.name)

    def applica(self, edit, pending=None, protetti=()):
        pending = pending if pending is not None else ws._Pending()
        ws._apply_one(self.wt, edit, list(protetti), pending)
        return pending

    def test_percorso_protetto(self):
        with self.assertRaises(ValueError):
            self.applica(ws.Edit(".git/config", "", "x"), protetti=ws.DEFAULT_PROTECTED)

    def test_file_nuovo_secondo_pezzo_e_ripartenza(self):
        p = self.applica(ws.Edit("n.py", "", "a\nb\nc\nd\n"))
        self.assertEqual(p["n.py"], "a\nb\nc\nd\n")
        p = self.applica(ws.Edit("n.py", "", "e\nf\n"), pending=p)
        self.assertEqual(p["n.py"], "a\nb\nc\nd\ne\nf\n")  # si aggiunge in coda
        p = self.applica(ws.Edit("n.py", "", "a\nb\nc\nnuovo\n"), pending=p)
        self.assertEqual(p["n.py"], "a\nb\nc\nnuovo\n")  # ripartito dall'inizio

    def test_file_esistente_non_si_riscrive(self):
        (self.wt / "e.py").write_text("vecchio\n")
        with mock.patch.object(ws.sovrascrivibile, "si_puo_riscrivere", return_value=False), \
                mock.patch.object(ws.file_nuovo_sessione, "creato_dalla_sessione", return_value=False):
            with self.assertRaises(ValueError):
                self.applica(ws.Edit("e.py", "", "nuovo\n"))

    def test_sostituzione_su_file_mancante_e_non_corrispondente(self):
        with self.assertRaises(ValueError) as c:
            self.applica(ws.Edit("manca.py", "x", "y"))
        self.assertIn("non esiste", str(c.exception))
        (self.wt / "e.py").write_text("def f():\n    pass\n")
        with self.assertRaises(ValueError) as c:
            self.applica(ws.Edit("e.py", "def g():", "y"))
        self.assertIn("non corrisponde", str(c.exception))

    def test_blocchi_funzione(self):
        (self.wt / "m.py").write_text("def f():\n    return 1\n")
        (self.wt / "t.txt").write_text("testo\n")
        p = self.applica(ws.Edit("m.py", "", "def f():\n    return 2\n", funzione="f"))
        self.assertIn("return 2", p["m.py"])
        with self.assertRaises(ValueError) as c:
            self.applica(ws.Edit("manca.txt", "", "x", funzione="f"))
        self.assertIn("file nuovo", str(c.exception))
        with self.assertRaises(ValueError) as c:
            self.applica(ws.Edit("t.txt", "", "x", funzione="f"))
        self.assertIn("non è Python", str(c.exception))
        with self.assertRaises(ValueError) as c:
            self.applica(ws.Edit("m.py", "", "def f(:\n", funzione="f"))
        self.assertIn("non valido", str(c.exception))

    def test_blocchi_ancora(self):
        (self.wt / "m.py").write_text("a = 1\nb = 2\n")
        p = self.applica(ws.Edit("m.py", "", "c = 3\n", ancora="a = 1", posizione="DOPO"))
        self.assertIn("c = 3", p["m.py"])
        p = self.applica(ws.Edit("m.py", "", "z = 0\n", ancora="a = 1", posizione="PRIMA"))
        self.assertTrue(p["m.py"].startswith("z = 0"))
        p = self.applica(ws.Edit("m.py", "", "a = 9\n", ancora="a = 1", posizione="SOSTITUISCI"))
        self.assertIn("a = 9", p["m.py"])
        with self.assertRaises(ValueError):
            self.applica(ws.Edit("m.py", "", "x\n", ancora="non c'è", posizione="DOPO"))
        with self.assertRaises(ValueError):
            self.applica(ws.Edit("manca.py", "", "x\n", ancora="a", posizione="DOPO"))

    def test_riscritture_a_pezzi(self):
        (self.wt / "m.py").write_text("v\n")
        modifiche = [ws.Edit("m.py", "", "w\n"), ws.Edit("ignorata.py", "", "x\n"), ws.Edit("m.py", "cerca", "y\n")]
        scritti = ws.apply_rewrites(self.wt, modifiche, {"m.py"}, [])
        self.assertEqual(scritti, ["m.py"])
        with self.assertRaises(ValueError):
            ws.apply_rewrites(self.wt, [ws.Edit(".git/x", "", "z\n")], {".git/x"}, ws.DEFAULT_PROTECTED)


class ProveETest(unittest.TestCase):
    def test_test_interrotti_per_tempo(self):
        with tempfile.TemporaryDirectory() as t, mock.patch("tools.load_guard.slot"):
            r = ws.run_tests(Path(t), "sleep 5", timeout=1)
        self.assertEqual((r["passed"], r["exit_code"]), (False, None))
        self.assertIn("interrotti", r["output"])

    def test_test_rossi_con_stderr(self):
        with tempfile.TemporaryDirectory() as t, mock.patch("tools.load_guard.slot"):
            r = ws.run_tests(Path(t), "echo fuori; echo errore 1>&2; exit 3")
        self.assertFalse(r["passed"])
        self.assertIn("errore", r["output"])
        self.assertIn("failures", r)


class StaticiTest(unittest.TestCase):
    def test_nomi_di_primo_livello(self):
        import ast
        self.assertIsNone(ws._top_level_names(ast.parse("def __getattr__(n): pass")))
        self.assertIsNone(ws._top_level_names(ast.parse("from x import *")))
        self.assertEqual(ws._top_level_names(ast.parse("import a.b as c\nx = 1\nclass K: pass")), {"c", "x", "K"})

    def test_problemi_statici(self):
        with tempfile.TemporaryDirectory() as t:
            repo = nuovo_repo(Path(t))
            base = g(repo, "rev-parse", "HEAD").strip()
            (repo / "lib.py").write_text("def esiste():\n    pass\n")
            (repo / "rotto_lib.py").write_text("def (:\n")
            (repo / "usa.py").write_text("import lib\nimport rotto_lib\nlib.esiste()\nlib.manca()\nrotto_lib.x()\n")
            (repo / "sintassi.py").write_text("def (:\n")
            g(repo, "add", "-A")
            g(repo, "commit", "-qm", "due")
            problemi = ws.static_problems(repo, base)
        self.assertEqual(len(problemi), 3)
        self.assertTrue(any("lib.manca non esiste" in p for p in problemi))
        self.assertTrue(any("errore di sintassi" in p for p in problemi))

    def test_comandi_di_installazione(self):
        with tempfile.TemporaryDirectory() as t:
            repo = nuovo_repo(Path(t))
            base = g(repo, "rev-parse", "HEAD").strip()
            (repo / "requirements.txt").write_text("x\n")
            (repo / "web").mkdir()
            (repo / "web" / "package.json").write_text("{}")
            g(repo, "add", "-A")
            g(repo, "commit", "-qm", "dip")
            scorta = Path(t) / "scorta"
            # K40: la casa scarica da fuori (qui finta), il recinto installa dalla scorta senza rete.
            toppa = mock.patch.object(ws.scarico_pacchetti, "scarica", return_value=scorta)
            toppa.start()
            self.addCleanup(toppa.stop)
            comando = ws.install_command(repo, base, {"command": "python3 -m unittest"})
            self.assertIn(f"pip install -q --isolated --no-index --find-links {scorta / 'pip'} "
                          f"--only-binary=:all: -r {scorta / 'fogli' / 'requirements.txt'}", comando)
            self.assertIn("--ignore-scripts", comando)
            self.assertIn("npm install --offline", comando)
            self.assertTrue(ws.install_command(repo, base, {"install": "make dip"}).endswith("; make dip"))
            solo_js = ws.install_command(repo, base, {"command": "npm test"})
            self.assertNotIn("pip", solo_js)
            self.assertIsNone(ws.install_command(repo, g(repo, "rev-parse", "HEAD").strip(), {}))


def setUpModule():
    # Comandi veri: sul Mac dentro il recinto (K03), dove manca solo per le prove senza.
    from tests.recinto_finto import senza_recinto_dove_manca
    senza_recinto_dove_manca()


class UsciteRareTest(unittest.TestCase):
    def test_percorso_che_porta_fuori_dal_progetto(self):
        with tempfile.TemporaryDirectory() as t:
            radice = Path(t).resolve()
            with self.assertRaisesRegex(ValueError, "porta fuori dal progetto"):
                ws._senza_link("../fuori.txt", radice)

    def test_versione_npm_che_non_e_testo_non_e_ammessa(self):
        for valore in (3, None, ["1.0.0"]):
            self.assertTrue(ws._versione_npm_non_ammessa(valore), valore)

    def test_niente_da_scaricare_niente_installazione(self):
        with tempfile.TemporaryDirectory() as t:
            lavoro = Path(t).resolve()
            (lavoro / "requirements.txt").write_text("six==1.16.0\n")
            with mock.patch.object(ws, "git", return_value="requirements.txt\n"), \
                    mock.patch.object(ws.scarico_pacchetti, "scarica") as scarica:
                self.assertIsNone(ws.install_command(lavoro, "abc", {"command": "npm test"}))
        scarica.assert_not_called()


if __name__ == "__main__":
    unittest.main()
