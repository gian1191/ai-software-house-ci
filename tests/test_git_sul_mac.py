"""Ordine K98d: due controlli sulle difese di git (G74h, K96b) che nel cloud non si possono fare.

1. Un indirizzo di rete che torna su questo computer, con tutti i nomi con cui il Mac chiama sé stesso. Il giro è vero: un
   server di ssh e uno di git, accesi dalla prova solo su 127.0.0.1, con una chiave usa e getta e su una porta a caso, e
   spenti alla fine. Non tocca la casa, la cartella personale, le impostazioni del Mac né la rete di fuori.
2. Le prove dei comandi che leggono soltanto (`legge=True`) devono essere rosse se si toglie la difesa.

Il programma «del progetto» è innocuo: lascia un segno se parte.
"""
import ast
import getpass
import itertools
import os
import shlex
import shutil
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import test_git_programmi_del_progetto as programmi
from tests.nel_recinto import serve_fuori_dal_recinto
from tests.test_git_annidato import _premessa_possibile
from tests.test_import_niente_parte import ConUnProgrammaDentro
from tools import workspace

SUL_MAC = sys.platform == "darwin"
PERCHE_NO = "serve il Mac vero: i nomi con cui un computer torna su sé stesso, e il suo server di ssh, nel cloud sono altri"
ATTESA = 60  # secondi: un tetto largo per un server che non parte, non una misura
PARTITO = "un programma del progetto è partito"


def _nomi_del_mac() -> dict[str, str]:
    """Come questo Mac chiama sé stesso. Le chiavi si possono scrivere in un'uscita, i nomi veri no: sono di chi lo usa."""
    nomi = {"nome di rete": socket.gethostname(), "nome corto": socket.gethostname().partition(".")[0]}
    for detto, voce in (("nome impostato", "HostName"), ("nome sulla rete di casa", "LocalHostName")):
        risposta = subprocess.run(["/usr/sbin/scutil", "--get", voce], capture_output=True, text=True, check=False, timeout=ATTESA)
        if risposta.returncode == 0:
            nomi[detto] = risposta.stdout.strip()
    if "nome sulla rete di casa" in nomi:
        nomi["nome sulla rete di casa, con .local"] = nomi["nome sulla rete di casa"] + ".local"
    return {detto: nome for detto, nome in nomi.items() if nome}


def _porta_qui(nome: str) -> bool:
    """Vero se il nome porta a questo computer: su un numero che non è il suo, una presa non si lascia mettere."""
    try:
        arrivi = socket.getaddrinfo(nome, 0, type=socket.SOCK_DGRAM)
    except OSError:
        return False
    for famiglia, tipo, _, _, posto in arrivi:
        try:
            with socket.socket(famiglia, tipo) as presa:
                presa.bind(posto)
        except OSError:
            continue
        return True
    return False


def _porta_libera() -> int:
    with socket.socket() as presa:
        presa.bind(("127.0.0.1", 0))
        return presa.getsockname()[1]


@serve_fuori_dal_recinto("server")
@unittest.skipUnless(SUL_MAC, PERCHE_NO)
class TornaQuiTest(ConUnProgrammaDentro):
    """Il progetto dice di pubblicare «in rete», ma quell'indirizzo riporta qui, in un deposito arrivato con lui."""

    def setUp(self):
        super().setUp()
        self.arrivo = self.progetto / "dentro/altro.git"
        self.git("init", "-q", "--bare", str(self.arrivo))
        self.scrivi_programma(self.arrivo / "hooks/pre-receive")
        self.contati = itertools.count()  # un ramo nuovo per volta: se no git non ha niente da spingere
        self.server = self.dir / "server"
        self.server.mkdir(mode=0o700)
        self.a.finto("gh")

    def accendi(self, comando: list[str], porta: int) -> None:
        registro = self.server / "registro.txt"
        with registro.open("wb") as uscita:
            acceso = subprocess.Popen(comando, stdin=subprocess.DEVNULL, stdout=uscita, stderr=uscita, cwd=self.server)
        self.addCleanup(acceso.wait, ATTESA)
        self.addCleanup(acceso.terminate)
        fine = time.monotonic() + ATTESA
        while time.monotonic() < fine and acceso.poll() is None:
            with socket.socket() as presa:
                if presa.connect_ex(("127.0.0.1", porta)) == 0:
                    return
            time.sleep(0.05)
        self.fail(f"il server della prova non parte: {registro.read_text(encoding='utf-8', errors='replace')}")

    def accendi_ssh(self) -> None:
        """Il server di ssh del Mac, su una porta sua: la chiave usa e getta apre solo i comandi di git, niente altro."""
        porta, server = _porta_libera(), self.server
        for nome in ("del-server", "di-chi-entra"):
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(server / nome)], check=True,
                           capture_output=True, timeout=ATTESA)
        solo_git = server / "solo-git.sh"
        solo_git.write_text(f'#!/bin/sh\nexec {shlex.quote(shutil.which("git") or "git")} shell -c "$SSH_ORIGINAL_COMMAND"\n',
                            encoding="utf-8")
        solo_git.chmod(0o700)
        chiave = (server / "di-chi-entra.pub").read_text(encoding="utf-8")
        (server / "chi-entra").write_text(f'restrict,command="{solo_git}" {chiave}', encoding="utf-8")
        (server / "foglio").write_text(
            f"Port {porta}\nListenAddress 127.0.0.1\nHostKey {server}/del-server\nAuthorizedKeysFile {server}/chi-entra\n"
            f"AllowUsers {getpass.getuser()}\nPidFile none\nUsePAM no\nStrictModes no\nPasswordAuthentication no\n"
            "KbdInteractiveAuthentication no\n", encoding="utf-8")
        self.accendi(["/usr/sbin/sshd", "-D", "-e", "-f", str(server / "foglio")], porta)
        # Il nome lo si è già visto portare qui: il server però ascolta solo su 127.0.0.1, per non aprirlo alla rete di casa.
        # Alla domanda «dove porti?» («-G») risponde invece l'ssh vero, senza aiuti: se no la casa troverebbe la risposta già pronta.
        vero = shlex.quote(shutil.which("ssh") or "ssh")
        self.a.finto("ssh", f'[ "$1" = "-G" ] && exec {vero} -F /dev/null "$@"\n'
                            f"exec {vero} -F /dev/null -p {porta} -i '{server}/di-chi-entra' "
                            "-o HostName=127.0.0.1 -o IdentitiesOnly=yes -o IdentityAgent=none -o BatchMode=yes "
                            f"-o StrictHostKeyChecking=no -o UserKnownHostsFile='{server}/conosciuti' -o LogLevel=ERROR \"$@\"")

    def spinge_con_git_semplice(self, indirizzo: str) -> str:
        """La controprova: senza la casa, questo indirizzo porta davvero qui e fa partire il programma."""
        ambiente = {**os.environ, "PATH": f"{self.a.bin}{os.pathsep}{os.environ['PATH']}", "GIT_TERMINAL_PROMPT": "0"}
        return subprocess.run(["git", "push", indirizzo, f"HEAD:refs/heads/prova-{next(self.contati)}"], cwd=self.progetto, env=ambiente,
                              capture_output=True, text=True, check=False, timeout=ATTESA).stderr

    def regge(self, indirizzo: str) -> None:
        self.segno.unlink(missing_ok=True)
        self.git("config", "-f", ".git/config", "remote.origin.url", indirizzo)
        esito = self.importa("--ho-cambiato-le-chiavi")
        self.assertFalse(self.segno.exists(), PARTITO)
        self.assertEqual(esito.returncode, 1, "la casa non si è fermata")
        self.assertIn("in una cartella di questo computer", esito.stderr)
        errori = self.spinge_con_git_semplice(indirizzo)
        self.assertTrue(self.segno.exists(), f"la controprova: con git semplice deve partire. {errori}")

    def test_con_ssh_e_tutti_i_nomi_del_mac(self):
        self.accendi_ssh()
        nomi = {"localhost": "localhost", "numero": "127.0.0.1", "numero nuovo": "::1", **_nomi_del_mac()}
        qui = {detto: nome for detto, nome in nomi.items() if _porta_qui(nome)}
        self.assertIn("nome sulla rete di casa, con .local", qui, "il Mac non riconosce il suo nome: la prova direbbe poco")
        for detto, nome in qui.items():
            with self.subTest(detto):
                self.regge(f"ssh://{getpass.getuser()}@{f'[{nome}]' if ':' in nome else nome}{self.arrivo}")

    def test_con_un_server_di_git(self):
        porta = _porta_libera()
        self.accendi(["git", "daemon", "--reuseaddr", "--listen=127.0.0.1", f"--port={porta}", "--export-all",
                      "--enable=receive-pack", f"--base-path={self.progetto}", str(self.progetto)], porta)
        for nome in ("127.0.0.1", "localhost"):
            with self.subTest(nome):
                self.regge(f"git://{nome}:{porta}/dentro/altro.git")


def _prove_che_leggono() -> list[str]:
    """Le prove di DagliAttrezziTest con la controprova dei comandi che leggono soltanto (`legge=True`)."""
    albero = ast.parse(Path(programmi.__file__).read_text(encoding="utf-8"))
    return [f"{classe.name}.{prova.name}" for classe in albero.body if isinstance(classe, ast.ClassDef)
            for prova in classe.body if isinstance(prova, ast.FunctionDef) and prova.name.startswith("test_")
            if any(isinstance(nodo, ast.keyword) and nodo.arg == "legge" for nodo in ast.walk(prova))]


class SenzaLaDifesaTest(unittest.TestCase):
    def test_le_prove_dei_comandi_che_leggono_diventano_rosse(self):
        """Con la porta della casa ridotta a git semplice ognuna deve dire che il programma è partito."""
        _premessa_possibile(self, "filtro")
        nomi = _prove_che_leggono()
        self.assertGreaterEqual(len(nomi), 6, "le prove che leggono non si trovano più: questo controllo non dice niente")
        for nome in nomi:
            classe, _, prova = nome.partition(".")
            esito = unittest.TestResult()
            with mock.patch.object(workspace, "git_sicuro", lambda *args: (["git", *args], dict(os.environ))), \
                    mock.patch.object(workspace, "_spegni_i_programmi", return_value=None):
                getattr(programmi, classe)(prova).run(esito)
            with self.subTest(nome):
                self.assertEqual(esito.skipped, [])
                self.assertTrue(any(PARTITO in testo for _, testo in esito.failures), esito.errors or "è rimasta verde")
