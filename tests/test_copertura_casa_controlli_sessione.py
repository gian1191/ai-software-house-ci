import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools", "hooks"))
import casa_controlli


def scrivi(cartella, nome, corpo):
    with open(os.path.join(cartella, nome), "w", encoding="utf-8") as f:
        f.write(corpo)


AVVISA = "import json\nprint(json.dumps({'systemMessage': 'attenzione'}))\n"


class TestEseguiHookRari(unittest.TestCase):
    def test_json_senza_campi_noti_non_da_messaggio(self):
        with tempfile.TemporaryDirectory() as d:
            scrivi(d, "h.py", "print('{\"altro\": 1}')\n")
            self.assertIsNone(casa_controlli.esegui_hook(os.path.join(d, "h.py"), {}, d))
            scrivi(d, "h2.py", "print('{\"systemMessage\": \"  \"}')\n")
            self.assertIsNone(casa_controlli.esegui_hook(os.path.join(d, "h2.py"), {}, d))


class TestControllaSessione(unittest.TestCase):
    def test_cartella_senza_script_non_da_messaggi(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(casa_controlli.controlla_sessione(d, d, []), [])

    def test_tutti_e_quattro_gli_hook_avvisano(self):
        with tempfile.TemporaryDirectory() as hook, tempfile.TemporaryDirectory() as cwd:
            for nome in ("lavoro_non_salvato", "pulizia_rami", "documentazione", "testi_italiano"):
                scrivi(hook, nome + ".py", AVVISA)
            scrivi(cwd, "nota.txt", "ciao")
            messaggi = casa_controlli.controlla_sessione(cwd, hook, ["nota.txt", "manca.txt", "x.py"])
        nomi = [m[0] for m in messaggi]
        self.assertEqual(nomi, ["lavoro_non_salvato", "pulizia_rami", "documentazione", "testi_italiano"])
        self.assertTrue(all(m[1] == "avvisa" for m in messaggi))

    def test_file_txt_non_leggibile_si_salta(self):
        with tempfile.TemporaryDirectory() as hook, tempfile.TemporaryDirectory() as cwd:
            scrivi(hook, "testi_italiano.py", AVVISA)
            with open(os.path.join(cwd, "bin.txt"), "wb") as f:
                f.write(b"\xff\xfe\x00")
            self.assertEqual(casa_controlli.controlla_sessione(cwd, hook, ["bin.txt"]), [])


if __name__ == "__main__":
    unittest.main()
