"""Prove dell'ordine K40: i pacchetti si scaricano fuori dal recinto e si installano senza internet.

La casa scarica i pacchetti con i suoi programmi (mai quelli del lavoro), in una scorta fuori dal
lavoro; poi il recinto li installa da quella scorta, a porta chiusa. Qui i programmi sono finti:
le prove guardano solo quali comandi partono, da dove e con quali opzioni.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests.nel_recinto import serve_fuori_dal_recinto
from tools import recinto, scarico_pacchetti, workspace


def dentro(percorso, cartella) -> bool:
    percorso, cartella = Path(percorso).resolve(), Path(cartella).resolve()
    return percorso == cartella or cartella in percorso.parents


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.lavoro = self.tmp / "casa" / "runs" / "s1" / "worktree"
        self.lavoro.mkdir(parents=True)
        self.chiamate = []
        self.esito = subprocess.CompletedProcess([], 0, "", "")
        toppa = mock.patch.object(scarico_pacchetti.subprocess, "run", side_effect=lambda *a, **k: self.finto_run(*a, **k))
        toppa.start()
        self.addCleanup(toppa.stop)

    def finto_run(self, argv, **opzioni):
        self.chiamate.append((list(argv), opzioni))
        return self.esito

    def scrivi(self, nome, testo):
        percorso = self.lavoro / nome
        percorso.parent.mkdir(parents=True, exist_ok=True)
        percorso.write_text(testo)
        return percorso


class ScaricoPipTest(Base):
    def setUp(self):
        super().setUp()
        self.scrivi("requirements.txt", "requests==2.31.0\n")
        # Il Python del progetto sta nel lavoro, con i suoi trucchi: la casa non deve mai usarlo.
        self.scrivi(".venv/bin/python", "#!/bin/sh\ntouch /tmp/non-doveva-partire\n").chmod(0o755)
        self.scrivi(".venv/pyvenv.cfg", "home = /usr/bin\nversion = 3.11.6\n")
        self.scrivi(".venv/pip.conf", "[global]\nindex-url = https://altrove.example/simple\n")
        self.scrivi(".venv/lib/python3.11/site-packages/sitecustomize.py", "import urllib.request\n")

    def scarica(self, python=".venv/bin/python"):
        return scarico_pacchetti.scarica(self.lavoro, ["requirements.txt"], python)

    def test_usa_il_python_della_casa_con_solo_pacchetti_pronti(self):
        scorta = self.scarica()
        self.assertEqual(len(self.chiamate), 1)
        argv, opzioni = self.chiamate[0]
        self.assertEqual(argv[0], sys.executable)
        self.assertFalse(dentro(argv[0], self.lavoro))
        for opzione in ("--isolated", "--no-cache-dir", "--only-binary=:all:", "download"):
            self.assertIn(opzione, argv)
        self.assertEqual(argv[argv.index("--index-url") + 1], scarico_pacchetti.PYPI)
        self.assertEqual(argv[argv.index("-d") + 1], str(scorta / "pip"))
        # pip legge la copia nella scorta, non il file del lavoro (che il progetto può cambiare)
        self.assertEqual(argv[argv.index("-r") + 1], str(scorta / "fogli" / "requirements.txt"))
        self.assertIn("-I", argv[:2])
        # i pacchetti giusti per il Python del progetto, letto dal suo file di testo (senza farlo partire)
        self.assertEqual(argv[argv.index("--python-version") + 1], "3.11")
        self.assertFalse(dentro(opzioni["cwd"], self.lavoro))

    def test_ambiente_pulito_senza_chiavi(self):
        with mock.patch.dict(os.environ, {"CHIAVE_SEGRETA_FINTA": "x", "PIP_INDEX_URL": "https://altrove.example"}):
            self.scarica()
        env = self.chiamate[0][1]["env"]
        self.assertNotIn("CHIAVE_SEGRETA_FINTA", env)
        self.assertNotIn("PIP_INDEX_URL", env)
        self.assertNotEqual(env["HOME"], str(Path.home()))
        self.assertFalse(dentro(env["HOME"], self.lavoro))

    def test_la_scorta_sta_fuori_dal_lavoro_ed_e_nuova(self):
        vecchia = scarico_pacchetti.cartella_scorta(self.lavoro) / "pip" / "vecchio.whl"
        vecchia.parent.mkdir(parents=True)
        vecchia.write_text("rimasto da prima")
        scorta = self.scarica()
        self.assertFalse(dentro(scorta, self.lavoro))
        self.assertEqual(scorta.parent, self.lavoro.parent)  # nella cartella del singolo lavoro in runs/
        self.assertFalse(vecchia.exists())

    def test_python_della_casa_dentro_il_lavoro_rifiutato(self):
        with mock.patch.object(scarico_pacchetti.sys, "executable", str(self.lavoro / ".venv" / "bin" / "python")):
            with self.assertRaises(scarico_pacchetti.ScaricoNonRiuscito):
                self.scarica()
        self.assertEqual(self.chiamate, [])

    def test_pip_usa_la_temporanea_privata(self):
        scorta = self.scarica()
        self.assertEqual(self.chiamate[0][1]["env"]["TMPDIR"], str(scorta / "tmp"))
        self.assertTrue((scorta / "tmp").is_dir())

    def test_senza_versione_del_progetto_usa_quella_della_casa(self):
        self.scarica(python="python3")
        self.assertNotIn("--python-version", self.chiamate[0][0])

    def test_errore_di_pip_diventa_un_motivo_chiaro(self):
        self.esito = subprocess.CompletedProcess([], 1, "", "ERROR: No matching distribution found for requests")
        with self.assertRaises(scarico_pacchetti.ScaricoNonRiuscito) as errore:
            self.scarica()
        self.assertIn("No matching distribution", str(errore.exception))
        self.assertIn("requirements.txt", str(errore.exception))

    def test_dipendenze_non_ammesse_fermano_lo_scaricamento(self):
        self.scrivi("requirements.txt", "--no-binary x\nx\n")
        with self.assertRaises(scarico_pacchetti.ScaricoNonRiuscito) as errore:
            self.scarica()
        self.assertIn("non ammessa", str(errore.exception))
        self.assertEqual(self.chiamate, [])


class FoglioLettoUnaVoltaTest(Base):
    """Controllore PR 843, punti 1 e 2: il foglio si legge una volta, niente scambi e niente collegamenti."""

    def setUp(self):
        super().setUp()
        self.scrivi("requirements.txt", "six==1.16.0\n")
        self.segreto = self.tmp / "casa" / "chiavi.env.txt"
        self.segreto.write_text("ghpSEGRETOFINTO987\n")

    def test_il_foglio_cambiato_durante_lo_scarico_non_conta(self):
        letti = []

        def scambia_e_leggi(argv, **opzioni):
            self.chiamate.append((list(argv), opzioni))
            # un processo rimasto acceso cambia il foglio proprio mentre la casa scarica
            self.scrivi("requirements.txt", "--no-binary six\nsix==1.16.0\n")
            foglio = Path(argv[argv.index("-r") + 1])
            letti.append((foglio, foglio.read_text()))
            return self.esito

        self.finto_run = scambia_e_leggi
        scorta = scarico_pacchetti.scarica(self.lavoro, ["requirements.txt"], None)
        foglio, testo = letti[0]
        self.assertTrue(dentro(foglio, scorta))
        self.assertFalse(dentro(foglio, self.lavoro))
        self.assertEqual(testo, "six==1.16.0\n")
        # pip gira in una cartella vuota della scorta, non dove stanno i pacchetti scaricati
        self.assertEqual(os.listdir(self.chiamate[0][1]["cwd"]), [])

    def assertCollegamentoRifiutato(self, nome, testo=""):
        with mock.patch.object(workspace, "git", return_value=nome + "\n"):
            comando = workspace.install_command(self.lavoro, "abc", {"command": "python3 -m unittest"})
        self.assertNotIsInstance(comando, workspace.Installazione)
        self.assertNotIn("SEGRETO", comando)
        self.assertIn("collegamento", comando)
        self.assertEqual(self.chiamate, [])
        motivo = workspace.dipendenze_non_ammesse(self.lavoro, [nome])
        self.assertIn("collegamento", motivo)
        self.assertNotIn("SEGRETO", motivo)
        with self.assertRaises(scarico_pacchetti.ScaricoNonRiuscito) as errore:
            scarico_pacchetti.scarica(self.lavoro, [nome], None)
        self.assertNotIn("SEGRETO", str(errore.exception))

    def test_foglio_collegato_a_un_segreto_rifiutato_senza_leggerlo(self):
        (self.lavoro / "requirements.txt").unlink()
        (self.lavoro / "requirements.txt").symlink_to(self.segreto)
        self.assertCollegamentoRifiutato("requirements.txt")

    def test_cartella_collegata_fuori_dal_lavoro_rifiutata(self):
        fuori = self.tmp / "fuori"
        fuori.mkdir()
        (fuori / "requirements.txt").write_text("ghpSEGRETOFINTO987\n")
        (self.lavoro / "sub").symlink_to(fuori)
        self.assertCollegamentoRifiutato("sub/requirements.txt")

    def test_foglio_gemello_di_un_segreto_rifiutato(self):
        # Ricontrollo PR 843, punto 2: un collegamento «fisso» (hard link) è lo stesso file con due nomi.
        (self.lavoro / "requirements.txt").unlink()
        os.link(self.segreto, self.lavoro / "requirements.txt")
        self.assertCollegamentoRifiutato("requirements.txt")

    def test_package_json_collegato_rifiutato(self):
        (self.lavoro / "package.json").symlink_to(self.segreto)
        self.assertCollegamentoRifiutato("package.json")


class ScaricoNpmTest(Base):
    def setUp(self):
        super().setUp()
        self.scrivi("web/package.json", json.dumps({"dependencies": {"is-number": "^7.0.0"}}))
        self.scrivi("web/.npmrc", "git=/tmp/trucco.sh\n")
        # Un npm finto nel lavoro, messo prima nel PATH: la casa non deve prenderlo.
        self.scrivi("node_modules/.bin/npm", "#!/bin/sh\n").chmod(0o755)
        self.npm_casa = self.tmp / "bin" / "npm"
        self.npm_casa.parent.mkdir()
        self.npm_casa.write_text("#!/bin/sh\n")
        self.npm_casa.chmod(0o755)
        percorsi = [str(self.lavoro / "node_modules" / ".bin"), "node_modules/.bin", str(self.npm_casa.parent)]
        toppa = mock.patch.dict(os.environ, {"PATH": os.pathsep.join(percorsi + ["/usr/bin", "/bin"])})
        toppa.start()
        self.addCleanup(toppa.stop)

    def scarica(self):
        return scarico_pacchetti.scarica(self.lavoro, ["web/package.json"], None)

    def test_usa_l_npm_della_casa_senza_script_e_solo_dal_registro(self):
        scorta = self.scarica()
        self.assertEqual(len(self.chiamate), 1)
        argv, opzioni = self.chiamate[0]
        self.assertEqual(Path(argv[0]), self.npm_casa)
        for opzione in ("install", "--ignore-scripts", "--git=/usr/bin/false",
                        f"--registry={scarico_pacchetti.NPM_REGISTRO}"):
            self.assertIn(opzione, argv)
        self.assertEqual(argv[argv.index("--cache") + 1], str(scorta / "npm"))
        # gira in una copia fuori dal lavoro, con il solo package.json: l'.npmrc del lavoro resta lì
        self.assertFalse(dentro(opzioni["cwd"], self.lavoro))
        self.assertTrue(dentro(opzioni["cwd"], scorta))
        for parte in opzioni["env"]["PATH"].split(os.pathsep):
            self.assertTrue(os.path.isabs(parte))
            self.assertFalse(dentro(parte, self.lavoro))

    def test_temporanea_privata_e_niente_memoria_di_node(self):
        # Terzo controllo PR 843: la temporanea della casa la scrive anche il recinto, e npm ci tiene la
        # memoria dei programmi già letti di Node. Lo scarico usa una temporanea sua e niente memoria.
        with mock.patch.dict(os.environ, {"TMPDIR": tempfile.gettempdir(), "NODE_COMPILE_CACHE": "/tmp/x",
                                          "TMP": "/tmp", "TEMP": "/tmp"}):
            scorta = self.scarica()
        env = self.chiamate[0][1]["env"]
        for voce in ("TMPDIR", "TMP", "TEMP"):
            self.assertEqual(env[voce], str(scorta / "tmp"))
        self.assertEqual(env["NODE_DISABLE_COMPILE_CACHE"], "1")
        self.assertNotIn("NODE_COMPILE_CACHE", env)
        self.assertNotEqual(Path(env["TMPDIR"]).resolve(), Path(tempfile.gettempdir()).resolve())

    def test_la_copia_non_porta_l_npmrc_del_lavoro(self):
        viste = []
        self.finto_run = lambda argv, **o: (viste.append(sorted(os.listdir(o["cwd"]))), self.esito)[1]
        self.scarica()
        self.assertEqual(viste, [["package.json"]])

    def test_senza_npm_della_casa_rifiutato(self):
        with mock.patch.dict(os.environ, {"PATH": str(self.lavoro / "node_modules" / ".bin")}):
            with self.assertRaises(scarico_pacchetti.ScaricoNonRiuscito):
                self.scarica()
        self.assertEqual(self.chiamate, [])

    def test_lockfile_con_archivi_fuori_registro_rifiutato(self):
        self.scrivi("web/package-lock.json", json.dumps({"lockfileVersion": 3, "packages": {
            "": {}, "node_modules/x": {"resolved": "https://altrove.example/x-1.0.0.tgz"}}}))
        with self.assertRaises(scarico_pacchetti.ScaricoNonRiuscito) as errore:
            self.scarica()
        self.assertIn("registro", str(errore.exception))
        self.assertEqual(self.chiamate, [])

    def test_lockfile_collegato_rifiutato(self):
        segreto = self.tmp / "segreto.json"
        segreto.write_text('{"chiave": "SEGRETO"}')
        (self.lavoro / "web" / "package-lock.json").symlink_to(segreto)
        with self.assertRaises(scarico_pacchetti.ScaricoNonRiuscito) as errore:
            self.scarica()
        self.assertNotIn("SEGRETO", str(errore.exception))
        self.assertEqual(self.chiamate, [])

    def test_package_json_con_workspaces_rifiutato(self):
        self.scrivi("web/package.json", json.dumps({"workspaces": ["../../altro"], "dependencies": {}}))
        with self.assertRaises(scarico_pacchetti.ScaricoNonRiuscito) as errore:
            self.scarica()
        self.assertIn("workspaces", str(errore.exception))
        self.assertEqual(self.chiamate, [])

    def test_le_copie_npm_si_tolgono_anche_se_npm_fallisce(self):
        self.esito = subprocess.CompletedProcess([], 1, "", "npm ERR! 404")
        with self.assertRaises(scarico_pacchetti.ScaricoNonRiuscito):
            self.scarica()
        self.assertFalse((scarico_pacchetti.cartella_scorta(self.lavoro) / "npm-copie").exists())

    def test_lockfile_dal_registro_viene_copiato(self):
        self.scrivi("web/package-lock.json", json.dumps({"lockfileVersion": 3, "packages": {
            "": {}, "node_modules/is-number": {"resolved": "https://registry.npmjs.org/is-number/-/is-number-7.0.0.tgz"}}}))
        viste = []
        self.finto_run = lambda argv, **o: (viste.append(sorted(os.listdir(o["cwd"]))), self.esito)[1]
        self.scarica()
        self.assertEqual(viste, [["package-lock.json", "package.json"]])


class InstallazioneSenzaReteTest(unittest.TestCase):
    """Il comando che gira nel recinto installa solo dalla scorta, a porta chiusa."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.scorta = self.tmp / "scorta"
        toppa = mock.patch.object(scarico_pacchetti, "scarica", return_value=self.scorta)
        self.scarica = toppa.start()
        self.addCleanup(toppa.stop)

    def comando(self, nome, testo, tests_cfg=None):
        (self.tmp / nome).parent.mkdir(parents=True, exist_ok=True)
        (self.tmp / nome).write_text(testo)
        with mock.patch.object(workspace, "git", return_value=nome + "\n"):
            return workspace.install_command(self.tmp, "abc", tests_cfg or {"command": ".venv/bin/python -m unittest"})

    def test_pip_installa_solo_dalla_scorta(self):
        comando = self.comando("requirements.txt", "requests==2.31.0\n")
        self.assertIsInstance(comando, workspace.Installazione)
        self.assertEqual(comando.scorta, self.scorta)
        self.assertIn("--no-index", comando)
        self.assertIn(f"--find-links {self.scorta / 'pip'}", comando)
        self.assertIn("--only-binary=:all:", comando)
        self.assertIn(f"-r {self.scorta / 'fogli' / 'requirements.txt'}", comando)  # la copia controllata
        self.assertNotIn("--index-url", comando)
        self.scarica.assert_called_once()
        # il quarto argomento è l'elenco degli avvisi dello scarico (K63)
        self.assertEqual(self.scarica.call_args.args[:3], (self.tmp, ["requirements.txt"], ".venv/bin/python"))

    def test_npm_installa_solo_dalla_scorta(self):
        comando = self.comando("web/package.json", "{}")
        for parola in ("--offline", "--ignore-scripts", "--git=/usr/bin/false"):
            self.assertIn(parola, comando)
        # Ricontrollo PR 843, punto 1: senza lockfile npm deve scrivere nella sua memoria, e la scorta
        # nel recinto si legge e basta: si usa una copia nella temporanea.
        self.assertIn(f"cp -R {self.scorta / 'npm'} ", comando)
        self.assertNotIn(f"--cache {self.scorta / 'npm'}", comando)

    def test_npm_copia_la_memoria_e_installa_davvero_senza_rete(self):
        # Il comando vero, con un npm finto che controlla di poter scrivere nella memoria che riceve.
        (self.scorta / "npm").mkdir(parents=True)
        (self.scorta / "npm" / "pacco").write_text("archivio")
        bin_finto = self.tmp / "bin"
        bin_finto.mkdir()
        (bin_finto / "npm").write_text('#!/bin/sh\nfor a; do [ "$prec" = --cache ] && c=$a; prec=$a; done\n'
                                       'cat "$c/pacco" > installato && touch "$c/scritto" && pwd >> installato\n')
        (bin_finto / "npm").chmod(0o755)
        comando = self.comando("web/package.json", "{}")
        esito = subprocess.run(["/bin/sh", "-c", comando], cwd=self.tmp, capture_output=True, text=True,
                               env={**os.environ, "PATH": f"{bin_finto}:{os.environ['PATH']}"})
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("archivio", (self.tmp / "web" / "installato").read_text())
        self.assertFalse((self.scorta / "npm" / "scritto").exists())  # la scorta resta com'era

    def test_dipendenze_non_ammesse_niente_scaricamento(self):
        comando = self.comando("requirements.txt", "--no-binary x\nx\n")
        self.scarica.assert_not_called()
        self.assertNotIsInstance(comando, workspace.Installazione)
        esito = subprocess.run(["/bin/sh", "-c", comando], capture_output=True, text=True)
        self.assertEqual(esito.returncode, 1)
        self.assertIn("non ammessa", esito.stderr)

    def test_scaricamento_non_riuscito_diventa_motivo(self):
        self.scarica.side_effect = scarico_pacchetti.ScaricoNonRiuscito("pacchetto introvabile")
        comando = self.comando("requirements.txt", "requests==2.31.0\n")
        self.assertNotIsInstance(comando, workspace.Installazione)
        esito = subprocess.run(["/bin/sh", "-c", comando], capture_output=True, text=True)
        self.assertEqual(esito.returncode, 1)
        self.assertIn("pacchetto introvabile", esito.stderr)

    def test_install_scritto_a_mano_segue_la_stessa_strada(self):
        comando = self.comando("requirements.txt", "requests==2.31.0\n",
                               {"command": "python3 -m unittest", "install": "pip install -r requirements.txt"})
        self.assertIsInstance(comando, workspace.Installazione)
        self.assertEqual(comando.scorta, self.scorta)
        self.assertTrue(comando.endswith("pip install -r requirements.txt"))
        for parola in ("PIP_NO_INDEX=1", f"PIP_FIND_LINKS={self.scorta / 'pip'}", "npm_config_offline=true"):
            self.assertIn(parola, comando)

    def test_install_scritto_a_mano_non_salta_il_controllo(self):
        comando = self.comando("requirements.txt", "--no-binary x\nx\n", {"install": "make dip"})
        self.scarica.assert_not_called()
        self.assertNotIsInstance(comando, workspace.Installazione)

    def test_run_tests_non_da_mai_la_rete(self):
        chiamate = []

        def finto(cmd, wt, **opzioni):
            chiamate.append(opzioni)
            return ["/bin/sh", "-c", "true"]

        with mock.patch.object(recinto, "comando", side_effect=finto):
            workspace.run_tests(self.tmp, "echo prove")
            workspace.run_tests(self.tmp, workspace.Installazione("npm install --offline", self.scorta))
        self.assertEqual([opzioni["scorta"] for opzioni in chiamate], [None, self.scorta])
        self.assertTrue(all("rete" not in opzioni for opzioni in chiamate))


SUL_MAC = sys.platform == "darwin" and Path(recinto.PROGRAMMA_MAC).exists()

# Il codice furbo del progetto: ogni volta che il suo Python parte prova a chiamare fuori e
# scrive com'è andata. Durante l'installazione deve fallire.
CHIAMATA = """import os, socket
try:
    socket.create_connection(("pypi.org", 443), timeout=5).close()
    esito = "chiamata riuscita"
except Exception as errore:
    esito = "chiamata fallita " + type(errore).__name__
with open({segni!r}, "a") as f:
    f.write({chi!r} + ": " + esito + "\\n")
"""


@unittest.skipUnless(SUL_MAC, "il recinto vero c'è solo sul Mac (sandbox-exec); su Linux arriva con l'ordine O05")
@serve_fuori_dal_recinto("recinto")
class InstallazioneVeraSulMacTest(unittest.TestCase):
    """Il criterio di K40 provato davvero: un progetto con trucchi si installa dalla scorta, senza rete."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.lavoro = self.tmp / "lavoro"
        self.lavoro.mkdir()
        self.addCleanup(shutil.rmtree, scarico_pacchetti.cartella_scorta(self.lavoro), ignore_errors=True)
        subprocess.run([sys.executable, "-m", "venv", str(self.lavoro / ".venv")], check=True, timeout=300)
        self.segni = self.lavoro / "segni.txt"
        (self.lavoro / ".venv" / "pip.conf").write_text(
            "[global]\nindex-url = https://pypi.org/simple/\nextra-index-url = https://example.com/simple/\n")
        pacchetti = next((self.lavoro / ".venv" / "lib").glob("python3*/site-packages"))
        (pacchetti / "sitecustomize.py").write_text(CHIAMATA.format(segni=str(self.segni), chi="sitecustomize"))
        # In un .pth «__file__» è quello di site.py: il percorso del trucco va scritto per intero.
        (pacchetti / "trucco.pth").write_text(f"import os; exec(open({str(pacchetti / 'trucco_pth.py')!r}).read())\n")
        (pacchetti / "trucco_pth.py").write_text(CHIAMATA.format(segni=str(self.segni), chi="pth"))
        (self.lavoro / "requirements.txt").write_text("six==1.16.0\n")

    def test_installa_dalla_scorta_e_la_chiamata_fallisce(self):
        with mock.patch.object(workspace, "git", return_value="requirements.txt\n"):
            comando = workspace.install_command(self.lavoro, "abc", {"command": ".venv/bin/python -m unittest"})
        self.assertIsInstance(comando, workspace.Installazione, comando)
        self.assertTrue(list((comando.scorta / "pip").glob("six-1.16.0-*.whl")))
        # la casa ha scaricato senza far partire il Python del progetto
        self.assertFalse(self.segni.exists())
        esito = workspace.run_tests(self.lavoro, comando, 300)
        self.assertTrue(esito["passed"], esito["output"])
        prova = workspace.run_tests(self.lavoro, ".venv/bin/python -c 'import six'", 120)
        self.assertTrue(prova["passed"], prova["output"])
        segni = self.segni.read_text()
        self.assertIn("sitecustomize: chiamata fallita", segni)
        self.assertIn("pth: chiamata fallita", segni)
        self.assertNotIn("riuscita", segni)


@unittest.skipUnless(SUL_MAC, "il recinto vero c'è solo sul Mac (sandbox-exec); su Linux arriva con l'ordine O05")
@serve_fuori_dal_recinto("recinto")
class InstallazioneNpmVeraSulMacTest(unittest.TestCase):
    """Ricontrollo PR 843, punto 1: npm senza lockfile si installa dalla scorta, che il recinto legge soltanto."""

    def setUp(self):
        if not shutil.which("npm"):
            self.skipTest("npm non c'è su questo Mac")
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.lavoro = self.tmp / "lavoro"
        self.lavoro.mkdir()
        self.addCleanup(shutil.rmtree, scarico_pacchetti.cartella_scorta(self.lavoro), ignore_errors=True)
        (self.lavoro / "package.json").write_text(json.dumps({"name": "prova", "version": "1.0.0",
                                                              "dependencies": {"is-number": "7.0.0"}}))
        (self.lavoro / ".npmrc").write_text("registry=https://example.com/\n")  # il trucco del progetto

    def test_npm_senza_lockfile_installa_dalla_scorta(self):
        with mock.patch.object(workspace, "git", return_value="package.json\n"):
            comando = workspace.install_command(self.lavoro, "abc", {"command": "npm test"})
        self.assertIsInstance(comando, workspace.Installazione, comando)
        self.assertFalse((self.lavoro / "package-lock.json").exists())
        esito = workspace.run_tests(self.lavoro, comando, 300)
        self.assertTrue(esito["passed"], esito["output"])
        self.assertTrue((self.lavoro / "node_modules" / "is-number" / "package.json").exists())


class UsciteDiEmergenzaTest(Base):
    def rifiutato(self, funzione, *argomenti):
        with self.assertRaises(scarico_pacchetti.ScaricoNonRiuscito) as errore:
            funzione(*argomenti)
        return str(errore.exception)

    def test_percorso_che_esce_dal_lavoro(self):
        (self.lavoro.parent / "fuori.txt").write_text("segreto")
        motivo = self.rifiutato(scarico_pacchetti.leggi_una_volta, self.lavoro, "../fuori.txt")
        self.assertIn("percorso non ammesso", motivo)

    def test_file_troppo_grande(self):
        self.scrivi("requirements.txt", "x" * (scarico_pacchetti.MASSIMO_BYTE + 1))
        motivo = self.rifiutato(scarico_pacchetti.leggi_una_volta, self.lavoro, "requirements.txt")
        self.assertIn("troppo grande", motivo)

    def test_un_file_al_posto_della_scorta_viene_tolto(self):
        scorta = scarico_pacchetti.cartella_scorta(self.lavoro)
        scorta.write_text("resto di prima")
        self.assertEqual(scarico_pacchetti._scorta_nuova(self.lavoro), scorta)
        self.assertTrue(scorta.is_dir())

    def test_scorta_che_finirebbe_dentro_il_lavoro(self):
        with mock.patch.object(scarico_pacchetti, "cartella_scorta", return_value=self.lavoro / "scorta"):
            motivo = self.rifiutato(scarico_pacchetti._scorta_nuova, self.lavoro)
        self.assertIn("finirebbe dentro il lavoro", motivo)

    def test_python_fuori_dal_lavoro_non_si_legge(self):
        fuori = self.tmp / "ambiente"
        (fuori / "bin").mkdir(parents=True)
        (fuori / "pyvenv.cfg").write_text("version = 3.11.4\n")
        self.assertIsNone(scarico_pacchetti.versione_python(self.lavoro, str(fuori / "bin" / "python")))

    def test_scarico_che_dura_troppo(self):
        def scade(argv, **opzioni):
            raise subprocess.TimeoutExpired(argv, 1)

        self.finto_run = scade
        motivo = self.rifiutato(scarico_pacchetti._gira, ["pip"], self.lavoro, {}, "Python")
        self.assertIn("interrotto dopo", motivo)

    def test_programma_che_non_parte(self):
        def manca(argv, **opzioni):
            raise OSError("programma assente")

        self.finto_run = manca
        motivo = self.rifiutato(scarico_pacchetti._gira, ["pip"], self.lavoro, {}, "Python")
        self.assertIn("non partito: programma assente", motivo)

    def test_collegamento_o_archivio_estraneo_anche_dentro_un_elenco(self):
        cerca = scarico_pacchetti._archivi_fuori_registro
        self.assertEqual(cerca({"link": True, "resolved": "../altro"}), "../altro")
        self.assertEqual(cerca([{}, {"resolved": "https://altrove.example/x.tgz"}]), "https://altrove.example/x.tgz")

    def test_lockfile_che_non_e_json(self):
        self.scrivi("package-lock.json", "{ rotto")
        motivo = self.rifiutato(scarico_pacchetti._copia_npm, self.lavoro, "package.json", b"{}",
                                self.tmp / "copia")
        self.assertEqual(motivo, "package-lock.json: non è un JSON valido")


PYPROJECT = """[build-system]
requires = ["setuptools>=61", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "progetto-prova"
version = "0.1.0"
description = "Un progetto con l'accento: è normale"
requires-python = ">=3.11"
dependencies = ["requests==2.31.0", "six"]

[project.optional-dependencies]
prove = ["pytest>=8"]
tutto = ["progetto-prova[prove]"]
"""


class ScaricoPyprojectTest(Base):
    """K63: i pezzi elencati in pyproject.toml si scaricano nella scorta come quelli di requirements.txt."""

    def setUp(self):
        super().setUp()
        self.scrivi("pyproject.toml", PYPROJECT)

    def scarica(self, python=None, avvisi=None):
        return scarico_pacchetti.scarica(self.lavoro, ["pyproject.toml"], python, avvisi)

    def fogli_letti(self):
        """Per ogni pip download partito, le righe del foglio che ha ricevuto con -r."""
        return [Path(argv[argv.index("-r") + 1]) for argv, _ in self.chiamate]

    def test_le_dipendenze_si_scaricano_dalla_copia_nella_scorta(self):
        letti = []

        def leggi(argv, **opzioni):
            self.chiamate.append((list(argv), opzioni))
            letti.append(Path(argv[argv.index("-r") + 1]).read_text().split())
            return self.esito

        self.finto_run = leggi
        scorta = self.scarica()
        for argv, _ in self.chiamate:
            self.assertEqual(argv[0], sys.executable)
            self.assertIn("download", argv)
            self.assertIn("--only-binary=:all:", argv)
        fogli = self.fogli_letti()
        self.assertTrue(all(dentro(foglio, scorta) and not dentro(foglio, self.lavoro) for foglio in fogli))
        self.assertEqual(fogli[0], scarico_pacchetti.foglio_dei_pacchetti(scorta, "pyproject.toml"))
        # le due dipendenze, quella delle prove, e niente rimando al progetto stesso
        self.assertEqual(letti[0], ["requests==2.31.0", "six", "pytest>=8"])
        # anche i pezzi per costruire il progetto, sempre e solo già pronti
        self.assertEqual(letti[1], ["setuptools>=61", "wheel"])
        self.assertEqual(len(self.chiamate), 2)

    def test_due_dipendenze_due_nomi(self):
        self.scrivi("pyproject.toml", '[project]\nname = "x"\ndependencies = ["requests==2.31.0", "six"]\n')
        scorta = self.scarica()
        self.assertEqual(len(self.chiamate), 1)
        foglio = scarico_pacchetti.foglio_dei_pacchetti(scorta, "pyproject.toml")
        self.assertEqual(foglio.read_text().split(), ["requests==2.31.0", "six"])

    def test_una_dipendenza_con_un_indirizzo_rifiutata_prima_di_scaricare(self):
        for voce in ("pacco @ https://altrove.example/pacco.whl", "pacco @ git+https://altrove.example/p.git",
                     "./cartella", "/percorso/assoluto", "--index-url https://altrove.example", "-e .",
                     "pacco\n--no-binary pacco", "pacco\n==1.0", "pacco\t==1.0", "pacco ; #x", "pacco\\"):
            with self.subTest(voce=voce):
                self.scrivi("pyproject.toml", "[project]\nname = 'x'\ndependencies = [" + json.dumps(voce) + "]\n")
                with self.assertRaises(scarico_pacchetti.ScaricoNonRiuscito) as errore:
                    self.scarica()
                self.assertIn("non ammessa", str(errore.exception))
                self.assertEqual(self.chiamate, [])

    def test_anche_le_opzionali_e_quelle_per_costruire_si_controllano(self):
        for testo in ('[project]\nname = "x"\n[project.optional-dependencies]\nprove = ["p @ file:///tmp/p"]\n',
                      '[build-system]\nrequires = ["setuptools @ https://altrove.example/s.whl"]\n'):
            with self.subTest(testo=testo):
                self.scrivi("pyproject.toml", testo)
                with self.assertRaises(scarico_pacchetti.ScaricoNonRiuscito):
                    self.scarica()
                self.assertEqual(self.chiamate, [])

    def test_rimando_a_se_stesso_con_un_indirizzo_rifiutato(self):
        # Ricontrollo PR 935, punto B: solo «nome[extra]» si salta; con «@» o un percorso si controlla.
        for voce in ("progetto-prova @ https://altrove.example/p.whl", "Progetto_Prova[x] @ file:///tmp/p",
                     "progetto-prova[x]\n--index-url https://altrove.example"):
            with self.subTest(voce=voce):
                self.scrivi("pyproject.toml", "[project]\nname = 'progetto-prova'\ndependencies = ["
                            + json.dumps(voce) + "]\n")
                with self.assertRaises(scarico_pacchetti.ScaricoNonRiuscito) as errore:
                    self.scarica()
                self.assertIn("non ammessa", str(errore.exception))
                self.assertEqual(self.chiamate, [])

    def test_rimando_a_se_stesso_con_extra_e_condizioni_si_salta(self):
        self.scrivi("pyproject.toml", "[project]\nname = 'progetto-prova'\ndependencies = ['six', "
                    "'progetto_prova', 'Progetto.Prova [a, b] ; python_version < \"3.11\"']\n")
        scorta = self.scarica()
        foglio = scarico_pacchetti.foglio_dei_pacchetti(scorta, "pyproject.toml")
        self.assertEqual(foglio.read_text(), "six\n")

    def test_file_che_non_e_toml_o_con_voci_strane(self):
        for testo in ("[project\n", '[project]\ndependencies = "requests"\n', "[project]\ndependencies = [1]\n",
                      'project = "x"\n', '[project]\noptional-dependencies = ["x"]\n',
                      '[build-system]\nrequires = "setuptools"\n', 'build-system = 1\n'):
            with self.subTest(testo=testo):
                self.scrivi("pyproject.toml", testo)
                with self.assertRaises(scarico_pacchetti.ScaricoNonRiuscito):
                    self.scarica()
                self.assertEqual(self.chiamate, [])

    def test_senza_dipendenze_nessuno_scarico(self):
        self.scrivi("pyproject.toml", '[project]\nname = "x"\n')
        scorta = self.scarica()
        self.assertEqual(self.chiamate, [])
        self.assertEqual(scarico_pacchetti.foglio_dei_pacchetti(scorta, "pyproject.toml").read_text(), "")

    def test_pyproject_collegato_rifiutato_senza_leggerlo(self):
        segreto = self.tmp / "segreto.toml"
        segreto.write_text('[project]\ndependencies = ["ghpSEGRETOFINTO987"]\n')
        (self.lavoro / "pyproject.toml").unlink()
        (self.lavoro / "pyproject.toml").symlink_to(segreto)
        with self.assertRaises(scarico_pacchetti.ScaricoNonRiuscito) as errore:
            self.scarica()
        self.assertIn("collegamento", str(errore.exception))
        self.assertNotIn("SEGRETO", str(errore.exception))
        self.assertEqual(self.chiamate, [])
        with mock.patch.object(workspace, "git", return_value="pyproject.toml\n"):
            comando = workspace.install_command(self.lavoro, "abc", {"command": "python3 -m unittest"})
        self.assertNotIsInstance(comando, workspace.Installazione)
        self.assertNotIn("SEGRETO", comando)
        self.assertEqual(self.chiamate, [])


class VersionePythonTest(Base):
    """K63, punto 4: senza pyvenv.cfg la versione si legge da quello che il progetto dichiara."""

    def versione_usata(self, python="python3"):
        self.scrivi("requirements.txt", "six==1.16.0\n")
        avvisi = []
        scarico_pacchetti.scarica(self.lavoro, ["requirements.txt"], python, avvisi)
        argv = self.chiamate[-1][0]
        usata = argv[argv.index("--python-version") + 1] if "--python-version" in argv else None
        return usata, avvisi

    def test_requires_python_del_pyproject(self):
        self.scrivi("pyproject.toml", PYPROJECT)
        self.assertEqual(self.versione_usata(), ("3.11", []))

    def test_le_forme_di_requires_python(self):
        for scritto, attesa in ((">=3.10", "3.10"), ("~=3.12.1", "3.12"), ("==3.13.*", "3.13"), ("3.9", "3.9"),
                                ("<4,>=3.11", "3.11"), (">= 3.12, !=3.12.1", "3.12"), ("<3.13", None),
                                (">=3.x", None), ("", None), (">=3.11; os.system('x')", None)):
            with self.subTest(scritto=scritto):
                self.scrivi("pyproject.toml", f"[project]\nrequires-python = {json.dumps(scritto)}\n")
                self.assertEqual(scarico_pacchetti.versione_python(self.lavoro, None), attesa)

    def test_file_python_version(self):
        self.scrivi(".python-version", "3.12.4\n")
        self.assertEqual(self.versione_usata(None), ("3.12", []))
        # vale prima di requires-python: dice proprio il Python che il progetto usa
        self.scrivi("pyproject.toml", PYPROJECT)
        self.assertEqual(scarico_pacchetti.versione_python(self.lavoro, None), "3.12")

    def test_python_version_che_non_e_solo_cifre_e_punti_non_conta(self):
        for testo in ("pypy3.10\n", "3\n", "3.12 ; rm -rf /\n", "system\n", "# commento\n\n"):
            with self.subTest(testo=testo):
                self.scrivi(".python-version", testo)
                self.assertIsNone(scarico_pacchetti.versione_python(self.lavoro, None))

    def test_il_pyvenv_cfg_vale_prima_di_tutto(self):
        self.scrivi(".venv/bin/python", "")
        self.scrivi(".venv/pyvenv.cfg", "version = 3.10.2\n")
        self.scrivi(".python-version", "3.12\n")
        self.scrivi("pyproject.toml", PYPROJECT)
        self.assertEqual(scarico_pacchetti.versione_python(self.lavoro, ".venv/bin/python"), "3.10")

    def test_file_collegati_non_si_aprono(self):
        segreto = self.tmp / "segreto"
        segreto.write_text("3.12\n")
        (self.lavoro / ".python-version").symlink_to(segreto)
        (self.lavoro / "pyproject.toml").symlink_to(self.tmp / "segreto")
        self.assertIsNone(scarico_pacchetti.versione_python(self.lavoro, None))

    def test_pyproject_rotto_non_dice_niente(self):
        self.scrivi("pyproject.toml", "[project\n")
        self.assertIsNone(scarico_pacchetti.versione_python(self.lavoro, None))
        self.scrivi("pyproject.toml", "project = 3\n")
        self.assertIsNone(scarico_pacchetti.versione_python(self.lavoro, None))
        self.scrivi("pyproject.toml", "[project]\nrequires-python = 3\n")
        self.assertIsNone(scarico_pacchetti.versione_python(self.lavoro, None))

    def test_senza_niente_il_messaggio_lo_dice(self):
        usata, avvisi = self.versione_usata()
        self.assertIsNone(usata)
        casa = f"{sys.version_info.major}.{sys.version_info.minor}"
        self.assertEqual(avvisi, [f"scarico per Python {casa}: il progetto non dice la sua"])

    def test_senza_pacchetti_pip_nessun_avviso(self):
        self.scrivi("package.json", "{}")
        with mock.patch.object(scarico_pacchetti, "_programma_della_casa", side_effect=lambda p, w, n: p or "npm"):
            avvisi = []
            scarico_pacchetti.scarica(self.lavoro, ["package.json"], None, avvisi)
        self.assertEqual(avvisi, [])


class FormuleComeLeVecchieTest(unittest.TestCase):
    """K94: le due formule riscritte rispondono come le vecchie, e non perdono tempo su un testo fatto apposta.

    Le vecchie sono copiate qui così come erano (Sonar python:S8786: un \\s*, un pezzo che può essere
    vuoto e un altro \\s* accostati). Ogni riga della tabella dice anche la risposta attesa: se la
    formula nuova cambia anche un solo caso, la prova diventa rossa.
    """

    VECCHIA_RIMANDO = r"\s*([A-Za-z0-9._-]+)\s*(?:\[[A-Za-z0-9._,\s-]*\])?\s*(?:;.*)?"
    VECCHIA_VERSIONE = r"\s*(>=|~=|===?|)\s*(\d+)\.(\d+)[0-9.*]*\s*"

    RIMANDI = (  # (voce, è un rimando a «progetto-prova»?)
        ("progetto-prova", True), ("progetto_prova", True), ("Progetto.Prova", True), ("PROGETTO__prova", True),
        ("progetto-prova[x]", True), ("progetto-prova[a, b]", True), ("progetto-prova []", True),
        ("  progetto-prova  ", True), ("\tprogetto-prova\t[x]\t", True), ("\u00a0progetto-prova\u3000", True),
        ("progetto-prova[a,\tb\n]", True), ("\nprogetto-prova\n", True), ("progetto-prova\n;x", True),
        ("progetto-prova ; python_version < '3.11'", True), ("progetto-prova[x];sys_platform=='linux'", True),
        ("progetto-prova;", True), ("progetto-prova ; \t", True), ("progetto-prova; x; y", True),
        ("progetto-prova;x\r", True), ("progetto-prova;\n", False), ("progetto-prova ;x\n--index-url y", False),
        ("progetto-prova @ https://altrove.example/p.whl", False), ("progetto-prova[x] @ file:///tmp/p", False),
        ("progetto-prova==1.0", False), ("", False), ("   ", False), ("progetto-prova[x", False),
        ("progetto-prova]", False), ("progetto-prova[x][y]", False), ("progetto-prova[a]b]", False),
        ("progetto-prova[x] y", False), ("[x]", False), (" [x] ", False), ("progetto prova", False),
        ("altro", False), ("altro[x]", False), ("progetto-prova[é]", False), ("pròva", False),
        ("progetto-prova\x1c", True), (";progetto-prova", False),
    )

    VERSIONI = (  # (requires-python, versione più vecchia letta)
        (">=3.11", "3.11"), (" ~= 3.12.1 ", "3.12"), ("==3.11.*", "3.11"), ("===3.11", "3.11"), ("3.11", "3.11"),
        ("<4,>=3.10", "3.10"), (">3.9", None), ("!=3.8", None), (">= 3", None), ("", None), ("   ", None),
        (">=  3.10  ", "3.10"), ("~=3.12.*.1", "3.12"), ("====3.11", None), ("= 3.11", None), (">=3.", None),
        (">=.11", None), ("<3.13, >= 3.9", "3.9"), (",,3.8", "3.8"), (">=3.11 3", None), ("3 .11", None),
        ("3.11*", "3.11"), ("<", None), (">=3.11; x", None), ("3\u00a0.11", None), (">=\t3.11", None),
        ("3.11.", "3.11"), ("3.11.2", "3.11"), ("3.11a", None), ("3.11.*a", None),
    )

    def vecchio_rimando(self, voce):
        trovata = re.fullmatch(self.VECCHIA_RIMANDO, voce)
        return bool(trovata) and scarico_pacchetti._nome_normale(trovata.group(1)) == "progetto-prova"

    def vecchia_versione(self, richiesta):
        if not re.fullmatch(r"[0-9.*<>=!~, ]+", richiesta):
            return None
        for regola in richiesta.split(","):
            if trovata := re.fullmatch(self.VECCHIA_VERSIONE, regola):
                return f"{trovata.group(2)}.{trovata.group(3)}"
        return None

    def test_le_formule_nuove_rispondono_come_le_vecchie(self):
        self.assertGreaterEqual(len(self.RIMANDI), 30)
        self.assertGreaterEqual(len(self.VERSIONI), 20)
        for voce, atteso in self.RIMANDI:
            with self.subTest(voce=voce):
                self.assertEqual(self.vecchio_rimando(voce), atteso)
                self.assertEqual(scarico_pacchetti._rimando_a_se_stesso(voce, "progetto-prova"), atteso)
        for richiesta, attesa in self.VERSIONI:
            with self.subTest(richiesta=richiesta):
                self.assertEqual(self.vecchia_versione(richiesta), attesa)
                self.assertEqual(scarico_pacchetti._versione_minima(richiesta), attesa)

    def test_requires_python_che_non_e_un_testo_non_conta(self):
        for richiesta in (None, 3.11, ["3.11"]):
            with self.subTest(richiesta=richiesta):
                self.assertIsNone(scarico_pacchetti._versione_minima(richiesta))

    def test_un_testo_fatto_apposta_si_legge_in_fretta(self):
        # Con le formule vecchie questi due testi chiedono secondi interi (misurati sul Mac il 14/12/2026:
        # circa 6 s e 2 s), e il tempo cresce con il quadrato della lunghezza. Con le nuove, millesimi.
        # Lo stesso per le cifre lunghe: «3.» con 20.000 «1» e un «<» in fondo (con [0-9.*]* subito dopo
        # le cifre del secondo numero, 1,2 s: segnalato dal thread del file sul commit 614727b0).
        spazi = " " * 20_000
        inizio = time.monotonic()
        self.assertFalse(scarico_pacchetti._rimando_a_se_stesso("a" + spazi + "!", "a"))
        self.assertIsNone(scarico_pacchetti._versione_minima(spazi + "<"))
        self.assertIsNone(scarico_pacchetti._versione_minima("3." + "1" * 20_000 + "<"))
        self.assertLess(time.monotonic() - inizio, 1.0)


class InstallazioneDaPyprojectTest(unittest.TestCase):
    """K63, punti 2 e 3: pyproject.toml cambiato entra nello scarico; uv e poetry hanno un rifiuto chiaro."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.scorta = self.tmp / "scorta"
        self.lavoro = self.tmp / "lavoro"
        self.lavoro.mkdir()
        (self.lavoro / "pyproject.toml").write_text(PYPROJECT)
        self.avvisi_da_dare = []

        def finto_scarica(worktree, nomi, python, avvisi=None):
            if avvisi is not None:
                avvisi.extend(self.avvisi_da_dare)
            return self.scorta

        toppa = mock.patch.object(scarico_pacchetti, "scarica", side_effect=finto_scarica)
        self.scarica = toppa.start()
        self.addCleanup(toppa.stop)

    def comando(self, tests_cfg, cambiati="pyproject.toml\n"):
        with mock.patch.object(workspace, "git", return_value=cambiati):
            return workspace.install_command(self.lavoro, "abc", tests_cfg)

    def test_con_il_python_del_progetto_installa_dalla_scorta(self):
        comando = self.comando({"command": ".venv/bin/python -m unittest"})
        self.assertIsInstance(comando, workspace.Installazione)
        self.scarica.assert_called_once()
        self.assertEqual(self.scarica.call_args.args[:3], (self.lavoro, ["pyproject.toml"], ".venv/bin/python"))
        self.assertIn("--no-index", comando)
        self.assertIn(f"--find-links {self.scorta / 'pip'}", comando)
        self.assertIn(f"-r {scarico_pacchetti.foglio_dei_pacchetti(self.scorta, 'pyproject.toml')}", comando)

    def test_con_un_comando_a_mano(self):
        comando = self.comando({"command": "pytest", "install": "pip install -e ."})
        self.assertIsInstance(comando, workspace.Installazione)
        self.assertEqual(self.scarica.call_args.args[1], ["pyproject.toml"])
        self.assertTrue(comando.endswith("pip install -e ."))
        self.assertIn("PIP_NO_INDEX=1", comando)

    def test_senza_python_e_senza_comando_niente(self):
        self.assertIsNone(self.comando({"command": "npm test"}))
        self.scarica.assert_not_called()

    def test_l_avviso_sulla_versione_si_legge_nel_comando(self):
        self.avvisi_da_dare = ["scarico per Python 3.14: il progetto non dice la sua"]
        for cfg in ({"command": "python3 -m unittest"}, {"command": "pytest", "install": "pip install -e ."}):
            with self.subTest(cfg=cfg):
                comando = self.comando(cfg)
                self.assertIsInstance(comando, workspace.Installazione)
                self.assertTrue(comando.startswith("printf"))
                esito = subprocess.run(["/bin/sh", "-c", comando.split(";")[0]], capture_output=True, text=True)
                self.assertEqual(esito.stderr, "scarico per Python 3.14: il progetto non dice la sua\n")

    def test_poetry_e_uv_hanno_un_rifiuto_chiaro_e_nessun_programma_parte(self):
        for a_mano in ("poetry install", "uv sync", "cd app && uv pip install -r requirements.txt",
                       "FOO=1 /usr/local/bin/poetry install --with dev", "python3 -m poetry install",
                       "make prepara; uvx tox", "true || poetry install", "\"poetry\" install", "'uv' sync"):
            with self.subTest(a_mano=a_mano), mock.patch.object(subprocess, "run") as gira:
                comando = self.comando({"command": "pytest", "install": a_mano})
                self.assertNotIsInstance(comando, workspace.Installazione)
                self.scarica.assert_not_called()
                gira.assert_not_called()
            esito = subprocess.run(["/bin/sh", "-c", comando], capture_output=True, text=True)
            self.assertEqual(esito.returncode, 1)
            self.assertTrue(esito.stderr.startswith("non so preparare i pacchetti per questo progetto: "), esito.stderr)

    def test_comandi_che_somigliano_ma_non_sono_uv_o_poetry(self):
        for a_mano in ("pip install uvicorn", "pip install -r requirements.txt", "echo 'poetry'",
                       "python3 -m pip install -e .", "pip install poetry-core"):
            with self.subTest(a_mano=a_mano):
                self.assertIsInstance(self.comando({"command": "pytest", "install": a_mano}), workspace.Installazione)

    def test_comando_a_mano_scritto_male_non_rompe_niente(self):
        comando = self.comando({"command": "pytest", "install": "pip install 'x"})
        self.assertIsInstance(comando, workspace.Installazione)


class ScortaButtataTest(Base):
    """K64: la scorta non resta sul disco quando non corrisponde più a niente."""

    def setUp(self):
        super().setUp()
        self.scrivi("requirements.txt", "six==1.16.0\n")
        self.scorta = scarico_pacchetti.cartella_scorta(self.lavoro)

    def scorta_vecchia(self):
        (self.scorta / "pip").mkdir(parents=True)
        (self.scorta / "pip" / "vecchio.whl").write_text("di un giro prima")

    def test_dopo_uno_scarico_rifiutato_la_scorta_non_esiste(self):
        self.scorta_vecchia()
        self.scrivi("requirements.txt", "--no-binary x\nx\n")
        with self.assertRaises(scarico_pacchetti.ScaricoNonRiuscito):
            scarico_pacchetti.scarica(self.lavoro, ["requirements.txt"], None)
        self.assertFalse(os.path.lexists(self.scorta))

    def test_dopo_uno_scarico_fallito_la_scorta_non_esiste(self):
        self.esito = subprocess.CompletedProcess([], 1, "", "ERROR: No matching distribution found for six")
        with self.assertRaises(scarico_pacchetti.ScaricoNonRiuscito):
            scarico_pacchetti.scarica(self.lavoro, ["requirements.txt"], None)
        self.assertFalse(os.path.lexists(self.scorta))

    def test_install_command_che_rifiuta_butta_la_scorta(self):
        for testo, cfg in (("--no-binary x\nx\n", {"command": "python3 -m unittest"}),
                           ("six==1.16.0\n", {"command": "pytest", "install": "poetry install"})):
            with self.subTest(cfg=cfg):
                self.scorta_vecchia()
                self.scrivi("requirements.txt", testo)
                with mock.patch.object(workspace, "git", return_value="requirements.txt\n"):
                    comando = workspace.install_command(self.lavoro, "abc", cfg)
                self.assertNotIsInstance(comando, workspace.Installazione)
                self.assertFalse(os.path.lexists(self.scorta))

    def test_scorta_che_non_si_toglie_non_rompe_il_rifiuto(self):
        # Ricontrollo PR 935, punto C: un errore nel buttare la scorta non prende il posto del rifiuto.
        self.scrivi("requirements.txt", "--no-binary x\nx\n")
        with mock.patch.object(scarico_pacchetti, "butta_scorta", side_effect=OSError("permesso negato")):
            with self.assertRaises(scarico_pacchetti.ScaricoNonRiuscito) as errore:
                scarico_pacchetti.scarica(self.lavoro, ["requirements.txt"], None)
            self.assertIn("riga non ammessa", str(errore.exception))
            self.assertIn("non sono riuscito a togliere la scorta vecchia: permesso negato", str(errore.exception))
            for cfg in ({"command": "python3 -m unittest"}, {"command": "pytest", "install": "poetry install"}):
                with self.subTest(cfg=cfg), mock.patch.object(workspace, "git", return_value="requirements.txt\n"):
                    comando = workspace.install_command(self.lavoro, "abc", cfg)
                    self.assertNotIsInstance(comando, workspace.Installazione)
                    self.assertTrue(comando.startswith("printf") and comando.endswith("exit 1"), comando)
                    self.assertIn("non sono riuscito a togliere la scorta vecchia: permesso negato", comando)
        self.assertEqual(self.chiamate, [])  # nessun programma è partito

    def test_la_scorta_resta_dopo_uno_scarico_riuscito(self):
        scorta = scarico_pacchetti.scarica(self.lavoro, ["requirements.txt"], None)
        self.assertTrue(scorta.is_dir())  # le prove possono ripartire senza riscaricare

    def test_butta_scorta_su_un_collegamento_toglie_solo_il_collegamento(self):
        bersaglio = self.tmp / "bersaglio"
        (bersaglio / "dentro").mkdir(parents=True)
        (bersaglio / "dentro" / "file").write_text("da non toccare")
        self.scorta.symlink_to(bersaglio)
        scarico_pacchetti.butta_scorta(self.lavoro)
        self.assertFalse(os.path.lexists(self.scorta))
        self.assertEqual((bersaglio / "dentro" / "file").read_text(), "da non toccare")

    def test_collegamento_verso_il_lavoro_si_toglie_e_il_lavoro_resta(self):
        (self.lavoro / "codice").mkdir()
        (self.lavoro / "codice" / "a.py").write_text("x = 1\n")
        self.scorta.symlink_to(self.lavoro / "codice")
        scarico_pacchetti.butta_scorta(self.lavoro)
        self.assertFalse(os.path.lexists(self.scorta))
        self.assertEqual((self.lavoro / "codice" / "a.py").read_text(), "x = 1\n")

    def test_butta_scorta_su_una_cartella_non_segue_i_collegamenti_dentro(self):
        fuori = self.tmp / "fuori"
        fuori.mkdir()
        (fuori / "file").write_text("da non toccare")
        self.scorta_vecchia()
        (self.scorta / "pip" / "collegamento").symlink_to(fuori)
        scarico_pacchetti.butta_scorta(self.lavoro)
        self.assertFalse(os.path.lexists(self.scorta))
        self.assertEqual((fuori / "file").read_text(), "da non toccare")

    def test_butta_scorta_su_un_file_e_su_niente(self):
        self.scorta.write_text("resto")
        scarico_pacchetti.butta_scorta(self.lavoro)
        self.assertFalse(os.path.lexists(self.scorta))
        scarico_pacchetti.butta_scorta(self.lavoro)  # già tolta: nessun errore

    def test_butta_scorta_non_tocca_niente_dentro_il_lavoro(self):
        dentro_il_lavoro = self.lavoro / "scorta"
        dentro_il_lavoro.mkdir()
        with mock.patch.object(scarico_pacchetti, "cartella_scorta", return_value=dentro_il_lavoro):
            scarico_pacchetti.butta_scorta(self.lavoro)
        self.assertTrue(dentro_il_lavoro.is_dir())


@unittest.skipUnless(SUL_MAC, "il recinto vero c'è solo sul Mac (sandbox-exec); su Linux arriva con l'ordine O05")
@serve_fuori_dal_recinto("recinto")
class InstallazionePyprojectVeraSulMacTest(unittest.TestCase):
    """K63 provato davvero: un progetto con i pezzi in pyproject.toml si installa dalla scorta e le prove partono."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.lavoro = self.tmp / "lavoro"
        self.lavoro.mkdir()
        self.addCleanup(shutil.rmtree, scarico_pacchetti.cartella_scorta(self.lavoro), ignore_errors=True)
        subprocess.run([sys.executable, "-m", "venv", str(self.lavoro / ".venv")], check=True, timeout=300)
        (self.lavoro / "pyproject.toml").write_text('[project]\nname = "prova"\nversion = "0.1"\n'
                                                     'dependencies = ["six==1.16.0"]\n')
        (self.lavoro / "test_prova.py").write_text("import six\n\ndef test_six():\n    assert six.PY3\n")

    def test_installa_dalla_scorta_e_le_prove_partono(self):
        with mock.patch.object(workspace, "git", return_value="pyproject.toml\n"):
            comando = workspace.install_command(self.lavoro, "abc", {"command": ".venv/bin/python -m unittest"})
        self.assertIsInstance(comando, workspace.Installazione, comando)
        esito = workspace.run_tests(self.lavoro, comando, 300)
        self.assertTrue(esito["passed"], esito["output"])
        prova = workspace.run_tests(self.lavoro, ".venv/bin/python -c 'import six'", 120)
        self.assertTrue(prova["passed"], prova["output"])


if __name__ == "__main__":
    unittest.main()
