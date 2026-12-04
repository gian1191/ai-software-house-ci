# prova-di-regola
import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent


def _valore(chiave):
    for riga in (RADICE / "sonar-project.properties").read_text(encoding="utf-8").splitlines():
        if riga.startswith(chiave + "="):
            return riga.split("=", 1)[1].strip()
    raise KeyError(chiave)


class TestSonarPropertiesPercorsi(unittest.TestCase):
    def test_cartelle_e_file_indicati_esistono(self):
        for voce in _valore("sonar.sources").split(",") + [_valore("sonar.tests")]:
            self.assertTrue((RADICE / voce).exists(), voce)

    def test_i_file_del_codice_sono_utf8(self):
        for cartella in ("tools", "tests", "youtube_tool", "templates"):
            for percorso in (RADICE / cartella).rglob("*"):
                if percorso.is_file() and percorso.suffix in (".py", ".js", ".html", ".css", ".sh", ".md", ".txt", ".json"):
                    percorso.read_bytes().decode("utf-8")


if __name__ == "__main__":
    unittest.main()
