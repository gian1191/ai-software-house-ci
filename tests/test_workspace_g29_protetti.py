"""G29: i programmi che scelgono quali lavori vanno al Revisore e alla pubblicazione sono file protetti.

Sono «chi decide quali cause arrivano in aula»: se la casa potesse cambiarli da sola, potrebbe
decidere che un lavoro non ha bisogno del Revisore. Per toccarli serve il sì di Titolare.
"""
import tempfile
import unittest
from pathlib import Path

from tools import workspace

# I sei programmi dell'ordine G29. Se uno esce dall'elenco dei file protetti, questa prova diventa rossa.
SEI_PROGRAMMI = (
    "tools/rami_locali.py",
    "tools/rami_locali_pubblica.sh",
    "tools/ramo_base.py",
    "tools/ramo_in_main.py",
    "tools/unioni_automatiche.sh",
    "tools/sonar_copertura.py",
)


class TestG29ProgrammiProtetti(unittest.TestCase):
    def test_ognuno_e_riconosciuto_come_protetto(self):
        for percorso in SEI_PROGRAMMI:
            with self.subTest(percorso=percorso):
                motivo = workspace.check_path(percorso, workspace.DEFAULT_PROTECTED)
                self.assertIsNotNone(motivo)
                self.assertIn("percorso protetto", motivo)

    def test_anche_scritto_con_le_maiuscole(self):
        # Sul Mac «TOOLS/Ramo_Base.py» è lo stesso file di «tools/ramo_base.py».
        for percorso in SEI_PROGRAMMI:
            with self.subTest(percorso=percorso):
                self.assertIsNotNone(workspace.check_path(percorso.upper(), workspace.DEFAULT_PROTECTED))

    def test_ognuno_e_scritto_per_nome_nell_elenco(self):
        # Non basta un modello largo che li prenda per caso: ognuno è scritto per nome,
        # così chi lo toglie vede subito quale programma resta scoperto.
        mancanti = [p for p in SEI_PROGRAMMI if p not in workspace.DEFAULT_PROTECTED]
        self.assertEqual(mancanti, [], f"usciti da DEFAULT_PROTECTED: {mancanti}")

    def test_un_file_vicino_resta_libero(self):
        # La regola è precisa: un programma accanto, non nell'elenco, si può ancora toccare.
        self.assertIsNone(workspace.check_path("tools/rami_locali_altro.py", workspace.DEFAULT_PROTECTED))
        self.assertIsNone(workspace.check_path("tools/sonar_copertura_note.md", workspace.DEFAULT_PROTECTED))

    def test_la_casa_non_li_salva(self):
        # Il gesto vero: un lavoro della casa che cambia uno dei sei viene fermato prima di scrivere.
        with tempfile.TemporaryDirectory() as cartella:
            for percorso in SEI_PROGRAMMI:
                with self.subTest(percorso=percorso):
                    edit = workspace.Edit(path=percorso, search="", replace="x = 1\n")
                    with self.assertRaises(ValueError) as errore:
                        workspace.apply_edits(Path(cartella), [edit], workspace.DEFAULT_PROTECTED)
                    self.assertIn("protetto", str(errore.exception))
                    self.assertFalse((Path(cartella) / percorso).exists())


if __name__ == "__main__":
    unittest.main()
