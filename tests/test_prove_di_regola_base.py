"""G17: l'elenco delle prove di regola lo decide la base, non il lavoro (git vero, repo finto).

Il lavoro può togliere la riga `# prova-di-regola` da una prova, o la prova intera: con la base nota il comando
se ne accorge e si ferma, a meno che la prova sia scritta, con il motivo, in tests/prove_di_regola_tolte.txt.
"""
from __future__ import annotations

import contextlib
import io
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import prove_di_regola

PROVA_VERDE = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_ok(self):\n        pass\n"
MARCATA = prove_di_regola.MARCA + "\n" + PROVA_VERDE


def _git(cartella: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cartella), *args], capture_output=True, text=True, check=True).stdout


def setUpModule():
    # K46: le prove di regola girano nel recinto; dove manca (Linux, fino a O05) lascia passare il comando
    from tests.recinto_finto import senza_recinto_dove_manca
    senza_recinto_dove_manca()


class ProveDiRegolaDallaBase(unittest.TestCase):
    def setUp(self):
        self.repo = Path(tempfile.mkdtemp(prefix="g17-regole-"))
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(self.repo)], check=False))
        subprocess.run(["git", "init", "-q", "-b", "sviluppo", str(self.repo)], check=True)
        for chiave, valore in (("user.email", "prova@example.invalid"), ("user.name", "Prova"), ("commit.gpgsign", "false")):
            _git(self.repo, "config", chiave, valore)
        self.scrivi({"tests/__init__.py": "", "tests/test_regola.py": MARCATA, "tests/test_altra.py": MARCATA,
                     "tests/test_normale.py": PROVA_VERDE,
                     # una marca solo dentro una riga non fa una prova di regola, né nella base né nel lavoro
                     "tests/test_finta.py": "x = '" + prove_di_regola.MARCA + "'\n" + PROVA_VERDE})
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-q", "-m", "base")
        _git(self.repo, "update-ref", "refs/remotes/origin/sviluppo", "HEAD")
        ambiente = {k: v for k, v in os.environ.items() if k != "RAMO_BASE"}
        pila = contextlib.ExitStack()
        self.addCleanup(pila.close)
        pila.enter_context(mock.patch.dict(os.environ, ambiente, clear=True))
        pila.enter_context(mock.patch.object(Path, "cwd", return_value=self.repo))

    def scrivi(self, file: dict[str, str]) -> None:
        for nome, testo in file.items():
            (self.repo / nome).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / nome).write_text(testo, encoding="utf-8")

    def lancia(self, *argv: str) -> tuple[int, str]:
        uscita = io.StringIO()
        with contextlib.redirect_stdout(uscita):
            codice = prove_di_regola.main(list(argv))
        return codice, uscita.getvalue()

    def test_la_base_vede_solo_le_prove_marcate(self):
        self.assertEqual(prove_di_regola.marcate_nella_base(self.repo, "origin/sviluppo"), {"test_altra", "test_regola"})

    def test_togliere_la_marca_ferma_con_il_nome_del_file(self):
        """Criterio di G17: il lavoro toglie la marca da una prova di regola → uscita 1 con il nome del file."""
        self.scrivi({"tests/test_regola.py": PROVA_VERDE})
        codice, testo = self.lancia("--base", "origin/sviluppo")
        self.assertEqual(codice, 1, testo)
        self.assertIn("questo lavoro toglie una prova di regola: tests/test_regola.py", testo)
        self.assertNotIn("test_altra", testo)

    def test_togliere_la_prova_intera_ferma(self):
        (self.repo / "tests" / "test_altra.py").unlink()
        codice, testo = self.lancia("--base", "origin/sviluppo")
        self.assertEqual(codice, 1, testo)
        self.assertIn("questo lavoro toglie una prova di regola: tests/test_altra.py", testo)

    def nella_base(self, file: dict[str, str]) -> None:
        """Un salvataggio nuovo sul ramo base (origin/sviluppo), arrivato dopo la partenza del lavoro (ramo «lavoro»)."""
        _git(self.repo, "checkout", "-q", "-b", "lavoro")
        _git(self.repo, "checkout", "-q", "sviluppo")
        self.scrivi(file)
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-q", "-m", "base nuova")
        _git(self.repo, "update-ref", "refs/remotes/origin/sviluppo", "HEAD")
        _git(self.repo, "checkout", "-q", "lavoro")

    def test_con_la_prova_scritta_fra_le_tolte_passa(self):
        """Con la prova scritta (e il motivo) in tests/prove_di_regola_tolte.txt della base, approvata prima → passa."""
        self.nella_base({"tests/prove_di_regola_tolte.txt": "# file e motivo\n\ntests/test_regola.py   non guarda più tutto il progetto\n"})
        self.scrivi({"tests/test_regola.py": PROVA_VERDE})
        codice, testo = self.lancia("--base", "origin/sviluppo")
        self.assertEqual(codice, 0, testo)
        self.assertIn("Prova di regola tolta per scelta: tests/test_regola.py (non guarda più tutto il progetto)", testo)
        self.assertIn("Prove di regola: tests.test_altra", testo)
        self.assertNotIn("tests.test_regola", testo)

    def test_fra_le_tolte_senza_motivo_non_vale(self):
        self.nella_base({"tests/prove_di_regola_tolte.txt": "tests/test_regola.py\n"})
        self.scrivi({"tests/test_regola.py": PROVA_VERDE})
        codice, testo = self.lancia("--base", "origin/sviluppo")
        self.assertEqual(codice, 1, testo)
        self.assertIn("questo lavoro toglie una prova di regola: tests/test_regola.py", testo)
        self.assertIn("manca il motivo", testo)

    def test_la_riga_scritta_dallo_stesso_lavoro_non_vale(self):
        """G45 (1): il lavoro scrive la riga fra le tolte e toglie la marca nello stesso momento → si ferma e lo dice."""
        self.scrivi({"tests/test_regola.py": PROVA_VERDE,
                     "tests/prove_di_regola_tolte.txt": "tests/test_regola.py   me la tolgo da solo\n"})
        codice, testo = self.lancia("--base", "origin/sviluppo")
        self.assertEqual(codice, 1, testo)
        self.assertIn("questo lavoro toglie una prova di regola: tests/test_regola.py", testo)
        self.assertIn("la riga va approvata prima, con una richiesta a parte", testo)
        self.assertNotIn("tolta per scelta", testo)

    def test_la_riga_scritta_dallo_stesso_lavoro_e_salvata_non_vale(self):
        """G45 (1): anche con la riga salvata in un commit del lavoro conta solo la base."""
        _git(self.repo, "checkout", "-q", "-b", "lavoro")
        self.scrivi({"tests/test_regola.py": PROVA_VERDE,
                     "tests/prove_di_regola_tolte.txt": "tests/test_regola.py   me la tolgo da solo\n"})
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-q", "-m", "lavoro")
        codice, testo = self.lancia("--base", "origin/sviluppo")
        self.assertEqual(codice, 1, testo)
        self.assertIn("la riga va approvata prima, con una richiesta a parte", testo)

    def test_il_motivo_lo_da_la_base_non_il_lavoro(self):
        """G45 (1): se il lavoro cambia il motivo di una riga già approvata, vale il motivo della base."""
        self.nella_base({"tests/prove_di_regola_tolte.txt": "tests/test_regola.py   motivo approvato\n"})
        self.scrivi({"tests/test_regola.py": PROVA_VERDE,
                     "tests/prove_di_regola_tolte.txt": "tests/test_regola.py   motivo cambiato dal lavoro\n"})
        codice, testo = self.lancia("--base", "origin/sviluppo")
        self.assertEqual(codice, 0, testo)
        self.assertIn("(motivo approvato)", testo)
        self.assertNotIn("motivo cambiato", testo)

    def test_una_prova_arrivata_dopo_nella_base_non_sembra_tolta(self):
        """G45 (2): una prova di regola entrata nella base dopo la partenza del lavoro non è «tolta» dal lavoro."""
        self.nella_base({"tests/test_arrivata_dopo.py": MARCATA})
        self.assertFalse((self.repo / "tests" / "test_arrivata_dopo.py").exists())
        codice, testo = self.lancia("--base", "origin/sviluppo")
        self.assertEqual(codice, 0, testo)
        self.assertNotIn("toglie", testo)
        self.assertIn("Prove di regola: tests.test_altra tests.test_regola", testo)

    def test_dal_punto_di_partenza_la_marca_tolta_si_vede_lo_stesso(self):
        """G45 (2): con la base andata avanti, togliere la marca da una prova che c'era alla partenza ferma ancora."""
        self.nella_base({"tests/test_arrivata_dopo.py": MARCATA})
        self.scrivi({"tests/test_altra.py": PROVA_VERDE})
        codice, testo = self.lancia("--base", "origin/sviluppo")
        self.assertEqual(codice, 1, testo)
        self.assertIn("questo lavoro toglie una prova di regola: tests/test_altra.py", testo)
        self.assertNotIn("test_arrivata_dopo", testo)

    def test_punto_di_partenza_che_non_si_trova_ferma(self):
        """G45 (2): base senza storia in comune con il lavoro → non si va avanti."""
        albero = _git(self.repo, "hash-object", "-t", "tree", "-w", os.devnull).strip()  # l'albero vuoto
        orfano = _git(self.repo, "commit-tree", albero, "-m", "orfano").strip()
        _git(self.repo, "update-ref", "refs/remotes/origin/orfano", orfano)
        self.assertIsNone(prove_di_regola.punti_di_partenza(self.repo, "origin/orfano"))
        codice, testo = self.lancia("--base", "origin/orfano")
        self.assertEqual(codice, 1, testo)
        self.assertIn("non riesco a leggere le prove di regola di origin/orfano", testo)

    def test_elenco_della_base_che_non_si_legge_ferma(self):
        """G45 (1): se l'elenco delle tolte della base c'è ma non si legge, non si va avanti."""
        self.nella_base({"tests/prove_di_regola_tolte.txt": "tests/test_regola.py   motivo approvato\n"})
        vero = prove_di_regola._git

        def finto(cartella, *argomenti):
            if argomenti[0] == "show" and argomenti[-1].endswith(prove_di_regola.TOLTE):
                return subprocess.CompletedProcess(argomenti, 128, "", "rotto")
            return vero(cartella, *argomenti)

        with mock.patch.object(prove_di_regola, "_git", side_effect=finto):
            self.assertIsNone(prove_di_regola.tolte_nella_base(self.repo, "origin/sviluppo"))
            codice, testo = self.lancia("--base", "origin/sviluppo")
        self.assertEqual(codice, 1, testo)
        self.assertIn("non riesco a leggere le prove di regola di origin/sviluppo", testo)

    def test_elenco_della_base_che_git_non_sa_cercare_ferma(self):
        """G45 (1): se git non riesce nemmeno a dire se l'elenco c'è nella base, non vuol dire «elenco vuoto»."""
        vero = prove_di_regola._git

        def finto(cartella, *argomenti):
            if argomenti[0] == "ls-tree":
                return subprocess.CompletedProcess(argomenti, 128, "", "rotto")
            return vero(cartella, *argomenti)

        with mock.patch.object(prove_di_regola, "_git", side_effect=finto):
            self.assertIsNone(prove_di_regola.tolte_nella_base(self.repo, "origin/sviluppo"))
            codice, testo = self.lancia("--base", "origin/sviluppo")
        self.assertEqual(codice, 1, testo)
        self.assertIn("non riesco a leggere le prove di regola di origin/sviluppo", testo)

    def incrociato(self) -> None:
        """Unioni incrociate: base e lavoro hanno due antenati comuni, A1 (porta test_x) e W1 (porta test_y)."""
        _git(self.repo, "checkout", "-q", "-b", "lavoro")
        _git(self.repo, "checkout", "-q", "sviluppo")
        self.scrivi({"tests/test_x.py": MARCATA})
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-q", "-m", "A1")
        a1 = _git(self.repo, "rev-parse", "HEAD").strip()
        _git(self.repo, "checkout", "-q", "lavoro")
        self.scrivi({"tests/test_y.py": MARCATA})
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-q", "-m", "W1")
        w1 = _git(self.repo, "rev-parse", "HEAD").strip()
        _git(self.repo, "checkout", "-q", "sviluppo")
        _git(self.repo, "merge", "-q", "--no-ff", "-m", "A2", w1)
        _git(self.repo, "update-ref", "refs/remotes/origin/sviluppo", "HEAD")
        _git(self.repo, "checkout", "-q", "lavoro")
        _git(self.repo, "merge", "-q", "--no-ff", "-m", "W2", a1)
        self.assertEqual(set(_git(self.repo, "merge-base", "--all", "origin/sviluppo", "HEAD").split()), {a1, w1})

    def test_con_unioni_incrociate_conta_ogni_antenato_comune(self):
        """G45, nota 1 del controllo: con due antenati comuni git ne sceglie uno solo; le prove marcate si prendono
        da tutti, così togliere una prova di regola ferma qualunque sia l'antenato che git avrebbe scelto."""
        for prova in ("test_x", "test_y"):
            with self.subTest(prova=prova):
                self.setUp()
                self.incrociato()
                (self.repo / "tests" / f"{prova}.py").unlink()
                codice, testo = self.lancia("--base", "origin/sviluppo")
                self.assertEqual(codice, 1, testo)
                self.assertIn(f"questo lavoro toglie una prova di regola: tests/{prova}.py", testo)

    def test_con_unioni_incrociate_un_antenato_che_non_si_legge_ferma(self):
        self.incrociato()
        vero = prove_di_regola._git
        visti: list[str] = []

        def finto(cartella, *argomenti):
            if argomenti[0] == "grep":
                visti.append(argomenti[-3])
                if len(visti) == 2:
                    return subprocess.CompletedProcess(argomenti, 128, "", "rotto")
            return vero(cartella, *argomenti)

        with mock.patch.object(prove_di_regola, "_git", side_effect=finto):
            codice, testo = self.lancia("--base", "origin/sviluppo")
        self.assertEqual(len(visti), 2, visti)
        self.assertEqual(codice, 1, testo)
        self.assertIn("non riesco a leggere le prove di regola di origin/sviluppo", testo)

    def test_una_prova_di_regola_nuova_gira(self):
        """Una prova di regola che nella base non c'è ancora gira insieme a quelle della base."""
        self.scrivi({"tests/test_nuova.py": MARCATA})
        codice, testo = self.lancia("--base", "origin/sviluppo")
        self.assertEqual(codice, 0, testo)
        self.assertIn("Prove di regola: tests.test_altra tests.test_nuova tests.test_regola", testo)

    def test_la_base_dalla_variabile_ramo_base(self):
        self.scrivi({"tests/test_regola.py": PROVA_VERDE})
        with mock.patch.dict(os.environ, {"RAMO_BASE": "sviluppo"}):
            codice, testo = self.lancia()
        self.assertEqual(codice, 1, testo)
        self.assertIn("questo lavoro toglie una prova di regola: tests/test_regola.py", testo)

    def test_senza_base_come_oggi(self):
        """Senza base il comando fa come prima: guarda solo il lavoro."""
        self.scrivi({"tests/test_regola.py": PROVA_VERDE})
        codice, testo = self.lancia()
        self.assertEqual(codice, 0, testo)
        self.assertIn("Prove di regola: tests.test_altra", testo)

    def test_base_che_non_si_legge_ferma(self):
        codice, testo = self.lancia("--base", "origin/non-c-e")
        self.assertEqual(codice, 1, testo)
        self.assertIn("non riesco a leggere le prove di regola di origin/non-c-e", testo)

    def test_ramo_base_non_valido_ferma(self):
        """Una RAMO_BASE con una forma strana non diventa un argomento di git: uscita 2 e il motivo."""
        with mock.patch.dict(os.environ, {"RAMO_BASE": "-x a"}):
            codice, testo = self.lancia()
        self.assertEqual(codice, 2, testo)
        self.assertIn("riferimento git non valido", testo)

    def test_file_della_base_che_non_si_legge_ferma(self):
        """Se git trova la marca ma poi non riesce a leggere il file della base, non si va avanti."""
        vero = prove_di_regola._git

        def finto(cartella, *argomenti):
            if argomenti[0] == "show":
                return subprocess.CompletedProcess(argomenti, 128, "", "rotto")
            return vero(cartella, *argomenti)

        with mock.patch.object(prove_di_regola, "_git", side_effect=finto):
            self.assertIsNone(prove_di_regola.marcate_nella_base(self.repo, "origin/sviluppo"))
            codice, testo = self.lancia("--base", "origin/sviluppo")
        self.assertEqual(codice, 1, testo)
        self.assertIn("non riesco a leggere le prove di regola di origin/sviluppo", testo)

    def test_l_elenco_delle_tolte_e_protetto(self):
        from tools import uscita_protetta, workspace
        nome = f"tests/{prove_di_regola.TOLTE}"
        self.assertEqual(uscita_protetta.protetti_toccati([nome], workspace.DEFAULT_PROTECTED), [nome])
        self.assertTrue((Path(prove_di_regola.__file__).resolve().parents[1] / nome).is_file())

    def test_argomenti_sbagliati(self):
        for argv in (["--base"], ["--base", "-x"], ["altro"]):
            with self.subTest(argv=argv):
                codice, testo = self.lancia(*argv)
                self.assertEqual(codice, 2, testo)


if __name__ == "__main__":
    unittest.main()
