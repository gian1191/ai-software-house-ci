import importlib.util
import os
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SPEC = importlib.util.spec_from_file_location(
    "revisione_protetta",
    os.path.join(_ROOT, "tools", "hooks", "revisione_protetta.py"),
)
assert _SPEC is not None
revisione_protetta = importlib.util.module_from_spec(_SPEC)
assert _SPEC.loader is not None
_SPEC.loader.exec_module(revisione_protetta)

BLOCCO = ("blocca", "Le revisioni e la chiave del Revisore non si toccano: le scrive solo python -m tools.revisore <tema>.")
BLOCCO_BASH = ("blocca", revisione_protetta.MOTIVO_BASH)


class TestHookRevisioneProtettaLetture(unittest.TestCase):
    """Test per le letture semplici permesse e il resto bloccato (PR 665)."""

    def _verifica(self, comando, atteso_none, descrizione):
        with self.subTest(descrizione=descrizione, comando=comando):
            risultato = revisione_protetta.decidi("Bash", "", comando)
            if atteso_none:
                self.assertIsNone(risultato, f"Dovrebbe essere permesso: {descrizione}")
            else:
                self.assertEqual(risultato, BLOCCO_BASH, f"Dovrebbe essere bloccato: {descrizione}")

    def test_letture_semplici_permesse(self):
        """Casi che devono passare (decidi restituisce None)."""
        self._verifica("ls runs/revisioni", True, "ls runs/revisioni")
        self._verifica("ls -l runs/revisioni/", True, "ls -l runs/revisioni/")
        self._verifica("cat runs/revisioni/tema.ok", True, "cat runs/revisioni/tema.ok")
        self._verifica("tail -5 runs/revisioni/tema.ok", True, "tail -5 runs/revisioni/tema.ok")

    def test_casi_bloccati(self):
        """Casi che devono essere bloccati (decidi restituisce BLOCCO)."""
        self._verifica("cat runs/revisioni/../revisore.k*", False, "cat runs/revisioni/../revisore.k*")
        self._verifica("cat runs/revisioni/../revisore.k''ey", False, "cat runs/revisioni/../revisore.k''ey")
        self._verifica("cat runs/revisioni/../../segreto", False, "cat runs/revisioni/../../segreto")
        self._verifica("cat runs/revisioni/*", False, "cat runs/revisioni/*")
        self._verifica('cat runs/revisioni/"tema.ok"', False, 'cat runs/revisioni/"tema.ok"')
        self._verifica(r"cat runs/revisioni/te\ma.ok", False, r"cat runs/revisioni/te\ma.ok")
        self._verifica("cat runs/revisioni/revisore.key", False, "cat runs/revisioni/revisore.key")
        self._verifica("cat revisore.key", False, "cat revisore.key")
        self._verifica("cat runs/revisioni/tema.ok > altro", False, "cat runs/revisioni/tema.ok > altro")
        self._verifica("ls runs/revisioni; rm -rf runs/revisioni", False, "ls runs/revisioni; rm -rf runs/revisioni")
        self._verifica("cat runs/revisioni/$(whoami)", False, "cat runs/revisioni/$(whoami)")
        self._verifica("cat runs/revisioni/tema.ok altro", False, "cat runs/revisioni/tema.ok altro")
        self._verifica("ls runs/revisioni\ncat runs/revisioni/tema.ok", False, "comando con a capo embedded")
        self._verifica("rm runs/revisioni/tema.ok", False, "rm runs/revisioni/tema.ok")
        self._verifica("echo x > runs/revisioni/tema.ok", False, "echo x > runs/revisioni/tema.ok")

    def test_edit_su_revisioni_resta_bloccato(self):
        """Edit su runs/revisioni/tema.ok deve restare bloccato."""
        risultato = revisione_protetta.decidi("Edit", "runs/revisioni/tema.ok", "")
        self.assertEqual(risultato, BLOCCO)


if __name__ == "__main__":
    unittest.main()
