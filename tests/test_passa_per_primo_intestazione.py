import unittest
from pathlib import Path


class TestPassaPerPrimoIntestazione(unittest.TestCase):
    def test_intestazione_x_ufficio_nel_blocco_in_testa(self):
        contenuto = Path("tools/visual_office.py").read_text(encoding="utf-8")

        # Trova il blocco tra "/api/fila/in-testa" e "fila_casa.in_testa_da_richiesta"
        inizio = contenuto.find('/api/fila/in-testa')
        self.assertNotEqual(inizio, -1, 'Stringa "/api/fila/in-testa" non trovata nel file')

        fine = contenuto.find("fila_casa.in_testa_da_richiesta", inizio)
        self.assertNotEqual(fine, -1, 'Stringa "fila_casa.in_testa_da_richiesta" non trovata dopo "/api/fila/in-testa"')

        blocco = contenuto[inizio:fine]

        # Verifica la presenza della nuova intestazione
        self.assertIn('self.headers.get("X-Ufficio", "")', blocco,
                      'Manca self.headers.get("X-Ufficio", "") nel blocco /api/fila/in-testa')

        # Verifica l'assenza della vecchia intestazione
        self.assertNotIn('self.headers.get("X-Office-Request"', blocco,
                         'Presente ancora self.headers.get("X-Office-Request" nel blocco /api/fila/in-testa')


if __name__ == "__main__":
    unittest.main()
