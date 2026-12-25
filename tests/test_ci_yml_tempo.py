# prova-di-regola
"""S26: il giro «Test e controlli» ha un tempo massimo, e non è così stretto da fermare un giro sano."""
import re
import unittest
from pathlib import Path

CI = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "ci.yml"
MINIMO, MASSIMO = 40, 60  # minuti: il 24/12/2026 un giro sano ne durava quasi 20, e il limite era 20


def limite(testo: str) -> int | None:
    """I minuti massimi del lavoro «Test e controlli»; None se non ci sono (GitHub allora aspetta sei ore)."""
    lavori = re.split(r"(?m)^  (?=[\w-]+:\s*$)", testo.split("\njobs:\n", 1)[1])
    lavoro = next(pezzo for pezzo in lavori if re.search(r"(?m)^    name: Test e controlli$", pezzo))
    # quattro spazi: il limite del lavoro intero, non quello di un passo (che sta più a destra)
    trovati = re.findall(r"(?m)^    timeout-minutes: (\d+)\s*(?:#.*)?$", lavoro)
    return int(trovati[0]) if len(trovati) == 1 else None


def va_bene(testo: str) -> bool:
    minuti = limite(testo)
    return minuti is not None and MINIMO <= minuti <= MASSIMO


class TempoDelGiroTest(unittest.TestCase):
    def setUp(self):
        self.testo = CI.read_text(encoding="utf-8")

    def con(self, riga: str) -> str:
        """Il file vero con un'altra riga (o nessuna) al posto del limite."""
        cambiato, quante = re.subn(r"(?m)^    timeout-minutes: .*\n", riga, self.testo)
        self.assertEqual(quante, 1, "nel file c'è un solo limite per il lavoro intero")
        return cambiato

    def test_il_limite_c_e_ed_e_largo_abbastanza(self):
        self.assertTrue(va_bene(self.testo), f"minuti letti: {limite(self.testo)}, ammessi da {MINIMO} a {MASSIMO}")

    def test_un_limite_stretto_enorme_o_assente_non_passa(self):
        for riga in ("    timeout-minutes: 20\n", "    timeout-minutes: 39\n", "    timeout-minutes: 61\n",
                     "    timeout-minutes: 360\n", "    # timeout-minutes: 45\n", ""):
            with self.subTest(riga=riga.strip()):
                self.assertFalse(va_bene(self.con(riga)))

    def test_il_limite_di_un_passo_non_vale_per_il_lavoro(self):
        self.assertFalse(va_bene(self.con("").replace("    steps:\n", "    steps:\n        timeout-minutes: 45\n", 1)))

    def test_i_due_estremi_passano(self):
        for minuti in (MINIMO, MASSIMO):
            self.assertTrue(va_bene(self.con(f"    timeout-minutes: {minuti}\n")))


if __name__ == "__main__":
    unittest.main()
