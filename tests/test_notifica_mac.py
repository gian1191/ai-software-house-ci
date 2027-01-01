import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tools import freno_generatori, limite_claude_giro, notifica_mac, rimetti_non_pronti, visual_office


def principale(nome):
    return {"__main__": SimpleNamespace(__spec__=SimpleNamespace(name=nome) if nome else None)}


AVVISA = """
from tools import notifica_mac
notifica_mac.manda(["osascript", "-e", 'display notification "ciao" with title "Casa: prova"'])
"""
FOGLIO = f"""
import subprocess, sys, unittest
{AVVISA}
class T(unittest.TestCase):
    def test_avvisa(self):
        notifica_mac.manda(["osascript", "-e", 'display notification "ciao" with title "Casa: prova"'])
        subprocess.run([sys.executable, "avvisa.py"], check=True)
        print("PROVA-FATTA", flush=True)
"""
LANCIA = """
import sys, unittest
sys.path.insert(0, "tests")
unittest.TextTestRunner().run(unittest.TestLoader().loadTestsFromName("test_finto"))
"""
FIGLIO = """
import subprocess, sys
subprocess.run([sys.executable, *sys.argv[1:]], check=True)
"""
STRUMENTO = """#!/bin/sh
echo "$(basename "$0")" >> "$REGISTRO"
"""


class CasaFinta(unittest.TestCase):
    """Un progettino con gli strumenti veri della casa e programmi finti al posto di Mac e Telegram: chi parte lo scrive."""

    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.casa = Path(cartella.name).resolve()
        (self.casa / "tools").symlink_to(notifica_mac.RADICE / "tools")
        for nome, testo in {"tests/test_finto.py": FOGLIO, "avvisa.py": AVVISA, "lancia.py": LANCIA, "figlio.py": FIGLIO,
                            "lancia_dopo_tools.py": "import tools\n" + LANCIA, "bin/osascript": STRUMENTO,
                            "bin/terminal-notifier": STRUMENTO, ".house-notify/telegram_notifica.py": STRUMENTO}.items():
            foglio = self.casa / nome
            foglio.parent.mkdir(exist_ok=True)
            foglio.write_text(testo, encoding="utf-8")
            foglio.chmod(0o755)
        self.registro = self.casa / "registro.txt"

    def lancia(self, *argomenti):
        """(programmi di avviso partiti, uscita) di un processo che non sa niente di noi."""
        self.registro.unlink(missing_ok=True)
        percorsi = [p for p in os.environ["PATH"].split(os.pathsep) if p != str(notifica_mac.FINTI)]
        ambiente = {k: v for k, v in os.environ.items() if k != "CASA_SOTTO_PROVA"}
        ambiente.update(HOME=str(self.casa), REGISTRO=str(self.registro), PYTHONPATH=str(self.casa),
                        PATH=os.pathsep.join([str(self.casa / "bin"), *percorsi]))
        fatto = subprocess.run([sys.executable, *argomenti], cwd=self.casa, env=ambiente, capture_output=True, text=True,
                               timeout=120, check=False)
        self.assertEqual(fatto.returncode, 0, fatto.stderr)
        return self.registro.read_text(encoding="utf-8").split() if self.registro.exists() else [], fatto.stdout

    def test_nessun_avviso_vero_in_qualunque_modo_si_lancino_le_prove(self):
        modi = {"unittest": ["-m", "unittest", "tests/test_finto.py"],
                "coverage": ["-m", "coverage", "run", f"--data-file={self.casa / 'dati'}", "-m", "unittest", "tests/test_finto.py"],
                "programmino": ["lancia.py"],
                "programmino che carica prima gli strumenti": ["lancia_dopo_tools.py"]}
        if importlib.util.find_spec("pytest"):
            modi["pytest"] = ["-m", "pytest", "-q", "-s", "-p", "no:cacheprovider", "tests/test_finto.py"]
        modi.update({f"{nome}, da un processo figlio": ["figlio.py", *modo] for nome, modo in list(modi.items())})
        for nome, modo in modi.items():
            with self.subTest(modo=nome):
                partiti, uscita = self.lancia(*modo)
                self.assertIn("PROVA-FATTA", uscita)
                self.assertEqual(partiti, [])

    def test_la_casa_che_lavora_avvisa_come_prima(self):
        for modo in (["avvisa.py"], ["figlio.py", "avvisa.py"], ["-c", "import unittest.mock\n" + AVVISA]):
            with self.subTest(modo=modo[0]):
                self.assertEqual(self.lancia(*modo)[0], ["terminal-notifier", "telegram_notifica.py"])


class NotificaMacTest(unittest.TestCase):
    def test_riconosce_le_prove(self):
        self.assertTrue(notifica_mac.sotto_prova(principale("unittest.__main__"), {}))
        self.assertFalse(notifica_mac.sotto_prova(principale("tools.freno_generatori"), {}))
        self.assertFalse(notifica_mac.sotto_prova(principale(None), {}))
        self.assertFalse(notifica_mac.sotto_prova({}, {}))

    def test_riconosce_un_foglio_di_prove_caricato_e_la_chiave(self):
        def caricato(percorso):
            return {"m": SimpleNamespace(__file__=percorso and str(percorso))}

        self.assertTrue(notifica_mac.sotto_prova(caricato(Path(__file__).resolve()), {}))
        for altro in (notifica_mac.RADICE / "tools" / "test_mirati.py", "/altro/progetto/tests/test_suo.py", None):
            with self.subTest(altro=altro):
                self.assertFalse(notifica_mac.sotto_prova(caricato(altro), {}))
        self.assertTrue(notifica_mac.sotto_prova({}, {notifica_mac.CHIAVE_PROVE: "1"}))

    def test_la_vedetta_zittisce_solo_per_i_fogli_di_prove(self):
        for nome, dove, zitto in (("test_notifica_mac", "tests", True), ("tools.test_mirati", "tools", False),
                                  ("test_che_non_esiste", "tests", False), ("json", "tests", False)):
            with self.subTest(nome=nome), mock.patch.object(notifica_mac, "zittisci") as zittisci:
                self.assertIsNone(notifica_mac.Vedetta.find_spec(nome, [str(notifica_mac.RADICE / dove)]))
                self.assertEqual(zittisci.called, zitto)

    def test_nelle_prove_i_mittenti_veri_tacciono(self):
        with mock.patch.object(notifica_mac, "sotto_prova", return_value=True) as prova:
            # se il blocco non scattasse, il comando finto «false» con check=True solleverebbe
            notifica_mac.manda(["false"], check=True)
            freno_generatori.notifica("ciao")
            limite_claude_giro.notifica_mac("ciao")
            rimetti_non_pronti.notifica_mac("ciao")
            visual_office.mac_notify("titolo", "ciao")
        self.assertEqual(prova.call_count, 5)

    def test_fuori_dalle_prove_manda_e_il_finto_passa_sempre(self):
        with mock.patch.object(notifica_mac, "sotto_prova", return_value=False), \
                mock.patch.object(notifica_mac, "_VERI", ()), mock.patch.object(subprocess, "run") as corri:
            notifica_mac.manda(["x"], check=False)
        corri.assert_called_once_with(["x"], check=False)
        finto = mock.Mock()
        notifica_mac.manda(["y"], finto)
        finto.assert_called_once_with(["y"])

    def test_il_finto_e_davanti_e_lo_ereditano_shell_e_sottoprocessi(self):
        finto = str(notifica_mac.FINTI / "osascript")
        self.assertEqual(shutil.which("osascript"), finto)
        shell = subprocess.run(["bash", "-c", "command -v osascript && osascript -e x"],
                               capture_output=True, text=True, check=True)
        self.assertEqual(shell.stdout.strip(), finto)
        figlio = subprocess.run([sys.executable, "-c", "import shutil; print(shutil.which('osascript'))"],
                                capture_output=True, text=True, check=True)
        self.assertEqual(figlio.stdout.strip(), finto)

    def test_zittisci_non_ripete(self):
        ambiente = {"PATH": "/a"}
        notifica_mac.zittisci(ambiente)
        notifica_mac.zittisci(ambiente)
        self.assertEqual(ambiente, {"PATH": f"{notifica_mac.FINTI}{os.pathsep}/a", notifica_mac.CHIAVE_PROVE: "1"})


if __name__ == "__main__":
    unittest.main()
