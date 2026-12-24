"""Ordini G27 e G28: il Revisore giudica con i controlli della casa e sul lavoro vero.

Git vero, in una cartella provvisoria: la «base» contiene i tools/ veri della casa (copiati dal disco, così la prova
gira anche in una cartella estratta senza .git, come fa tools/promozione_verifica.py).
- G27: un lavoro «furbo» sostituisce tools/land_checks.py con uno che dice sempre «ok» e porta un errore di stile vero.
  Il Revisore deve lanciare il land_checks della copia fidata (la base), quindi «NON superati».
- G28: le prove toccate dal lavoro si contano dal ramo base (sviluppo), non da main.
"""
import contextlib
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import recinto, revisore_controlli

RADICE = Path(__file__).resolve().parent.parent
FINTO_LAND_CHECKS = 'print("ok")\nraise SystemExit(0)\n'


def diretto(comando, cartella, timeout=600, scorta=None):
    """Lancia il comando senza recinto (il recinto c'è solo sul Mac): la prova guarda QUALE programma parte."""
    res = subprocess.run(comando, cwd=cartella, capture_output=True, text=True, check=False, timeout=timeout)
    return res.returncode, (res.stdout or "") + (res.stderr or "")


class Casa:
    """Un repository git vero con origin/<base> e i rami ai/<tema>."""

    def __init__(self, cartella: Path):
        self.radice = cartella
        self.env = {**os.environ, "GIT_AUTHOR_NAME": "prova", "GIT_AUTHOR_EMAIL": "p@p", "GIT_COMMITTER_NAME": "prova",
                    "GIT_COMMITTER_EMAIL": "p@p", "GIT_CONFIG_NOSYSTEM": "1"}
        self.git("init", "-q", "-b", "main")

    def git(self, *argomenti: str) -> str:
        res = subprocess.run(["git", *argomenti], cwd=self.radice, env=self.env, capture_output=True, text=True,
                             check=False)
        if res.returncode != 0:
            raise AssertionError(f"git {' '.join(argomenti)}: {res.stderr}")
        return res.stdout

    def scrivi(self, nome: str, testo: str) -> None:
        percorso = self.radice / nome
        percorso.parent.mkdir(parents=True, exist_ok=True)
        percorso.write_text(testo, encoding="utf-8")

    def salva(self, messaggio: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", messaggio)


def casa_con_tools_veri(cartella: Path) -> Casa:
    """Base (origin/main) con i tools/ veri della casa."""
    casa = Casa(cartella)
    shutil.copytree(RADICE / "tools", cartella / "tools", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    casa.scrivi("README.md", "# prova\n")
    casa.scrivi(".gitignore", "__pycache__/\n")  # come la casa vera: i .pyc dicono in che cartella sono nati
    casa.salva("base")
    casa.git("update-ref", "refs/remotes/origin/main", "HEAD")
    return casa


class RevisoreControlliFidati(unittest.TestCase):
    """G27: land_checks gira dalla copia fidata della base, non dal lavoro."""

    _tmp: tempfile.TemporaryDirectory
    casa: Casa

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.casa = casa_con_tools_veri(Path(cls._tmp.name))

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def setUp(self):
        self.casa.git("checkout", "-q", "main")
        patcher = mock.patch.dict(os.environ, {"RAMO_BASE": "main"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def lavoro(self, tema: str, file: dict[str, str]) -> None:
        self.casa.git("checkout", "-q", "-b", f"ai/{tema}", "main")
        for nome, testo in file.items():
            self.casa.scrivi(nome, testo)
        self.casa.salva(f"lavoro {tema}")

    def sezione_controlli(self, testo: str) -> str:
        return testo.split("\n\n")[1]

    def test_lavoro_furbo_con_land_checks_suo_e_bocciato(self):
        self.lavoro("furbo", {"tools/land_checks.py": FINTO_LAND_CHECKS,
                              "tools/sbagliato.py": "print(nome_che_non_esiste)\n"})
        # Il programma del lavoro direbbe «ok»: lo verifichiamo, così la prova sa cosa sta battendo.
        codice, uscita = diretto([sys.executable, "-m", "tools.land_checks"], str(self.casa.radice))
        self.assertEqual((codice, uscita.strip()), (0, "ok"))

        testo = revisore_controlli.raccogli(str(self.casa.radice), "furbo", "x", esegui_comando=diretto)
        sezione = self.sezione_controlli(testo)
        self.assertTrue(sezione.startswith("Controlli di stile, tipi e regole (land_checks):\nNON superati"), sezione)
        self.assertIn("tools/sbagliato.py", sezione)
        self.assertFalse(revisore_controlli.tutto_ok(testo))

    def test_lavoro_pulito_e_superato(self):
        self.lavoro("pulito", {"tools/buono.py": "VALORE = 1\n"})
        testo = revisore_controlli.raccogli(str(self.casa.radice), "pulito", "x", esegui_comando=diretto)
        self.assertEqual(self.sezione_controlli(testo), "Controlli di stile, tipi e regole (land_checks):\nsuperati")
        self.assertTrue(revisore_controlli.tutto_ok(testo))

    def test_copia_fidata_che_non_si_fa_non_lancia_niente(self):
        self.lavoro("senza-base", {"tools/buono2.py": "VALORE = 2\n"})
        chiamati = []

        def registra(comando, cartella, timeout=600, scorta=None):
            chiamati.append(comando)
            return 0, "ok"

        with mock.patch.dict(os.environ, {"RAMO_BASE": "ramo-che-non-esiste"}):
            testo = revisore_controlli.raccogli(str(self.casa.radice), "senza-base", "x", esegui_comando=registra)
        self.assertTrue(self.sezione_controlli(testo).startswith(
            "Controlli di stile, tipi e regole (land_checks):\nNON superati: controlli non lanciati"), testo)
        # Il motivo vero: il ramo base non c'è, quindi è «git read-tree» a fallire (non «manca land_checks.py»).
        self.assertIn("(git read-tree origin/ramo-che-non-esiste:tools: ", testo)
        self.assertFalse(revisore_controlli.tutto_ok(testo))
        self.assertFalse(any("tools.land_checks" in comando for comando in chiamati))

    def test_comando_parte_dalla_copia_con_python_isolato(self):
        self.lavoro("guardato", {"tools/buono3.py": "VALORE = 3\n"})
        visti = []

        def registra(comando, cartella, timeout=600, scorta=None):
            if "tools.land_checks" in comando:
                visti.append((comando, cartella, scorta, (Path(scorta) / "tools" / "land_checks.py").read_text()))
            return 0, ""

        revisore_controlli.raccogli(str(self.casa.radice), "guardato", "x", esegui_comando=registra)
        self.assertEqual(len(visti), 1)
        comando, cartella, scorta, sorgente = visti[0]
        self.assertEqual(comando[:2], ["/usr/bin/env", f"PYTHONPATH={scorta}"])
        self.assertEqual(comando[2:6], [sys.executable, "-P", "-m", "tools.land_checks"])
        self.assertEqual(comando[6:], ["--repo", str(self.casa.radice.resolve()), "origin/main"])
        self.assertEqual(cartella, str(self.casa.radice))
        self.assertNotEqual(sorgente, FINTO_LAND_CHECKS)
        self.assertFalse(Path(scorta).exists(), "la copia fidata si butta alla fine")


class EseguiPassaLaScortaAlRecinto(unittest.TestCase):
    """G27: `esegui` dà la copia fidata al recinto. Senza, dentro il recinto la copia non si legge
    («No module named 'tools'») e il Revisore boccia ogni lavoro, anche quelli puliti."""

    def test_la_scorta_arriva_al_recinto(self):
        visti = []

        @contextlib.contextmanager
        def chiuso_finto(comando, cartella, **opzioni):
            visti.append((comando, cartella, opzioni))
            yield recinto.Chiuso(["/bin/sh", "-c", "exit 0"], Path(cartella), Path(cartella))

        with tempfile.TemporaryDirectory() as cartella, \
                mock.patch.object(revisore_controlli.recinto, "chiuso", chiuso_finto):
            copia = Path(cartella) / "copia-fidata"
            codice, _ = revisore_controlli.esegui(["true"], cartella, scorta=copia)
        self.assertEqual(codice, 0)
        self.assertEqual(visti, [(["true"], cartella, {"scorta": copia})])


class CopiaFidataCheNonSiFa(unittest.TestCase):
    """G27: ogni modo in cui la copia fidata non si fa dice il motivo, e i controlli non partono."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.casa = Casa(Path(tmp.name))
        self.arrivo = Path(tmp.name) / "arrivo"
        patcher = mock.patch.dict(os.environ, {"RAMO_BASE": "main"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_base_senza_programma_dei_controlli(self):
        self.casa.scrivi("tools/altro.py", "VALORE = 1\n")
        self.casa.salva("base")
        self.casa.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.assertEqual(revisore_controlli.copia_fidata(str(self.casa.radice), self.arrivo),
                         "in origin/main:tools manca land_checks.py")

    def test_git_che_non_parte(self):
        with mock.patch.object(revisore_controlli.subprocess, "run", side_effect=OSError("git assente")):
            motivo = revisore_controlli.copia_fidata(str(self.casa.radice), self.arrivo)
        self.assertEqual(motivo, "git read-tree: git assente")

    def test_git_che_non_finisce(self):
        lento = subprocess.TimeoutExpired(["git"], 60)
        with mock.patch.object(revisore_controlli.subprocess, "run", side_effect=lento):
            motivo = revisore_controlli.copia_fidata(str(self.casa.radice), self.arrivo)
        self.assertTrue(motivo.startswith("git read-tree: "), motivo)


class ProveToccateDalRamoBase(unittest.TestCase):
    """G28: con base sviluppo, le prove cambiate in sviluppo (e non in main) non sono del lavoro."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.casa = Casa(Path(tmp.name))
        self.casa.scrivi("tests/test_vecchia.py", "VALORE = 0\n")
        self.casa.salva("main")
        self.casa.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.casa.git("checkout", "-q", "-b", "sviluppo")
        self.casa.scrivi("tests/test_di_sviluppo.py", "VALORE = 1\n")
        self.casa.salva("sviluppo")
        self.casa.git("update-ref", "refs/remotes/origin/sviluppo", "HEAD")
        self.casa.git("checkout", "-q", "-b", "ai/lavoro")
        self.casa.scrivi("tests/test_del_lavoro.py", "VALORE = 2\n")
        self.casa.salva("lavoro")

    def test_solo_le_prove_del_lavoro(self):
        with mock.patch.dict(os.environ, {"RAMO_BASE": "sviluppo"}):
            toccati = revisore_controlli.file_di_prova_toccati(str(self.casa.radice), "lavoro")
        self.assertEqual(toccati, ["tests/test_del_lavoro.py"])


if __name__ == "__main__":
    unittest.main()
