"""Casi rari del controllo sulle cancellazioni: ogni uso indiretto deve bloccare, le parole comuni no."""
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import non_rompere, usi_simboli
from tools.usi_simboli import CERTO, DUBBIO

# Percorsi finti costruiti con variabili: non sono file del progetto.
T = "tools"
MOD = f"{T}/modx.py"


def livello(altro, testo, nome="pronta", tipo="funzione"):
    trovati = usi_simboli.usi(nome, tipo, MOD, {altro: testo})
    return trovati[0].livello if trovati else None


class TestUsiCerti(unittest.TestCase):
    def test_import_e_attributi(self):
        for testo in ("from tools.modx import pronta", "from tools import modx\nmodx.pronta()",
                      "from tools import modx as m\nm.pronta()", "import tools.modx\ntools.modx.pronta()",
                      "import tools.modx as m\nm.pronta()", "from . import modx\nmodx.pronta()",
                      "from .modx import pronta", "from tools.modx import *\npronta()"):
            self.assertEqual(livello(f"{T}/y.py", testo), CERTO, testo)

    def test_per_nome(self):
        for testo in ("from tools import modx\ngetattr(modx, 'pronta')()",
                      "from tools import modx\nmock.patch.object(modx, 'pronta')",
                      "mock.patch('tools.modx.pronta')", "run(['-c', 'from tools.modx import a, pronta'])",
                      "import importlib\nm = importlib.import_module('tools.modx')\nm.pronta()",
                      "__import__('tools.modx').pronta"):
            self.assertEqual(livello("tests/y.py", testo), CERTO, testo)

    def test_script_hook_e_configurazioni(self):
        self.assertEqual(livello("scripts/a.sh", "python -c 'from tools.modx import pronta'"), CERTO)
        self.assertEqual(livello(".claude/settings.json", '{"c": "tools.modx:pronta"}'), CERTO)
        self.assertEqual(livello("AGENTS.md", "lancia `modx.pronta()`"), CERTO)


class TestDubbi(unittest.TestCase):
    def test_nome_calcolato_e_modulo_in_giro(self):
        for testo in ("from tools import modx\ngetattr(modx, 'pro' + x)", "from tools import modx\nvars(modx)",
                      "from tools import modx\nmodx.__dict__[x]", "from tools import modx\nCOMANDI = {'a': 'pronta'}",
                      "from tools import modx\nfor m in [modx]:\n    m.pronta()",
                      "import importlib\nimportlib.import_module('tools.' + x)\nN = ['tools.modx', 'pronta']"):
            self.assertEqual(livello(f"{T}/hooks/y.py", testo), DUBBIO, testo)

    def test_configurazione_che_nomina_modulo_e_nome(self):
        self.assertEqual(livello("house.json", '{"modulo": "modx", "funzione": "pronta"}'), DUBBIO)
        self.assertEqual(livello("scripts/a.sh", "M=modx; F=pronta"), DUBBIO)

    def test_file_python_illeggibile(self):
        self.assertEqual(livello(f"{T}/y.py", "def (:\n  modx pronta"), DUBBIO)

    def test_metodo(self):
        usa = "from tools.modx import Casa\nCasa().apri()"
        self.assertEqual(livello(f"{T}/y.py", usa, "Casa.apri", "metodo"), DUBBIO)
        self.assertIsNone(livello(f"{T}/y.py", "f.apri()", "Casa.apri", "metodo"))
        self.assertEqual(livello(MOD, "class Casa:\n    def b(self):\n        self.apri()", "Casa.apri", "metodo"), DUBBIO)


    def test_modulo_e_nome_montati_a_pezzi(self):
        testo = "import importlib\nm = importlib.import_module('tools.' + 'mo' + 'dx')\ngetattr(m, 'pro' + 'nta')()"
        self.assertEqual(livello("/fuori/a.py", testo), DUBBIO)
        self.assertIsNone(livello("/fuori/a.py", "import importlib\nimportlib.import_module(x)"))
        carica = "import importlib\nm = importlib.import_module(f'tools.{x}')\n"
        self.assertEqual(livello("/fuori/a.py", carica + "m.pronta()"), DUBBIO)
        self.assertIsNone(livello("/fuori/a.py", carica + "m.main()"))


class TestParoleComuni(unittest.TestCase):
    def test_non_contano(self):
        for altro, testo in ((f"{T}/y.py", "pronta = 1  # modx\nprint('pronta')"),
                             (f"{T}/y.py", '"""Un tempo c\'era modx.pronta."""\n'),
                             (f"{T}/y.py", "from tools import modx\nmodx.altra()\npronta = 2"),
                             ("scripts/a.sh", "# modx pronta\necho pronta"), ("README.md", "modx è pronta")):
            self.assertIsNone(livello(altro, testo), testo)

    def test_main_negli_script_e_il_ramo(self):
        self.assertIsNone(livello("scripts/a.sh", "python -m tools.modx; git log main", "main"))
        self.assertEqual(livello("scripts/a.sh", "python -c 'from tools.modx import main'", "main"), CERTO)

    def test_import_tolto_non_fa_dubbi(self):
        testo = "from tools import modx\nimport os\nX = ['os']"
        self.assertIsNone(livello(f"{T}/y.py", testo, "os", "import"))
        self.assertEqual(livello(f"{T}/y.py", "from tools import modx\nmodx.os.sep", "os", "import"), CERTO)


class TestDentroIlModulo(unittest.TestCase):
    def test_usato_ancora(self):
        self.assertEqual(livello(MOD, "def b():\n    return pronta()"), CERTO)
        self.assertEqual(livello(MOD, "__all__ = ['pronta']"), CERTO)
        self.assertEqual(livello(MOD, "def b(x):\n    return globals()['cmd_' + x]"), DUBBIO)
        self.assertIsNone(livello(MOD, "def b(pronta):\n    return pronta"))


class TestVarie(unittest.TestCase):
    def test_definiti(self):
        testo = "try:\n    from a import b\nexcept ImportError:\n    b = None\nif x:\n    def c(): pass\n"
        self.assertEqual(usi_simboli.definiti(testo), {"b": "valore", "c": "funzione"})
        self.assertIsNone(usi_simboli.definiti("def ("))

    def test_modulo_e_file_guardati(self):
        self.assertEqual(usi_simboli.modulo_di(f"{T}/__init__.py"), T)
        self.assertTrue(usi_simboli.leggibile(".githooks/pre-commit"))
        for no in ("docs/a.md", "skills-sorgenti/a.py", "runs/a.json", "foto.png", "ordine.txt"):
            self.assertFalse(usi_simboli.leggibile(no), no)

    def test_richiami_a_file_cancellato(self):
        file = {"a.plist": "<string>-m</string> <string>x</string>", "b.sh": "python -m tools.modx --x",
                "c.py": "['-m', 'tools.modx']", "d.sh": "python -m tools.modx_altro", "tests/t.py": "-m tools.modx"}
        self.assertEqual(usi_simboli.richiami_file(MOD, file), ["b.sh", "c.py"])
        self.assertEqual(usi_simboli.richiami_file("scripts/avvia.sh", {"a.json": "bash avvia.sh"}), ["a.json"])


class TestSuRepoFinto(unittest.TestCase):
    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        self.casa = Path(temporanea.name).resolve() / "casa"
        self.repo = self.casa / "repo"
        (self.repo / T / "hooks").mkdir(parents=True)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "a@b.c")
        self.git("config", "user.name", "t")
        (self.repo / ".git" / "info" / "exclude").write_text("runs/\n")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.repo, capture_output=True, check=True)

    def commit(self, file, messaggio="x"):
        for nome, testo in file.items():
            if testo is None:
                (self.repo / nome).unlink()
            else:
                (self.repo / nome).write_text(testo)
        self.git("add", "-A")
        self.git("commit", "-qm", messaggio, "--allow-empty")

    def problemi(self):
        return non_rompere.problemi("base", self.repo, self.casa)

    def test_dubbio_si_chiude_con_il_motivo(self):
        hook = f"{T}/hooks/h.py"
        self.commit({MOD: "def pronta(): pass\n", hook: "from tools import modx\ngetattr(modx, x)\n"})
        self.git("branch", "base")
        self.commit({MOD: ""})
        self.assertIn("NON sono sicuro", self.problemi()[0])
        self.commit({}, "uso-controllato: modx.pronta il getattr legge solo i comandi")
        self.assertEqual(self.problemi(), [])

    def test_uso_certo_non_si_esenta(self):
        self.commit({MOD: "def pronta(): pass\n", "a.sh": "python -c 'import tools.modx; tools.modx.pronta()'\n"})
        self.git("branch", "base")
        self.commit({MOD: ""}, "uso-controllato: modx.pronta fidati")
        self.assertIn("lo usano ancora", self.problemi()[0])

    def test_file_cancellato_chiamato_da_un_avvio_del_mac(self):
        self.commit({MOD: "X = 1\n"})
        self.git("branch", "base")
        self.commit({MOD: None})
        self.assertEqual(self.problemi(), [])
        agenti = self.casa / "Library" / "LaunchAgents"
        agenti.mkdir(parents=True)
        (agenti / "a.plist").write_text("<string>-m</string>\n<string>tools.modx</string>")
        self.assertIn("lo chiamano ancora", self.problemi()[0])

    def test_script_fuori_dal_repo(self):
        self.commit({MOD: "def pronta(): pass\n"})
        self.git("branch", "base")
        self.commit({MOD: ""})
        self.assertEqual(self.problemi(), [])
        chiama = "from tools import modx\nmodx.pronta()\n"
        lontano = self.casa / "Library" / "Application Support" / "x y"
        avvisi = self.repo / "runs" / "avvisi"
        agenti = self.casa / "Library" / "LaunchAgents"
        for cartella in (lontano, avvisi, agenti, self.casa / ".house-notify" / "giro"):
            cartella.mkdir(parents=True)
        (agenti / "a.plist").write_text("<string>$HOME/Library/Application Support/x y/primo.sh</string>")
        (lontano / "primo.sh").write_text('python3 "$HOME/Library/Application Support/x y/secondo.py"\n')
        (lontano / "secondo.py").write_text(chiama)
        self.assertIn("secondo.py", self.problemi()[0])
        (lontano / "secondo.py").unlink()
        (self.casa / ".house-notify" / "giro" / "g.py").write_text(chiama)
        self.assertIn("g.py", self.problemi()[0])
        (self.casa / ".house-notify" / "giro" / "g.py").unlink()
        (avvisi / "r.py").write_text(chiama)
        self.assertIn("r.py", self.problemi()[0])

    def test_cosa_si_legge_fuori(self):
        radice = self.casa / "repo"
        for nome in ("runs/a.sh", "work/b.sh", "skills-sorgenti/c.sh"):
            (radice / nome).parent.mkdir(parents=True, exist_ok=True)
            (radice / nome).write_text("x")
        self.assertTrue(non_rompere._da_leggere(radice / "runs" / "a.sh", self.casa, radice))
        for no in (radice / "work" / "b.sh", radice / "skills-sorgenti" / "c.sh", Path("/etc/hosts")):
            self.assertFalse(non_rompere._da_leggere(no, self.casa, radice), no)

    def test_sintassi_rotta_blocca(self):
        self.commit({MOD: "def pronta(): pass\n"})
        self.git("branch", "base")
        self.commit({MOD: "def (\n"})
        self.assertIn("non riesco a leggerlo", self.problemi()[0])


if __name__ == "__main__":
    unittest.main()
