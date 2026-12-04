import unittest
import orchestrator


class TestTelefoniInternazionali(unittest.TestCase):
    def test_veri(self):
        veri = [
            '+44 20 7946 0958',
            '+1 415 555 2671',
            '+39 0185 412 345',
            '0185 412345',
            '333 123 4567',
            '+33 1 42 68 53 00',
        ]
        for numero in veri:
            with self.subTest(numero=numero):
                self.assertIsNotNone(
                    orchestrator.PHONE_RE.search(numero),
                    f"Dovrebbe riconoscere: {numero}"
                )

    def test_falsi(self):
        falsi = [
            'rgba(255 255 255) 100 200 300',
            'padding: 0 12 100',
            'Camogli 16032 GE',
            '2026-11-02',
            '30 12 2026',
            '03.11.2026',
            '16032',
        ]
        for caso in falsi:
            with self.subTest(caso=caso):
                self.assertIsNone(
                    orchestrator.PHONE_RE.search(caso),
                    f"Non dovrebbe riconoscere: {caso}"
                )


if __name__ == '__main__':
    unittest.main()
