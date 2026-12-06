"""Test per tools/precontrollo_ordine.py — controllo preventivo sui file dichiarati esistenti."""
import tempfile
import unittest
from pathlib import Path

from tools import precontrollo_ordine


class PrecontrolloOrdineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.radice = Path(self.tmp.name)
        (self.radice / "tools").mkdir()
        (self.radice / "tools" / "esistente.py").write_text("# c'è\n")
        (self.radice / "skills").mkdir()
        (self.radice / "skills" / "mia_skill.md").write_text("# skill\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_percorsi_dati_per_esistenti_trova_percorsi_dopo_marcatore(self):
        testo = "Modifica tools/esistente.py che esiste già e usa skills/mia_skill.md già presente"
        percorsi = precontrollo_ordine.percorsi_dati_per_esistenti(testo)
        self.assertEqual(percorsi, ["tools/esistente.py", "skills/mia_skill.md"])

    def test_percorsi_dati_per_esistenti_ignora_senza_marcatore(self):
        testo = "Modifica tools/esistente.py e aggiungi una funzione"
        percorsi = precontrollo_ordine.percorsi_dati_per_esistenti(testo)
        self.assertEqual(percorsi, [])

    def test_percorsi_dati_per_esistenti_niente_doppi(self):
        testo = "tools/a.py esiste già e tools/a.py già presente"
        percorsi = precontrollo_ordine.percorsi_dati_per_esistenti(testo)
        self.assertEqual(percorsi, ["tools/a.py"])

    def test_file_mancanti_restituisce_solo_quelli_assenti(self):
        testo = "tools/esistente.py esiste già e tools/mancante.py già presente"
        mancanti = precontrollo_ordine.file_mancanti(testo, self.radice)
        self.assertEqual(mancanti, ["tools/mancante.py"])

    def test_file_mancanti_lista_vuota_se_tutti_presenti(self):
        testo = "tools/esistente.py esiste già"
        mancanti = precontrollo_ordine.file_mancanti(testo, self.radice)
        self.assertEqual(mancanti, [])

    def test_messaggio_vuoto_se_niente_mancanti(self):
        self.assertEqual(precontrollo_ordine.messaggio([]), "")

    def test_messaggio_elenco_se_mancanti(self):
        msg = precontrollo_ordine.messaggio(["tools/a.py", "skills/b.md"])
        self.assertIn("tools/a.py", msg)
        self.assertIn("skills/b.md", msg)
        self.assertIn("Prima di cominciare", msg)


if __name__ == "__main__":
    unittest.main()
