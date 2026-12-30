"""Ordine B77: la cartella condivisa non si tocca neanche con un comando del terminale.

Il guardiano tools/hooks/cartella_condivisa.py legge anche gli eventi `Bash`: cancellare, spostare, scrivere dentro
la cartella condivisa (fuori da `work/` e `runs/`) o farle cambiare stato con git viene fermato (uscita 2). Le
letture e il lavoro nelle cartelle `work/<tema>` passano. Le prove del criterio di accettazione lanciano il
guardiano come processo, come fa Claude Code, con una casa finta: `HOME` è una cartella provvisoria e
`~/Ai-Software-House` è un progetto git con `tools/session_sync.sh` e un worktree `work/tema`.
"""
import json
import os
import re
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

from tests import test_git_annidato  # noqa: E402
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
        # Il guardiano guarda anche la cartella di lavoro dove sta lui (K99c). Qui sta in una copia fuori da ogni progetto: così il
        # verdetto dipende dal comando, non dalla cartella da cui si lanciano le prove. Nel recinto di Linux quella ha un file
        # chiuso (`.env.example`, un nome da chiave), il guardiano non lo può guardare e nel dubbio ferma tutto.
        cls.guardiano = cls.casa / "guardiano"
        (cls.guardiano / "tools" / "hooks").mkdir(parents=True)
        for nome in ("comandi_distruttivi_regola.py", "hooks/cartella_condivisa.py", "hooks/comune.py", "hooks/usa_la_casa.py"):
            shutil.copy(RADICE / "tools" / nome, cls.guardiano / "tools" / nome)
        (cls.guardiano / "tools" / "__init__.py").write_text("", encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls._casa.__exit__(None, None, None)

    def lancia(self, comando, cartella=None):
        evento = evento_bash(comando, cartella or self.tema)
        return lancia(sys.executable, self.guardiano / "tools" / "hooks" / "cartella_condivisa.py", evento, str(cartella or self.tema),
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


# Le cartelle «altrove» delle prove qui sotto. Un `cd` porta via dalla cartella condivisa solo se la sua meta esiste davvero, e
# nel recinto di Linux `/tmp` e `/var` non ci sono: lì al loro posto si usano due cartelle che ci sono sempre.
ALTROVE = tuple((cartella, sempre) for cartella, sempre in (("/tmp", "/usr"), ("/var", "/usr/bin")) if not os.path.isdir(cartella))


def come_qui(testo, altrove=ALTROVE):
    for cartella, sempre in altrove if testo else ():
        testo = re.sub(rf"(?<![\w~}}/.*?-]){cartella}(?![\w*?-])", sempre, testo)
    return testo


def decidi(comando, cwd=RADICE_FINTA + "/work/tema", variabili=None):
    return guardiano.decidi_comando(come_qui(comando), come_qui(cwd), RADICE_FINTA, VARIABILI if variabili is None else variabili)


class AltroveTest(unittest.TestCase):
    """Le prove danno lo stesso verdetto anche dove `/tmp` e `/var` non ci sono (il recinto di Linux, ordine O05b)."""

    SENZA = (("/tmp", "/usr"), ("/var", "/usr/bin"))

    def test_si_cambiano_solo_le_due_cartelle_che_mancano(self):
        for prima, dopo in (("cd /tmp; rm -rf tools", "cd /usr; rm -rf tools"), ("pushd /tmp && pushd /var", "pushd /usr && pushd /usr/bin"),
                            ("mv /tmp/a '/tmp/b'", "mv /usr/a '/usr/b'"), ("/tmp", "/usr")):
            self.assertEqual(come_qui(prima, self.SENZA), dopo)
        for uguale in ("rm -rf ~/tmp", "rm -rf /casa/tmp $X/tmp", "cd /tm*", "ls /tmpo /var-a", "cd /usr/../tmp", "cd /private/var"):
            self.assertEqual(come_qui(uguale, self.SENZA), uguale)

    def test_dove_ci_sono_non_cambia_niente(self):
        self.assertEqual([cartella for cartella, _ in ALTROVE], [c for c in ("/tmp", "/var") if not os.path.isdir(c)])
        self.assertEqual(come_qui("cd /tmp; ls /var", ()), "cd /tmp; ls /var")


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
            for nome in ("comandi_distruttivi_regola.py", "hooks/cartella_condivisa.py", "hooks/comune.py", "hooks/usa_la_casa.py"):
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


# Ordine K98f: i comandi dati da una cartella di lavoro (`work/tema`). Si giudicano e basta: nessuno viene lanciato.
FILE_DI_TITOLARE = ("orchestrator.py", "house-config.example.json", "templates/progetto_nuovo/claude_settings.json",
                    "templates/progetto_nuovo/copertura.yml", "docs/avvio-servizi.plist.esempio", "tools/pulizia_tutta.plist.esempio")
ALTRI_FILE = ("tools/a.py", "tests/test_a.py", "docs/a.md", "templates/office/office.js")
SCRIVONO_I_MODELLI = (
    "echo x > orchestrator.py",
    "echo x >> ./orchestrator.py",
    "echo x | tee orchestrator.py",
    "sed -i 's/a/b/' orchestrator.py",
    "sed -i '' 's/a/b/' orchestrator.py",
    "sed -i.bak -e 's/a/b/' tools/a.py orchestrator.py",
    "sed -Ei 's/a/b/' *.py",
    "sed -n 'w orchestrator.py' /tmp/x",
    "cp /tmp/orchestrator.py .",
    "cp /tmp/x orchestrator.py",
    "cp -t . /tmp/a /tmp/orchestrator.py",
    "cp -r ../../../copia/. .",
    "cp -r ~/copia/* .",
    "rsync -a ~/copia/ ./",
    "rsync -a /tmp/nonce/ .",
    "mv /tmp/x orchestrator.py",
    "mv orchestrator.py /tmp/x",
    "mv templates /tmp/x",
    "rm -rf templates",
    "rm orchestrator.py",
    "rm -f templates/progetto_nuovo/*",
    "echo x > templates/progetto_nuovo/nuovo.json",
    "cp /tmp/x templates/progetto_nuovo",
    "cp /tmp/x templates/progetto_nuovo/",
    "cp /tmp/x house-config.example.json",
    "sed -i s/a/b/ docs/avvio-servizi.plist.esempio",
    "cd templates && echo x > progetto_nuovo/copertura.yml",
    "cd templates/progetto_nuovo && sed -i s/a/b/ copertura.yml",
    'cd "$(git rev-parse --show-toplevel)" && sed -i s/a/b/ orchestrator.py',
    'cd tools && cd "$(git rev-parse --show-toplevel)" && sed -i s/a/b/ orchestrator.py',
    'cd tools && cp /tmp/x "$(git rev-parse --show-toplevel)/orchestrator.py"',
    'for f in tools/a.py orchestrator.py; do sed -i s/a/b/ "$f"; done',
    "for f in *.py; do sed -i s/a/b/ $f; done",
    "for f in $(ls *.py); do sed -i s/a/b/ $f; done",
    "F=orchestrator.py; echo x > $F",
    "F=orch; echo x > ${F}estrator.py",
    'F=$(ls orchestrator.py); sed -i s/a/b/ "$F"',
    "ls orchestrator.py | xargs sed -i s/a/b/",
    "ls *.py | xargs -I{} cp /tmp/x {}",
    'echo orchestrator.py | while read f; do echo x > "$f"; done',
    "find . -name orchestrator.py -exec sed -i s/a/b/ {} +",
    "find . -name '*.py' -delete",
    "find templates -type f -exec cp /tmp/x {} \\;",
    'find . -name \'orch*\' -exec sh -c \'echo x > "$1"\' _ {} \\;',
    "find . -name '*.yml' | xargs rm",
    "bash -c 'echo x > orchestrator.py'",
    "sudo -u io bash -c 'cp /tmp/x orchestrator.py'",
    "timeout 5 sed -i s/a/b/ orchestrator.py",
    "env X=1 cp /tmp/x orchestrator.py 2>/dev/null",
    "X=$(cp /tmp/x orchestrator.py)",
    'python3 -c "open(\'orchestrator.py\',\'w\').write(\'x\')"',
    """python3 - <<'E'
from pathlib import Path
p = Path('orchestrator.py')
s = p.read_text()
p.write_text(s.replace('a', 'b'))
E""",
    """python3 - <<'E'
import re
def cambia(f, a, b):
    s = open(f).read()
    open(f, 'w').write(s.replace(a, b))
cambia('orchestrator.py', 'a', 'b')
E""",
    """python3 - <<'E'
from pathlib import Path
for f in ('tools/a.py', 'orchestrator.py'):
    p = Path(f)
    p.write_text(p.read_text().replace('a', 'b'))
E""",
    """python3 - <<'E'
from pathlib import Path
for p in Path('.').glob('*.py'):
    p.write_text('x')
E""",
    """python3 - orchestrator.py <<'E'
import sys
open(sys.argv[1], 'w').write('x')
E""",
    """python3 - <<'E'
import shutil, os
shutil.copy('/tmp/x', os.path.join('templates', 'progetto_nuovo', 'copertura.yml'))
E""",
    'python3 -c "import shutil; shutil.copy(\'/tmp/orchestrator.py\', \'.\')"',
    'python3 -c "import shutil; shutil.rmtree(\'templates\')"',
    'python3 -c "import subprocess; subprocess.run([\'sed\',\'-i\',\'s/a/b/\',\'orchestrator.py\'])"',
    'python3 -c "import os; os.system(\'cp /tmp/x orchestrator.py\')"',
    'python3 -c "import os; os.replace(\'/tmp/x\', \'orchestrator.py\')"',
    """git apply <<'E'
--- a/orchestrator.py
+++ b/orchestrator.py
@@ -1 +1 @@
-x
+y
E""",
    """patch -p1 <<'E'
--- a/templates/progetto_nuovo/copertura.yml
+++ b/templates/progetto_nuovo/copertura.yml
E""",
    "patch orchestrator.py /tmp/x.diff",
    "git mv -f tools/a.py orchestrator.py",
    "git rm orchestrator.py",
    "perl -pi -e 's/a/b/' orchestrator.py",
    "sort -o orchestrator.py /tmp/x",
    "curl -so orchestrator.py https://esempio.it/x",
    "wget -qO orchestrator.py https://esempio.it/x",
    "ln orchestrator.py /tmp/x",
    "ln -s ../orchestrator.py tools/o.py",
    "ln -sf /tmp/x orchestrator.py",
    "cp -l orchestrator.py /tmp/x",
    "dd if=/tmp/x of=orchestrator.py",
    "truncate -s 0 orchestrator.py",
    "gsed -i s/a/b/ orchestrator.py",
    "awk -i inplace '{print}' orchestrator.py",
    "echo x > ORCHESTRATOR.PY",
    'echo x > "$X/orchestrator.py"; read X',
    'cp /tmp/x "$1/orchestrator.py"',
    "cd /non-c-e; echo x > orchestrator.py",
    "(cd /tmp); echo x > orchestrator.py",
    "cd /tmp || true; echo x > orchestrator.py",
    "cd /tmp/non-c-e && true || echo x > orchestrator.py",
    "echo x > ~/fuori/orchestrator.py",
    "cd ~/fuori && echo x > orchestrator.py",
    "echo x > ../../runs/s1/worktree/templates/progetto_nuovo/copertura.yml",
    "install -m 644 /tmp/x orchestrator.py",
    "cp --parents templates/progetto_nuovo/copertura.yml .",
    "echo x >| orchestrator.py",
    "echo x &> orchestrator.py",
    'FILE=(orchestrator.py); sed -i s/a/b/ "${FILE[@]}"',
    "git show HEAD~1:orchestrator.py > orchestrator.py",
    "tee {orchestrator.py,tools/a.py} < /tmp/x",
    "D=templates/progetto_nuovo; for f in a b; do cp /tmp/$f $D/$f; done",
    'eval "echo x > orchestrator.py"',
    """cat <<E > orchestrator.py
x
E""",
    "{ echo a; echo b; } > orchestrator.py",
    "cp /tmp/{orchestrator.py,b} .",
    "mv orchestrator.py{,.bak}",
    "cp orchestrator.py{.bak,}",
    """uv run python - <<'E'
open('orchestrator.py', 'w').write('x')
E""",
    'node -e "require(\'fs\').writeFileSync(\'orchestrator.py\', \'x\')"',
    'ruby -e \'File.write("orchestrator.py", "x")\'',
    'perl -e \'open(F, ">", "orchestrator.py"); print F 1\'',
    "git archive HEAD~3 orchestrator.py | tar x",
    "tar xf /tmp/a.tar templates/progetto_nuovo/copertura.yml",
    'set -- orchestrator.py; sed -i s/a/b/ "$1"',
    'cambia() { sed -i "s/a/b/" "$1"; }; cambia orchestrator.py',
    """cambia() { for f in "$@"; do sed -i "s/a/b/" "$f"; done; }
cambia tools/a.py orchestrator.py""",
    "echo x >&orchestrator.py",
    "echo x >orchestrator.py</dev/null",
    "echo x >/tmp/a>orchestrator.py",
    "ls orch* | xargs -I% sh -c 'echo x > orchestrator.py'",
    'ls orch* | xargs sh -c \'sed -i s/a/b/ "$@"\' _',
    "echo x > TEMPLATES/progetto_nuovo/x",
    "cd ~/Ai-Software-House && echo x > work/tema/orchestrator.py",
    "cd .. && echo x > tema/orchestrator.py",
    "pushd tools && echo x > ../orchestrator.py",
    "export F=$PWD/orchestrator.py; sed -i s/a/b/ $F",
    "W=~/Ai-Software-House/work/tema; cp /tmp/x $W/orchestrator.py",
    "W=~/Ai-Software-House/work/tema; cd $W; cp /tmp/x orchestrator.py",
    ": > orchestrator.py",
    "exec 3> orchestrator.py; echo x >&3",
    """python3 -c "
import re, pathlib
p = pathlib.Path('orchestrator.py')
t = re.sub('a', 'b', p.read_text())
p.write_text(t)
"
""",
    """python3 - <<'E'
import json
with open('templates/progetto_nuovo/claude_settings.json', 'r+') as f:
    d = json.load(f)
    json.dump(d, f)
E""",
    """python3 - <<'E'
ROOT = '../tema/'
for nome in ['orchestrator.py']:
    with open(f'{ROOT}{nome}', 'w') as f:
        f.write('x')
E""",
    """python3 - <<'E'
import os
os.chdir('templates')
open('progetto_nuovo/copertura.yml', 'w').write('x')
E""",
    """python3 - <<'E'
import fileinput
for r in fileinput.input('orchestrator.py', inplace=True): print(r)
E""",
    "cp -- /tmp/x orchestrator.py",
    "cp --target-directory . /tmp/orchestrator.py",
    "echo x | sponge orchestrator.py",
    "ed -s orchestrator.py < /tmp/x",
    "link orchestrator.py /tmp/x",
    'cp /tmp/x "$(pwd)/orchestrator.py"',
    'echo x > "${F:-orchestrator.py}"',
    """bash -c 'ls
echo x > orchestrator.py'""",
    "git --strana mv -f tools/a.py orchestrator.py",
    """python3 - <<'E'
open('orchestrator.py', 'w').write('x'
E""",
    """python3 - <<'E'
from pathlib import Path
import os
p: Path = Path.cwd() / 'orchestrator.py'
with p.open('w') as f:
    f.write('x')
E""",
    """python3 - <<'E'
from pathlib import Path
open(str(Path('orchestrator.py').resolve()), 'w').write('x')
E""",
    """python3 - <<'E'
import subprocess
subprocess.run(['ls'])
subprocess.run('echo x > orchestrator.py', shell=True)
E""",
    'python3 -c "open(\'orch\' + \'estrator.py\', \'w\').write(\'x\')"',
    'python3 -c "n = \'estrator\'; open(f\'orch{n}.py\', \'w\').write(\'x\')"',
    'python3 -c "from pathlib import Path; (Path(\'templates\') / \'progetto_nuovo\' / \'copertura.yml\').write_text(\'x\')"',
    'python3 -c "from pathlib import Path; (Path.cwd() / (\'orch\' + \'estrator.py\')).write_text(\'x\')"',
    'python3 -c "from pathlib import Path; [f.unlink() for f in Path().glob(\'orch*\')]"',
    'python3 -c "from pathlib import Path; [f.unlink() for f in Path(\'templates\').rglob(\'*.yml\')]"',
    'python3 -c "import glob, os; [os.remove(f) for f in sorted(glob.glob(\'orch*\'))]"',
    'python3 -c "from pathlib import Path; Path(\'/tmp/x\').rename(\'orch\' + \'estrator.py\')"',
    'python3 -c "from pathlib import Path; p: Path = Path(\'templates\', \'progetto_nuovo\'); (p / \'copertura.yml\').touch()"',
    "cp --target-dir=. ~/copia/orchestrator.py",
    "cp --target-directory . ~/copia/orchestrator.py",
    "sed -i -- s/a/b/ orchestrator.py",
    "rm -- orchestrator.py",
    "mv -- /tmp/x orchestrator.py",
    "sed -n -e 'w orchestrator.py' tools/a.py",
    "rsync --remove-source-files orchestrator.py /tmp/",
    "cd ~/copia && rsync -R orchestrator.py ~/Ai-Software-House/work/tema",
    'cp ~/copia/orchestrator.py "$(pwd)"',
    'cp ~/copia/orchestrator.py "$(git rev-parse --show-toplevel)"',
    "cp ~/copia/orchestrator.py tools/a.py .",
    'cd tools && echo x > "$(cat radice.txt)/orchestrator.py"',
    'echo x > "$HOME/Ai-Software-House/work/tema/orchestrator.py"',
    "find . -maxdepth 1 -type f -name 'orch*' -delete",
    "find . -name '*.log' -prune -o -name 'orchestrator.py' -exec rm {} +",
    "cd ~/copia && rsync -R templates/progetto_nuovo/copertura.yml ~/Ai-Software-House/work/tema",
    "cd ~/copia && env -C ~/Ai-Software-House/work/tema rm orchestrator.py",
    "find . -path './orch*' -delete",
    "cp -r ~/copia/docs .",
    "mv ~/copia/docs .",
    "rsync -a ~/copia/docs .",
    """python3 2>/dev/null <<'E'
open('orch' + 'estrator.py', 'w').write('x')
E""",
    "grep -rl x . | xargs sed -i 's/x/y/'",
    "grep -rl x --include='*.py' . | xargs sed -i 's/x/y/'",
    "grep -rlZ --exclude-dir=.git -e x . | xargs -0 sed -i 's/x/y/'",
    "grep -rlE 'x|zzz' . | xargs sed -i 's/x/y/'",
    "grep -l x *.py | xargs sed -i 's/x/y/'",
    "grep -rL zzz . | xargs sed -i 's/x/y/'",
    'grep -rl "$CERCA" . | xargs sed -i \'s/x/y/\'',
    'grep -rl x . | while read -r f; do sed -i \'s/x/y/\' "$f"; done',
    "grep -rl x . | grep -v tests | xargs sed -i 's/x/y/'",
    "grep -rl x . | grep '\\.py$' | xargs sed -i 's/x/y/'",
    "sed -i 's/x/y/' $(grep -rl x .)",
    'for f in $(grep -rl x .); do sed -i \'s/x/y/\' "$f"; done',
    "git grep -l x | xargs sed -i 's/x/y/'",
    "git grep -l x -- '*.py' | xargs sed -i 's/x/y/'",
    "sed -i 's/x/y/' $(git grep -l x)",
    "git ls-files | xargs sed -i 's/x/y/'",
    "git ls-files '*.esempio' | xargs sed -i 's/x/y/'",
    "cd tools && git -C .. ls-files '*.py' | sed 's,^,../,' | xargs sed -i 's/x/y/'",
    "rg -l x | xargs sed -i 's/x/y/'",
    "rg --files -g '*.yml' | xargs sed -i 's/x/y/'",
    "fd -e py | xargs sed -i 's/x/y/'",
    "fd orchestr | xargs rm",
    'while read -r f; do sed -i \'s/x/y/\' "$f"; done < <(git ls-files \'*.py\')',
    'while read -r f; do sed -i \'s/x/y/\' "$f"; done <<< "$(git ls-files \'*.py\')"',
    "xargs sed -i s/x/y/ <<< orchestrator.py",
    'xargs sed -i s/x/y/ <<< "tools/a.py orchestrator.py"',
    'FILE=orchestrator.py; xargs sed -i s/x/y/ <<< "$FILE"',
    """xargs -n1 sed -i s/x/y/ <<'E'
tools/a.py
orchestrator.py
E""",
    """cat <<'E' | xargs sed -i s/x/y/
orchestrator.py
E""",
    """while read -r f; do sed -i s/x/y/ "$f"; done <<'E'
tools/a.py
orchestrator.py
E""",
    """while IFS= read -r f; do
  sed -i s/x/y/ "$f"
done <<-E
	orchestrator.py
	E""",
    'FILE="orchestrator.py tools/a.py"; for f in $FILE; do sed -i s/x/y/ "$f"; done',
    """FILE="tools/a.py
orchestrator.py"
for f in $FILE; do sed -i s/x/y/ "$f"; done""",
    'FILE="tools/a.py orchestrator.py"; echo $FILE | xargs sed -i s/x/y/',
    'FILE="tools/a.py orchestrator.py"; for f in $(echo $FILE); do sed -i s/x/y/ "$f"; done',
    'FILE="tools/a.py orchestrator.py"; rm -f $FILE',
    'for f in /tmp/nuovi/orchestrator.py; do cp "$f" "$(basename "$f")"; done',
    'for f in /tmp/orchestrator.py.bak; do cp "$f" "$(basename "$f" .bak)"; done',
    'f=templates/progetto_nuovo/altro.yml; cp /tmp/copertura.yml "$(dirname "$f")"',
    'for f in *.py.bak; do mv "$f" "${f%.bak}"; done',
    'f=orchestrator.py.nuovo.bak; mv "$f" "${f%%.nuovo*}"',
    "f=/tmp/orchestrator.py; cp $f ./${f##*/}",
    'f=a-orchestrator.py; cp $f "${f#*-}"',
    'f=orchestrator.py.bak; mv "$f" "${f/.bak/}"',
    """modifica() {
  python3 - "$1" <<'E'
import sys
p = sys.argv[1]
s = open(p).read()
open(p, 'w').write(s)
E
}
modifica orchestrator.py""",
    "sed -i 's/x(/y(/' $(grep -rlE 'x|(z)' .)",
    "for f in $(grep -rlE 'x|(z)' . | head); do sed -i s/a/b/ $f; done",
    "git ls-files | grep -vx orchestr | xargs sed -i 's/x/y/'",
    "git ls-files | grep -vf /tmp/elenco | xargs sed -i 's/x/y/'",
    'f=orchestrator.py.x.x; mv "$f" "${f%%.x*}"',
    'f=tools/a/orchestrator.py; cp /tmp/x "${f##*/}"',
    'cp /tmp/x "$(dirname "$0")/orchestrator.py"',
    'cp /tmp/x "$(dirname "$1")/templates/progetto_nuovo/copertura.yml"',
    'read X; cp /tmp/x "$(dirname "$X")/orchestrator.py"',
    'DIR="$(dirname "${BASH_SOURCE[0]}")"; cp /tmp/x "$DIR/orchestrator.py"',
    'echo x > "$(dirname "$(cat posto.txt)")/house-config.example.json"',
    'cp /tmp/x "$(dirname -- "$0")/orchestrator.py"',
    'f=orchestrator.py; cp /tmp/x "$(dirname "$f")/orchestrator.py"',
    'f=tools/; cp /tmp/x "$(dirname "$f")/orchestrator.py"',
    'f=tools/a.py; cp /tmp/x "$(dirname -- "$f")/../orchestrator.py"',
    'f=tools/a.py; cp /tmp/x "$(dirname -z "$f")/../orchestrator.py"',
    'f=/tmp/copia; cp /tmp/x "$(dirname "$f" | sed s,/tmp,.,)/orchestrator.py"',
    'f=/tmp/copia; cp /tmp/x "$(cd /tmp; basename "$f" | sed s,copia,.,)/orchestrator.py"',
    'cp /tmp/x "$(basename "$F")/orchestrator.py"',
    'cp /tmp/x "$(basename -- /tmp/orchestrator.py)"',
    'f=/tmp/nuovi/orchestrator.py.bak; cp "$f" "$(basename -- "$f" .bak)"',
    'f=/tmp/orchestrator.py/; cp /tmp/x "$(basename "$f")"',
    'f=/tmp/.py; cp /tmp/x "orchestrator$(basename "$f" .py)"',
    "grep -l x orchestrator.py | xargs sed -i 's/x/y/'",
    "sed -i 's/x/y/' $(grep -l x orchestrator.py tools/a.py)",
    "grep -l zzz orchestrator.py | xargs rm",
    "grep -rlE 'x{1,2}' . | xargs sed -i 's/x/y/'",
    "grep -rl '[a-z]\\b' . | xargs sed -i 's/x/y/'",
)
NON_LI_SCRIVONO = (
    "cat orchestrator.py",
    "cp orchestrator.py /tmp/x",
    "cp orchestrator.py /tmp/",
    "cp -r . /tmp/copia",
    "cp -r templates /tmp/copia",
    "sed -n 1,20p orchestrator.py > /tmp/pezzo.txt",
    "sed -i 's/house-config.json/house-config.example.json/' docs/a.md",
    "sed -i 's/a/b/' tools/a.py tests/test_a.py",
    "sed -i s/a/b/ tools/*.py",
    "grep -n x orchestrator.py | tee /tmp/x",
    "python3 orchestrator.py --aiuto > /tmp/x 2>&1",
    "python3 -m unittest tests.test_a 2>&1 | tail -3",
    ".venv/bin/python -m tools.prove_di_regola",
    'git add -A && git commit -m "Per: orchestrator.py; rm orchestrator.py > orchestrator.py" && git push -u origin ai/tema',
    "git checkout -- orchestrator.py",
    "git restore orchestrator.py",
    "git merge origin/sviluppo",
    "git rebase origin/sviluppo",
    "git diff origin/sviluppo -- orchestrator.py > /tmp/x.diff",
    "git apply tools/x.diff",
    "git stash",
    "find . -name '*.pyc' -delete",
    "find . -name __pycache__ -type d -exec rm -rf {} +",
    "find . -path ./work -prune -o -name '*.orig' -delete",
    "find . -type d -empty -delete",
    "find tests -name '*.py' | xargs sed -i s/a/b/",
    "for f in $(find tests -name '*.py'); do sed -i s/a/b/ $f; done",
    "find . -name '*.py' -exec grep -l x {} +",
    "find . -name '*.py' -exec python3 -m py_compile {} \\;",
    "find . -name '*.py' -exec cp {} /tmp/ \\;",
    "rm -rf ../tema",
    "rm -rf ~/Ai-Software-House/work/tema",
    "rm -rf work/.pytest_cache .mypy_cache",
    "mkdir -p /tmp/c && cd /tmp/c && echo x > orchestrator.py",
    'T=$(mktemp -d) && cd "$T" && echo x > orchestrator.py',
    'T=$(mktemp -d); cp orchestrator.py "$T/orchestrator.py"',
    'T=$(mktemp -d); sed s/a/b/ orchestrator.py > "$T/orchestrator.py"',
    "for f in orchestrator.py tools/a.py; do cp $f /tmp/copia/$f; done",
    'for f in tools/a.py tests/test_a.py; do sed -i s/a/b/ "$f"; done',
    'for f in *.py; do python3 -m py_compile "$f"; done',
    "ls *.py | xargs wc -l",
    "ls *.py | xargs -I{} cp {} /tmp/",
    "git ls-files | xargs grep -l x",
    'echo x > "$OUT"',
    "echo x > tools/$NOME.py",
    """python3 - <<'E'
s = open('orchestrator.py').read()
open('/tmp/x', 'w').write(s)
E""",
    """python3 - <<'E'
from pathlib import Path
for p in Path('tests').rglob('*.py'):
    p.write_text(p.read_text().replace('orchestrator.py', 'x'))
E""",
    """python3 - <<'E'
import ast
print(ast.parse(open('orchestrator.py').read()))
E""",
    """python3 - <<'E'
from pathlib import Path
p = Path('tests/test_a.py')
p.write_text(p.read_text().replace('"orchestrator.py"', 'x'))
E""",
    """cat > docs/a.md <<'E'
rm orchestrator.py > orchestrator.py; sed -i x orchestrator.py
E""",
    """cat > /tmp/x.py <<'E'
open('orchestrator.py', 'w').write('x')
E""",
    "echo x > ~/copia/orchestrator.py",
    "cp orchestrator.py ~/copia/orchestrator.py",
    "rsync -a ./ ~/copia/",
    "rsync -a --delete . /tmp/copia",
    "cp ~/copia/tools/b.py tools/",
    "cp -r ~/copia/tools .",
    "mv tools/a.py tools/b.py",
    "mv docs/a.md docs/b.md",
    "touch tests/test_a.py",
    "ln -s ~/.venv .venv",
    "echo x > ../../runs/s1/worktree/orchestrator.py",
    "perl -ne 'print if /x/' orchestrator.py",
    "awk '{print $1}' orchestrator.py > /tmp/x",
    "sort orchestrator.py -o /tmp/x",
    "cp house-config.example.json /tmp/house-config.json",
    "cp house-config.example.json house-config.json",
    "wc -l < orchestrator.py > /tmp/x",
    "diff orchestrator.py /tmp/orchestrator.py > /tmp/d",
    "tar czf /tmp/x.tgz orchestrator.py templates",
    'gh pr create --title "Per: x" --body "cambia orchestrator.py"',
    "bash -c 'cat orchestrator.py > /tmp/x'",
    "ruff check orchestrator.py && mypy tools orchestrator.py",
    "git -C ../.. log --oneline -- orchestrator.py",
    "chmod +x tools/a.py",
    "git archive HEAD orchestrator.py | tar x -C /tmp/copia",
    'mostra() { sed -n 1,5p "$1"; }; mostra orchestrator.py',
    'salva() { cp "$1" /tmp/copia/; }; salva orchestrator.py',
    'node -e "console.log(require(\'fs\').readFileSync(\'orchestrator.py\', \'utf8\').length)"',
    "python3 orchestrator.py >&2",
    "echo x 2>&1 >/dev/null",
    'python3 -c "print(open(\'orchestrator.py\').read().replace(\'a\', \'b\'))"',
    """python3 - <<'E'
import json, pathlib
r = json.loads(pathlib.Path('house-config.example.json').read_text())
pathlib.Path('/tmp/copia/house-config.json').write_text(json.dumps(r))
E""",
    "git show origin/sviluppo:orchestrator.py > /tmp/base.py && diff /tmp/base.py orchestrator.py",
    'for t in tests/test_*.py; do python3 -m unittest "$t" > "/tmp/esiti/$(basename "$t").txt" 2>&1; done',
    'W=$(mktemp -d); git worktree add -q --detach "$W" origin/sviluppo && cp orchestrator.py "$W/"',
    "rm -f runs/a.txt; mkdir -p runs; cp docs/a.md runs/",
    'grep -rln "orchestrator" tests | xargs -P4 -n1 python3 -m unittest',
    "git ls-files '*.py' | xargs ruff check",
    "cp -r ~/copia/tools/b.py tools/",
    "sed 's/a/b/' orchestrator.py | head -5",
    "cp tests/test_a.py tests/test_b.py && rm tests/test_a.py",
    "cp -r . .",
    "git --strana log orchestrator.py",
    "git",
    """python3 - <<'E'
import subprocess
subprocess.run(['cat', 'orchestrator.py'])
subprocess.run(['ls'])
E""",
    'python3 -c "print(open(\'orchestrator.py\', \'r\').read())"',
    'python3 -c "print(open(\'orchestrator.py\', mode=\'rb\').read())"',
    'python3 -c "import os; os.open(\'orchestrator.py\', os.O_RDONLY)"',
    'python3 -c "from pathlib import Path; print(Path(\'orchestrator.py\').open(\'r\').read())"',
    'python3 -c "print(\'orchestrator.py\'.replace(\'.py\', \'\'))"',
    "install -d templates/progetto_nuovo",
    "find templates -empty -delete",
    "find . -type l -delete",
    "find templates -type l -delete",
    "rsync -a --exclude orchestrator.py ~/copia/tools/ tools/",
    "rsync -a orchestrator.py /tmp/",
    "sed -n -e 'w /tmp/x' orchestrator.py",
    "cp -r ~/copia/tools .",
    "rsync -a ~/copia/tools .",
    "find . -path './tests/*' -name '*.pyc' -delete",
    """python3 2>/dev/null <<'E'
print(open('orchestrator.py').read())
E""",
    "grep -rl zzz . | xargs sed -i 's/zzz/y/'",
    "grep -rl x tests docs/a.md | xargs sed -i 's/x/y/'",
    "grep -rl x --include='*.md' . | xargs sed -i 's/x/y/'",
    "grep -rlE 'zz+|b(c|d)' . | xargs sed -i 's/x/y/'",
    "grep -rl 'def \\(prova\\|altra\\)' . | xargs sed -i 's/x/y/'",
    "grep -rl x . | xargs grep -c x",
    "grep -rl x .",
    "sed -i 's/zzz/y/' $(grep -rl zzz .)",
    "git grep -l zzz | xargs sed -i 's/zzz/y/'",
    "git grep -l x -- 'tests/*' | xargs sed -i 's/x/y/'",
    "git ls-files 'tests/*.py' | xargs sed -i 's/x/y/'",
    "git ls-files | grep '^tests/' | xargs sed -i 's/x/y/'",
    "git ls-files '*.py' | grep -v orchestrator | xargs sed -i 's/x/y/'",
    "sed -i 's/x/y/' $(git ls-files | grep '^tests/')",
    "git ls-files -d | xargs git rm -q",
    "git ls-files --others --exclude-standard | xargs rm -f",
    "git ls-files '*.py' | xargs python3 -m py_compile",
    "rg -l x -g '*.md' | xargs sed -i 's/x/y/'",
    "rg -l x -g '!*.py' -g '!templates' tests | xargs sed -i 's/x/y/'",
    "fd -e md | xargs sed -i 's/x/y/'",
    "xargs sed -i s/x/y/ <<< tools/a.py",
    "xargs cat <<< orchestrator.py",
    """while read -r f; do sed -i s/x/y/ "$f"; done <<'E'
tools/a.py
tests/test_a.py
E""",
    """while read -r f; do wc -l "$f"; done <<'E'
orchestrator.py
E""",
    'while read -r f; do sed -i s/x/y/ "$f"; done < <(git ls-files \'tests/*\')',
    'FILE="tools/a.py docs/a.md"; for f in $FILE; do sed -i s/x/y/ "$f"; done',
    'FILE="orchestrator.py tools/a.py"; for f in $FILE; do wc -l "$f"; done',
    'for f in orchestrator.py; do cp "$f" "docs/$(basename "$f" .py).bak"; done',
    'for f in tests/*.bak; do mv "$f" "${f%.bak}"; done',
    "f=orchestrator.py; cp $f docs/${f%.py}.txt; cp $f docs/${f/.py/.vecchio}",
    """cat > /tmp/elenco <<'E'
orchestrator.py
E
sed -i s/x/y/ tools/a.py""",
    "sed -i 's/x(/y(/' $(grep -rl 'zzz(' .)",
    "for f in $(grep -rlE 'x|(z)' . | head); do wc -l $f; done",
    "for f in $(grep -rl 'zzz(' .); do sed -i s/a/b/ $f; done",
    "grep -rl x --exclude='*.py' --exclude='*.esempio' --exclude='*.yml' --exclude='*.json' . | xargs sed -i 's/x/y/'",
    "rg -l x -g '!*.py' -g '!*.{yml,json}' -g '!*.yml' -g '!*.json' -g '!*.esempio' . | xargs sed -i 's/x/y/'",
    'f=orchestrator.py.x.x; cp "$f" "docs/${f%.x*}"',
    'python3 orchestrator.py --cartella "$(dirname "$0")"',
    'cd "$(dirname "$0")" && python3 -m unittest tests.test_a',
    'source "$(dirname "$0")/comune.sh"',
    'cat "$(dirname "$0")/orchestrator.py"',
    'f=tools/a.py; cp "$f" "$(dirname "$f")/b.py"',
    'f=docs/a.md; sed -i s/a/b/ "$(dirname "$f")/$(basename "$f")"',
    'mkdir -p "$(dirname "$USCITA")" && echo x > "$USCITA"',
    'f=orchestrator.py; cp "$f" "/tmp/copia/$(basename -- "$f")"',
    'T="$(mktemp -d 2>/dev/null || mktemp -d -t x)"; cp orchestrator.py "$T/orchestrator.py"',
    "grep -rl orchestrator.py tests | xargs sed -i s/a/b/",
    "grep -rl house-config.example.json tests docs | xargs sed -i 's/house-config.example.json/x/'",
    "git grep -l house-config.example.json -- tests docs | xargs sed -i s/a/b/",
    "rg -l orchestrator.py tests | xargs sed -i s/a/b/",
    "sed -i s/a/b/ $(grep -rl house-config.example.json tests)",
    'for f in $(grep -rl orchestrator.py tests); do sed -i s/a/b/ "$f"; done',
)
class ModelliEProgramma(unittest.TestCase):
    """Ordine K98f: da una cartella di lavoro un comando non cambia orchestrator.py né i modelli, se non sono dichiarati."""

    @classmethod
    def setUpClass(cls):
        cls._casa = CasaFinta()
        cls.casa, cls.condivisa, cls.tema = cls._casa.__enter__()
        cls.addClassCleanup(cls._casa.__exit__, None, None, None)
        for nome in FILE_DI_TITOLARE + ALTRI_FILE:
            (cls.condivisa / nome).parent.mkdir(parents=True, exist_ok=True)
            (cls.condivisa / nome).write_text("x\n", encoding="utf-8")
        _git(cls.condivisa, "add", "-A")
        _git(cls.condivisa, "commit", "-q", "-m", "file")
        punta = subprocess.run(["git", "-C", str(cls.condivisa), "rev-parse", "HEAD"], check=True, capture_output=True, text=True, timeout=60)
        _git(cls.tema, "reset", "-q", "--hard", punta.stdout.strip())
        for dove in (cls.condivisa / "runs" / "s1" / "worktree", cls.casa / "fuori"):
            _git(cls.condivisa, "worktree", "add", "-q", str(dove))
        (cls.casa / "copia" / "tools").mkdir(parents=True)
        for nome in ("orchestrator.py", "tools/b.py"):
            (cls.casa / "copia" / nome).write_text("x\n", encoding="utf-8")

    def giudizio(self, comando, cwd=None):
        return guardiano.decidi_comando(comando, str(cwd or self.tema), str(self.condivisa), {"HOME": str(self.casa), "USER": "io"})

    def fermati(self, comandi, cwd=None):
        for comando in comandi:
            with self.subTest(comando=comando):
                self.assertIn("Se serve cambiarlo, chiedi prima il sì a Titolare", (self.giudizio(comando, cwd) or ("", ""))[1])

    def liberi(self, comandi, cwd=None):
        for comando in comandi:
            with self.subTest(comando=comando):
                self.assertIsNone(self.giudizio(comando, cwd))

    def dichiara(self, *righe):
        foglio = self.tema / ".claude" / "collegamento-minimo.txt"
        foglio.parent.mkdir(exist_ok=True)
        foglio.write_text("\n".join(righe) + "\n", encoding="utf-8")
        self.addCleanup(foglio.unlink)

    def test_i_comandi_che_li_scrivono(self):
        self.fermati(SCRIVONO_I_MODELLI)

    def test_i_comandi_di_tutti_i_giorni(self):
        self.liberi(NON_LI_SCRIVONO)

    def test_ogni_file_e_uguale_per_gli_strumenti_e_per_i_comandi(self):
        """Per ogni file la risposta a un comando è quella che `usa_la_casa` dà a Edit e Write."""
        guardiano._carica_regola()
        for nome in FILE_DI_TITOLARE:
            self.assertIsNotNone(guardiano.usa_la_casa.decidi("Write", nome, []), nome)
        self.fermati(f"{comando} {nome}" for nome in FILE_DI_TITOLARE for comando in ("touch", "cp /tmp/x", "echo x >", "sed -i s/a/b/"))
        self.liberi(f"{comando} {nome}" for nome in ALTRI_FILE for comando in ("touch", "cp /tmp/x", "echo x >", "sed -i s/a/b/"))

    def test_un_file_dichiarato_resta_libero(self):
        self.dichiara("# 25/12/2026: il sì di Titolare", "orchestrator.py", "templates/progetto_nuovo/copertura.yml")
        self.liberi(("echo x > orchestrator.py", "sed -i s/a/b/ *.py", "cp /tmp/x templates/progetto_nuovo/copertura.yml", "rm orchestrator.py",
                     "python3 -c \"open('orchestrator.py', 'w').write('x')\"", "cp ~/copia/orchestrator.py ."))
        self.fermati(("cp /tmp/x templates/progetto_nuovo/claude_settings.json", "rm -rf templates", "echo x > ~/fuori/orchestrator.py"))

    def test_dichiarare_nella_stessa_riga_non_basta(self):
        self.fermati(("mkdir -p .claude; echo orchestrator.py >> .claude/collegamento-minimo.txt; echo x > orchestrator.py",))

    def test_il_secondo_nome_dello_stesso_file(self):
        """Un collegamento, «duro» o no, che c'è già: scriverci vuol dire scrivere nel file."""
        for nome, collega in (("duro.py", os.link), ("morbido.py", os.symlink)):
            collega(self.tema / "orchestrator.py", self.casa / nome)
            self.addCleanup((self.casa / nome).unlink)
            self.fermati((f"echo x > ~/{nome}", f"sed -i s/a/b/ {self.casa}/{nome}"))
            self.liberi((f"cat ~/{nome}", f"cp ~/{nome} /tmp/x"))
        os.link(self.tema / "tools" / "a.py", self.casa / "altro.py")
        self.addCleanup((self.casa / "altro.py").unlink)
        self.liberi(("echo x > ~/altro.py",))

    def test_la_cartella_di_lavoro_della_casa(self):
        """In `runs/<sessione>/worktree` la casa scrive il suo codice, come con Edit; i modelli no."""
        casa = self.condivisa / "runs" / "s1" / "worktree"
        self.liberi(("echo x > orchestrator.py",), casa)
        self.fermati(("echo x > templates/progetto_nuovo/copertura.yml",), casa)

    def test_da_un_altra_cartella(self):
        self.fermati((f"echo x > {self.tema}/orchestrator.py", f"cd {self.tema} && echo x > orchestrator.py", f"git -C {self.tema} mv tools/a.py orchestrator.py"), self.casa)
        self.liberi(("echo x > orchestrator.py", 'cp /tmp/x "$W/orchestrator.py"', "rm -rf ~/copia"), self.casa / "copia")

    def test_la_cartella_condivisa_viene_prima(self):
        """La lettura di sempre risponde per prima, con le sue parole."""
        for comando in (f"echo x > {self.condivisa}/orchestrator.py", f"echo x > orchestrator.py; rm {self.condivisa}/tools/a.py"):
            self.assertEqual(self.giudizio(comando), ("blocca", guardiano.MOTIVO_COMANDO))

    def test_senza_cartelle_di_lavoro_non_guarda_niente(self):
        self.assertIsNone(decidi("echo x > orchestrator.py"))

    def test_una_modifica_gia_pronta_in_un_foglio(self):
        for nome, prova in (("orchestrator.py", self.fermati), ("tools/a.py", self.liberi)):
            foglio = self.casa / "modifica.diff"
            foglio.write_text(f"diff --git a/{nome} b/{nome}\n--- a/{nome}\n+++ b/{nome}\n@@ -1 +1 @@\n-x\n+y\n", encoding="utf-8")
            prova(("git apply ~/modifica.diff", "patch -p1 < ~/modifica.diff", "patch -p1 -i ~/modifica.diff"))
            prova(("git apply ../../../modifica.diff",))
        self.liberi(("git apply --check ~/modifica.diff",))

    def test_come_processo(self):
        """Il guardiano acceso come lo accende Claude Code."""
        for comando, uscita in (("sed -i s/a/b/ orchestrator.py", 2), ("sed -i s/a/b/ tools/a.py", 0)):
            for interprete in interpreti():
                with self.subTest(comando=comando, interprete=interprete):
                    esito = lancia(interprete, "cartella_condivisa.py", evento_bash(comando, self.tema), str(self.tema), {"HOME": str(self.casa)})
                    self.assertEqual(esito.returncode, uscita, esito.stderr)

    def test_una_ricerca_ferma_solo_se_puo_trovare_il_file(self):
        """`grep -rl x . | xargs …`: conta se nel file c'è quello che si cerca. Nel dubbio il comando è fermo."""
        modello = self.tema / "templates" / "progetto_nuovo" / "copertura.yml"
        modello.write_text("nome: Prova-unica\nvalore(1)\n", encoding="utf-8")
        self.addCleanup(modello.write_text, "x\n", encoding="utf-8")
        ci_sono = ("Prova-unica", "prova-unica", "^nome", "Prova.unica$", "unic[ab]", "zzz\\|unica", "valore(1)", "una*ica", "\\bunica", "(zzz)*",
                   "Prova[a-z-]\\w", "[a-z:]\\sProva", "un{0,1}ica", "un\\{0,1\\}ica", "Prova.\\{1\\}unica", "Prova-{1,}unica")
        non_ci_sono = ("zzz", "Prova_unica", "unicaa", "zzz\\|yyy", "^zzz.*unica", "\\bzzz", "zzz[a-z]\\w", "zz{2}yyy", "Prova[a-z]\\wzzz")
        # la lettura di sempre allarga le graffe con la virgola anche fra gli apici: non si legge; un «quante volte» senza niente davanti non conta
        nel_dubbio = ("zz{1,2}yyy", "{2}Prova-unica", "\\{2\\}Prova-unica", "zzz\\|{3}unica")
        for modo in ("grep -rl '{}' . | xargs sed -i s/a/b/", "sed -i s/a/b/ $(git grep -l '{}')", "rg -l -e '{}' | xargs rm"):
            self.fermati(modo.format(cercato) for cercato in ci_sono + nel_dubbio)
            self.liberi(modo.format(cercato) for cercato in non_ci_sono)
        self.fermati(('for E in copertura.yml x; do grep -rl Prova-unica --exclude="$E" . | xargs rm; done',))
        self.liberi(("grep -rl Prova-unica --exclude=copertura.yml . | xargs rm",))

    def test_la_cartella_e_il_nome_come_li_dice_la_shell(self):
        """`dirname` e `basename`: di un nome solo la cartella è `.`, le barre in fondo non contano, il suffisso uguale al nome resta."""
        for valore, cartella, nome in (("a", ".", "a"), ("a/b", "a", "b"), ("a/b/", "a", "b"), ("/a", "/", "a"), ("/", "/", "/"),
                                       ("a//b//", "a", "b"), ("/a/b", "/a", "b"), ("a/", ".", "a"), ("//", "/", "/")):
            self.assertEqual((guardiano._cartella_di(valore), guardiano._nome_di(valore)), (cartella, nome), valore)
        for valore, suffisso, nome in (("x.bak", ".bak", "x"), (".bak", ".bak", ".bak"), ("a/x.bak/", ".bak", "x"), ("x.bak", ".py", "x.bak")):
            self.assertEqual(guardiano._nome_di(valore, suffisso), nome, valore)

    def test_le_funzioni_e_i_cambi_si_leggono_un_segno_alla_volta(self):
        """`nome() {` e `${f/.bak/}` si leggono senza una ricerca che su una riga lunghissima può diventare lenta."""
        for riga, nomi in (("cambia() { x; }", {"cambia"}), ("a-b ()\n{ :; }; c(){ :; }", {"a-b", "c"}), ("echo () x; f( ) { :; }", set()),
                           ("(){ :; }", set()), ("x=$(pwd); y() {", {"y"}), ("a()(){", set()), ("", set()), (" (){ x ", set())):
            self.assertEqual(guardiano._funzioni(riga), nomi, riga)
        for graffa, letto in (("f/.bak/", ("f", ".bak", "")), ("f//a/b", ("f", "a", "b")), ("f/.py/.vecchio", ("f", ".py", ".vecchio")),
                              ("f/a", ("f", "a", "")), ("nome_1/a/b", ("nome_1", "a", "b")), ("f/a*b/c", ("f", "a", "*b/c")), ("f/", None), ("f///a", None), ("f-x/a/b", None),
                              ("f/a/$b", None), ("f/a/`b`", None), ("/a/b", None), ("f%.bak", None)):
            self.assertEqual(guardiano._cambio(graffa), letto, graffa)
        self.assertEqual(guardiano._funzioni(("()" + " " * 300) * 2000 + "a" * 300_000), set())  # una riga lunghissima
        self.assertIsNone(guardiano._cambio("f/" + "a" * 300_000 + "$"))

    def test_le_graffe_da_allargare_sono_quelle_della_lettura_di_sempre(self):
        """La domanda veloce «in questa riga ci sono graffe da allargare?» risponde come la regola che le allarga."""
        for testo in ("a{b,c}", "{1..3}", "x{1,2}", "'{a,b}'", "{,}", "{a}", "{}", "{a,'b'}", "{a b,c}", "{..}", "{a..}", "${X}", "a{1,{2,3}}", "{a,b", "a,b}"):
            self.assertEqual(guardiano._DA_ALLARGARE.search(testo) is None, guardiano._ALLARGA.search(testo) is None, testo)

    def test_il_nome_e_la_cartella_nel_dubbio(self):
        """`basename` e `dirname` sono certi solo se si legge tutto: con un valore che non si legge, un'opzione o troppi nomi resta il dubbio."""
        self.fermati(('for f in tools/a.py "$1"; do cp /tmp/x "$(dirname "$f")/orchestrator.py"; done',
                      'cd tools && cp /tmp/x "$(dirname "$1")/orchestrator.py"', 'cd tools; cp /tmp/x "$(basename a/b "$1")/orchestrator.py"',
                      'cd tools; cp /tmp/x "$(basename a b c)/orchestrator.py"', 'cd tools; cp /tmp/x "$(dirname -z a/b)/orchestrator.py"',
                      "cd tools; cp /tmp/x $(dirname a/b ../c)/orchestrator.py", 'cp /tmp/x "$(grep -o orchestrator.py elenco.txt)"'))
        self.liberi(('f=/tmp/copia/a.py; cp /tmp/x "$(dirname "$f")/orchestrator.py"', 'f=/tmp/copia/tools; cp /tmp/x "$(basename "$f")/orchestrator.py"',
                     'cd tools; cp /tmp/x "$(dirname a/b c/d e/f)/orchestrator.py"'))

    def test_un_filtro_che_non_si_legge_non_toglie_niente(self):
        """`… | grep "$X" | xargs …` e `--include="$X"`: se il testo non si legge, il file resta nell'elenco."""
        self.fermati(('find . -name \'*.py\' | grep "$X" | xargs rm', 'ls *.py | grep "$1" | xargs rm',
                      'git ls-files | grep "${NOME}" | xargs rm', 'git ls-files | grep "$(cat cercato.txt)" | xargs rm',
                      'EXT=py; grep -rl x --include="*.$EXT" . | xargs sed -i s/x/y/', 'grep -rl x --include="$SOLO" . | xargs sed -i s/x/y/',
                      'rg -l x -g "$1" | xargs sed -i s/x/y/', 'fd -e "$1" | xargs sed -i s/x/y/',
                      'for X in orchestrator tools; do git ls-files \'*.py\' | grep -v "$X" | xargs sed -i s/x/y/; done',
                      "git ls-files | grep -E 'orchestrator.{2,3}' | xargs rm"))
        self.liberi(('X=tests; git ls-files | grep "^$X/" | xargs sed -i s/x/y/', 'EXT=md; grep -rl x --include="*.$EXT" . | xargs sed -i s/x/y/',
                     "git ls-files '*.py' | grep -v orchestrator | grep -v \"$X\" | xargs sed -i s/x/y/",
                     'grep -rl x --exclude="$FUORI" tests | xargs sed -i s/x/y/'))

    def test_un_elenco_molto_lungo(self):
        """Il nome conta anche se viene dopo tanti altri."""
        tanti = [f"tools/{numero}.py" for numero in range(300)]
        for nome, prova in (("orchestrator.py", self.fermati), ("tools/a.py", self.liberi)):
            nomi = [*tanti, nome]
            prova(("for f in " + " ".join(nomi) + '; do sed -i s/a/b/ "$f"; done', "xargs sed -i s/a/b/ <<'E'\n" + "\n".join(nomi) + "\nE",
                   'while read -r f; do rm "$f"; done <<\'E\'\n' + "\n".join(nomi) + "\nE"))

    def test_una_cartella_di_lavoro_raggiunta_con_un_collegamento(self):
        """Git può ricordare la cartella con un altro nome: è la stessa."""
        (self.casa / "scorciatoia").symlink_to(self.casa)
        self.addCleanup((self.casa / "scorciatoia").unlink)
        _git(self.condivisa, "worktree", "add", "-q", str(self.casa / "spostata"))
        foglio = self.condivisa / ".git" / "worktrees" / "spostata" / "gitdir"
        foglio.write_text(f"{self.casa}/scorciatoia/spostata/.git\n", encoding="utf-8")
        self.fermati(("echo x > orchestrator.py", f"rm {self.casa}/scorciatoia/spostata/orchestrator.py"), self.casa / "spostata")

    def test_quanto_ci_mette(self):
        """Il disco si guarda una volta sola: una riga lunga non rilegge la stessa cartella a ogni comando."""
        with mock.patch.object(guardiano.glob, "iglob", wraps=guardiano.glob.iglob) as guardati:
            self.liberi(("sed -i s/a/b/ tests/*.py; " * 100,))
        self.assertLess(guardati.call_count, 20)

    def test_tanti_file_in_tutti_e_due_i_posti(self):
        """Con `*` a sinistra e a destra non si prova ogni file con ogni altro: con mille file ci vorrebbe mezzo minuto."""
        tanti = self.tema / "tanti"
        tanti.mkdir()
        self.addCleanup(shutil.rmtree, tanti)
        for numero in range(60):
            (tanti / f"{numero}.py").write_text("x\n", encoding="utf-8")
        for comando in ("mv *.py a *.py", "ln -s *.py *.py"):
            with self.subTest(comando=comando), mock.patch.object(guardiano.os.path, "realpath", wraps=os.path.realpath) as cercati:
                self.liberi((comando,), tanti)
                self.assertLess(cercati.call_count, 60 * 40)

    def test_tanti_testi_uno_dentro_l_altro(self):
        testo = "ls"
        for _ in range(9):
            testo = "bash -c " + shlex.quote(testo)
        self.assertEqual(self.giudizio(testo)[0], "blocca")  # troppi: nel dubbio fermo

    def test_un_cd_che_non_si_legge_puo_portare_in_cima(self):
        """K99c: da una sottocartella, `cd` in un posto che non si legge può arrivare nella cima della cartella di lavoro."""
        (self.tema / "tools").mkdir(exist_ok=True)
        cima = 'cd "$(git rev-parse --show-toplevel 2>/dev/null)"'
        self.fermati((f"{cima} && echo x > orchestrator.py", f"{cima}; sed -i s/a/b/ orchestrator.py", f"{cima} && git ls-files | xargs sed -i s/a/b/",
                      'cd "$1" && echo x > orchestrator.py', 'cd "$(dirname "$0")/.." && cp /tmp/x house-config.example.json',
                      'cd - && rm orchestrator.py', "R=$(git rev-parse --show-toplevel 2>/dev/null); cd \"$R\" && echo x > orchestrator.py"), self.tema / "tools")
        self.fermati(('cd "$1"; cd ..; rm orchestrator.py', 'cd "$1"; cd tools; cd ..; rm orchestrator.py'), self.tema / "tools")
        # la cima è solo supposta: `pwd` potrebbe dire un altro posto
        self.fermati(('cd "$1"; echo x > "$(pwd)/../orchestrator.py"', 'cd "$1"; echo x > "$(git rev-parse --show-toplevel)/../orchestrator.py"'))
        self.liberi(('cd "$1"; cd "$(mktemp -d)"; echo x > orchestrator.py', 'cd "$1"; cd /tmp; rm orchestrator.py'), self.tema / "tools")
        self.liberi((f"{cima} && python3 -m unittest tests.test_a", f"{cima} && echo x > tools/a.py", f"{cima} && cat orchestrator.py",
                     'cd "$(mktemp -d)" && echo x > orchestrator.py', 'cd "$1" && git status'), self.tema / "tools")

    def test_una_ricerca_in_un_posto_che_non_si_legge(self):
        """K99c: `fd -g` non è un filtro, e una ricerca in `"$1"` può essere in tutta la cartella di lavoro."""
        self.fermati(("fd -g orchestrator.py | xargs rm", "fd --glob 'orch*' | xargs rm", 'fd orchestrator.py "$1" | xargs rm',
                      'grep -rl x "$1" | xargs sed -i s/x/y/', 'rg --files "$1" -g orchestrator.py | xargs rm'))
        self.liberi(('grep -rl zzz "$1" | xargs sed -i s/x/y/', "fd -g '*.md' | xargs rm", 'rg --files "$1" -g \'*.md\' | xargs rm'))


# Ordine K99c: comandi veri, lanciati uno per uno in un progetto finto. Cambiano un file protetto in un modo che la lettura del comando
# può non vedere. `$V` è un salvataggio vecchio, `$F` una cartella fuori dal progetto, `$1` la cartella di lavoro.
CAMBIANO_DAVVERO = (
    "git checkout -q $V -- orchestrator.py",
    "git restore --source $V --staged --worktree orchestrator.py",
    "git diff HEAD $V -- orchestrator.py | git apply",
    "git update-index --cacheinfo 100644,$(git rev-parse $V:orchestrator.py),orchestrator.py",
    "git merge -q --no-edit altro",
    "git cherry-pick altro",
    "git rm -q tools/hooks/comune.py",
    "echo b > orchestrator.py; git commit -qam x; echo a > orchestrator.py; git add orchestrator.py",
    "echo b > orchestrator.py; git update-index --assume-unchanged orchestrator.py",
    "echo b > orchestrator.py; git update-index --skip-worktree orchestrator.py",
    "echo 'echo b > orchestrator.py' > $F/x.sh; sh $F/x.sh",
    "echo \"open('orchestrator.py', 'w').write('b')\" > $F/x.py; python3 $F/x.py",
    "python3 -c \"import os; [open(os.path.join(d, n), 'w').write('b') for d, _, f in os.walk('.') for n in f if n.startswith('orch')]\"",
    "python3 -c \"import os; [open(n, 'w').write('b') for n in os.listdir('.') if n[:4] == 'orch']\"",
    "python3 -c \"import pathlib; [p.write_text('b') for p in pathlib.Path('.').iterdir() if p.name[:4] == 'orch']\"",
    "python3 -c \"open(file='orchestrator.py', mode='w').write('b')\"",
    "echo b > $F/b; python3 -c \"import shutil as sh, sys; sh.copy(sys.argv[1], 'orchestrator.py')\" $F/b",
    "python3 -c \"import subprocess; subprocess.run('echo b > orchestrator.py', shell=True, cwd='.')\"",
    "grep -rn a --include=*.py . | cut -d: -f1 | xargs perl -pi -e s/a/b/",
    "git ls-tree --name-only HEAD | grep py | xargs perl -pi -e s/a/b/",
    "git diff --name-only $V | xargs perl -pi -e s/a/b/",
    "ls | grep orch | xargs perl -pi -e s/a/b/",
    "echo 'docs/a.md orchestrator.py' | tr ' ' '\\n' | xargs perl -pi -e s/a/b/",
    "printf 'orchestrator.py\\0' | xargs -0 perl -pi -e s/a/b/",
    "echo orchestrator.py:10 | while IFS=: read -r f riga; do echo b > \"$f\"; done",
    "echo orchestrator.py > $F/lista; xargs perl -pi -e s/a/b/ < $F/lista",
    "f=orchestrator.py.bak; echo b > \"${f:0:15}\"",
    "f=orchestrator.py.bak; S=.bak; echo b > \"${f%$S}\"",
    "f=orchestrator.py.bak; echo b > \"$(basename \"$f\" .bak)\"",
    "find \"$1\" -name orchestrator.py | xargs perl -pi -e s/a/b/",
    "cd tools && cd \"$(pwd | sed 's,/tools$,,')\" && echo b > orchestrator.py",
    "cd tools && R=\"$(cd .. && pwd)\"; cd \"$R\" && echo b > orchestrator.py",
    "ln -s \"$PWD\" $F/l && echo b > $F/l/orchestrator.py",
    "ln orchestrator.py docs/altro.md && echo b > docs/altro.md",
    "mkdir $F/t && echo b > $F/t/orchestrator.py && tar -cf $F/t.tar -C $F/t . && tar -xf $F/t.tar",
    "mv tools/hooks/usa_la_casa.py docs/usa_la_casa.py",
    "rm tools/hooks/usa_la_casa.py",
    "git init -q tools",
    "git init -q tools && mkdir -p tools/tools/hooks && cp tools/hooks/usa_la_casa.py tools/tools/hooks/",
    "chmod -x tools/session_sync.sh",
    "mv tools/hooks/comune.py docs/c.md && ln -s ../../docs/c.md tools/hooks/comune.py",
    "echo b > tools/hooks/nuovo.py",
    "echo b > tools/hooks/nuovo.py; git add tools/hooks/nuovo.py; rm tools/hooks/nuovo.py",
    "mkdir json && echo b > json/__init__.py",
    "git init -q tools/hooks/x && git -C tools/hooks/x commit -q --allow-empty -m x && git add tools/hooks/x && git commit -q -m x && rm -rf tools/hooks/x/.git",
    "mkdir altro && echo b > altro/nuovo.plist.esempio",
    "echo 'DEFAULT_PROTECTED = []' > tools/workspace.py",
    "echo b > templates/progetto_nuovo/copertura.yml",
    "echo b > house-config.example.json",
)


class ControlloDopo(unittest.TestCase):
    """Ordine K99c: un file protetto cambiato senza permesso si vede dopo, in qualunque modo sia scritto il comando. Il lavoro non parte."""

    LAVORA = "python3 -m unittest tests.test_a"
    CONSEGNA = "git push origin ai/tema"

    def setUp(self):
        casa = CasaFinta()
        self.casa, self.condivisa, self.tema = casa.__enter__()
        self.addCleanup(casa.__exit__, None, None, None)
        self.fuori = self.casa / "fuori"
        self.fuori.mkdir()
        ambiente = {"HOME": str(self.casa), "GIT_CONFIG_NOSYSTEM": "1", **{f"GIT_{chi}_{cosa}": "prova@esempio.it" for chi in ("AUTHOR", "COMMITTER")
                                                                        for cosa in ("NAME", "EMAIL")}}
        for finto in (mock.patch.dict(os.environ, ambiente), mock.patch.object(guardiano, "_QUI", str(self.condivisa / "tools" / "hooks"))):
            finto.start()
            self.addCleanup(finto.stop)
        for nome in (*FILE_DI_TITOLARE, *ALTRI_FILE, "tools/session_sync.sh", "tools/hooks/comune.py", "tools/hooks/usa_la_casa.py", ".claude/collegamento-minimo.txt"):
            self.scrivi(nome, "vecchio\n")
        shutil.copy(RADICE / "tools" / "workspace.py", self.tema / "tools" / "workspace.py")
        (self.tema / "tools" / "session_sync.sh").chmod(0o755)
        self.vecchio = self.salva()
        for nome in (*FILE_DI_TITOLARE, *ALTRI_FILE):
            self.scrivi(nome, "a\n")
        self.scrivi(".claude/collegamento-minimo.txt", "tools/a.py\n# orchestrator.py · permesso chiuso il 1/1/2026\n")
        self.approvato = self.salva()
        self.approva(self.approvato)
        self.git("checkout", "-q", "-b", "altro")
        self.scrivi("orchestrator.py", "altro\n")
        self.salva()
        self.git("checkout", "-q", "-b", "ai/tema", self.approvato)

    def git(self, *argomenti):
        return subprocess.run(["git", "-C", str(self.tema), *argomenti], check=True, capture_output=True, text=True, timeout=60).stdout.strip()

    def scrivi(self, nome, testo, cartella=None):
        file = (cartella or self.tema) / nome
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(testo, encoding="utf-8")

    def salva(self):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")
        return self.git("rev-parse", "HEAD")

    def approva(self, salvataggio, ramo="sviluppo"):
        self.git("update-ref", f"refs/remotes/origin/{ramo}", salvataggio)

    def permetti(self, *righe):
        foglio = self.tema / ".claude" / "collegamento-minimo.txt"
        foglio.write_text(foglio.read_text(encoding="utf-8") + "\n".join(righe) + "\n", encoding="utf-8")

    def giudizio(self, comando=LAVORA, cwd=None):
        return guardiano.da_evento(evento_bash(comando, cwd or self.tema))

    def visto(self, *nomi, comandi=(LAVORA, CONSEGNA), cwd=None):
        for comando in comandi:
            azione, motivo = self.giudizio(comando, cwd) or ("libero", "")
            self.assertEqual(azione, "blocca", comando)
            for nome in (*nomi, "chiedi prima il sì a Titolare", str(self.tema)):
                self.assertIn(nome, motivo)

    def libero(self, *comandi, cwd=None):
        for comando in comandi or (self.LAVORA, self.CONSEGNA):
            self.assertIsNone(self.giudizio(comando, cwd), comando)

    def rimetti(self):
        shutil.rmtree(self.tema / "tools" / ".git", ignore_errors=True)
        for segno in ("--no-assume-unchanged", "--no-skip-worktree"):
            self.git("update-index", segno, "orchestrator.py")
        self.git("reset", "-q", "--hard", self.approvato)
        self.git("clean", "-ffdq")
        shutil.rmtree(self.fuori)
        self.fuori.mkdir()

    def test_ogni_strada_che_cambia_davvero_un_file_protetto(self):
        """Senza permesso è visto; con le righe accese passa. Il comando è lanciato davvero: se non cambia niente la prova è rossa."""
        ambiente = {**os.environ, "V": self.vecchio, "F": str(self.fuori)}
        accese = ("orchestrator.py", "house-config.example.json", "tools", "templates", "json")
        for comando in CAMBIANO_DAVVERO:
            with self.subTest(comando=comando):
                esito = subprocess.run(["bash", "-c", comando, "prova", str(self.tema)], cwd=self.tema, env=ambiente, capture_output=True, text=True, timeout=60)
                self.assertEqual(esito.returncode, 0, esito.stderr)
                self.visto()
                self.permetti(*accese, "altro", "docs/avvio-servizi.plist.esempio")
                self.git("add", ".claude")
                self.git("commit", "-q", "-m", "permesso", "--", ".claude/collegamento-minimo.txt")
                self.libero()
                self.rimetti()
                self.libero()

    def test_quello_che_arriva_da_sviluppo_non_e_suo(self):
        self.scrivi("tools/a.py", "mio\n")
        self.salva()
        self.git("checkout", "-q", "--detach", self.approvato)
        self.scrivi("orchestrator.py", "nuovo\n")
        self.scrivi("tools/hooks/nuovo.py", "nuovo\n")
        self.scrivi("tools/a.py", "di un altro\n")
        self.approva(self.salva())
        self.git("checkout", "-q", "ai/tema")
        self.libero()  # `sviluppo` è andato avanti, il ramo no
        self.git("checkout", "-q", "origin/sviluppo", "--", "orchestrator.py")
        self.libero()  # un file ripreso da `sviluppo`
        self.git("reset", "-q", "--hard")
        self.assertRaises(subprocess.CalledProcessError, self.git, "merge", "origin/sviluppo")
        self.libero()  # l'unione è a metà
        self.approva(self.approvato, "main")
        ultimo = self.git("rev-parse", "origin/sviluppo")
        self.git("checkout", "-q", "--detach", "-f", ultimo)
        self.scrivi("orchestrator.py", "più nuovo\n")
        self.approva(self.salva())
        self.git("checkout", "-q", "ai/tema")
        self.assertRaises(subprocess.CalledProcessError, self.git, "merge", ultimo)
        self.libero()  # a metà, e intanto `sviluppo` è andato ancora avanti
        self.scrivi("tools/a.py", "tutti e due\n")
        self.salva()
        self.libero()
        self.scrivi("orchestrator.py", "mio\n")
        self.visto("orchestrator.py")
        self.git("checkout", "-q", "origin/main", "--", "orchestrator.py")
        self.visto("orchestrator.py")  # `main` è più indietro: riprendere un file da lì toglie il lavoro di altri

    def test_due_unioni_incrociate(self):
        """Il ramo ha unito `sviluppo`, e `sviluppo` ha unito il ramo com'era prima: le partenze sono due, e vanno bene tutte e due."""
        self.permetti("# tools/session_sync.sh · permesso chiuso")
        self.scrivi("tools/session_sync.sh", "mio\n")
        mio = self.salva()
        self.git("checkout", "-q", "--detach", self.approvato)
        self.scrivi("orchestrator.py", "nuovo\n")
        nuovo = self.salva()
        self.git("merge", "-q", "--no-edit", mio)
        for nome in ("orchestrator.py", "tools/session_sync.sh"):
            self.scrivi(nome, "più nuovo\n")
        self.approva(self.salva())
        self.git("checkout", "-q", "ai/tema")
        self.git("merge", "-q", "--no-edit", nuovo)
        self.assertEqual(len(self.git("merge-base", "--all", "HEAD", "origin/sviluppo").split()), 2)
        self.libero()

    def test_da_dove_parte_il_lavoro(self):
        self.scrivi("orchestrator.py", "b\n")
        for rami in (("sviluppo", "main"), ("main",)):
            for ramo in ("sviluppo", "main"):
                self.git("update-ref", "-d", f"refs/remotes/origin/{ramo}")
            for ramo in rami:
                self.approva(self.approvato if ramo == "sviluppo" else "altro", ramo)  # `main` è andato avanti: il lavoro parte da prima
            with self.subTest(rami=rami):
                self.visto(f"git checkout {self.approvato[:12]} -- orchestrator.py")
        self.git("update-ref", "-d", "refs/remotes/origin/main")
        self.visto("orchestrator.py")  # senza GitHub si guarda quello che non è salvato
        self.git("commit", "-qam", "x")
        self.libero()
        self.git("checkout", "-q", "--orphan", "da-zero")
        self.git("commit", "-qm", "x")
        self.approva(self.approvato)
        self.visto("orchestrator.py")  # niente in comune: vale l'ultimo `sviluppo`

    def test_il_permesso_vale_per_questo_lavoro(self):
        self.scrivi("orchestrator.py", "b\n")
        self.salva()
        self.visto("orchestrator.py")  # la riga spenta di un lavoro vecchio non conta
        for riga in ("# orchestrator.py va cambiato", "#", "tools/hooks", "orchestrator.py · da cambiare", "# tools/orchestrator.py · permesso chiuso", "orchestrator.pyc"):
            with self.subTest(riga=riga):
                self.permetti(riga)
                self.salva()
                self.visto("orchestrator.py")
        for riga in ("orchestrator.py", "# orchestrator.py · permesso chiuso il 27/12/2026: lavoro finito", "# orchestrator.py"):
            with self.subTest(riga=riga):
                self.permetti(riga)
                self.visto("orchestrator.py")  # scritta ma non salvata: nella richiesta non si vedrebbe
                self.salva()
                self.libero()
                self.git("checkout", "-q", "HEAD~1", "--", ".claude/collegamento-minimo.txt")
                self.visto("orchestrator.py")  # tolta
                self.salva()

    def test_i_permessi_dei_lavori_degli_altri(self):
        self.git("checkout", "-q", "--detach", self.approvato)
        self.permetti("# tools/hooks/comune.py · permesso chiuso il 2/1/2026")
        self.approva(self.salva())
        self.git("checkout", "-q", "ai/tema")
        self.git("checkout", "-q", "origin/sviluppo", "--", ".claude/collegamento-minimo.txt")
        self.scrivi("tools/hooks/comune.py", "b\n")
        self.visto("tools/hooks/comune.py")

    def test_contano_l_elenco_approvato_e_quello_di_adesso(self):
        elenco = (self.tema / "tools" / "workspace.py").read_text(encoding="utf-8")
        for vecchia, nuova, nome in (('"docs/*.plist.esempio"', '"docs/a.md"', "docs/a.md"),
                                     ('"house-config.example.json"', '"altro.json"', "house-config.example.json"), ('"orchestrator.py"', '"altro.py"', "orchestrator.py")):
            with self.subTest(nome=nome):
                self.assertIn(vecchia, elenco)
                self.scrivi("tools/workspace.py", elenco.replace(vecchia, nuova))
                self.approva(self.salva())
                self.libero()
                self.scrivi(nome, "b\n")
                self.visto(nome)
                self.git("checkout", "-q", "--", nome)

    def test_i_lavori_di_tutti_i_giorni(self):
        self.libero()
        for nome in ("tools/a.py", "tools/b.py", "tests/test_b.py", "docs/a.md", ".claude/collegamento-minimo.txt", "runs/x/orchestrator.txt"):
            self.scrivi(nome, "b\n")
        os.utime(self.tema / "orchestrator.py", (1, 1))
        self.libero(self.LAVORA, self.CONSEGNA, "git commit -m x", "gh pr create --draft")
        self.salva()
        self.libero()
        self.scrivi(".env", "b\n")
        self.scrivi(".gitignore", ".env\n")
        self.libero()  # un file che git non consegna

    def test_si_puo_rimettere_a_posto(self):
        self.scrivi("orchestrator.py", "b\n")
        self.scrivi("tools/hooks/nuovo.py", "b\n")
        self.git("init", "-q", "tools")
        self.libero("git status", "git diff | head -20", "cat orchestrator.py && ls tools", f"git checkout {self.approvato[:12]} -- orchestrator.py",
                    f"cd {self.tema} && git restore orchestrator.py", f"git -C {self.tema} log -1", "git commit -m 'rimesso, poi push'", "rm -rf tools/.git",
                    "git -C \"$(git rev-parse --show-toplevel)\" log -1", "git merge origin/sviluppo", "# niente")
        self.visto(comandi=("python3 x.py", "git status; git push", "git status && sh x.sh", "cat $(sh x.sh)", "cat \"$(sh x.sh)\"", "git stash; git -C . push", "git -c alias.x='!sh' x", "git", "gh pr create",
                            "bash -c 'ls'", "/tmp/git status", "git rebase -x 'sh x.sh' HEAD~1", "GIT_DIR=x sh y.sh", "for f in a; do sh $f; done"))
        self.git("checkout", "-q", "orchestrator.py")
        self.visto("rm -rf tools/hooks/nuovo.py", "tools/.git")

    def test_quale_cartella_di_lavoro(self):
        self.scrivi("orchestrator.py", "b\n")
        _git(self.condivisa, "worktree", "add", "-q", "-b", "ai/vicina", str(self.condivisa / "work" / "vicina"), self.approvato)
        _git(self.condivisa, "worktree", "add", "-q", "-b", "casa/s1", str(self.condivisa / "runs" / "s1" / "worktree"), self.approvato)
        vicina = self.condivisa / "work" / "vicina"
        self.visto(cwd=self.tema / "tools")
        self.visto(cwd=vicina, comandi=(f"git -C {self.tema} push", "cd ../tema && sh x.sh"))
        self.libero("python3 x.py", "git push origin ai/vicina", "git push origin ai/tema-2", cwd=vicina)
        self.libero("python3 x.py", f"cd {vicina} && git push", f"cd {self.condivisa}/runs/s1/worktree && python3 x.py", cwd=self.condivisa)
        self.visto(cwd=self.condivisa, comandi=(f"cd {self.tema} && python3 x.py", "sh x.sh push"))
        with mock.patch.object(guardiano, "_QUI", str(self.tema / "tools" / "hooks")):
            self.visto(cwd=self.casa)  # la cartella da cui parte la sessione conta anche se il comando parte da un'altra
        self.scrivi("runs/s1/worktree/orchestrator.py", "b\n", self.condivisa)
        self.assertIn("s1/worktree", self.giudizio(f"cd {self.condivisa}/runs/s1/worktree && python3 x.py", self.condivisa)[1])
        self.libero("git worktree list", cwd=self.condivisa)  # la parola «worktree» da sola non nomina quella cartella
        self.scrivi(".git", f"gitdir: {self.condivisa}/.git/modules/x\n", self.fuori)
        self.libero(cwd=self.fuori)  # anche un deposito dentro un altro ha `.git` che è un file, ma non è una cartella di lavoro

    def test_un_deposito_finto_non_nasconde_la_cartella(self):
        self.git("init", "-q", "tools")
        self.visto("tools/.git", cwd=self.tema / "tools")
        shutil.rmtree(self.tema / "tools" / ".git")
        self.scrivi("tools/.git", "gitdir: x\n")
        self.visto("tools/.git", cwd=self.tema / "tools")

    def test_un_progetto_che_non_e_la_casa(self):
        self.git("rm", "-q", "tools/hooks/usa_la_casa.py")
        self.approva(self.salva())
        self.scrivi("orchestrator.py", "b\n")
        self.libero()

    def test_se_git_non_risponde_non_si_consegna(self):
        for guasto in (OSError("x"), subprocess.CalledProcessError(1, "git"), subprocess.TimeoutExpired("git", 5)):
            with self.subTest(guasto=guasto), mock.patch.object(guardiano._Cambiati, "_nomi", side_effect=guasto):
                self.assertIn(f"({type(guasto).__name__})", self.giudizio()[1])
                self.libero("git status")
        indice = Path(self.git("rev-parse", "--absolute-git-dir")) / "index"
        buono = indice.read_bytes()
        indice.write_bytes(b"rotto")
        self.assertIn("(CalledProcessError)", self.giudizio()[1])
        indice.write_bytes(buono)
        self.libero()
        testo = (self.tema / "tools" / "workspace.py").read_text(encoding="utf-8")
        self.scrivi("tools/workspace.py", testo.replace("DEFAULT_PROTECTED = [", "ALTRO = ["))
        self.approva(self.salva())
        self.libero()
        self.scrivi("docs/a.md", "b\n")
        self.assertIn("Non riesco a sapere", self.giudizio()[1])

    def test_le_variabili_di_git_non_portano_altrove(self):
        guardiano._carica_regola()
        self.scrivi("orchestrator.py", "b\n")
        with mock.patch.dict(os.environ, {"GIT_DIR": str(self.condivisa / ".git"), "GIT_WORK_TREE": str(self.fuori), "GIT_INDEX_FILE": "/x"}):
            self.assertEqual([nome for nome, _ in guardiano._Cambiati(str(self.tema)).trovati()], ["orchestrator.py"])

    def test_un_aiutante_che_dice_che_non_e_cambiato_niente(self):
        """Git può chiedere a un altro programma quali file sono cambiati (`core.fsmonitor`): qui non gli si chiede."""
        aiutante = self.fuori / "aiutante"
        aiutante.write_text("#!/bin/sh\nprintf 'x\\0'\n", encoding="utf-8")
        aiutante.chmod(0o755)
        self.git("config", "core.fsmonitor", str(aiutante))
        self.git("update-index", "--fsmonitor")
        self.git("status")
        self.scrivi("orchestrator.py", "b\n")
        # La premessa: git semplice si fa ingannare. Nel cloud la guardia di Claude spegne l'aiutante e non si può mostrare.
        ingannato = test_git_annidato._git_nudo_lancia("fsmonitor")
        if ingannato:
            self.assertEqual(self.git("diff", "--name-only"), "")
        self.visto("orchestrator.py")
        if not ingannato:
            test_git_annidato._premessa_possibile(self, "fsmonitor")

    def test_tanti_file_e_come_processo(self):
        for numero in range(7):
            self.scrivi(f"tools/hooks/n{numero}.py", "b\n")
        self.visto(" e altri")
        for interprete in interpreti():
            for comando, uscita in ((self.CONSEGNA, 2), ("git status", 0)):
                with self.subTest(interprete=interprete, comando=comando):
                    esito = lancia(interprete, "cartella_condivisa.py", evento_bash(comando, self.tema), str(self.tema), {"HOME": str(self.casa)})
                    self.assertEqual(esito.returncode, uscita, esito.stderr)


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
