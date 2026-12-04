import unittest
from tools import load_guard


class LoadGuardArgvTest(unittest.TestCase):
    def test_comando_inesistente_restituisce_2(self):
        # Comando che non esiste nel PATH
        result = load_guard.main(["run", "sviluppo", "--", "comando-che-non-esiste-xyz"])
        self.assertEqual(result, 2)

    def test_tipo_non_valido_restituisce_2(self):
        # Tipo non presente in LIMITS
        result = load_guard.main(["run", "tipo-strano", "--", "ls"])
        self.assertEqual(result, 2)

    def test_comando_che_inizia_con_trattino_restituisce_2(self):
        # Comando che inizia con "-" (potenziale flag injection)
        result = load_guard.main(["run", "sviluppo", "--", "-c"])
        self.assertEqual(result, 2)


if __name__ == "__main__":
    unittest.main()
