"""Prove dell'ordine K40: i pacchetti si scaricano fuori dal recinto e si installano senza internet.

La casa scarica i pacchetti con i suoi programmi (mai quelli del lavoro), in una scorta fuori dal
lavoro; poi il recinto li installa da quella scorta, a porta chiusa. Qui i programmi sono finti:
le prove guardano solo quali comandi partono, da dove e con quali opzioni.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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
        self.segreto = self.tmp / "casa" / ".env"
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
        self.scarica.assert_called_once_with(self.tmp, ["requirements.txt"], ".venv/bin/python")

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


if __name__ == "__main__":
    unittest.main()
