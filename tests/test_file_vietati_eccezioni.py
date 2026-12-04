import unittest

from tools import file_vietati


class FileVietatiEccezioniTest(unittest.TestCase):
    def test_non_modificare_altri_file_con_solo_non_vieta_il_file_da_cambiare(self):
        task = ("Non modificare altri file: solo la riga 435 di orchestrator.py e il file di prove nuovo. "
                "Il valore nel house-config.json locale è già a 900.")
        self.assertEqual(file_vietati.file_vietati(task), [])

    def test_oltre_e_tranne_introducono_eccezioni(self):
        self.assertEqual(file_vietati.file_vietati("Non toccare altri file oltre a tools/a.py."), [])
        self.assertEqual(file_vietati.file_vietati("Non modificare nulla tranne tools/a.py."), [])

    def test_resta_vietato_cio_che_precede_l_eccezione(self):
        self.assertEqual(file_vietati.file_vietati("Non toccare start_house.py, solo tools/a.py."), ["start_house.py"])

    def test_secondo_divieto_sulla_stessa_riga(self):
        task = "Non modificare altri file: solo tools/a.py. Non toccare orchestrator.py."
        self.assertEqual(file_vietati.file_vietati(task), ["orchestrator.py"])

    def test_il_divieto_non_continua_nella_frase_dopo(self):
        task = "Non toccare altro. Attenzione: in tools/workspace.py resta un solo controllo."
        self.assertEqual(file_vietati.file_vietati(task), [])
        task = "Non toccare start_house.py. Prova in file NUOVO: legge tools/visual_office.py."
        self.assertEqual(file_vietati.file_vietati(task), ["start_house.py"])


if __name__ == "__main__":
    unittest.main()
