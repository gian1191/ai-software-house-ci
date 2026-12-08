"""Prove del recinto (ordine K03).

Il recinto chiude il codice scritto dai modelli: niente rete, niente chiavi, si scrive solo
nella cartella del lavoro e in una cartella temporanea. Le prove «vere» girano solo sul Mac,
dove c'è `sandbox-exec`; altrove si saltano e dicono perché (il recinto per Linux è l'ordine O05).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tools import recinto, safe_shell, revisore_controlli, scarico_pacchetti, workspace
from tools.exit_criteria import run_exit_criteria

SUL_MAC = sys.platform == "darwin" and Path(recinto.PROGRAMMA_MAC).exists()
PERCHE_SALTO = ("il recinto vero c'è solo sul Mac (sandbox-exec); su Linux arriva con l'ordine O05, "
                "e fino ad allora la casa lì si rifiuta di far girare il codice dei modelli")


class ProfiloTest(unittest.TestCase):
    """Le regole scritte nel profilo: si leggono anche su Linux."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.casa_utente = self.tmp / "utente"
        self.casa = self.tmp / "casa"
        self.lavoro = self.casa / "runs" / "s1" / "lavoro"
        self.lavoro.mkdir(parents=True)
        self.profilo = recinto._profilo_mac(self.lavoro, casa_utente=self.casa_utente, casa=self.casa,
                                            temporanea=self.tmp / "temp")

    def test_niente_rete(self):
        self.assertIn("(deny network*)", self.profilo)
        self.assertNotIn("(allow network", self.profilo)

    def test_chiavi_dell_utente_nascoste(self):
        for nome in (".ssh", ".config", ".aws", ".gnupg"):
            self.assertIn(f'(subpath "{(self.casa_utente / nome).resolve()}")', self.profilo)

    def test_parti_private_della_casa_nascoste(self):
        for nome in ("runs", "databases", "house-config.json"):
            self.assertIn(str((self.casa / nome).resolve()), self.profilo)

    def test_file_env_nascosti_ovunque(self):
        self.assertIn('(deny file-read* (regex #"/\\.env(\\.[^/]*)?$"))', self.profilo)

    def test_si_scrive_solo_nel_lavoro_e_nella_temporanea(self):
        self.assertIn("(deny file-write*)", self.profilo)
        scrittura = self.profilo.index("(deny file-write*)")
        permessi = self.profilo.index(f'(subpath "{self.lavoro.resolve()}")', scrittura)
        self.assertGreater(permessi, scrittura)
        self.assertIn(f'(subpath "{(self.tmp / "temp").resolve()}")', self.profilo)

    def test_le_chiavi_restano_chiuse_anche_dentro_le_cartelle_permesse(self):
        # In un profilo vince l'ultima regola: i divieti sulle chiavi vanno dopo i permessi.
        permessi = self.profilo.index(f'(subpath "{self.lavoro.resolve()}")')
        chiavi = self.profilo.index(f'(subpath "{(self.casa_utente / ".ssh").resolve()}")')
        self.assertGreater(chiavi, permessi)

    def test_la_macchina_di_git_non_si_tocca(self):
        self.assertIn(f'(deny file-write* (subpath "{(self.lavoro / ".git").resolve()}"))', self.profilo)

    def test_virgolette_nei_percorsi_non_rompono_il_profilo(self):
        strano = self.tmp / 'a"b\\c'
        strano.mkdir()
        profilo = recinto._profilo_mac(strano, casa_utente=self.casa_utente, casa=self.casa,
                                       temporanea=self.tmp / "temp")
        self.assertIn('a\\"b\\\\c', profilo)

    def test_niente_citofono_verso_i_programmi_del_mac(self):
        for servizio in ("com.apple.coreservices.launchservicesd", "com.apple.SecurityServer",
                         "com.apple.pasteboard.1", "com.apple.coreservices.appleevents"):
            self.assertIn(f'(global-name "{servizio}")', self.profilo)
        self.assertIn("(deny mach-lookup ", self.profilo)
        for programma in ("/usr/bin/open", "/usr/bin/" + "osascript", "/bin/launchctl", "/usr/bin/security", "/usr/bin/pbpaste"):
            self.assertIn(f'(literal "{programma}")', self.profilo)
        self.assertIn("(deny process-exec ", self.profilo)
        self.assertIn("(deny job-creation)", self.profilo)  # anche una copia di launchctl

    def test_nessuna_regola_apre_la_rete_neanche_per_le_installazioni(self):
        # K40: i pacchetti li scarica la casa da fuori; nel recinto la porta di internet non si apre mai.
        scorta = self.casa / "runs" / "s1" / "lavoro.scorta-pacchetti"
        profilo = recinto._profilo_mac(self.lavoro, casa_utente=self.casa_utente, casa=self.casa,
                                       temporanea=self.tmp / "temp", scorta=scorta)
        for testo in (self.profilo, profilo):
            self.assertIn("(deny network*)", testo)
            self.assertNotIn("(allow network", testo)
            self.assertNotIn("443", testo)

    def test_la_scorta_si_legge_ma_non_si_scrive(self):
        scorta = self.casa / "runs" / "s1" / "lavoro.scorta-pacchetti"
        profilo = recinto._profilo_mac(self.lavoro, casa_utente=self.casa_utente, casa=self.casa,
                                       temporanea=self.tmp / "temp", scorta=scorta)
        regola = f'(allow file-read* (subpath "{scorta.resolve()}"))'
        self.assertIn(regola, profilo)
        # dopo il divieto sulle parti private della casa (runs), che altrimenti la nasconderebbe
        self.assertGreater(profilo.index(regola), profilo.index("(deny file-read* (subpath"))
        self.assertNotIn(f'file-write* (subpath "{scorta.resolve()}")', profilo)

    def test_il_parametro_rete_non_esiste_piu(self):
        with self.assertRaises(TypeError):
            recinto.comando("true", self.lavoro, rete=True)
        with self.assertRaises(TypeError):
            recinto._profilo_mac(self.lavoro, rete=True)


class ProfiloIdenticoTest(unittest.TestCase):
    """S10: il profilo del Mac resta identico, lettera per lettera, a quello di prima della modifica.

    Le impronte sono state prese dal profilo di `sviluppo` 888d69e (prima di S10), con le stesse cartelle finte.
    Se cambia anche una sola lettera del profilo, l'impronta cambia e la prova diventa rossa."""

    # K40 (sessione L68): senza scorta il profilo è identico a quello di prima (stessa impronta di
    # «senza rete»); il profilo che apriva la porta 443 non c'è più, al suo posto quello con la scorta
    # dei pacchetti in sola lettura.
    SCORTA = Path("/recinto-prova/casa/runs/s1/lavoro.scorta-pacchetti")
    PRIMA = {None: "a4d9bb0ad53aca4dd2068ead2e2448aedaa2cfb8972d05710051e65d266aa3d6",
             SCORTA: "8336e28ea6910422559f40858d8ffa5f787f50322701edf5e56e48aabc635f03"}

    def test_il_profilo_del_mac_non_cambia(self):
        import hashlib
        from tools import cache_controlli
        finta = Path("/recinto-prova")  # cartelle che non esistono: lo stesso testo sul Mac e su Linux
        with mock.patch.object(cache_controlli, "cartella_cache", return_value=finta / "cache" / "mypy"):
            for scorta, impronta in self.PRIMA.items():
                profilo = recinto._profilo_mac(finta / "casa" / "runs" / "s1" / "lavoro", scorta=scorta,
                                               casa_utente=finta / "utente", casa=finta / "casa",
                                               temporanea=finta / "temp")
                self.assertEqual(hashlib.sha256(profilo.encode()).hexdigest(), impronta, profilo)


class ComandoTest(unittest.TestCase):
    """Come viene avvolto il comando, e il rifiuto quando il recinto manca."""

    def setUp(self):
        # Una cartella di lavoro tutta nuova: /tmp fisso conterrebbe la casa se la copia sta lì.
        self.lavoro = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.lavoro, ignore_errors=True)

    def test_sul_mac_il_comando_passa_da_sandbox_exec(self):
        with mock.patch.object(recinto, "_ha_sandbox_exec", return_value=True):
            argv = recinto.comando("echo ciao", self.lavoro, piattaforma="darwin")
        self.assertEqual(argv[:2], [recinto.PROGRAMMA_MAC, "-p"])
        self.assertEqual(argv[3:], ["/bin/sh", "-c", "echo ciao"])

    def test_una_lista_resta_una_lista(self):
        with mock.patch.object(recinto, "_ha_sandbox_exec", return_value=True):
            argv = recinto.comando(["git", "status"], self.lavoro, piattaforma="darwin")
        self.assertEqual(argv[3:], ["git", "status"])

    def test_senza_sandbox_exec_rifiuta(self):
        with mock.patch.object(recinto, "_ha_sandbox_exec", return_value=False):
            with self.assertRaises(recinto.RecintoMancante):
                recinto.comando("echo ciao", self.lavoro, piattaforma="darwin")

    def test_su_linux_rifiuta_finche_non_arriva_o05(self):
        with self.assertRaises(recinto.RecintoMancante) as errore:
            recinto.comando("echo ciao", self.lavoro, piattaforma="linux")
        self.assertIn("O05", str(errore.exception))


class LavoroAParteTest(unittest.TestCase):
    """La cartella del lavoro non può essere la casa, la cartella personale o la radice (porta C)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.casa = self.tmp / "casa"

    def rifiutato(self, cartella, casa=None):
        with self.assertRaises(recinto.LavoroNonAmmesso, msg=str(cartella)):
            recinto._controlla_lavoro(Path(cartella), casa=casa)

    def test_la_casa_vera_e_rifiutata(self):
        with self.assertRaises(recinto.LavoroNonAmmesso):
            recinto.comando("true", recinto.casa_della_casa())

    def test_radice_e_cartella_personale_rifiutate(self):
        self.rifiutato("/", self.casa)
        self.rifiutato(Path.home(), self.casa)
        self.rifiutato(Path.home() / ".ssh", self.casa)
        self.rifiutato(Path.home() / ".ssh" / "dentro", self.casa)

    def test_la_casa_e_le_sue_parti_rifiutate(self):
        for cartella in ("", "tools", "databases/x", "runs", "runs/.cache-controlli", ".claude/x", "work"):
            self.rifiutato(self.casa / cartella, self.casa)
        self.rifiutato(self.tmp, self.casa)  # contiene la casa

    def test_le_cartelle_di_lavoro_vere_passano(self):
        recinto._controlla_lavoro(self.casa / "runs" / "s1" / "lavoro", casa=self.casa)
        recinto._controlla_lavoro(self.casa / "work" / "l32", casa=self.casa)
        recinto._controlla_lavoro(self.tmp / "altro", casa=self.casa)


class SenzaRecintoNonSiParteTest(unittest.TestCase):
    """I quattro punti che fanno girare codice dei modelli: senza recinto si fermano, non proseguono."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        (self.tmp / "segno").write_text("")
        patcher = mock.patch.object(recinto, "comando", side_effect=recinto.RecintoMancante("manca il recinto"))
        self.comando = patcher.start()
        self.addCleanup(patcher.stop)

    def test_run_tests(self):
        esito = workspace.run_tests(self.tmp, "touch fatto")
        self.assertFalse(esito["passed"])
        self.assertIn("manca il recinto", esito["output"])
        self.assertFalse((self.tmp / "fatto").exists())

    def test_exit_criteria(self):
        ok, testo = run_exit_criteria(str(self.tmp), ["touch fatto"])
        self.assertFalse(ok)
        self.assertIn("manca il recinto", testo)
        self.assertFalse((self.tmp / "fatto").exists())

    def test_revisore_controlli(self):
        codice, testo = revisore_controlli.esegui(["touch", "fatto"], str(self.tmp))
        self.assertNotEqual(codice, 0)
        self.assertIn("manca il recinto", testo)
        self.assertFalse((self.tmp / "fatto").exists())

    def test_safe_shell(self):
        esito = safe_shell.run_allowed(self.tmp, "ls")
        self.assertFalse(esito["ok"])
        self.assertIn("manca il recinto", esito["output"])


class InstallazioneTest(unittest.TestCase):
    """Le dipendenze si installano senza far girare gli script dei pacchetti, e senza rete (K40)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        # Lo scaricamento vero (fuori dal recinto) ha le sue prove in test_scarico_pacchetti.
        toppa = mock.patch.object(scarico_pacchetti, "scarica", return_value=self.tmp / "scorta")
        toppa.start()
        self.addCleanup(toppa.stop)

    def comando(self, file_cambiato):
        with mock.patch.object(workspace, "git", return_value=file_cambiato + "\n"):
            (self.tmp / file_cambiato).parent.mkdir(parents=True, exist_ok=True)
            (self.tmp / file_cambiato).write_text("{}" if file_cambiato.endswith(".json") else "requests==2.31.0\n")
            return workspace.install_command(self.tmp, "abc", {"command": ".venv/bin/python -m unittest"})

    def test_npm_senza_script(self):
        comando = self.comando("web/package.json")
        self.assertIn("--ignore-scripts", comando)
        # nessuna dipendenza da git, nemmeno nascosta in un altro pacchetto o chiesta da un .npmrc
        self.assertIn("--git=/usr/bin/false", comando)
        self.assertIn("--registry=https://registry.npmjs.org/", comando)
        self.assertIsInstance(comando, workspace.Installazione)

    def test_pip_solo_pacchetti_pronti(self):
        comando = self.comando("requirements.txt")
        self.assertIn("--only-binary=:all:", comando)
        self.assertIsInstance(comando, workspace.Installazione)

    def scrivi(self, nome, testo):
        (self.tmp / nome).parent.mkdir(parents=True, exist_ok=True)
        (self.tmp / nome).write_text(testo)
        with mock.patch.object(workspace, "git", return_value=nome + "\n"):
            return workspace.install_command(self.tmp, "abc", {"command": "python3 -m unittest"})

    def assertRifiutato(self, comando, parola):
        self.assertNotIsInstance(comando, workspace.Installazione)  # niente rete
        esito = subprocess.run(["/bin/sh", "-c", comando], capture_output=True, text=True)
        self.assertEqual(esito.returncode, 1)
        self.assertIn(parola, esito.stderr)

    def test_pip_con_trucchi_rifiutato(self):
        for riga in ("--no-binary pacchetto", "pacchetto --no-binary=:all:", "-r altro.txt", "-e .",
                     "--index-url https://altrove.example/simple", "--extra-index-url https://x.example",
                     "-f https://x.example/pacchi", "pacchetto @ https://x.example/p.whl",
                     "git+https://github.com/u/r", "./cartella", "/tmp/p.whl", "-c vincoli.txt"):
            with self.subTest(riga=riga):
                self.assertRifiutato(self.scrivi("requirements.txt", f"requests==2.31.0\n{riga}\n"), "non ammessa")

    def test_pip_file_cartelle_archivi_e_righe_spezzate_rifiutati(self):
        # Le forme provate dal controllore: pip le prende come pacchetto da costruire (setup.py gira).
        (self.tmp / "evilpkg").mkdir()
        (self.tmp / "evilpkg-1.0.tar.gz").write_text("finto")
        for riga in ("file:/tmp/x/evilpkg-1.0.tar.gz", "evilpkg/", "sub/../evilpkg", "evilpkg-1.0.tar.gz",
                     "file:/\\\n//tmp/x/evilpkg-1.0.tar.gz", "https:/\\\n/sito.example/p.tar.gz",
                     "altro.whl", "pacchetto.zip", "evilpkg",
                     'evilpkg ; python_version > "3" --no-binary evilpkg',
                     'evilpkg ; python_version>"3" --no-binary=evilpkg',
                     'evilpkg ; python_version > "3" --index-url=http'):
            with self.subTest(riga=riga):
                self.assertRifiutato(self.scrivi("requirements.txt", f"requests==2.31.0\n{riga}\n"), "requirements.txt")

    def test_pip_con_codifiche_strane_rifiutato(self):
        # pip toglie il BOM, capisce UTF-16 e «# coding:»: il controllo non deve farsi ingannare.
        for dati in ("\ufeff--no-binary x\nx\n".encode("utf-8"), "--no-binary x\nx\n".encode("utf-16"),
                     "--no-binary x\nx\n".encode("utf-32"), b"# -*- coding: utf-7 -*-\n+AC0ALQ-no-binary x\nx\n",
                     b"x\x00\n", "pacchetto # perché\n".encode("utf-8")):
            with self.subTest(dati=dati[:12]):
                (self.tmp / "requirements.txt").write_bytes(dati)
                with mock.patch.object(workspace, "git", return_value="requirements.txt\n"):
                    comando = workspace.install_command(self.tmp, "abc", {"command": "python3 -m unittest"})
                self.assertRifiutato(comando, "requirements.txt")

    def test_pip_con_nomi_e_versioni_passa(self):
        comando = self.scrivi("requirements.txt", "# commento\nrequests==2.31.0  # rete\n"
                              "rich>=13 ; python_version > '3.8'\nidna==3.7 --hash=sha256:abc\n\n"
                              "rich[jupyter]>=13,<14 ; python_version > \"3.8\"\nPyYAML~=6.0\nzope.interface!=5.0.*\n")
        self.assertIsInstance(comando, workspace.Installazione)

    def test_npm_fuori_registro_rifiutato(self):
        for versione in ("git+file:///tmp/r", "git+https://x.example/r.git", "github:u/r", "u/r",
                         "file:../x", "link:../x", "~/cartella", "./x", "https://x.example/p.tgz", "npm:nome@git+https://x/r"):
            with self.subTest(versione=versione):
                self.assertRifiutato(self.scrivi("package.json", json.dumps({"dependencies": {"x": versione}})),
                                     "non viene dal registro")
        self.assertRifiutato(self.scrivi("package.json", json.dumps({"overrides": {"a": {"b": "github:u/r"}}})),
                             "non viene dal registro")
        self.assertRifiutato(self.scrivi("package.json", "{rotto"), "JSON")

    def test_npm_dal_registro_passa(self):
        dati = {"dependencies": {"a": "^1.2.3", "@scope/b": "~2.0.0", "c": "latest", "d": "npm:lodash@^4.17.0"},
                "devDependencies": {"e": ">=1 <2", "f": "1.x"}}
        self.assertIsInstance(self.scrivi("package.json", json.dumps(dati)), workspace.Installazione)

    def test_nessun_comando_chiede_la_rete(self):
        chiamate = []

        def finto(cmd, wt, **opzioni):
            chiamate.append(opzioni)
            return ["/bin/sh", "-c", "true"]

        with mock.patch.object(recinto, "comando", side_effect=finto):
            workspace.run_tests(self.tmp, "echo prove")
            workspace.run_tests(self.tmp, workspace.Installazione("npm install --offline", self.tmp / "scorta"))
        self.assertTrue(all("rete" not in opzioni for opzioni in chiamate))
        self.assertEqual(chiamate[1]["scorta"], self.tmp / "scorta")


@unittest.skipUnless(SUL_MAC, PERCHE_SALTO)
class RecintoVeroSulMacTest(unittest.TestCase):
    """Il criterio di accettazione di K03, provato davvero dentro il recinto."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.lavoro = self.tmp / "lavoro"
        self.lavoro.mkdir()

    def gira(self, comando, **opzioni):
        argv = recinto.comando(comando, self.lavoro, **opzioni)
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(self.tmp / "casa-finta"),
               "TMPDIR": tempfile.gettempdir()}
        return subprocess.run(argv, cwd=self.lavoro, capture_output=True, text=True, timeout=60, env=env)

    def test_leggere_la_chiave_ssh_fallisce_con_permesso_negato(self):
        utente = self.tmp / "utente"
        (utente / ".ssh").mkdir(parents=True)
        (utente / ".ssh" / "id_rsa").write_text("CHIAVE-SEGRETA")
        argv = ["/usr/bin/sandbox-exec", "-p",
                recinto._profilo_mac(self.lavoro, casa_utente=utente), "/bin/cat", str(utente / ".ssh" / "id_rsa")]
        esito = subprocess.run(argv, capture_output=True, text=True, timeout=60)
        self.assertNotEqual(esito.returncode, 0)
        self.assertNotIn("CHIAVE-SEGRETA", esito.stdout)
        self.assertIn("Operation not permitted", esito.stderr)

    def test_la_vera_cartella_ssh_non_si_legge(self):
        esito = self.gira(f"cat {Path.home() / '.ssh' / 'id_rsa'}")
        self.assertNotEqual(esito.returncode, 0)
        self.assertEqual(esito.stdout, "")

    def test_internet_non_si_raggiunge(self):
        esito = self.gira("curl -sS --max-time 10 https://example.com")
        self.assertNotEqual(esito.returncode, 0)

    def test_scrivere_nel_lavoro_riesce(self):
        esito = self.gira("echo fatto > prova.txt && cat prova.txt")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertEqual((self.lavoro / "prova.txt").read_text().strip(), "fatto")

    def test_scrivere_fuori_dal_lavoro_fallisce(self):
        fuori = Path.home() / f"recinto-prova-{os.getpid()}.txt"
        self.addCleanup(lambda: fuori.unlink(missing_ok=True))
        esito = self.gira(f"echo no > {fuori}")
        self.assertNotEqual(esito.returncode, 0)
        self.assertFalse(fuori.exists())

    def test_la_temporanea_si_usa(self):
        esito = self.gira([sys.executable, "-c", "import tempfile; tempfile.NamedTemporaryFile().write(b'x')"])
        self.assertEqual(esito.returncode, 0, esito.stderr)

    def test_un_file_env_non_si_legge_neanche_nel_lavoro(self):
        (self.lavoro / ".env").write_text("CHIAVE=segreta")
        esito = self.gira("cat .env")
        self.assertNotEqual(esito.returncode, 0)
        self.assertNotIn("segreta", esito.stdout)

    def test_open_non_fa_partire_il_terminale_fuori(self):
        segno = self.tmp / "segno-open"
        script = self.lavoro / "scappa.command"
        script.write_text(f"#!/bin/sh\ntouch {segno}\n")
        script.chmod(0o755)
        esito = self.gira(["/usr/bin/open", str(script)])
        time.sleep(5)
        self.assertNotEqual(esito.returncode, 0)
        self.assertFalse(segno.exists())

    def test_una_copia_di_open_non_fa_partire_il_terminale(self):
        segno = self.tmp / "segno-open-copia"
        script = self.lavoro / "scappa2.command"
        script.write_text(f"#!/bin/sh\ntouch {segno}\n")
        script.chmod(0o755)
        esito = self.gira(f"cp /usr/bin/open ./apri && ./apri {script}")
        time.sleep(5)
        self.assertNotEqual(esito.returncode, 0)
        self.assertFalse(segno.exists())

    def test_una_copia_di_launchctl_non_lancia_lavori_fuori(self):
        segno = self.tmp / "segno-launchctl-copia"
        nome = f"recinto-prova-copia-{os.getpid()}"
        self.addCleanup(subprocess.run, ["/bin/launchctl", "remove", nome], capture_output=True)
        self.gira(f"cp /bin/launchctl ./lancia && ./lancia submit -l {nome} -- /usr/bin/touch {segno}")
        time.sleep(3)
        self.assertFalse(segno.exists())

    def test_launchctl_non_lancia_lavori_fuori(self):
        segno = self.tmp / "segno-launchctl"
        nome = f"recinto-prova-{os.getpid()}"
        self.addCleanup(subprocess.run, ["/bin/launchctl", "remove", nome], capture_output=True)
        esito = self.gira(["/bin/launchctl", "submit", "-l", nome, "--", "/usr/bin/touch", str(segno)])
        time.sleep(3)
        self.assertNotEqual(esito.returncode, 0)
        self.assertFalse(segno.exists())

    def test_il_portachiavi_non_risponde(self):
        # Solo il codice di uscita: la chiave non va mai stampata (niente -w). Confronto con la stessa
        # domanda fatta fuori dal recinto: se lì la voce non c'è, la prova non dimostrerebbe niente.
        domanda = ["find-generic-password", "-s", "gh:github.com"]
        fuori = subprocess.run(["/usr/bin/security", *domanda], capture_output=True, text=True, timeout=30)
        if fuori.returncode != 0:
            self.skipTest("nel portachiavi non c'è la voce gh:github.com: niente da confrontare")
        esito = self.gira(["/usr/bin/security", *domanda])
        self.assertNotEqual(esito.returncode, 0)
        copia = self.gira("cp /usr/bin/security ./sicurezza && ./sicurezza " + " ".join(domanda))
        self.assertNotEqual(copia.returncode, 0)
        self.assertNotIn("keychain:", copia.stdout)

    def test_gli_appunti_non_si_leggono(self):
        prima = subprocess.run(["/usr/bin/pbpaste"], capture_output=True, timeout=30).stdout
        self.addCleanup(subprocess.run, ["/usr/bin/pbcopy"], input=prima, timeout=30)
        segreto = f"recinto-prova-appunti-{os.getpid()}"
        subprocess.run(["/usr/bin/pbcopy"], input=segreto.encode(), check=True, timeout=30)
        esito = self.gira(["/usr/bin/pbpaste"])
        copia = self.gira("cp /usr/bin/pbpaste ./incolla && ./incolla")
        self.assertNotIn(segreto, esito.stdout)
        self.assertNotIn(segreto, copia.stdout)

    def test_il_profilo_con_la_scorta_e_valido(self):
        # La scorta vera sta in runs/<sessione>: qui una cartella fuori dalla temporanea, che il recinto
        # lascerebbe scrivere comunque.
        scorta = Path(tempfile.mkdtemp(dir="/tmp", prefix="scorta-prova-")).resolve()
        self.addCleanup(shutil.rmtree, scorta, ignore_errors=True)
        if Path(tempfile.gettempdir()).resolve() in (scorta, *scorta.parents):
            self.skipTest("la temporanea è /tmp: lì il recinto lascia scrivere")
        (scorta / "pacco.txt").write_text("dalla scorta")
        esito = self.gira(f"cat {scorta / 'pacco.txt'} && touch {scorta / 'scritto'}", scorta=scorta)
        self.assertIn("dalla scorta", esito.stdout)
        self.assertNotEqual(esito.returncode, 0)  # leggere sì, scrivere no
        self.assertFalse((scorta / "scritto").exists())


class UsciteDelRecintoTest(unittest.TestCase):
    """Valgono su ogni sistema: quello che è del Mac è finto."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_sandbox_exec_c_e_solo_se_il_programma_esiste(self):
        finto = self.tmp / "sandbox-exec"
        with mock.patch.object(recinto, "PROGRAMMA_MAC", str(finto)):
            self.assertFalse(recinto._ha_sandbox_exec())
            finto.write_text("")
            self.assertTrue(recinto._ha_sandbox_exec())

    def test_una_scorta_che_apre_la_casa_e_rifiutata(self):
        casa = self.tmp / "casa"
        lavoro = casa / "runs" / "s1" / "lavoro"
        lavoro.mkdir(parents=True)
        with mock.patch.object(recinto, "casa_della_casa", return_value=casa):
            with self.assertRaises(recinto.LavoroNonAmmesso) as errore:
                recinto.comando("true", lavoro, "darwin", scorta=casa)
        self.assertIn("recinto rifiutato", str(errore.exception))

    def test_utente_che_non_e_nell_elenco_resta_la_cartella_di_home(self):
        with mock.patch.object(recinto.pwd, "getpwuid", side_effect=KeyError(12345)), \
                mock.patch.object(recinto.Path, "home", return_value=self.tmp):
            self.assertEqual(recinto._case_utente(), [self.tmp])


if __name__ == "__main__":
    unittest.main()
