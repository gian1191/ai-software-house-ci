"""Prove dell'ordine di correzione messo in fila per le segnalazioni nuove."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import segnalazioni_nuove
from tools import segnalazioni_ordine as so
from tools import segnalazioni_voci
from tools.percorsi_ordini import cartella_ordini
from tools.segnalazioni_ordine_testo import PREFISSO, nome_ordine

VOCE = segnalazioni_voci.Voce("python:S3516", "uno", "stesso valore", 4)


class MettiInFilaTest(unittest.TestCase):
    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        self.runs = Path(temporanea.name)
        self.cartella = cartella_ordini(self.runs)
        self.cartella.mkdir(parents=True, exist_ok=True)
        (self.cartella / "fila.txt").write_text("# nota\naltro\n", encoding="utf-8")
        self.nuove = self._finta(mock.patch.object(segnalazioni_nuove, "nuove", return_value=[VOCE]))
        self.scrivi = self._finta(mock.patch.object(so.freno_generatori, "scrivi_ordine", return_value=True))
        self.cima = self._finta(mock.patch.object(so, "in_cima"))

    def _finta(self, patcher):
        finta = patcher.start()
        self.addCleanup(patcher.stop)
        return finta

    def test_sviluppo_scrive_e_mette_in_cima(self):
        nome = so.metti_in_fila("sviluppo", 9, self.runs, "t")
        self.assertTrue(nome.startswith(PREFISSO))
        self.scrivi.assert_called_once()
        self.cima.assert_called_once_with(self.cartella / "fila.txt", nome)

    def test_stesso_elenco_gia_scritto_non_si_ripete(self):
        (self.cartella / nome_ordine("sviluppo", VOCE.testo())).write_text("x", encoding="utf-8")
        self.assertIsNone(so.metti_in_fila("sviluppo", 9, self.runs, "t"))
        self.scrivi.assert_not_called()

    def test_nessuna_segnalazione(self):
        self.nuove.return_value = []
        self.assertIsNone(so.metti_in_fila("sviluppo", 9, self.runs, "t"))
        self.scrivi.assert_not_called()

    def test_freno_nega(self):
        self.scrivi.return_value = False
        self.assertIsNone(so.metti_in_fila("sviluppo", 9, self.runs, "t"))
        self.cima.assert_not_called()

    def test_lavoro_non_approvato_non_fa_nulla(self):
        (self.cartella / "fila-stato.txt").write_text("", encoding="utf-8")
        with mock.patch.object(so.auto, "ordine_approvato", return_value=None):
            self.assertIsNone(so.metti_in_fila("ai-house/x", 9, self.runs, "t"))
        self.nuove.assert_not_called()

    def test_lavoro_approvato_porta_l_originale(self):
        (self.cartella / "fila-stato.txt").write_text("", encoding="utf-8")
        with mock.patch.object(so.auto, "ordine_approvato", return_value="ordine.txt"), \
                mock.patch.object(so.auto, "testo_originale", return_value="lavoro di partenza"):
            nome = so.metti_in_fila("ai-house/x", 9, self.runs, "t")
        self.assertIsNotNone(nome)
        self.assertIn("lavoro di partenza", self.scrivi.call_args[0][2])


if __name__ == "__main__":
    unittest.main()
