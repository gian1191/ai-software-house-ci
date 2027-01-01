import os
import subprocess
import sys
import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent


class TestPercorsoDiAvvio(unittest.TestCase):
    def percorso_dopo_l_avvio(self, percorso_iniziale):
        ambiente = {**os.environ, "PATH": percorso_iniziale}
        ambiente.pop("CASA_SOTTO_PROVA", None)  # si guarda l'avvio vero: dentro le prove davanti c'è l'osascript finto
        out = subprocess.run([sys.executable, "-c", "import start_house, os; print(os.environ['PATH'])"], cwd=RADICE,
                             env=ambiente, capture_output=True, text=True, check=True)
        return out.stdout.strip().splitlines()[-1].split(os.pathsep)

    def test_un_servizio_con_percorso_povero_trova_i_programmi_di_homebrew(self):
        cartelle = self.percorso_dopo_l_avvio("/usr/bin:/bin:/usr/sbin:/sbin")
        self.assertIn("/opt/homebrew/bin", cartelle)
        self.assertIn("/usr/local/bin", cartelle)

    def test_le_cartelle_gia_presenti_non_si_ripetono(self):
        cartelle = self.percorso_dopo_l_avvio("/usr/bin:/opt/homebrew/bin")
        self.assertEqual(cartelle.count("/opt/homebrew/bin"), 1)

    def test_l_ordine_di_prima_resta(self):
        cartelle = self.percorso_dopo_l_avvio("/usr/bin:/bin")
        self.assertEqual(cartelle[:2], ["/usr/bin", "/bin"])


if __name__ == "__main__":
    unittest.main()
