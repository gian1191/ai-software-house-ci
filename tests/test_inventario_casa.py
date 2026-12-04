"""Test per tools/inventario_casa.py"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools import inventario_casa  # noqa: E402


class TestInventarioCasa(unittest.TestCase):
    def casa_finta(self, casa):
        """Prepara una casa finta con una skill, uno strumento e un pacchetto."""
        skills_dir = casa / "skills"
        skills_dir.mkdir()
        (skills_dir / "a.md").write_text(
            "---\nname: alfa\ndescription: prima skill\n---\nContenuto della skill.\n",
            encoding="utf-8"
        )
        tools_dir = casa / "tools"
        tools_dir.mkdir()
        (tools_dir / "b.py").write_text(
            '"""Modulo B."""\nprint("ciao")\n',
            encoding="utf-8"
        )
        (tools_dir / "__init__.py").write_text("", encoding="utf-8")
        pk_dir = casa / "pk"
        pk_dir.mkdir()
        (pk_dir / "__init__.py").write_text("", encoding="utf-8")

    def test_inventario_con_casa_finta(self):
        with tempfile.TemporaryDirectory() as tmp:
            casa = Path(tmp)
            self.casa_finta(casa)

            # Chiama inventario
            testo = inventario_casa.inventario(casa=casa)

            # Verifiche contenuto
            self.assertIn("alfa", testo)
            self.assertIn("prima skill", testo)
            self.assertIn("b", testo)
            self.assertIn("Modulo B.", testo)
            self.assertIn("pk", testo)
            self.assertNotIn("__init__", testo)

            # Verifica struttura blocchi
            self.assertIn("Skill:", testo)
            self.assertIn("Strumenti:", testo)
            self.assertIn("Pacchetti:", testo)

    def test_taglio_limite(self):
        with tempfile.TemporaryDirectory() as tmp:
            casa = Path(tmp)
            self.casa_finta(casa)

            # Chiama inventario con limite molto basso
            testo = inventario_casa.inventario(casa=casa, limite=50)

            # Verifica che il testo sia tagliato e finisca con [...]
            self.assertLessEqual(len(testo), 50)
            self.assertTrue(testo.endswith(" [...]") or testo.endswith("[...]"))


if __name__ == "__main__":
    unittest.main()
