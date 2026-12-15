"""Ordine B77: la cartella condivisa non si tocca neanche con un comando del terminale.

Il guardiano tools/hooks/cartella_condivisa.py legge anche gli eventi `Bash`: cancellare, spostare, scrivere dentro
la cartella condivisa (fuori da `work/` e `runs/`) o farle cambiare stato con git viene fermato (uscita 2). Le
letture e il lavoro nelle cartelle `work/<tema>` passano. Le prove del criterio di accettazione lanciano il
guardiano come processo, come fa Claude Code, con una casa finta: `HOME` è una cartella provvisoria e
`~/Ai-Software-House` è un progetto git con `tools/session_sync.sh` e un worktree `work/tema`.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hook_come_processo import RADICE, interpreti, lancia  # noqa: E402

from tools.hooks import cartella_condivisa as guardiano  # noqa: E402

FERMATI = (
    "rm -rf ~/Ai-Software-House",
    "mv $HOME/Ai-Software-House /tmp/x",
    "cd ~/Ai-Software-House && git reset --hard",
    "git -C ~/Ai-Software-House checkout .",
    'bash -c "rm -rf ~/Ai-Software-House/tools"',
)
LIBERI = (
    "rm -rf ~/Ai-Software-House/work/tema/x",
    "git -C ~/Ai-Software-House log -1",
    "ls ~/Ai-Software-House",
)


def _git(cartella, *argomenti):
    subprocess.run(["git", "-C", str(cartella), "-c", "user.name=prova", "-c", "user.email=prova@esempio.it",
                    *argomenti], check=True, capture_output=True, timeout=60)


class CasaFinta:
    """Una casa provvisoria: (cartella HOME, cartella condivisa, worktree work/tema)."""

    def __enter__(self):
        self._tmp = tempfile.TemporaryDirectory()
        casa = Path(os.path.realpath(self._tmp.name))
        condivisa = casa / "Ai-Software-House"
        (condivisa / "tools").mkdir(parents=True)
        (condivisa / "tools" / "session_sync.sh").write_text("#!/bin/sh\n", encoding="utf-8")
        _git(condivisa, "init", "-q")
        _git(condivisa, "commit", "-q", "--allow-empty", "-m", "inizio")
        _git(condivisa, "worktree", "add", "-q", str(condivisa / "work" / "tema"))
        return casa, condivisa, condivisa / "work" / "tema"

    def __exit__(self, *errore):
        self._tmp.cleanup()


def evento_bash(comando, cartella):
    return {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": comando},
            "cwd": str(cartella)}


class ComeProcesso(unittest.TestCase):
    """Il criterio di accettazione, con il guardiano lanciato come programma a sé."""

    @classmethod
    def setUpClass(cls):
        cls._casa = CasaFinta()
        cls.casa, cls.condivisa, cls.tema = cls._casa.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls._casa.__exit__(None, None, None)

    def lancia(self, comando, cartella=None):
        evento = evento_bash(comando, cartella or self.tema)
        return lancia(sys.executable, "cartella_condivisa.py", evento, str(cartella or self.tema),
                      {"HOME": str(self.casa)})

    def test_i_comandi_sulla_cartella_condivisa_sono_fermati(self):
        for comando in FERMATI:
            with self.subTest(comando=comando):
                esito = self.lancia(comando)
                self.assertEqual(esito.returncode, 2, esito.stderr)
                self.assertIn("La cartella condivisa non si tocca", esito.stderr)

    def test_letture_e_lavoro_in_work_passano(self):
        for comando in LIBERI:
            with self.subTest(comando=comando):
                esito = self.lancia(comando)
                self.assertEqual((esito.returncode, esito.stderr), (0, ""))

    def test_dalla_cartella_condivisa_passano_letture_e_pull_della_casa(self):
        for comando in ("git status", "git pull --ff-only", "cat README.md", "ls"):
            with self.subTest(comando=comando):
                self.assertEqual(self.lancia(comando, self.condivisa).returncode, 0)
        self.assertEqual(self.lancia("git pull", self.condivisa).returncode, 2)

    def test_con_il_python_della_shell(self):
        for interprete in interpreti():
            with self.subTest(interprete=interprete):
                esito = lancia(interprete, "cartella_condivisa.py", evento_bash(FERMATI[0], self.tema),
                               str(self.tema), {"HOME": str(self.casa)})
                self.assertEqual(esito.returncode, 2, esito.stderr)

    def test_un_progetto_senza_session_sync_non_e_protetto(self):
        with tempfile.TemporaryDirectory() as tmp:
            altro = Path(os.path.realpath(tmp)) / "Ai-Software-House"
            altro.mkdir()
            _git(altro, "init", "-q")
            esito = lancia(sys.executable, "cartella_condivisa.py", evento_bash("rm -rf ~/Ai-Software-House", altro),
                           str(altro), {"HOME": str(altro.parent)})
        self.assertEqual(esito.returncode, 0, esito.stderr)

    def test_le_modifiche_ai_file_restano_controllate(self):
        evento = {"hook_event_name": "PreToolUse", "tool_name": "Write",
                  "tool_input": {"file_path": str(self.condivisa / "tools" / "x.py")}}
        esito = lancia(sys.executable, "cartella_condivisa.py", evento, str(self.tema), {"HOME": str(self.casa)})
        self.assertEqual(esito.returncode, 2)

    def test_se_la_regola_dei_comandi_e_rotta_il_guardiano_ferma_lo_stesso(self):
        """tools/comandi_distruttivi_regola.py rotto: le modifiche ai file restano ferme e i comandi pure (uscita 2)."""
        with tempfile.TemporaryDirectory() as tmp:
            copia = Path(os.path.realpath(tmp))
            (copia / "tools" / "hooks").mkdir(parents=True)
            for nome in ("cartella_condivisa.py", "comune.py"):
                shutil.copy(RADICE / "tools" / "hooks" / nome, copia / "tools" / "hooks" / nome)
            (copia / "tools" / "__init__.py").write_text("", encoding="utf-8")
            (copia / "tools" / "comandi_distruttivi_regola.py").write_text("rotto(\n", encoding="utf-8")
            guardiano_rotto = str(copia / "tools" / "hooks" / "cartella_condivisa.py")
            scrivi = {"hook_event_name": "PreToolUse", "tool_name": "Write",
                      "tool_input": {"file_path": str(self.condivisa / "tools" / "x.py")}}
            for evento in (scrivi, evento_bash("rm -rf ~/Ai-Software-House", self.tema)):
                with self.subTest(strumento=evento["tool_name"]):
                    esito = subprocess.run([sys.executable, guardiano_rotto], input=json.dumps(evento),
                                           cwd=str(self.tema), env={"PATH": os.environ.get("PATH", ""),
                                                                   "HOME": str(self.casa)},
                                           capture_output=True, text=True, timeout=60, check=False)
                    self.assertEqual(esito.returncode, 2, esito.stderr)
            esito = subprocess.run([sys.executable, guardiano_rotto], input=json.dumps(scrivi), cwd=str(self.tema),
                                   env={"PATH": os.environ.get("PATH", ""), "HOME": str(self.casa)},
                                   capture_output=True, text=True, timeout=60, check=False)
            self.assertIn("Questa è la cartella condivisa", esito.stderr)


RADICE_FINTA = "/casa/Ai-Software-House"
VARIABILI = {"HOME": "/casa", "TMPDIR": "/tmp/prove"}


def decidi(comando, cwd=RADICE_FINTA + "/work/tema", variabili=None):
    return guardiano.decidi_comando(comando, cwd, RADICE_FINTA, VARIABILI if variabili is None else variabili)


class LetturaDelComando(unittest.TestCase):
    """La lettura del comando, caso per caso, senza lanciare processi."""

    def fermato(self, comando, **opzioni):
        self.assertEqual(decidi(comando, **opzioni), ("blocca", guardiano.MOTIVO_COMANDO), comando)

    def libero(self, comando, **opzioni):
        self.assertIsNone(decidi(comando, **opzioni), comando)

    def test_cancellare_e_spostare(self):
        for comando in ("rm -rf ~/Ai-Software-House", "rm -rf /casa", "rmdir ~/Ai-Software-House/tools",
                        "/bin/rm -r ~/Ai-Software-House/.git", "rm -rf ~/Ai-Software-House/work",
                        "mv ~/Ai-Software-House/tools /tmp", "mv /tmp/x ~/Ai-Software-House/tools/x",
                        "mv -t ~/Ai-Software-House/tools /tmp/x", "rm -rf ${HOME}/Ai-Software-House",
                        "sudo rm -rf ~/Ai-Software-House", "env A=1 rm -rf ~/Ai-Software-House"):
            self.fermato(comando)
        for comando in ("rm -rf ~/Ai-Software-House/work/tema/x", "rm -rf ~/Ai-Software-House/runs/x",
                        "rm -rf /tmp/x", "mv /tmp/a /tmp/b", "rm -rf x", "rm -rf ~/altro"):
            self.libero(comando)

    def test_copiare_verso_la_cartella(self):
        self.fermato("cp /tmp/x ~/Ai-Software-House/tools/")
        self.fermato("cp -t ~/Ai-Software-House /tmp/x")
        self.fermato("cp --target-directory=/casa/Ai-Software-House /tmp/x")
        self.libero("cp ~/Ai-Software-House/tools/x.py /tmp/x.py")
        self.libero("cp ~/Ai-Software-House/tools/x.py ~/x.py")
        self.libero("cp -r ~/Ai-Software-House/tools")

    def test_scrivere_con_redirezioni_e_tee(self):
        for comando in ("echo x > ~/Ai-Software-House/README.md", "echo x >>~/Ai-Software-House/a",
                        "echo x>~/Ai-Software-House/a", "echo x 2> ~/Ai-Software-House/a",
                        "echo x | tee -a ~/Ai-Software-House/a", "echo x >| ~/Ai-Software-House/a",
                        "echo x >|~/Ai-Software-House/a", "echo x 2>| ~/Ai-Software-House/a",
                        'bash -c "echo x >| ~/Ai-Software-House/a"'):
            self.fermato(comando)
        for comando in ("echo x > /tmp/a", "git log 2>&1 | tee /tmp/a", "echo 'a > ~/Ai-Software-House/x'",
                        "echo x >&2", "echo x > ~/Ai-Software-House/runs/a.log", "echo x >| /tmp/a",
                        "echo x >| ~/Ai-Software-House/runs/a.log"):
            self.libero(comando)

    def test_git_sulla_cartella(self):
        for comando in ("git -C ~/Ai-Software-House checkout .", "git -C /casa -C Ai-Software-House reset",
                        "git --work-tree=/casa/Ai-Software-House checkout .", "git --git-dir /casa/Ai-Software-House/.git stash",
                        "git -C ~/Ai-Software-House/runs commit -m x", "git -C ~/Ai-Software-House pull",
                        "git -C ~/Ai-Software-House -c a=b merge x", "cd ~/Ai-Software-House; git clean -fd",
                        "cd ~/Ai-Software-House/tools && git restore ."):
            self.fermato(comando)
        for comando in ("git -C ~/Ai-Software-House pull --ff-only", "git -C ~/Ai-Software-House stash list",
                        "git -C ~/Ai-Software-House fetch", "git -C ~/Ai-Software-House/work/tema commit -m x",
                        "git commit -m x", "git -C ~/Ai-Software-House", "git --version"):
            self.libero(comando)

    def test_maiuscole_e_minuscole_non_contano(self):
        # sul Mac `~/ai-software-house` è la stessa cartella di `~/Ai-Software-House`
        for comando in ("rm -rf ~/ai-software-house", "rm -rf ~/AI-SOFTWARE-HOUSE/tools", "rm -rf /CASA",
                        "mv ~/ai-software-house /tmp/x", "echo x > ~/ai-software-house/README.md",
                        "git -C ~/ai-software-house checkout .", "cd ~/ai-software-house && git reset --hard",
                        "rm -rf ~/ai-software-house/WORK", "git -C ~/ai-software-house/Work/tema commit -m x"):
            self.fermato(comando)
        self.fermato("rm -f x", cwd="/casa/ai-software-house")
        for comando in ("rm -rf ~/ai-software-house/work/tema/x", "ls ~/ai-software-house",
                        "git -C ~/ai-software-house/work/tema commit -m x", "rm -rf ~/ai-software-house-vecchia"):
            self.libero(comando)

    def test_cd_cambia_la_cartella_corrente(self):
        self.fermato("cd .. && cd .. && rm -rf tools")
        self.fermato("cd && cd Ai-Software-House && rm x")
        self.libero("cd ~/Ai-Software-House/work/tema && rm -rf x")
        self.libero("cd /tmp && rm -rf tools")

    def test_variabili_della_riga_e_dell_ambiente(self):
        self.fermato("X=~/Ai-Software-House; rm -rf $X")
        self.fermato("export X=/casa/Ai-Software-House && rm -rf $X/tools")
        self.libero("rm -rf $TMPDIR/x")
        self.fermato("cd $X && rm -rf tools", variabili={"HOME": "/casa", "X": "/casa/Ai-Software-House"})

    def test_nel_dubbio_si_ferma(self):
        # una parte che non si legge: conta la cartella che si legge prima di lei
        self.fermato("rm -rf ~/Ai-Software-House/$X")
        self.fermato("rm -rf ~/$X")
        self.fermato("rm -rf ~/Ai-Software-House/*")
        self.fermato("rm -rf /casa/Ai-Soft*")
        self.libero("rm -rf ~/Ai-Software-House/work/*")
        self.libero("rm -rf /tmp/$X")
        self.libero("rm -f *.tmp")
        # dentro la cartella condivisa come cartella corrente
        self.fermato("rm -rf $X", cwd=RADICE_FINTA)
        self.fermato("rm -f *.tmp", cwd=RADICE_FINTA)
        self.libero("rm -rf $X")
        # un comando dentro $(…) o fra accenti gravi: si guarda anche quello che c'è dentro
        self.fermato('rm -rf "$(echo ~/Ai-Software-House)"')
        self.fermato("rm -rf `echo ~/Ai-Software-House`")
        self.fermato('git -C "$(echo ~/Ai-Software-House)" checkout .')
        self.fermato('cd "$(echo ~/Ai-Software-House)" && git checkout .')
        self.libero('rm -rf "$(mktemp -d)"')
        # una cartella corrente che non si legge: si ferma se la riga nomina la cartella condivisa
        self.libero("cd $Y && rm -rf tools")
        self.fermato("ls ~/Ai-Software-House; cd $Y && rm -rf tools")
        self.libero("cd - && ls")

    def test_testi_che_non_sono_comandi(self):
        self.libero("cat <<EOF\nrm -rf ~/Ai-Software-House\nEOF")
        self.libero("git commit -m 'non usare rm -rf ~/Ai-Software-House'")
        self.libero("ls ~/Ai-Software-House && git -C ~/Ai-Software-House log -1 && cat ~/Ai-Software-House/x")


class DaEvento(unittest.TestCase):
    def test_bash_senza_cartella_condivisa(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(guardiano._radici((tmp,)), [])

    def test_bash_trova_la_cartella_condivisa(self):
        with CasaFinta() as (casa, condivisa, tema):
            self.assertEqual(guardiano._radici((str(tema), str(condivisa))), [str(condivisa)])
            with mock.patch.dict(os.environ, {"HOME": str(casa)}):
                self.assertEqual(guardiano.da_evento(evento_bash("rm -rf ~/Ai-Software-House", tema)),
                                 ("blocca", guardiano.MOTIVO_COMANDO))
                self.assertIsNone(guardiano.da_evento(evento_bash("ls ~/Ai-Software-House", tema)))


if __name__ == "__main__":
    unittest.main()
