import unittest
from tools import prova_telefono


class TestProvaTelefono(unittest.TestCase):
    def test_none_restituisce_lista_vuota(self):
        self.assertEqual(prova_telefono.problemi(None), [])

    def test_dizionario_senza_difetti_restituisce_lista_vuota(self):
        misure = {
            "sala_in_alto": True,
            "altezza_minima_campi": 40,
            "scorre_di_lato": False,
        }
        self.assertEqual(prova_telefono.problemi(misure), [])

    def test_tre_difetti_restituisce_tre_frasi(self):
        misure = {
            "sala_in_alto": False,
            "altezza_minima_campi": 30,
            "scorre_di_lato": True,
        }
        risultato = prova_telefono.problemi(misure)
        self.assertEqual(len(risultato), 3)
        self.assertIn("La Sala controllo non sta in alto sul telefono.", risultato)
        self.assertIn("I campi dei filtri sono troppo bassi per il dito (meno di 40 punti).", risultato)
        self.assertIn("La pagina scorre di lato sul telefono.", risultato)

    def test_altezza_minima_campi_none_non_genera_errori_ne_frasi(self):
        misure = {
            "sala_in_alto": True,
            "altezza_minima_campi": None,
            "scorre_di_lato": False,
        }
        risultato = prova_telefono.problemi(misure)
        self.assertEqual(risultato, [])


if __name__ == "__main__":
    unittest.main()
