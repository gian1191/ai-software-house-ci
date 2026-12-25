"""Ordine B77: la cartella condivisa non si tocca neanche con un comando del terminale.

Il guardiano tools/hooks/cartella_condivisa.py legge anche gli eventi `Bash`: cancellare, spostare, scrivere dentro
la cartella condivisa (fuori da `work/` e `runs/`) o farle cambiare stato con git viene fermato (uscita 2). Le
letture e il lavoro nelle cartelle `work/<tema>` passano. Le prove del criterio di accettazione lanciano il
guardiano come processo, come fa Claude Code, con una casa finta: `HOME` è una cartella provvisoria e
`~/Ai-Software-House` è un progetto git con `tools/session_sync.sh` e un worktree `work/tema`.
"""
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hook_come_processo import RADICE, interpreti, lancia  # noqa: E402

from tests.nel_recinto import serve_fuori_dal_recinto  # noqa: E402
from tools.hooks import cartella_condivisa as guardiano  # noqa: E402

GUARDIANO = str(RADICE / "tools" / "hooks" / "cartella_condivisa.py")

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
    """Una casa provvisoria: (cartella HOME, cartella condivisa, worktree work/tema). Nasce in `dove`, se è detto."""

    def __init__(self, dove=None):
        self._dove = dove

    def __enter__(self):
        self._tmp = tempfile.TemporaryDirectory(dir=self._dove)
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

    def test_un_comando_lanciato_da_un_altro_programma(self):
        for comando, cartella in (("sudo --user root git commit -m x", self.condivisa), (f"env -C {self.condivisa} git commit -m x", self.tema),
                                  (f"sudo --chdir={self.condivisa} git commit -m x", self.tema)):
            with self.subTest(comando=comando):
                esito = self.lancia(comando, cartella)
                self.assertEqual(esito.returncode, 2, esito.stderr)
                self.assertIn("La cartella condivisa non si tocca", esito.stderr)
        self.assertEqual(self.lancia(f"env -C {self.condivisa} git status").returncode, 0)
        self.assertEqual(self.lancia("sudo --user root git commit -m x").returncode, 0)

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


class ScrittureStrane(unittest.TestCase):
    """Ordine G56 (a): gli stessi comandi di prima, scritti in un modo insolito, sono fermati lo stesso."""

    def fermato(self, comando, **opzioni):
        self.assertEqual(decidi(comando, **opzioni), ("blocca", guardiano.MOTIVO_COMANDO), comando)

    def libero(self, comando, **opzioni):
        self.assertIsNone(decidi(comando, **opzioni), comando)

    def test_timeout_e_builtin_davanti(self):
        self.fermato("timeout 5 rm -rf ~/Ai-Software-House")
        self.fermato("timeout -s KILL -k 2 5 rm -rf ~/Ai-Software-House")
        self.fermato("/usr/bin/timeout --foreground 5 rm -rf ~/Ai-Software-House")
        self.fermato("builtin cd ~/Ai-Software-House && git reset --hard")
        self.libero("timeout 5 rm -rf /tmp/x")

    def test_cd_con_opzioni(self):
        self.fermato("cd -- ~/Ai-Software-House && git checkout .")
        self.fermato("cd -P ~/Ai-Software-House && git checkout .")
        self.fermato("cd -L -P ~/Ai-Software-House && rm x")
        self.fermato("cd -- && cd Ai-Software-House && rm x")
        self.libero("cd -P ~/Ai-Software-House/work/tema && rm x")

    def test_cd_meno_torna_alla_cartella_di_prima(self):
        self.fermato("cd work/tema && cd - && rm -rf x", cwd=RADICE_FINTA)
        self.libero("cd /tmp && cd - && rm -rf x")

    def test_pushd_popd(self):
        self.fermato("pushd /tmp && popd && rm -rf x", cwd=RADICE_FINTA)
        self.libero("pushd /tmp && popd && rm -rf x")
        self.libero("popd && rm -rf x")
        self.libero("pushd +1 && rm -rf x")
        self.fermato("pushd /tmp && pushd && rm -rf x", cwd=RADICE_FINTA)
        self.libero("pushd && rm -rf x", cwd=RADICE_FINTA + "/work/tema")
        # con la pila vuota la shell dà errore e resta dov'è
        self.fermato("popd; rm -rf x", cwd=RADICE_FINTA)
        self.fermato("pushd +1; rm -rf x", cwd=RADICE_FINTA)
        # `+N` e `-N` come la shell: la pila è (cartella corrente, poi le cartelle messe da pushd)
        self.fermato("pushd /tmp && pushd +1 && rm -rf x", cwd=RADICE_FINTA)
        self.fermato("pushd /tmp && pushd /var && pushd -0 && rm -rf x", cwd=RADICE_FINTA)
        self.libero("pushd /tmp && pushd /var && pushd +1 && rm -rf x", cwd=RADICE_FINTA)
        self.fermato("pushd x && pushd +5; rm -rf y", cwd=RADICE_FINTA)
        self.libero("pushd /tmp && pushd +5; rm -rf y")
        self.fermato("pushd /tmp && popd +0 && rm -rf x", cwd=RADICE_FINTA)
        self.libero("pushd /tmp && popd +1 && rm -rf x", cwd=RADICE_FINTA)
        # `popd -n` toglie una cartella dalla pila senza cambiare cartella: qui non si legge, non è un `popd`
        self.libero("pushd /tmp && popd -n; rm -rf x", cwd=RADICE_FINTA + "/tools")

    def test_pwd_segue_cd(self):
        variabili = dict(VARIABILI, PWD=RADICE_FINTA + "/work/tema")
        self.fermato("cd ~/Ai-Software-House && rm -rf $PWD/tools", variabili=variabili)
        self.libero("cd ~/Ai-Software-House/work/tema && rm -rf $PWD/x", variabili=variabili)
        self.fermato("rm -rf $PWD/x", cwd=RADICE_FINTA, variabili=variabili)
        self.fermato("rm -rf ~+/x", cwd=RADICE_FINTA)
        self.fermato("cd ~/Ai-Software-House/work/tema && cd /tmp && rm -rf ~-/../../x")

    def test_graffe_con_valore_di_riserva(self):
        self.fermato("rm -rf ${HOME:-x}/Ai-Software-House")
        self.fermato("rm -rf ${NESSUNO:-/casa}/Ai-Software-House")
        self.fermato("rm -rf ${NESSUNO-/casa}/Ai-Software-House")
        self.fermato("rm -rf ${HOME:=x}/Ai-Software-House")
        self.fermato("rm -rf ${HOME:+/casa/Ai-Software-House}")
        self.fermato("rm -rf ${VUOTA:-/casa}/Ai-Software-House", variabili=dict(VARIABILI, VUOTA=""))
        self.libero("rm -rf ${VUOTA-/casa}/Ai-Software-House", variabili=dict(VARIABILI, VUOTA=""))
        self.libero("rm -rf ${NESSUNO:+/casa/Ai-Software-House}")
        self.fermato("rm -rf ${HOME}/Ai-Software-House")
        self.fermato("rm -rf ${A:-${HOME}}/Ai-Software-House")
        self.libero("rm -rf ${HOME:-x}/altro")
        # una graffa che non si legge (`${#x}`, `${x%y}`, `${x:?}`) vale come una parte che non si legge
        self.fermato("rm -rf ~/Ai-Software-House/${X%y}")
        self.fermato("rm -rf ~/${X%y}Ai-Software-House-vecchia")
        self.fermato("rm -rf ${NESSUNO:?}", cwd=RADICE_FINTA)
        self.libero("rm -rf ${#X}")

    def test_tilde_di_un_utente(self):
        self.fermato("rm -rf ~titolare/Ai-Software-House", variabili=dict(VARIABILI, USER="titolare"))
        self.fermato("rm -rf ~titolare/Ai-Software-House", variabili=dict(VARIABILI, LOGNAME="titolare"))
        self.libero("rm -rf ~nessuno_che_esiste/Ai-Software-House")
        with mock.patch.object(guardiano.pwd, "getpwnam", return_value=mock.Mock(pw_dir="/casa")) as utente:
            self.fermato("rm -rf ~altro_utente/Ai-Software-House")
        utente.assert_called_with("altro_utente")

    @serve_fuori_dal_recinto("utenti")
    def test_tilde_di_un_utente_vero(self):
        casa_di_root = os.path.realpath(os.path.expanduser("~root"))
        self.assertEqual(guardiano.decidi_comando("rm -rf ~root/Ai-Software-House", "/tmp",
                                                  casa_di_root + "/Ai-Software-House", VARIABILI),
                         ("blocca", guardiano.MOTIVO_COMANDO))

    def test_git_dir_nella_riga(self):
        self.fermato("GIT_DIR=~/Ai-Software-House/.git git checkout .")
        self.fermato("GIT_WORK_TREE=/casa/Ai-Software-House git reset --hard")
        self.fermato("env GIT_DIR=/casa/Ai-Software-House/.git git stash")
        self.fermato("env -u X GIT_DIR=/casa/Ai-Software-House/.git git stash")
        self.fermato("git checkout .", variabili=dict(VARIABILI, GIT_DIR="/casa/Ai-Software-House/.git"))
        self.libero("GIT_DIR=~/Ai-Software-House/.git git log")
        self.libero("GIT_DIR=/tmp/x/.git git checkout .")

    def test_bash_con_testo_ansi(self):
        self.fermato("bash -c $'rm -rf ~/Ai-Software-House'")
        self.fermato("bash -c $'echo \\'a\\'; rm -rf ~/Ai-Software-House'")
        self.fermato("bash -c $'rm -rf \\x7e/Ai-Software-House'")
        self.fermato("bash -c $'rm -rf \\176/Ai-Software-House\\n'")
        self.fermato("bash -c $'echo \\e\\?\\cA; rm\\t-rf ~/Ai-Software-House'")
        self.fermato("rm -rf $'/casa/Ai-Software-House'")
        self.fermato('bash -c $"rm -rf ~/Ai-Software-House"')
        self.libero("echo $'rm -rf ~/Ai-Software-House'")
        self.libero("echo \"$'a'\" 'b$' > /tmp/x")
        self.libero("echo $'non finito")

    def test_xargs(self):
        self.fermato("echo ~/Ai-Software-House | xargs rm -rf")
        self.fermato("ls -d ~/Ai-Software-House | xargs -I{} mv {} /tmp")
        self.fermato("echo x | xargs rm -rf", cwd=RADICE_FINTA)
        self.libero("echo /tmp/x | xargs rm -rf")
        self.libero("ls ~/Ai-Software-House | xargs echo")

    def test_graffe_che_si_allargano(self):
        self.fermato("rm -rf ~/Ai-Software-Hous{e,x}")
        self.fermato("rm -rf ~/{Ai-Software-House,altro}/tools")
        self.fermato("rm -rf ~/Ai-Software-Hous{d..f}")
        self.libero("rm -rf ~/{a,b}")
        self.fermato("{ rm -rf ~/Ai-Software-House; }")
        self.libero("find . -name x -exec echo {} \\;")


class ComandiNuovi(unittest.TestCase):
    """Ordine G56 (b): i comandi che prima il guardiano non guardava."""

    def fermato(self, comando, **opzioni):
        self.assertEqual(decidi(comando, **opzioni), ("blocca", guardiano.MOTIVO_COMANDO), comando)

    def libero(self, comando, **opzioni):
        self.assertIsNone(decidi(comando, **opzioni), comando)

    def test_git_che_scrive(self):
        for comando in ("rm -rf .", "mv a b", "cherry-pick x", "revert x", "apply p.diff", "apply --index p.diff",
                        "apply --stat --apply p.diff", "am p.mbox", "branch -D x", "branch -d x", "branch --delete x",
                        "branch -m a b", "branch -Df x", "branch --force x y", "worktree remove work/tema"):
            self.fermato("git -C ~/Ai-Software-House " + comando)
        for comando in ("apply --check p.diff", "apply --stat p.diff", "branch", "branch -a", "branch --list x",
                        "branch -vv", "worktree list"):
            self.libero("git -C ~/Ai-Software-House " + comando)
        self.libero("git rm -rf x")

    def test_find_che_cancella(self):
        self.fermato("find ~/Ai-Software-House -name x -delete")
        self.fermato("find -L ~/Ai-Software-House/tools -exec rm {} +")
        self.fermato("find ~ -name '*.pyc' -delete")
        self.fermato("find . -delete", cwd=RADICE_FINTA)
        self.fermato("find -delete", cwd=RADICE_FINTA)
        self.fermato("find ~/Ai-Software-House/runs -delete")
        self.fermato("find ~/Ai-Software-House \\( -name a \\) -execdir sh -c 'x' \\;")
        self.libero("find ~/Ai-Software-House -name x")
        self.libero("find ~/Ai-Software-House -name x -exec cat {} \\;")
        self.libero("find ~/Ai-Software-House/work/tema -delete")
        self.libero("find /tmp -delete")

    def test_comandi_che_cambiano_file(self):
        for comando in ("touch ~/Ai-Software-House/x", "touch -t 202601010000 ~/Ai-Software-House/x",
                        "sed -i '' s/a/b/ ~/Ai-Software-House/README.md", "sed -i s/a/b/ ~/Ai-Software-House/a",
                        "sed --in-place -e s/a/b/ ~/Ai-Software-House/a", "sed -ni.bak p ~/Ai-Software-House/a",
                        "dd if=/dev/zero of=~/Ai-Software-House/x", "truncate -s 0 ~/Ai-Software-House/README.md",
                        "rsync -a --delete /tmp/x/ ~/Ai-Software-House/", "rsync -a /tmp/x ~/Ai-Software-House/tools",
                        "rsync -a --remove-source-files ~/Ai-Software-House/tools /tmp/x",
                        "ln -sf /tmp/x ~/Ai-Software-House/README.md", "ln -s -t ~/Ai-Software-House /tmp/x",
                        "chmod 000 ~/Ai-Software-House/tools", "chmod -R -w ~/Ai-Software-House",
                        "chmod --reference=/tmp/x ~/Ai-Software-House", "chown -R nessuno ~/Ai-Software-House",
                        "chgrp staff ~/Ai-Software-House/a", "unlink ~/Ai-Software-House/README.md",
                        "touch -- -x ~/Ai-Software-House/a"):
            self.fermato(comando)
        self.fermato("ln -s /tmp/x", cwd=RADICE_FINTA)
        for comando in ("sed s/a/b/ ~/Ai-Software-House/README.md", "sed -n p ~/Ai-Software-House/a",
                        "rsync -a ~/Ai-Software-House/tools /tmp/x", "chmod +x ~/Ai-Software-House/work/tema/a.sh", "touch -r ~/Ai-Software-House/README.md /tmp/x",
                        "dd if=~/Ai-Software-House/x of=/tmp/x", "touch /tmp/x", "ln -s ~/Ai-Software-House/a /tmp/a",
                        "ln -s /tmp/x"):
            self.libero(comando)

    def test_python_che_cancella(self):
        for comando in ("python3 -c \"import shutil; shutil.rmtree('/casa/Ai-Software-House')\"",
                        "python3 -c 'import os; os.remove(\"/casa/Ai-Software-House/README.md\")'",
                        "python -c \"import os; os.unlink(os.path.expanduser('~/Ai-Software-House/a'))\"",
                        "/usr/bin/python3.14 -I -c \"import pathlib; pathlib.Path('~').rmdir()\"",
                        "python3 -c \"import os, shutil; shutil.rmtree(os.environ['HOME'] + '/Ai-Software-House')\"",
                        "python3 - <<'EOF'\nimport shutil\nshutil.rmtree('/casa/Ai-Software-House/tools')\nEOF",
                        "python3 -c \"open('/casa/Ai-Software-House/a', 'w').write('x')\""):
            self.fermato(comando)
        self.fermato("python3 -c \"import shutil; shutil.rmtree(x)\"", cwd=RADICE_FINTA)
        for comando in ("python3 -c \"print(open('/casa/Ai-Software-House/README.md').read())\"",
                        "python3 -c \"import shutil; shutil.rmtree('/tmp/x')\"",
                        "python3 script.py ~/Ai-Software-House", "python3 -m pytest -q"):
            self.libero(comando)


class CartelleDiLavoroDellaCasa(unittest.TestCase):
    """Ordine G56 (c): `runs/<sessione>/worktree` è una cartella di lavoro a sé, lì git lavora libero."""

    def test_git_nelle_cartelle_di_lavoro_della_casa(self):
        cartella = RADICE_FINTA + "/runs/L1/worktree"
        for comando in ("git commit -m x", "git checkout -b x", "git stash", "git merge x", "git reset --hard",
                        "git -C ~/Ai-Software-House/runs/L1/worktree/tools commit -m x"):
            with self.subTest(comando=comando):
                self.assertIsNone(decidi(comando, cwd=cartella))
        self.assertIsNone(decidi("git -C ~/Ai-Software-House/runs/L1/worktree commit -m x"))

    def test_fuori_dalla_cartella_di_lavoro_git_resta_fermato(self):
        for comando, cartella in (("git commit -m x", RADICE_FINTA + "/runs/L1"),
                                  ("git commit -m x", RADICE_FINTA + "/runs/L1/altro"),
                                  ("git -C ~/Ai-Software-House/runs/x commit -m x", RADICE_FINTA + "/work/tema"),
                                  ("git -C ~/Ai-Software-House/runs/L1/WORKTREE commit -m x", "/tmp")):
            with self.subTest(comando=comando, cartella=cartella):
                self.assertEqual(decidi(comando, cwd=cartella), ("blocca", guardiano.MOTIVO_COMANDO))

    COMANDI = (("git commit --allow-empty -m x", 0), ("git stash", 0), ("git -C ~/Ai-Software-House checkout .", 2))

    def nella_cartella_della_casa(self, programma=GUARDIANO, dove=None, solo_la_casa_finta=True):
        """Le uscite del guardiano `programma`, lanciato in `runs/L1/worktree` di una casa finta nata in `dove`.

        Il guardiano protegge anche la casa in cui sta il suo file. Qui si prova quella finta: con
        `solo_la_casa_finta` git non risale sopra la cartella tools/ del guardiano e la sua casa non la trova.
        Senza, il foglio cadeva nel recinto: lì la provvisoria nasce in `runs/` della casa che fa le prove, dove
        per il guardiano git è fermo (ed è giusto così)."""
        tetto = {"GIT_CEILING_DIRECTORIES": str(Path(programma).parents[1])} if solo_la_casa_finta else {}
        uscite = {}
        with CasaFinta(dove) as (casa, condivisa, _tema):
            cartella = condivisa / "runs" / "L1" / "worktree"
            _git(condivisa, "worktree", "add", "-q", "-b", "casa-l1", str(cartella))
            for comando, _uscita in self.COMANDI:
                esito = lancia(sys.executable, programma, evento_bash(comando, cartella), str(cartella),
                               {"HOME": str(casa), **tetto})
                uscite[comando] = (esito.returncode, esito.stderr)
        return uscite

    def test_come_processo_in_una_cartella_della_casa(self):
        uscite = self.nella_cartella_della_casa()
        for comando, uscita in self.COMANDI:
            with self.subTest(comando=comando):
                self.assertEqual(uscite[comando][0], uscita, uscite[comando][1])

    def test_come_processo_con_la_provvisoria_nella_casa_del_guardiano(self):
        """Come nel recinto (S22): il guardiano sta in una casa vera e la casa finta nasce nella sua `runs/`."""
        with tempfile.TemporaryDirectory() as tmp:
            vera = Path(os.path.realpath(tmp)) / "Ai-Software-House"
            (vera / "tools" / "hooks").mkdir(parents=True)
            for nome in ("comandi_distruttivi_regola.py", "hooks/cartella_condivisa.py", "hooks/comune.py"):
                shutil.copy(RADICE / "tools" / nome, vera / "tools" / nome)
            (vera / "tools" / "__init__.py").write_text("", encoding="utf-8")
            (vera / "tools" / "session_sync.sh").write_text("#!/bin/sh\n", encoding="utf-8")
            _git(vera, "init", "-q")
            provvisoria = vera / "runs" / ".provvisorie" / "recinto-prova"
            provvisoria.mkdir(parents=True)
            programma = str(vera / "tools" / "hooks" / "cartella_condivisa.py")
            uscite = self.nella_cartella_della_casa(programma, provvisoria)
            for comando, uscita in self.COMANDI:
                with self.subTest(comando=comando):
                    self.assertEqual(uscite[comando][0], uscita, uscite[comando][1])
            # Senza il tetto il guardiano trova anche la sua casa, e lì `runs/.provvisorie` per git non è una
            # cartella di lavoro: tutto fermo. È il rosso che la sentinella del recinto ha visto il 24/12/2026.
            for comando, (uscita, errore) in self.nella_cartella_della_casa(programma, provvisoria, False).items():
                with self.subTest(comando=comando, tetto="no"):
                    self.assertEqual(uscita, 2, errore)
                    self.assertIn("La cartella condivisa non si tocca", errore)


class FalsiAllarmi(unittest.TestCase):
    """Ordine G56 (d): testi che non sono comandi non fermano il lavoro."""

    def test_messaggio_di_commit_con_punto_e_virgola_o_parentesi(self):
        for comando in ("git commit -m 'nota; rm -rf ~/Ai-Software-House'",
                        "git commit -m 'nota (rm -rf ~/Ai-Software-House)'",
                        'git commit -m "nota; rm -rf ~/Ai-Software-House"',
                        "git commit -m \"l'ordine; rm -rf ~/Ai-Software-House\"",
                        "git commit -m 'a' # l'ultimo; rm -rf ~/Ai-Software-House",
                        "git commit -m nota\\;\\ rm\\ -rf\\ ~/Ai-Software-House",
                        "{ git commit -m 'a; rm -rf ~/Ai-Software-House'; }"):
            with self.subTest(comando=comando):
                self.assertIsNone(decidi(comando))

    def test_i_comandi_veri_dopo_il_messaggio_restano_fermati(self):
        for comando in ("git commit -m 'nota'; rm -rf ~/Ai-Software-House",
                        "git commit -m 'nota' && (rm -rf ~/Ai-Software-House)",
                        "git commit -m l'ordine; rm -rf ~/Ai-Software-House",
                        "su -c 'ls; rm -rf ~/Ai-Software-House'",
                        "ssh casa 'ls; rm -rf ~/Ai-Software-House'"):
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando), ("blocca", guardiano.MOTIVO_COMANDO))

    def test_git_log_in_un_file_dato_da_una_variabile(self):
        self.assertIsNone(decidi('git -C ~/Ai-Software-House log > "$OUT"'))
        self.assertIsNone(decidi("git -C ~/Ai-Software-House log -1 >$OUT 2>&1"))
        for comando in ('OUT=$(echo ~/Ai-Software-House/a); git -C ~/Ai-Software-House log > "$OUT"',
                        'read OUT; git -C ~/Ai-Software-House log > "$OUT"',
                        'for OUT in a; do git -C ~/Ai-Software-House log > "$OUT"; done',
                        'source x.sh; git -C ~/Ai-Software-House log > "$OUT"',
                        '. ./x.sh && git -C ~/Ai-Software-House log > "$OUT"',
                        'eval x; git -C ~/Ai-Software-House log > "$OUT"',
                        'echo x > $(echo ~/Ai-Software-House/a)', 'echo x > "${X:-/casa/Ai-Software-House/a}"'):
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando), ("blocca", guardiano.MOTIVO_COMANDO))
        self.assertEqual(decidi('git log > "$OUT"', cwd=RADICE_FINTA), ("blocca", guardiano.MOTIVO_COMANDO))
        # quinto riparo: `cd $Y` non ha una meta scritta in chiaro, si resta nella cartella condivisa
        self.assertEqual(decidi('cd $Y && git log > "$OUT"', cwd=RADICE_FINTA), ("blocca", guardiano.MOTIVO_COMANDO))
        self.assertEqual(decidi('git -C ~/Ai-Software-House log > "$OUT"',
                                variabili=dict(VARIABILI, OUT="/casa/Ai-Software-House/a")),
                         ("blocca", guardiano.MOTIVO_COMANDO))


class TestiCheGitEsegue(unittest.TestCase):
    """Ordine G56, riparo dopo il giudizio della richiesta 981: si salta solo il testo del messaggio (`-m`,
    `--message`) di `commit`, `merge`, `tag`, `stash` e `notes`. Il testo fra virgolette che git esegue con la shell
    (`rebase -x`, un alias con `!`, `submodule foreach`, `filter-branch`, `difftool -x`, `bisect run`,
    `mergetool.*.cmd`) si guarda anche spezzato, come prima."""

    ESEGUITI = (
        "git rebase --exec 'true; rm -rf ~/Ai-Software-House' main",
        "git rebase -x 'echo; rm -rf ~/Ai-Software-House/tools' main",
        "git rebase -x 'echo; cd ~/Ai-Software-House && git reset --hard' main",
        "git -c alias.x='!true; rm -rf ~/Ai-Software-House' x",
        "git -c alias.x='!true; cd ~/Ai-Software-House && git checkout .' x",
        "git submodule foreach 'true; rm -rf ~/Ai-Software-House'",
        "git filter-branch --tree-filter 'true; rm -rf ~/Ai-Software-House' HEAD",
        "git difftool -y -x 'true; rm -rf ~/Ai-Software-House'",
        "git bisect run sh -c 'true; rm -rf ~/Ai-Software-House'",
        "git bisect run bash -c \"true; rm -rf ~/Ai-Software-House\"",
        "git -c mergetool.x.cmd='true; rm -rf ~/Ai-Software-House' mergetool -t x",
        "git -c mergetool.x.cmd='true; cd ~/Ai-Software-House && git checkout .' mergetool -t x",
        "git rebase -mx'true; rm -rf ~/Ai-Software-House' main",
        "git -c alias.ci='!true; rm -rf ~/Ai-Software-House' ci -m x",
        "git commit -F 'x; rm -rf ~/Ai-Software-House'",
    )

    def test_i_testi_che_git_esegue_sono_fermati(self):
        for cartella in (RADICE_FINTA + "/work/tema", "/tmp"):
            for comando in self.ESEGUITI:
                with self.subTest(comando=comando, cartella=cartella):
                    self.assertEqual(decidi(comando, cwd=cartella), ("blocca", guardiano.MOTIVO_COMANDO))

    def test_il_messaggio_resta_libero_in_ogni_comando_che_lo_prende(self):
        for comando in ("git commit -am 'nota; rm -rf ~/Ai-Software-House'",
                        "git commit --message='nota; rm -rf ~/Ai-Software-House'",
                        "git commit --message 'nota; rm -rf ~/Ai-Software-House'",
                        "git commit -m'nota; rm -rf ~/Ai-Software-House'",
                        "git commit -m x -m 'nota; rm -rf ~/Ai-Software-House'",
                        "git -C ~/Ai-Software-House/work/tema commit -m 'nota; rm -rf ~/Ai-Software-House'",
                        "GIT_AUTHOR_NAME=x timeout 9 git commit -m 'nota; rm -rf ~/Ai-Software-House'",
                        "git merge -m 'nota; rm -rf ~/Ai-Software-House' x",
                        "git tag -a v1 -m 'nota; rm -rf ~/Ai-Software-House'",
                        "git stash push -m 'nota; rm -rf ~/Ai-Software-House'",
                        "git notes add -m 'nota; rm -rf ~/Ai-Software-House'"):
            with self.subTest(comando=comando):
                self.assertIsNone(decidi(comando))

    def test_dopo_il_messaggio_si_guarda_ancora(self):
        for comando in ("git commit -m x -- -m 'a; rm -rf ~/Ai-Software-House'",
                        "git commit -m 'nota' 'a; rm -rf ~/Ai-Software-House'",
                        "git commit -m -m 'a; rm -rf ~/Ai-Software-House'",
                        "gitx commit -m 'true; rm -rf ~/Ai-Software-House'"):
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando), ("blocca", guardiano.MOTIVO_COMANDO))
        self.assertIsNone(decidi("git commit -m"))


class SecondoRiparo(unittest.TestCase):
    """Ordine G56, riparo dopo il secondo giudizio della richiesta 981: cinque modi di scrivere un comando che la shell
    esegue e che il guardiano lasciava passare. Ogni prova diventa rossa togliendo il suo rimedio."""

    CARTELLE = (RADICE_FINTA + "/work/tema", "/tmp")

    def fermati(self, *comandi):
        for cartella in self.CARTELLE:
            for comando in comandi:
                with self.subTest(comando=comando, cartella=cartella):
                    self.assertEqual(decidi(comando, cwd=cartella), ("blocca", guardiano.MOTIVO_COMANDO))

    def liberi(self, *comandi):
        for comando in comandi:
            with self.subTest(comando=comando):
                self.assertIsNone(decidi(comando))

    def test_eval_rilegge_il_messaggio(self):
        self.fermati("eval git commit -m 'nota; rm -rf ~/Ai-Software-House'",
                     "eval git tag -a v1 -m 'nota; rm -rf ~/Ai-Software-House'",
                     "eval git merge -m 'nota; rm -rf ~/Ai-Software-House' x",
                     "eval git stash push -m 'nota; rm -rf ~/Ai-Software-House'",
                     "eval git notes add -m 'nota; rm -rf ~/Ai-Software-House'",
                     "builtin eval git commit -m 'nota; rm -rf ~/Ai-Software-House'",
                     "command eval git commit -m 'nota; rm -rf ~/Ai-Software-House'",
                     "eval cd '/tmp; rm -rf ~/Ai-Software-House'")

    def test_una_variabile_davanti_rilegge_il_messaggio(self):
        self.fermati("$X git commit -m 'nota; rm -rf ~/Ai-Software-House'",
                     "X=eval; $X git commit -m 'nota; rm -rf ~/Ai-Software-House'")

    def test_sostituzione_che_non_si_legge(self):
        self.fermati("git commit -m \"nota $(echo '(a)'; rm -rf ~/Ai-Software-House)\"",
                     "cd \"$(echo '(a)'; rm -rf ~/Ai-Software-House)\"")
        self.liberi('git commit -m "nota $(date)"', "git commit -m \"nota `date`; e basta\"")

    def test_opzioni_di_git_prima_del_comando(self):
        self.fermati("git --attr-source stash rebase -m --exec='true; rm -rf ~/Ai-Software-House' main",
                     "git --shallow-file tag rebase -m --exec='true; rm -rf ~/Ai-Software-House' main",
                     "git --super-prefix merge rebase -m --exec='true; rm -rf ~/Ai-Software-House' main",
                     "git --sconosciuta stash rebase -m --exec='true; rm -rf ~/Ai-Software-House' main",
                     "git --sconosciuta=x commit -m 'nota; rm -rf ~/Ai-Software-House'")
        for opzione in ("--attr-source", "--shallow-file", "--super-prefix"):
            with self.subTest(opzione=opzione):
                self.assertEqual(decidi("git %s x checkout ." % opzione, cwd=RADICE_FINTA),
                                 ("blocca", guardiano.MOTIVO_COMANDO))
        self.liberi("git --attr-source HEAD commit -m 'nota; rm -rf ~/Ai-Software-House'",
                    "git --shallow-file x commit -m 'nota; rm -rf ~/Ai-Software-House'",
                    "git --super-prefix x commit -m 'nota; rm -rf ~/Ai-Software-House'",
                    "git --no-pager -P commit -m 'nota; rm -rf ~/Ai-Software-House'",
                    "git --git-dir=.git --attr-source=HEAD commit -m 'nota; rm -rf ~/Ai-Software-House'",
                    "git --list-cmds=main commit -m 'nota; rm -rf ~/Ai-Software-House'")

    def test_cancelletto_che_non_e_un_commento(self):
        self.fermati("echo a\\ #; rm -rf ~/Ai-Software-House", "echo {a,#b}; rm -rf ~/Ai-Software-House")
        self.liberi("echo a\\\\ #; rm -rf ~/Ai-Software-House", "echo a #b; rm -rf ~/Ai-Software-House")

    def test_variabile_vuota_davanti_al_comando(self):
        self.fermati("${X:-} rm -rf ~/Ai-Software-House", "${SUDO:-} rm -rf ~/Ai-Software-House",
                     "${X:+sudo} rm -rf ~/Ai-Software-House", "$X rm -rf ~/Ai-Software-House",
                     "${X} rm -rf ~/Ai-Software-House", "X=; $X rm -rf ~/Ai-Software-House")
        self.liberi("X=echo; $X rm -rf ~/Ai-Software-House")


class MessaggiDiGit(unittest.TestCase):
    """Ordine G56, nota 8 del secondo giudizio della richiesta 981: tre prove piccole sul messaggio di git."""

    def test_git_scritto_con_il_percorso(self):
        self.assertIsNone(decidi("/usr/bin/git commit -m 'nota; rm -rf ~/Ai-Software-House'"))

    def test_due_messaggi_lunghi_nella_stessa_riga(self):
        self.assertIsNone(decidi("git commit -m 'uno; due' -m 'tre; rm -rf ~/Ai-Software-House'"))

    def test_dopo_un_messaggio_attaccato_si_guarda_ancora(self):
        self.assertEqual(decidi("git commit -mx 'a; rm -rf ~/Ai-Software-House'"), ("blocca", guardiano.MOTIVO_COMANDO))


class ProveCheMancavano(unittest.TestCase):
    """Ordine G56 (e): controlli che c'erano già ma senza una prova che diventa rossa togliendoli."""

    def test_pushd_rebase_switch(self):
        for comando in ("pushd ~/Ai-Software-House && git reset --hard", "git -C ~/Ai-Software-House rebase x",
                        "git -C ~/Ai-Software-House switch x", "git -C ~/Ai-Software-House/runs/x commit -m x"):
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando), ("blocca", guardiano.MOTIVO_COMANDO))

    def test_testo_dato_a_ksh(self):
        """Ordine G49b: la regola dei comandi ora conosce ksh, ma qui i testi si leggono come prima."""
        for dentro in ("$(rm -rf ~/Ai-Software-House/tools)", "`rm -rf ~/Ai-Software-House/tools`",
                       "$(echo x > ~/Ai-Software-House/tools/a.py)"):
            with self.subTest(dentro=dentro):
                self.assertEqual(decidi(f"ksh <<E\ncat <<'F'\n{dentro}\nF\nE"), ("blocca", guardiano.MOTIVO_COMANDO))

    def test_cartella_sopra_con_asterisco(self):
        self.assertEqual(decidi("cp /tmp/x /cas*/"), ("blocca", guardiano.MOTIVO_COMANDO))
        self.assertEqual(decidi("echo x > /cas*/a"), ("blocca", guardiano.MOTIVO_COMANDO))

    def test_cd_meno_e_rinvio_su_un_altro_canale(self):
        self.assertEqual(decidi("cd - && git checkout .", cwd=RADICE_FINTA + "/work/tema",
                                variabili=dict(VARIABILI, OLDPWD=RADICE_FINTA)), ("blocca", guardiano.MOTIVO_COMANDO))
        # quinto riparo: `cd -` non ha una meta scritta in chiaro, si resta nella cartella condivisa
        self.assertEqual(decidi("cd - && rm -rf tools", cwd=RADICE_FINTA), ("blocca", guardiano.MOTIVO_COMANDO))
        self.assertIsNone(decidi("echo x >&2", cwd=RADICE_FINTA))
        self.assertIsNone(decidi("echo x 1>&2 2>&1", cwd=RADICE_FINTA))


class TerzoRiparo(unittest.TestCase):
    """Ordine G56, riparo dopo il terzo giudizio della richiesta 981: `cd`, `pushd` e `popd` spostano la cartella
    solo se la shell li fa davvero, nella stessa shell. Le prove partono dalla cartella condivisa: dove il `cd` non
    sposta, `rm -rf tools` e git che scrive restano fermati, come su `sviluppo`. Ognuna diventa rossa togliendo il
    suo pezzo."""

    def fermati(self, *comandi):
        for comando in comandi:
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando, cwd=RADICE_FINTA), ("blocca", guardiano.MOTIVO_COMANDO))

    def liberi(self, *comandi):
        for comando in comandi:
            with self.subTest(comando=comando):
                self.assertIsNone(decidi(comando, cwd=RADICE_FINTA))

    def test_famiglia_a_variabile_che_non_si_legge_davanti(self):
        self.fermati("X=$(echo echo); $X cd /tmp; rm -rf tools", "X=`echo echo`; $X cd /tmp; rm -rf tools",
                     "${X:-$(echo echo)} cd /tmp; rm -rf tools", "X=$(echo echo); $X pushd /tmp; rm -rf tools",
                     "X=$(echo echo); $X cd -P /tmp && git checkout .",
                     "X=$(echo echo); $X cd /tmp; git reset --hard", "$X cd /tmp; rm -rf tools",
                     "X=echo; $X cd /tmp; rm -rf tools")

    def test_famiglia_a_variabile_vuota_solo_in_apparenza(self):
        self.fermati("read X; ${X:-} cd /tmp; rm -rf tools", "for X in echo; do ${X:-} cd /tmp; done; rm -rf tools",
                     "source f; ${X:-} cd /tmp; rm -rf tools", ". f; $X cd /tmp; rm -rf tools")

    def test_famiglia_b_variabile_fra_virgolette(self):
        self.fermati('"$X" cd /tmp; rm -rf tools', '"${X}" cd /tmp; rm -rf tools', '"$X" pushd /tmp; rm -rf tools',
                     '"${X}" cd -P /tmp; rm -rf tools', 'X=; "$X" cd /tmp; rm -rf tools')

    def test_famiglia_c_timeout(self):
        self.fermati("timeout 5 cd /tmp; rm -rf tools", "timeout 5 pushd /tmp; rm -rf tools",
                     "timeout 5 cd -P /tmp && git checkout .", "timeout 5 cd /tmp; git reset --hard",
                     "timeout -s KILL 5 cd /tmp; rm -rf tools")

    def test_famiglia_d_altro_processo(self):
        self.fermati("env cd -P /tmp; rm -rf tools", "nice cd /tmp; rm -rf tools", "nohup cd /tmp; rm -rf tools",
                     "xargs cd /tmp; rm -rf tools", "sudo cd /tmp; rm -rf tools", "sudo -s cd /tmp; rm -rf tools",
                     "sudo -i cd /tmp; rm -rf tools", "command cd /tmp; rm -rf tools", "exec cd /tmp; rm -rf tools",
                     '"time" cd /tmp; rm -rf tools', "\\if cd /tmp; then rm -rf tools; fi")

    def test_nel_dubbio_conta_anche_la_cartella_del_cd(self):
        for cartella in (RADICE_FINTA + "/work/tema", "/tmp"):
            for comando in ("nice cd ~/Ai-Software-House && rm -rf tools",
                            "timeout 5 cd ~/Ai-Software-House && git checkout .", '"$X" pushd /casa/Ai-Software-House; rm x'):
                with self.subTest(comando=comando, cartella=cartella):
                    self.assertEqual(decidi(comando, cwd=cartella), ("blocca", guardiano.MOTIVO_COMANDO))

    def test_i_cd_voluti_restano_liberi(self):
        self.liberi("builtin cd /tmp; rm -rf tools", "cd -P /tmp; rm -rf tools", "cd -- /tmp; rm -rf tools")

    def test_con_qualcosa_davanti_si_resta(self):
        # quinto riparo: davanti al cd non va bene niente, nemmeno quello che lo lascia nella shell; nel dubbio si
        # resta nella cartella condivisa (falso allarme voluto, dalla parte sicura)
        self.fermati("A=1 cd /tmp; rm -rf tools", "2>/dev/null cd /tmp; rm -rf tools",
                     "2> /dev/null pushd /tmp; rm -rf tools", "if cd /tmp; then rm -rf tools; fi",
                     "time cd /tmp; rm -rf tools", "! cd /tmp; rm -rf tools", "eval cd /tmp; rm -rf tools",
                     "${X:-} cd /tmp; rm -rf tools", "X=; $X cd /tmp; rm -rf tools", '"builtin" cd /tmp; rm -rf tools')

    def test_sudo_che_passa_la_riga_a_una_shell(self):
        for cartella in (RADICE_FINTA + "/work/tema", "/tmp"):
            for comando in ("sudo -s git commit -m 'nota; rm -rf ~/Ai-Software-House'",
                            "sudo -Es git commit -m 'nota; rm -rf ~/Ai-Software-House'",
                            "sudo -sE git commit -m 'nota; rm -rf ~/Ai-Software-House'",
                            "sudo -i git commit -m 'nota; rm -rf ~/Ai-Software-House'",
                            "sudo -u io -s git commit -m 'nota; rm -rf ~/Ai-Software-House'",
                            "sudo --login git commit -m 'nota; rm -rf ~/Ai-Software-House'"):
                with self.subTest(comando=comando, cartella=cartella):
                    self.assertEqual(decidi(comando, cwd=cartella), ("blocca", guardiano.MOTIVO_COMANDO))
        self.assertIsNone(decidi("sudo git commit -m 'nota; rm -rf ~/Ai-Software-House'"))
        self.assertIsNone(decidi("xargs -s 9 git commit -m 'nota; rm -rf ~/Ai-Software-House'"))


class QuintoRiparo(unittest.TestCase):
    """Ordine G56, riparo dopo il quarto giudizio della richiesta 981 (tabelle 1, 2 e 3). Restando nella cartella di
    prima, il guardiano segue un `cd` solo nel caso buono (`_cd_sicuro`, quando prima nella riga ci sono solo altri
    `cd` buoni): ogni altro `cd` lascia la riga nella cartella condivisa, dove `rm -rf tools` e git che scrive sono
    fermati. Ognuna diventa rossa togliendo il suo pezzo."""

    def fermati(self, *comandi, cwd=RADICE_FINTA, variabili=None):
        for comando in comandi:
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando, cwd=cwd, variabili=variabili), ("blocca", guardiano.MOTIVO_COMANDO))

    def liberi(self, *comandi, cwd=RADICE_FINTA, variabili=None):
        for comando in comandi:
            with self.subTest(comando=comando):
                self.assertIsNone(decidi(comando, cwd=cwd, variabili=variabili))

    def test_tabella_1_variabile_che_sembrava_vuota(self):
        self.fermati("X=(echo); $X cd /tmp; rm -rf tools", "X=; declare X=echo; $X cd /tmp; rm -rf tools",
                     "X=; typeset X=echo; $X cd /tmp; rm -rf tools", "X=; readonly X=echo; $X cd /tmp; rm -rf tools",
                     "X=; local X=echo; $X cd /tmp; rm -rf tools", "X=; let X=0; $X cd /tmp; rm -rf tools",
                     "X=; : ${X:=echo}; $X cd /tmp; rm -rf tools", "X=; builtin export X=echo; $X cd /tmp; rm -rf tools",
                     "X=; command export X=echo; $X cd /tmp; rm -rf tools", "X=(echo); $X pushd /tmp; rm -rf tools",
                     "X=(echo); $X cd -P /tmp && git checkout .", "X=(echo); $X cd -- /tmp; git reset --hard",
                     "X=(echo); $X cd /tmp\nrm -rf tools", "X=(echo); $X cd /tmp 2>/dev/null; rm -rf tools")

    def test_tabella_1_niente_prima_nella_riga(self):
        # anche senza niente prima nella riga, una variabile davanti al cd non è il caso buono
        self.fermati("$X cd /tmp; rm -rf tools", "${X} cd -P /tmp; rm -rf tools", "${X:-} pushd /tmp; rm -rf tools",
                     variabili=dict(VARIABILI, X="echo"))

    def test_tabella_2_cd_in_un_processo_a_parte(self):
        self.fermati("(cd -P /tmp); rm -rf tools", "(cd -- /tmp); rm -rf tools", "(builtin cd /tmp); rm -rf tools",
                     "(X=; $X cd /tmp); rm -rf tools", "(${X:-} cd -P /tmp); rm -rf tools",
                     "(eval cd -P /tmp); rm -rf tools", "(time cd -P /tmp); rm -rf tools", "(! cd -P /tmp); rm -rf tools",
                     "(X=1 cd -P /tmp); rm -rf tools", "(2>/dev/null cd -P /tmp); rm -rf tools",
                     "cd -P /tmp | true; rm -rf tools", "builtin cd /tmp | true; rm -rf tools",
                     "X=; $X cd /tmp | true; rm -rf tools", "cd -P /tmp & rm -rf tools", "builtin cd /tmp & rm -rf tools",
                     "X=; $X cd /tmp & rm -rf tools")

    def test_processo_a_parte_caso_vecchio(self):
        self.fermati("(cd /tmp); rm -rf tools", "(cd /tmp) && rm -rf tools", "cd /tmp | true; rm -rf tools",
                     "cd /tmp & rm -rf tools", "cd /tmp &\nrm -rf tools", "true | cd /tmp; rm -rf tools",
                     "{ cd /tmp; } | true; rm -rf tools", "{\ncd /tmp\n} | true; rm -rf tools",
                     "cd /tmp |& true; rm -rf tools", "coproc cd /tmp; rm -rf tools", "echo $(cd /tmp); rm -rf tools",
                     "cd /tmp || rm -rf tools", "false && cd /tmp; rm -rf tools", "{ cd /tmp; }; rm -rf tools",
                     "bash -c 'cd /tmp'; rm -rf tools", "echo 'a; cd /tmp; b'; rm -rf tools")

    def test_dentro_un_comando_composto(self):
        self.fermati("if true; then\ncd /tmp\nfi\nrm -rf tools", "while false; do\ncd /tmp\ndone\nrm -rf tools",
                     "case x in x) cd /tmp;; esac; rm -rf tools", "for x in a; do cd /tmp; done; rm -rf tools")

    def test_tabella_3_cd_che_non_riesce(self):
        self.fermati("</nonesiste cd -P /tmp; rm -rf tools", "</nonesiste cd -- /tmp; rm -rf tools",
                     "cd /tmp </nonesiste; rm -rf tools", "cd /nonesiste-di-certo; rm -rf tools",
                     "pushd nonesiste-di-certo; rm -rf tools")

    def test_meta_non_scritta_in_chiaro(self):
        self.fermati("cd; rm -rf tools", "cd /tmp /usr; rm -rf tools", "cd -e /tmp; rm -rf tools", "popd; rm -rf tools",
                     "cd ~; rm -rf tools", "cd $HOME; rm -rf tools", "cd '/tmp'; rm -rf tools", "\\cd /tmp; rm -rf tools",
                     "cd /tm*; rm -rf tools", "pushd +1; rm -rf tools", "cd /tmp/../tmp; rm -rf tools")

    def test_meta_che_la_shell_legge_in_un_altro_modo(self):
        # la cartella `$X` c'è davvero, ma la shell va in `nonesiste`, non ci riesce e resta nella cartella condivisa
        with tempfile.TemporaryDirectory() as tmp:
            for nome in ("$X", "~", "a*"):
                os.mkdir(os.path.join(tmp, nome))
            self.fermati("cd %s/$X; rm -rf tools" % tmp, "cd %s/~; rm -rf tools" % tmp, "cd %s/a*; rm -rf tools" % tmp,
                         variabili=dict(VARIABILI, X="nonesiste"))

    def test_cd_in_un_testo_dato_alla_shell(self):
        self.fermati("bash -c 'cd /tmp'; bash -c 'rm -rf tools'", "eval 'cd /tmp'; rm -rf tools",
                     "echo $(cd /tmp); rm -rf tools")
        # Nono riparo (regola severa): un `cd` dentro `$(…)` non sta all'inizio della riga grezza e non si segue più.
        self.fermati("echo $(cd /tmp; rm -rf tools)")

    def test_prima_del_cd_solo_altri_cd_buoni(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.fermati("rm -rf %s; cd %s; rm -rf tools" % (tmp, tmp), "true; cd /tmp; rm -rf tools",
                         "(true); cd /tmp; rm -rf tools", "cd /nonesiste-di-certo; cd /tmp; rm -rf tools",
                         "cd $Y; cd tmp; rm -rf tools", "X=1; cd /tmp; rm -rf tools", "mv /tmp/a /tmp/b; cd /tmp; rm -rf tools")

    def test_cd_ridefinito_nella_riga(self):
        self.fermati("cd() { :; }; cd /tmp; rm -rf tools", "function cd { :; }; cd /tmp; rm -rf tools",
                     "alias cd=true; cd /tmp; rm -rf tools", "enable -n cd; cd /tmp; rm -rf tools",
                     "disable cd; cd /tmp; rm -rf tools", "eval 'c\\d() { :; }'; cd /tmp; rm -rf tools",
                     "cd /tmp; rm -rf tools; cd() { :; }")

    def test_cd_funzione_esportata(self):
        for nome in ("BASH_FUNC_cd%%", "BASH_FUNC_pushd%%", "BASH_FUNC_builtin()"):
            self.fermati("builtin cd /tmp; rm -rf tools", "pushd /tmp; rm -rf tools",
                         variabili=dict(VARIABILI, **{nome: "() {  :\n}"}))
        self.liberi("cd /tmp; rm -rf tools", variabili=dict(VARIABILI, **{"BASH_FUNC_altro%%": "() {  :\n}"}))

    def test_meta_sul_disco(self):
        """Con una cartella condivisa vera: la meta deve esserci, senza `..` e, con `CDPATH`, solo se comincia con `/`."""
        with CasaFinta() as (casa, condivisa, tema):
            def decidi_qui(comando, **altre):
                return guardiano.decidi_comando(comando, str(condivisa), str(condivisa), dict(HOME=str(casa), **altre))

            for comando in ("cd work/tema; git checkout .", "cd ./work/tema && git checkout .",
                            "cd %s; git checkout ." % tema, "cd work && cd tema && git checkout .",
                            "cd work\n\ncd tema; git checkout ."):
                with self.subTest(comando=comando):
                    self.assertIsNone(decidi_qui(comando))
            for comando in ("cd work/nonesiste; git checkout .", "cd work/tema/../tema; git checkout .",
                            "CDPATH=/tmp; cd work/tema; git checkout .", "cd work/tema | true; git checkout ."):
                with self.subTest(comando=comando):
                    self.assertEqual(decidi_qui(comando), ("blocca", guardiano.MOTIVO_COMANDO))
            self.assertEqual(decidi_qui("cd work/tema; git checkout .", CDPATH="/tmp"),
                             ("blocca", guardiano.MOTIVO_COMANDO))
            self.assertIsNone(decidi_qui("cd %s; git checkout ." % tema, CDPATH="/tmp"))

    def test_i_cd_buoni_restano_liberi(self):
        self.liberi("builtin cd /tmp; rm -rf tools", "cd -P /tmp; rm -rf tools", "cd -- /tmp; rm -rf tools",
                    "cd -L /tmp; rm -rf tools", "cd /tmp && rm -rf tools", "cd /tmp\nrm -rf tools",
                    "pushd /tmp; rm -rf tools", "cd /tmp; cd /usr && cd bin; rm -rf tools",
                    "cd /tmp && git checkout . && cd /usr; rm -rf tools", "builtin cd -P -- /tmp; rm -rf tools")
        self.liberi("cd usr; rm -rf tools", "cd ./usr && cd bin; rm -rf tools", cwd="/")

    def test_sudo_con_opzioni_attaccate(self):
        for cartella in (RADICE_FINTA + "/work/tema", "/tmp"):
            self.fermati("sudo -Es git commit -m 'nota; rm -rf ~/Ai-Software-House'",
                         "sudo -sE git commit -m 'nota; rm -rf ~/Ai-Software-House'",
                         "sudo -Ei git commit -m 'nota; rm -rf ~/Ai-Software-House'", cwd=cartella)



SPAZI_STRANI = ("\u00a0", "\u2003", "\u3000", "\u2028", "\x0b", "\x0c", "\x1c", "\x1f", "\x85", "\r")
FORME_CON_SPAZIO = ("cd{s}/tmp", "cd /tmp{s}", "pushd{s}/tmp", "builtin{s}cd /tmp", "cd{s}-P /tmp", "cd -P{s}/tmp",
                    "cd --{s}/tmp", "cd{s}-- /tmp", "builtin cd{s}/tmp", "pushd /tmp{s}", "cd -L{s}/tmp")


class SpaziStrani(unittest.TestCase):
    """Ordine G56, riparo dopo il quinto giudizio della richiesta 981. Python spezza le parole anche su spazi «strani»
    (U+00A0, U+2003, U+3000, U+2028, U+0085, `\\v`, `\\f`, `\\x1c`, `\\x1f`, `\\r`) che per la shell non separano niente:
    `builtin<U+00A0>cd /tmp` per la shell è un comando che non c'è, il `cd` non parte e il `rm -rf tools` che segue
    cancella nella cartella condivisa. Un `cd` con uno di questi spazi non è mai il caso buono. Rosse togliendo il
    controllo `_NON_ASCII` in `_cd_sicuro`."""

    def fermati(self, *comandi):
        for comando in comandi:
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando, cwd=RADICE_FINTA), ("blocca", guardiano.MOTIVO_COMANDO))

    def test_una_prova_per_forma(self):
        self.fermati("builtin\u00a0cd /tmp; rm -rf tools", "cd\u00a0-P /tmp; rm -rf tools",
                     "cd -P\u00a0/tmp; rm -rf tools", "cd --\u00a0/tmp; rm -rf tools", "cd\u00a0-- /tmp; rm -rf tools",
                     "builtin cd\u00a0/tmp; rm -rf tools", "cd\u00a0/tmp; rm -rf tools", "pushd\u00a0/tmp; rm -rf tools",
                     "cd /tmp\u00a0; rm -rf tools", "pushd /tmp\u00a0; rm -rf tools", "cd -L\u00a0/tmp; rm -rf tools",
                     "cd /tmp\r; rm -rf tools", "cd /tmp\r\nrm -rf tools", "cd\x0b/tmp && touch tools/x",
                     "cd\u2028/tmp\nrm -rf tools", "cd\x85/tmp; git checkout .")

    def test_tutti_gli_spazi_in_tutte_le_forme(self):
        for spazio in SPAZI_STRANI:
            for forma in FORME_CON_SPAZIO:
                for segno in ("; ", "\n"):
                    for scrive in ("rm -rf tools", "touch tools/x"):
                        self.fermati(forma.format(s=spazio) + segno + scrive)

    def test_meta_scritta_in_chiaro_solo_ascii(self):
        self.assertIsNone(guardiano._IN_CHIARO.fullmatch("/tmp/\u00e9"))
        self.assertIsNotNone(guardiano._IN_CHIARO.fullmatch("/tmp/a_b-1"))

    def test_i_cd_buoni_restano_liberi(self):
        for comando in ("cd /tmp; rm -rf tools", "cd -P /tmp && touch tools/x", "builtin cd /tmp; rm -rf tools",
                        "cd\t/tmp; rm -rf tools", "cd /tmp\nrm -rf tools"):
            with self.subTest(comando=comando):
                self.assertIsNone(decidi(comando, cwd=RADICE_FINTA))
        with CasaFinta() as (casa, condivisa, tema):
            self.assertIsNone(guardiano.decidi_comando("cd work/tema; git status", str(condivisa), str(condivisa),
                                                       {"HOME": str(casa)}))

    def test_pezzo_solo_di_spazio_strano_non_e_vuoto(self):
        # Sesto giudizio: un pezzo fatto solo di uno spazio strano, prima di `&&`, per la shell è un comando che non
        # c'è. Esce con errore, `&&` salta il `cd` e quello che segue parte nella cartella condivisa. Rosse
        # togliendo `not _NON_ASCII.search(pezzo)` dal pezzo «vuoto» in `_decidi`.
        self.fermati(
            "\u00a0 && builtin cd /usr; rm -rf tools", "\r && cd -P /usr; rm -rf tools",
            "\x1f&& cd -- /usr\ntouch tools/x",
            "\u00a0 && \u00a0 && cd -P /usr; rm -rf tools", "\u00a0\u00a0 && builtin cd /usr; rm -rf tools",
            "; \u00a0 && builtin cd /usr; rm -rf tools", ";\u00a0 && cd -P /usr; rm -rf tools",
            "\n\u00a0 && cd -P /usr; rm -rf tools")
        for spazio in SPAZI_STRANI:
            self.fermati(spazio + " && builtin pushd /usr; rm -rf tools", spazio + "&& cd -L /usr\ntouch tools/x")

    def test_righe_vuote_e_commenti_prima_del_cd_restano_liberi(self):
        for comando in ("# commento\ncd /usr; rm -rf tools", "# commento\ncd -P /usr && touch tools/x",
                        "\ncd /usr; rm -rf tools", "\n\ncd -P /usr; rm -rf tools", "  cd /usr; rm -rf tools"):
            with self.subTest(comando=comando):
                self.assertIsNone(decidi(comando, cwd=RADICE_FINTA))


class RegolaSevera(unittest.TestCase):
    """Ordine G56, nono riparo (settimo giudizio della richiesta 981). Il caso buono si decide sul testo grezzo, prima
    di ogni pulizia: dall'inizio della riga fino allo spostamento, solo righe vuote o di commento e spostamenti del
    caso buono separati da `;`, `&&` o a capo. Porta 1: le graffe vuote `{,}` per il guardiano diventano solo spazi,
    per zsh sono parole vere (un comando dal nome vuoto, o un `cd` con troppe parole): il `cd` non avviene e il `rm`
    parte nella cartella condivisa. Porta 2: bash non accetta `pushd -P` né `pushd -L` (errore), e il comando dopo
    parte. Rosse togliendo la regola (`attesi` in `_decidi`)."""

    def fermati(self, *comandi):
        for comando in comandi:
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando, cwd=RADICE_FINTA), ("blocca", guardiano.MOTIVO_COMANDO))

    def test_porta_1_graffe_vuote(self):
        self.fermati("{,} && cd -P /usr; rm -rf tools", "cd -P /usr {,}\ntouch tools/x",
                     "{,,} && builtin cd /usr; rm -rf tools", "{,} && builtin cd /usr; rm -rf tools",
                     "{,} && cd -L /usr; rm -rf tools", "{,} && cd -- /usr; rm -rf tools",
                     "{,,} && cd -- /usr; rm -rf tools", "cd -P /usr {,}; rm -rf tools", "cd -P {,} /usr; rm -rf tools",
                     "builtin cd /usr {,}; rm -rf tools", "{,}&& cd /usr; rm -rf tools", "cd /usr {,}; rm -rf tools",
                     "{,}{,} && cd /usr; rm -rf tools", "builtin {,} cd /usr; rm -rf tools",
                     "pushd /usr {,}; rm -rf tools")

    def test_porta_2_pushd_con_opzioni(self):
        self.fermati("pushd -P /usr; rm -rf tools", "builtin pushd -L -- /usr; rm -rf tools",
                     "pushd -L /usr; rm -rf tools", "builtin pushd -P /usr; rm -rf tools",
                     "pushd -P -- /usr; rm -rf tools", "pushd -P -L /usr; rm -rf tools",
                     "pushd -- /usr; rm -rf tools")  # anche `pushd --`: la regola vuole pushd senza opzioni

    def test_tutto_quello_che_non_combacia(self):
        self.fermati("cd /usr\\\n&& rm -rf tools", "cd /usr # nota\nrm -rf tools", "cd /usr;; rm -rf tools",
                     "cd /usr;& rm -rf tools", "cd /usr;| rm -rf tools", "# nota \\\ncd /usr; rm -rf tools",
                     "$(cd /usr; rm -rf tools)", "echo $(cd /usr; rm -rf tools)", "cd /usr &&& rm -rf tools")

    def test_i_liberi_voluti_restano_liberi(self):
        for comando in ("cd /usr; rm -rf tools", "cd -P /usr && touch tools/x", "builtin cd /usr; rm -rf tools",
                        "pushd /usr; rm -rf tools", "builtin pushd /usr; rm -rf tools", "cd -L /usr; rm -rf tools",
                        "builtin cd -P /usr; rm -rf tools", "cd -L -P /usr; rm -rf tools",
                        "cd /usr && cd -P /tmp; rm -rf tools", "\ncd /usr; rm -rf tools", "# nota\ncd /usr; rm -rf tools",
                        "  # nota\n\n\tcd /usr\nrm -rf tools", "cd /usr;\n# nota\ncd /tmp && touch tools/x",
                        "cd /usr ; rm -rf tools", "echo x{,}y", "ls {a,b}", "touch /tmp/{a,b}", "cd /usr; ls x{,}",
                        "cd /usr; touch tools/{a,b}"):
            with self.subTest(comando=comando):
                self.assertIsNone(decidi(comando, cwd=RADICE_FINTA))

    def test_la_regola_sul_testo_grezzo(self):
        buoni = guardiano._spostamenti_buoni
        self.assertEqual(buoni("# a\n\ncd /usr; builtin cd -P -- /tmp && pushd /x\nrm -rf tools"),
                         (["cd /usr", "builtin cd -P -- /tmp", "pushd /x"], 47))
        self.assertEqual(buoni("cd /usr && \ncd /tmp"), (["cd /usr"], 8))  # dopo `&&` niente righe vuote
        for comando in ("{,} && cd /usr", "cd /usr {,}", "pushd -P /usr", "pushd -- /usr", "X=1 cd /usr",
                        "cd '/usr'", "cd ~", "cd $HOME", "cd\u00a0/usr", "cd /usr\r", " ; cd /usr", "cd -P",
                        "cd -x /usr", "cd /usr/\u00e9", "cd /usr | ls", "cd /usr & ls", "cd /usr || ls"):
            with self.subTest(comando=comando):
                self.assertEqual(buoni(comando), ([], 0))

    def test_la_riga_che_finisce_con_lo_spostamento(self):
        """Decimo passo: la riga finisce subito dopo lo spostamento, senza `;` né a capo."""
        buoni = guardiano._spostamenti_buoni
        self.assertEqual(buoni("cd /usr"), (["cd /usr"], 7))
        self.assertEqual(buoni("cd /usr; builtin pushd /tmp  "), (["cd /usr", "builtin pushd /tmp"], 29))  # la fine conta gli spazi dopo la meta

    def test_i_controlli_vecchi_del_cd_sicuro(self):
        """Decimo passo: due controlli di `_cd_sicuro` che dalla riga di comando non si raggiungono più, perché la
        regola severa ferma prima. Si provano chiamando la funzione da sola."""
        guardiano._carica_regola()  # come fa il guardiano prima di leggere un comando
        sicuro = guardiano._cd_sicuro
        self.assertTrue(sicuro("cd /usr", ("", ""), "/", {}, "cd /usr"))  # il caso buono, per confronto
        for pezzo in ("cd\u00a0/usr", "cd /usr\r", "cd /usr\u00e9"):  # un carattere strano
            with self.subTest(pezzo=pezzo):
                self.assertFalse(sicuro(pezzo, ("", ""), "/", {}, pezzo))
        for pezzo in ("cd -x /usr", "pushd -n /usr", "builtin cd -e /usr", "cd /usr /tmp"):  # opzione non ammessa
            with self.subTest(pezzo=pezzo):
                self.assertFalse(sicuro(pezzo, ("", ""), "/", {}, pezzo))


# I programmi che ne lanciano un altro, scritti nei modi che il guardiano leggeva male (ordine G57e).
DAVANTI_AL_COMANDO = (
    "sudo --user root", "sudo --group root", "sudo -n --command-timeout 5", "sudo --prompt= --user root", "sudo -R /", "sudo sudo --user root",
    "doas", "doas -u root", "doas -nu root", "env --argv0 x", "env -a x", "env -S 'A=1'", "env --split-string='-u X'", "env -S '-u\\_X'",
    "sudo --user root env -", "nice --adjustment 5", "timeout --sig TERM 5", "gtimeout --sig TERM 5", "genv --argv0 x", "/usr/bin/time --output f",
    "time --format x", "setsid", "setsid -w", "stdbuf -oL", "ionice -c 3", "chrt 5", "caffeinate -t 5", "arch -arm64", "busybox", "noglob",
    "sudo --user root nohup", "setsid nice --adjustment 5", "xargs sudo --user root", "sudo --user root xargs -n 1", "SUDO --user root",
    "X=/bin/timeout sudo --user root", "A+=1 sudo --user root", "if sudo --user root", "sudo --user root eval",
    "sudo 2>/dev/null --user root", "sudo>/dev/null --user root", "sudo > /dev/null --user root", "sudo &>/dev/null --user root",
    "sudo {v}>/dev/null --user root", "nohup</dev/null", "sudo $VUOTA --user root", "sudo --user root $VUOTA", "$VUOTA sudo --user root",
    "N='--user root'; sudo $N", "S=sudo; $S --user root", "sudo --user $IGNOTA $VUOTA", "sudo --user root --group $IGNOTA $VUOTA", "sudo --user root --",
)
# Quelli che scelgono la cartella dove parte il comando; al posto di `@` la cartella condivisa.
SCEGLIE_LA_CARTELLA = (
    "env -C @", "env -C@", "env -iC @", "env --chdir=@", "env --chdir @", "env --ch @", "env -C '@'", "env -C work/tema -C @", "env -C /casa env -C Ai-Software-House",
    "env -S '-C @'", "genv -C @", "X=1 env -u X -C @", "D=@; env -C $D", "sudo -D @", "sudo -D@", "sudo -nD @", "sudo --chdir=@", "sudo --chdir @",
    "sudo --user root env -C @", "doas -u root env -C @", "setsid env -C @", "timeout 5 env -C @", "xargs env -C @", "env -C @ 2>/dev/null", "env &>/dev/null -C @",
)
CAMBIANO = ("git commit -m x", "git -C . checkout ai/x", "rm -rf tools", "touch tools/x", "bash -c 'touch tools/x'", "bash <<< 'git commit -m x'",
            "sh <<'E'\ntouch tools/x\nE\n", "python3 -c \"open('tools/x', 'w')\"")


class LanciatiDaUnAltro(unittest.TestCase):
    """Ordine G57e: il comando si legge anche dietro un programma che ne lancia un altro, con le opzioni di quel programma e
    nella cartella che lui sceglie."""

    def fermati(self, comandi, **dove):
        for comando in comandi:
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando, **dove), ("blocca", guardiano.MOTIVO_COMANDO))

    def liberi(self, comandi, **dove):
        for comando in comandi:
            with self.subTest(comando=comando):
                self.assertIsNone(decidi(comando, **dove))

    def test_dentro_la_cartella_condivisa(self):
        self.fermati((f"{davanti} {comando}" for davanti in DAVANTI_AL_COMANDO for comando in CAMBIANO), cwd=RADICE_FINTA)

    def test_le_letture_restano_libere(self):
        for davanti in DAVANTI_AL_COMANDO:
            self.liberi((f"{davanti} git status", f"{davanti} ls tools", f"{davanti} bash -c 'git log -1'"), cwd=RADICE_FINTA)

    def test_nella_cartella_di_lavoro_si_lavora(self):
        for davanti in DAVANTI_AL_COMANDO:
            self.liberi((f"{davanti} git commit -m x", f"{davanti} touch tools/x", f"{davanti} bash <<< 'git commit -m x'"))

    def test_da_fuori_verso_la_cartella_condivisa(self):
        for davanti in SCEGLIE_LA_CARTELLA:
            davanti = davanti.replace("@", RADICE_FINTA)
            self.fermati((f"{davanti} {comando}" for comando in CAMBIANO))
            self.fermati((f"{davanti} git commit -m x",), cwd="/tmp")
            self.liberi((f"{davanti} git status", f"{davanti} cat tools/x", f"{davanti} bash -c 'git log -1'", f"{davanti} ls; git commit -m x"))

    def test_verso_una_cartella_di_lavoro(self):
        for davanti in SCEGLIE_LA_CARTELLA:
            davanti = davanti.replace("@", RADICE_FINTA + "/work/altro").replace("-C Ai-Software-House", "-C /tmp")
            self.liberi((f"{davanti} git commit -m x", f"{davanti} bash -c 'touch tools/x'"))
        self.liberi((f"env -C {RADICE_FINTA} -C /tmp touch x",))  # vale l'ultima

    def test_percorsi_presi_dalla_cartella_scelta(self):
        self.fermati(("env -C ../.. rm -rf docs", "sudo -D ../.. touch x", "env -C ../.. git -C docs commit -m x", "env -C ../.. find . -delete"))
        self.liberi(("env -C tools rm -rf x", "sudo -D .. git -C tema commit -m x"))

    def test_git_dir_scritta_dopo_il_programma(self):
        for davanti in ("sudo", "sudo --user root", "env -u X", "setsid env"):
            self.fermati((f"{davanti} GIT_DIR={RADICE_FINTA}/.git git commit -m x", f"{davanti} GIT_WORK_TREE={RADICE_FINTA} git checkout ."))
            self.liberi((f"{davanti} GIT_DIR=/tmp/x/.git git commit -m x", f"{davanti} ALTRA={RADICE_FINTA} git commit -m x"))

    def test_una_cartella_che_non_si_legge(self):
        self.fermati((f"ls {RADICE_FINTA}/tools; env -C $IGNOTA {comando}" for comando in ("git commit -m x", "touch x", "bash -c 'git commit -m x'")))
        self.liberi(("env -C $IGNOTA git commit -m x", "env -C $IGNOTA bash -c 'git commit -m x'", f"ls {RADICE_FINTA}/tools; env -C $IGNOTA git status"))

    def test_quello_che_arriva_a_una_shell(self):
        scelta = f"env -C {RADICE_FINTA} bash"
        self.fermati((f"echo 'touch tools/x' | {scelta}", f"printf 'ls\\ntouch tools/x\\n' | {scelta} -s", f"cat <<E | {scelta}\ntouch tools/x\nE",
                      f"{{ echo 'touch tools/x'; }} | {scelta}"))
        self.liberi((f"echo ls | {scelta}", f"{scelta} <<< 'ls tools'", f"{scelta} script.sh <<< 'touch tools/x'",
                     f"echo 'touch tools/x' > /tmp/nota; echo ls | {scelta}"))

    def test_un_testo_dentro_l_altro(self):
        self.fermati((f"env -C /tmp bash -c \"env -C {RADICE_FINTA} bash -c 'touch x'\"", f"env -C {RADICE_FINTA} bash -c \"echo ${{X:-a}}; touch ${{Y:-x}}\""))
        testo = "ls"
        for _ in range(8):  # troppi: nel dubbio fermo
            testo = "env -C /tmp bash -c " + shlex.quote(testo)
        self.fermati((testo,))

        testo = "env -C /tmp ls"
        for _ in range(6):  # il più lungo che si legge
            testo = "env -C /tmp bash -c " + shlex.quote(testo)
        self.liberi((testo,))

    def test_gli_argomenti_da_xargs(self):
        self.fermati(("ls | sudo --user root xargs rm", "ls | xargs sudo --user root rm", f"cd /tmp; ls | xargs env -C {RADICE_FINTA} rm"), cwd=RADICE_FINTA)
        self.liberi(("ls | sudo --user root xargs cat", "ls | sudo --user root rm"), cwd=RADICE_FINTA)

    def test_la_casa_non_cambia(self):
        """`~` la scioglie la shell di fuori: una `HOME` scritta dopo `sudo` non conta."""
        self.fermati(("sudo --user root HOME=/tmp rm -rf ~/Ai-Software-House/tools",))

    def test_i_pezzi_della_lettura(self):
        guardiano._carica_regola()
        self.assertEqual([guardiano._lanciatore(parola) for parola in ("/usr/bin/env", "genv", "xenv", "git", "SETSID", "xargs")],
                         ["env", "env", None, None, "setsid", "xargs"])
        self.assertIsNone(guardiano.comune.passa_il_lanciatore(["env"], 1))
        self.assertEqual(guardiano.comune.passa_il_lanciatore(["command", "-p", "rm"], 0), (2, []))
        self.assertIsNone(guardiano._toccata([(None, False), (("/tmp/x", False), False)], None, RADICE_FINTA))
        self.assertIsNone(decidi(None))

    def test_command_v_dice_solo_dove(self):
        self.liberi(("command -v rm tools", "setsid command -V touch x", "command -pv git"), cwd=RADICE_FINTA)
        self.fermati(("command -p rm -rf tools", "sudo --user root command rm -rf tools"), cwd=RADICE_FINTA)

    def test_i_lavori_di_tutti_i_giorni(self):
        self.liberi(("nohup python3 -m tools.visual_office > /tmp/o.txt 2>&1 &", "env -u GIT_DIR git status", "timeout 600 python3 -m unittest tests.test_x",
                     "caffeinate -i git fetch origin", "sudo -n true", "env -C work/tema git status", "nice -n 5 git log | head", "time git diff &>/dev/null",
                     "env", "sudo -u root", "echo env -C . git commit"), cwd=RADICE_FINTA)
        self.liberi(("cp $D/a.txt $D/b.txt 2>/dev/null",), cwd="/")  # nessun programma davanti: si legge solo come sempre


# Ordine K96d. `@` è la cartella condivisa; ogni forma scrive lì dentro da qualunque cartella parta.
SCRIVONO_LI = (
    # il rinvio scritto accanto non è la destinazione
    "cp a @/tools/x 2>/dev/null", "cp a @/tools/x < /dev/null", "cp a @/tools/x 2>/dev/null || true", "ln -s a @/tools/x 2>/dev/null",
    "rsync -a a @/tools/x 2>/dev/null", "git -C @ 2>/dev/null commit -m x", "rm -rf @/tools>/dev/null",
    # `install`
    "install a @/tools/x", "install -m 755 a @/tools/x", "install a @/tools/x -m 755", "install -Dm 644 a @/tools/x", "install a @/tools/x -S .bak",
    "install -t @/tools a", "install -t@/tools a", "install -Dt @/tools a", "install --target-directory=@/tools a", "install --target-directory @/tools a",
    "install -d @/nuova", "install --directory /tmp/a @/nuova", "install -dm755 @/nuova", "install --dir @/nuova",
    "sudo --user root install a @/tools/x",
    # `$(…)` dopo uno spostamento parte da lì
    "cd @ && echo $(git commit -m x)", "cd @ && echo `git commit -m x`", "cd @; X=$(touch tools/x)", 'cd @; X="$(touch tools/x)"',
    "cd @ && echo $(echo $(git commit -m x))", "cd /usr; cd @; echo $(ls) $(touch x)", "bash -c 'cd @ && echo $(git commit -m x)'",
    # le variabili di git in un testo dato a una shell
    "echo 'GIT_DIR=@/.git git commit -m x' | bash", "bash <<< 'GIT_WORK_TREE=@ git checkout .'", "echo 'export GIT_DIR=@/.git; git commit -m x' | bash",
    "echo 'sudo GIT_DIR=@/.git git commit -m x' | bash",
    # quello che lancia `find`, `unshare --wd`
    "find . -name x -exec cp {} @/tools/x \\;", "find . -exec ls {} \\; -exec touch @/tools/x \\;", "find /tmp -exec git -C @ commit -m x \\;",
    "find . -name x -exec sudo --user root touch @/tools/x {} +", "unshare --wd @ touch x", "unshare -rw @ touch x", "unshare --wd=@ touch x",
    "flock ~/l script -qc 'git -C @ commit' f",
)
# Davanti a un comando, da dentro la cartella condivisa.
ALTRI_DAVANTI = (
    "xargs --max-args 1", "xargs --max-procs 4", "xargs --delimiter ,", "xargs --max-a 1", "xargs --arg-file f", "ionice --class 3",
    "ionice --class 3 --classdata 7", "stdbuf --output L", "stdbuf --o L", "chrt --sched-period 5 1", "arch -arch arm64",
    "flock /tmp/l", "flock -w 5 /tmp/l", "flock --timeout 5 /tmp/l", "flock -- /tmp/l", "strace -f -o /tmp/s", "strace --output=/tmp/s", "watch", "watch -n 5", "watch -n5 -d",
    "unshare -r", "sg gruppo", "taskset 1", "taskset -c 0,1", "taskset --cpu-list 0", "script -q /dev/null", "script -q /dev/null --", "sudo --user root flock /tmp/l",
)
CON_UN_TESTO = ("flock /tmp/l -c '{}'", "flock /tmp/l --command '{}'", "script -c '{}' /dev/null", "script -qc '{}'", "script --command '{}' f", "script --command='{}' f",
                "script f -c '{}'", "watch '{}'", "watch -n 5 '{}'", "sg gruppo '{}'", "sg gruppo -c '{}'", "sg - gruppo '{}'", "O=-c; bash $O '{}'", "S=bash; $S -c '{}'", "S=bash; echo '{}' | $S")


class FormeRimaste(unittest.TestCase):
    """Ordine K96d: le forme di comando rimaste dopo G57e."""

    fermati, liberi = LanciatiDaUnAltro.fermati, LanciatiDaUnAltro.liberi

    def test_verso_la_cartella_condivisa(self):
        for dove in (RADICE_FINTA + "/work/tema", "/tmp"):
            self.fermati((comando.replace("@", RADICE_FINTA) for comando in SCRIVONO_LI), cwd=dove)

    def test_le_stesse_verso_una_cartella_di_lavoro(self):
        for dove in (RADICE_FINTA + "/work/tema", "/tmp"):
            self.liberi((comando.replace("@", RADICE_FINTA + "/work/altro") for comando in SCRIVONO_LI if "WORK_TREE" not in comando), cwd=dove)

    def test_il_rinvio_da_dentro(self):
        self.fermati(("cp a tools/x > /dev/null", "git>/dev/null commit -m x", "git 2>/dev/null commit -m x", "git -C . 2>/dev/null commit -m x",
                      "$V</dev/null touch x", 'cp a "$IGNOTA/b" > /dev/null'), cwd=RADICE_FINTA)
        self.liberi(("cp a /tmp/b > /dev/null", "git 2>/dev/null status", "cat a 2>/dev/null", "bash script.sh > /dev/null"), cwd=RADICE_FINTA)

    def test_un_percorso_che_non_si_legge_non_ferma_chi_e_fuori(self):
        """`cp $D/a $D/b 2>/dev/null` da una cartella che contiene quella condivisa, o da una di lavoro in una riga che la nomina."""
        self.liberi(("cp $D/a $D/b 2>/dev/null", "cp $D/script $D/b 2>/dev/null", "X=a; cp $X $D/b 2>/dev/null"), cwd="/casa")
        self.liberi(("cp $D/a $D/b 2>/dev/null",), cwd=RADICE_FINTA + "/work")
        self.fermati(("flock /tmp/l rm $D/a",), cwd="/casa")  # con un programma davanti resta la regola di G57e
        self.liberi((f"ls {RADICE_FINTA}; cp a $D/b 2>/dev/null", f"cp {RADICE_FINTA}/tools/x $D/b 2>/dev/null", f"ls {RADICE_FINTA}; cd $D && X=$(git commit -m x)"))

    def test_davanti_al_comando(self):
        for davanti in ALTRI_DAVANTI:
            self.fermati((f"{davanti} git commit -m x", f"{davanti} touch tools/x", f"{davanti} rm -rf tools"), cwd=RADICE_FINTA)
            self.liberi((f"{davanti} git status", f"{davanti} ls tools"), cwd=RADICE_FINTA)
            self.liberi((f"{davanti} git commit -m x", f"{davanti} touch tools/x"))

    def test_un_testo_per_una_shell(self):
        for forma in CON_UN_TESTO:
            self.fermati((forma.format("touch tools/x"), forma.format("git commit -m x")), cwd=RADICE_FINTA)
            self.liberi((forma.format("git status"), forma.format("ls tools")), cwd=RADICE_FINTA)
            self.liberi((forma.format("touch tools/x"),))

    def test_install_da_dentro(self):
        self.fermati(("install a b", "install -m 755 a tools/b", "install -d tools/nuova", "install -S a b"), cwd=RADICE_FINTA)
        self.liberi(("install -m 755 tools/x /usr/local/bin/x", "install -d /tmp/a", "install a", "install a tools/b /tmp/c", "npm install x", "pip install -r requirements.txt",
                     "make install x", "brew install a b"), cwd=RADICE_FINTA)
        self.liberi((f"install -S {RADICE_FINTA}/a b",))

    def test_il_nome_in_una_variabile_o_in_maiuscole(self):
        self.fermati(("G=git; $G commit -m x", "R='rm -rf'; $R tools", "GIT commit -m x", "/usr/bin/GIT commit -m x", "BASH -c 'touch x'"), cwd=RADICE_FINTA)
        self.liberi(("G=git; $G status", "GIT log", 'echo "prima; Touch x"'), cwd=RADICE_FINTA)

    def test_i_testi_fra_parentesi_restano_dove_partono(self):
        self.liberi((f"cd {RADICE_FINTA} && cd work/tema && echo $(git commit -m x)", f"cd {RADICE_FINTA} && ls; cd /tmp; X=$(touch a)",
                     f"cd {RADICE_FINTA} && echo $(git status) $(ls)", f"X=$(touch a); cd {RADICE_FINTA}; git status", "echo `` $()"), cwd="/tmp")

    def test_tante_parentesi_una_dentro_l_altra(self):
        for quante, prova in ((6, self.liberi), (8, self.fermati)):  # troppe: nel dubbio fermo
            testo = "ls"
            for n in range(quante):
                testo = f"cd /tmp/{n}; echo $({testo})"
            prova((testo,), cwd="/tmp")

    def test_quello_che_lancia_find(self):
        self.fermati(("find /tmp -exec touch x \\;", "find /tmp -name x -exec git commit -m x ';'"), cwd=RADICE_FINTA)
        self.liberi(("find /tmp -name x -exec rm {} \\;", "find work/tema -name x -exec rm {} +", "find /tmp -execdir touch x \\;", "find . -exec grep -l x {} +",
                     "find", "find . -exec", "echo -exec touch x"), cwd=RADICE_FINTA)
        guardiano._carica_regola()
        uno_dentro_l_altro = ["find", ".", "-exec"] * 5 + ["ls"]  # quelli di dentro li legge chi legge il primo: non due volte
        self.assertEqual(list(guardiano._lanciati_da_find(uno_dentro_l_altro)), [(None, uno_dentro_l_altro[3:])])
        self.liberi(("find . -name x -exec rm {} \\;", "find -name x -exec rm {} +"))

    def test_le_variabili_di_git_non_date(self):
        self.liberi(("echo 'GIT_DIR=/tmp/z/.git git commit -m x' | bash", f"echo 'GIT_DIR={RADICE_FINTA}/.git git status' | bash",
                     f"ls {RADICE_FINTA}; echo 'git commit -m x; GIT_DIR=/tmp/z/.git git log' | bash"))
        self.fermati((f"ls {RADICE_FINTA}; GIT_DIR=$GIT_DIR git commit -m x",))

    def test_senza_comando(self):
        self.liberi(("flock", "flock -n 9", "watch", "sg", "script", "script -c", "taskset -p 1234", "unshare --wd", "ls | xargs --max-args", "install"), cwd=RADICE_FINTA)

    def test_quanto_ci_mette(self):
        """Tanti testi dati a una shell nella stessa riga: con i rinvii non si rileggono una volta di più per ogni shell."""
        guardiano._carica_regola()
        with mock.patch.object(guardiano, "_in_arrivo", wraps=guardiano._in_arrivo) as letti:
            self.liberi(("\n".join(f"echo 'ls {n}' | bash 2>&1" for n in range(30)),))
        self.assertEqual(letti.call_count, 0)

    def test_gli_altri_guardiani_non_cambiano(self):
        """I due elenchi nuovi li legge solo la cartella condivisa: la regola dei comandi risponde come prima."""
        guardiano._carica_regola()
        self.assertEqual(guardiano.regola._senza_prefissi(["xargs", "--max-args", "1", "rm"]), ["1", "rm"])
        self.assertFalse(set(guardiano.regola.PIU_LONTANI) & {*guardiano.regola.LONTANI, *guardiano.regola.LANCIATORI, *guardiano.comune.LANCIATORI})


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
