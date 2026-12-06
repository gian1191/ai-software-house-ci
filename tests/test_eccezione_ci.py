import ast
import inspect
import unittest
from pathlib import Path

from tools import workspace


class TestEccezioneCi(unittest.TestCase):
    def test_il_controllo_automatico_si_puo_scrivere(self):
        self.assertIsNone(workspace.check_path(".github/workflows/ci.yml", workspace.DEFAULT_PROTECTED))

    def test_il_resto_di_github_resta_protetto(self):
        for percorso in (".github/workflows/altro.yml", ".github/workflows/ci.yml.bak", ".github/secrets.yml", ".github/workflows/../x.yml"):
            self.assertIsNotNone(workspace.check_path(percorso, workspace.DEFAULT_PROTECTED), percorso)

    def test_nessun_codice_dopo_un_return_in_workspace(self):
        # Uso inspect.getfile per ottenere il percorso sorgente del modulo workspace
        modulo_path = Path(inspect.getfile(workspace))
        albero = ast.parse(modulo_path.read_text(encoding="utf-8"))
        for nodo in ast.walk(albero):
            for campo in ("body", "orelse", "finalbody"):
                blocco = getattr(nodo, campo, None)
                if not isinstance(blocco, list):
                    continue
                for istruzione, seguente in zip(blocco, blocco[1:]):
                    self.assertNotIsInstance(istruzione, (ast.Return, ast.Raise, ast.Continue, ast.Break),
                                             f"codice irraggiungibile alla riga {seguente.lineno}")


if __name__ == "__main__":
    unittest.main()
