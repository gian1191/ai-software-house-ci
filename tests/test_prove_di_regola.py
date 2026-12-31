"""Le prove di regola girano sempre; chi controlla tutto il repository deve essere marcato."""
# prova-di-regola
import contextlib
import io
import os
import re
import runpy
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import prove_di_regola, recinto, test_mirati

RADICE = Path(__file__).resolve().parent.parent
GUARDA_TUTTO = re.compile(r'\["grep"|"ls-files"|(?:RADICE|ROOT|REPO_ROOT|repo_root)\b[^\n]*\.rglob\(|HOOKS_DIR\.glob\(')


def finto_repo(cartella: str) -> Path:
    radice = Path(cartella)
    (radice / "tests").mkdir()
    (radice / "tests" / "test_regola.py").write_text(prove_di_regola.MARCA + "\n", encoding="utf-8")
    (radice / "tests" / "test_cosa.py").write_text("from tools import cosa\n", encoding="utf-8")
    return radice


class ProveDiRegolaTest(unittest.TestCase):
    def test_si_aggiungono_ai_test_mirati(self):
        with tempfile.TemporaryDirectory() as tmp:
            scelti = test_mirati.moduli_di_test(finto_repo(tmp), "tests", ["tools/cosa.py"])
        self.assertEqual(scelti, ["test_cosa", "test_regola"])

    def test_lancio(self):
        """K46: le prove di regola girano nel recinto, con l'ambiente pulito (niente chiavi del computer)."""
        cartelle = []

        @contextlib.contextmanager
        def recinto_finto(cmd, cartella, **opzioni):
            cartelle.append(cartella)
            yield recinto.Chiuso(["avvolto", *cmd], Path("/provvisoria"), Path("/provvisoria/casa"))

        with tempfile.TemporaryDirectory() as tmp:
            radice = finto_repo(tmp)
            esito = subprocess.CompletedProcess([], 3)
            with mock.patch.object(Path, "cwd", return_value=radice), contextlib.redirect_stdout(io.StringIO()), \
                    mock.patch.object(recinto, "chiuso", recinto_finto), \
                    mock.patch.dict(os.environ, {"CHIAVE_FINTA": "segreta"}), \
                    mock.patch.object(subprocess, "run", return_value=esito) as finto:
                self.assertEqual(prove_di_regola.main(), 3)
        self.assertEqual(cartelle, [radice])
        self.assertEqual(finto.call_args.args[0], ["avvolto", sys.executable, "-m", "unittest", "tests.test_regola"])
        self.assertNotIn("CHIAVE_FINTA", finto.call_args.kwargs["env"])
        self.assertEqual(finto.call_args.kwargs["env"]["HOME"], "/provvisoria/casa")

    def test_dal_ramo_di_una_sessione_la_casa_del_recinto_e_la_casa_vera(self):
        """K46 (L70): da work/<tema> la casa del recinto è la cartella principale, poi ASH_HOME torna com'era."""
        with tempfile.TemporaryDirectory() as tmp:
            principale = Path(tmp).resolve() / "casa"
            copia = principale / "work" / "tema"
            copia.mkdir(parents=True)

            def git_finto(argv, **opzioni):
                return subprocess.CompletedProcess(argv, 0, stdout=f"{principale / '.git'}\n")

            with mock.patch.dict(os.environ, {"ASH_HOME": ""}):
                self.assertEqual(prove_di_regola.casa_per_il_recinto(copia, git_finto), principale)
                self.assertIsNone(prove_di_regola.casa_per_il_recinto(principale, git_finto))
                self.assertIsNone(prove_di_regola.casa_per_il_recinto(Path(tmp), git_finto))
            with mock.patch.dict(os.environ, {"ASH_HOME": str(principale)}):
                self.assertIsNone(prove_di_regola.casa_per_il_recinto(copia, git_finto))

            viste = []

            @contextlib.contextmanager
            def recinto_finto(cmd, cartella, **opzioni):
                viste.append(os.environ.get("ASH_HOME"))
                yield recinto.Chiuso(["avvolto", *cmd], Path("/provvisoria"), Path("/provvisoria/casa"))

            for prima in (None, "/altra/casa"):
                with self.subTest(prima=prima), mock.patch.dict(os.environ, {}, clear=False):
                    os.environ.pop("ASH_HOME", None)
                    if prima:
                        os.environ["ASH_HOME"] = prima
                    with mock.patch.object(prove_di_regola, "casa_per_il_recinto", return_value=principale), \
                            mock.patch.object(recinto, "chiuso", recinto_finto), \
                            mock.patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0)):
                        self.assertEqual(prove_di_regola.lancia(["tests.test_regola"], copia), 0)
                    self.assertEqual(viste[-1], str(principale))
                    self.assertEqual(os.environ.get("ASH_HOME"), prima)

    def test_la_guardia_di_claude_vede_il_suo_programma_nel_recinto(self):
        """Solo se il primo `git` è la guardia di Claude, e solo una cartella di root che altri non scrivono."""
        guardia = f"/root/.claude/rm-guard/{'a' * 32}/git"
        finti = {"giusto": (0, 0o755), "di un altro": (501, 0o755), "scrivibile da tutti": (0, 0o777)}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"PATH": "/prima:/dopo"}):
            aiutante = Path(tmp) / "claude"
            aiutante.write_text("", encoding="utf-8")

            def percorso(git, nome="giusto", programma=aiutante):
                uid, modo = finti[nome]
                stato = os.stat_result((stat.S_IFREG | modo, 0, 0, 1, uid, 0, 0, 0, 0, 0))
                with mock.patch.object(shutil, "which", return_value=git), \
                        mock.patch.object(Path, "lstat", return_value=stato), \
                        mock.patch.object(Path, "is_file", return_value=programma == aiutante):
                    return prove_di_regola.percorso_per_il_recinto(programma)

            self.assertEqual(percorso(guardia), f"/prima:/dopo:{tmp}")
            for git in ("/usr/bin/git", "/tmp/rm-guard/git", f"{guardia}/altro/git", None):
                with self.subTest(git=git):
                    self.assertIsNone(percorso(git))
            for nome in ("di un altro", "scrivibile da tutti"):
                with self.subTest(nome=nome):
                    self.assertIsNone(percorso(guardia, nome))
            self.assertIsNone(percorso(guardia, programma=Path(tmp) / "manca"))

    def test_il_recinto_riceve_quel_percorso(self):
        visti = []

        @contextlib.contextmanager
        def recinto_finto(cmd, cartella, **opzioni):
            visti.append(opzioni["percorso"])
            yield recinto.Chiuso(["avvolto", *cmd], Path("/provvisoria"), Path("/provvisoria/casa"))

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(recinto, "chiuso", recinto_finto), \
                mock.patch.object(prove_di_regola, "casa_per_il_recinto", return_value=None), \
                mock.patch.object(prove_di_regola, "percorso_per_il_recinto", return_value="/un:/altro"), \
                mock.patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0)):
            self.assertEqual(prove_di_regola.lancia(["tests.test_regola"], Path(tmp)), 0)
        self.assertEqual(visti, ["/un:/altro"])

    def test_senza_recinto_non_eseguito(self):
        with tempfile.TemporaryDirectory() as tmp:
            uscita = io.StringIO()
            with mock.patch.object(Path, "cwd", return_value=finto_repo(tmp)), contextlib.redirect_stdout(uscita), \
                    mock.patch.object(recinto, "chiuso", side_effect=recinto.RecintoMancante("recinto mancante: prova")), \
                    mock.patch.object(subprocess, "run") as finto:
                self.assertEqual(prove_di_regola.main(), 1)
        finto.assert_not_called()
        self.assertIn("Prove di regola: non eseguito: recinto mancante: prova", uscita.getvalue())

    def test_senza_prove_marcate(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(Path, "cwd", return_value=Path(tmp)), \
                mock.patch.object(sys, "argv", ["prove_di_regola"]), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as uscita:
                runpy.run_path(prove_di_regola.__file__, run_name="__main__")
        self.assertEqual(uscita.exception.code, 0)

    def test_chi_guarda_tutto_il_repository_e_marcato(self):
        marcate = set(prove_di_regola.moduli(RADICE))
        mancanti = [p.stem for p in (RADICE / "tests").glob("test_*.py")
                    if GUARDA_TUTTO.search(p.read_text(encoding="utf-8")) and p.stem not in marcate]
        self.assertEqual(mancanti, [], "aggiungi la riga «# prova-di-regola»")

    def test_il_land_le_lancia(self):
        # G17: il land passa la base, così l'elenco delle prove di regola lo decide anche la base
        self.assertIn("tools.prove_di_regola --base origin/$BASE", (RADICE / "tools" / "session_sync.sh").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
