"""La configurazione degli hook in .claude/settings.json è valida e punta a script che esistono."""

# prova-di-regola
import json
import re
import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent


class TestConfigurazioneHook(unittest.TestCase):
    def comandi(self):
        dati = json.loads((RADICE / ".claude" / "settings.json").read_text())
        for gruppi in dati["hooks"].values():
            for gruppo in gruppi:
                for hook in gruppo["hooks"]:
                    yield hook["command"]

    def test_ogni_script_esiste(self):
        trovati = 0
        for comando in self.comandi():
            nome = re.search(r"tools/hooks/(\w+)\.py", comando).group(1)
            self.assertTrue((RADICE / "tools" / "hooks" / f"{nome}.py").exists(), nome)
            trovati += 1
        self.assertGreaterEqual(trovati, 12)

    def test_script_mancante_non_blocca(self):
        # K05: solo i guardiani che proteggono fermano se il loro file manca (tests/test_hook_nel_dubbio_ferma.py)
        # G52: anche revisione_protetta, cartella_condivisa e comandi_distruttivi_hook (tests/test_guardiano_rotto_ferma.py)
        fermano = ("main_protetto", "revisione_land", "land_verde_pubblico", "dati_privati", "sonar_falsi_positivi",
                   "revisione_protetta", "cartella_condivisa", "comandi_distruttivi_hook",
                   "protezioni_accese",  # 29/12: mai togliere una protezione
                   "interruttore_casa")  # O15: la casa ferma la riaccende solo Titolare
        for comando in self.comandi():
            nome = re.search(r"tools/hooks/(\w+)\.py", comando).group(1)
            self.assertIn("|| exit 2" if nome in fermano else "|| exit 0", comando)


if __name__ == "__main__":
    unittest.main()
