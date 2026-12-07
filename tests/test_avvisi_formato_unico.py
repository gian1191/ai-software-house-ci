"""Un solo formato: gli avvisi col formato di prima escono come quelli nuovi; il land non avvisa due volte."""
import unittest
from unittest import mock

from tools import land_automatico as la
from tools import telegram_testi as t


class TestFormatoUnico(unittest.TestCase):
    def test_vecchio_pubblicato(self):
        m = t.messaggio("✅", "Il lavoro «notifiche canale» è stato pubblicato su sviluppo",
                        "Esito: riuscito (commit f783938a)\nCosa devi fare tu: niente")
        self.assertEqual(m, "✅ Pubblicato: notifiche canale\nÈ andata a buon fine\nTu: niente")

    def test_vecchio_non_pubblicato(self):
        m = t.messaggio("❌", "Il lavoro «x» NON è stato pubblicato",
                        "Esito: NON riuscito. Motivo: test falliti\nCosa devi fare tu: niente, se ne occupa il thread")
        self.assertEqual(m, "❌ NON pubblicato: x\nPerché: alcune prove non sono passate\nTu: niente, ci pensa Claude")

    def test_giro_della_copia(self):
        m = t.messaggio("❌", "Giro copia pubblica",
                        "GitHub non ha risposto\nEsito: NON riuscito, riprovo da solo\nCosa devi fare tu: niente")
        self.assertEqual(m, "❌ NON riuscito: Giro copia pubblica\nPerché: GitHub non ha risposto\nTu: niente")

    def test_titolo_vecchio_finito_nel_testo(self):
        prima, resto = t.semplifica("x", "Il lavoro «y» è fatto\nEsito: riuscito\nCosa devi fare tu: niente")
        self.assertEqual((prima, resto), ("Riuscito: y", "È andata a buon fine\nTu: niente"))

    def test_vecchio_in_attesa(self):
        m = t.messaggio("⏳", "Promozione", "Esito: in attesa dei controlli\nCosa devi fare tu: niente")
        self.assertEqual(m, "⏳ In attesa: Promozione\nPerché: in attesa dei controlli\nTu: niente")

    def test_land_fermo_un_avviso_solo(self):
        avvisi = []
        fermo = mock.Mock(returncode=1, stdout="", stderr="ERRORE: documentazione")
        with mock.patch.multiple(la, rebase=mock.Mock(return_value=(True, "")), invia=mock.Mock(return_value="r"),
                                 controlla=mock.Mock(return_value="True"), verde_scritto=mock.Mock(return_value=True),
                                 base_ferma=mock.Mock(return_value=True), pubblica=mock.Mock(return_value=fermo)):
            esito = la.lavora("t", avvisa=lambda *a: avvisi.append(a))
        self.assertEqual((esito, avvisi), ("land-fallito", []))


if __name__ == "__main__":
    unittest.main()
