import tempfile
import unittest
from pathlib import Path

from tools import main_rosso
from tools.allinea_pr import decidi

SHA = "1a9ddd7dbf39b36646f6c74c273840178bfc1b56"


def esito(testo):
    cartella = tempfile.TemporaryDirectory()
    file = Path(cartella.name) / "suite-su-main.txt"
    file.write_text(testo, encoding="utf-8")
    return cartella, file


class MainRossoTest(unittest.TestCase):
    def test_rosso_sul_commit_attuale(self):
        c, f = esito("2026-11-21 22:50:35 main 1a9ddd7d: suite ROSSO (log: x)\n")
        with c:
            self.assertTrue(main_rosso.main_rosso(f, SHA))

    def test_rosso_ma_main_si_e_mosso(self):
        c, f = esito("2026-11-21 22:50:35 main 1a9ddd7d: suite ROSSO (log: x)\n")
        with c:
            self.assertFalse(main_rosso.main_rosso(f, "b" * 40))

    def test_verde_o_ultimo_verde(self):
        c, f = esito("main 1a9ddd7d: suite ROSSO\nmain 1a9ddd7d: suite VERDE\n")
        with c:
            self.assertFalse(main_rosso.main_rosso(f, SHA))

    def test_file_mancante_o_sha_ignoto(self):
        self.assertFalse(main_rosso.main_rosso(Path("/non/esiste.txt"), SHA))
        c, f = esito("main 1a9ddd7d: suite ROSSO\n")
        with c:
            self.assertFalse(main_rosso.main_rosso(f, ""))

    def test_decidi_aspetta_con_main_rosso_senza_tentativi(self):
        azione, motivo = decidi(2, False, True, main_rosso=True)
        self.assertEqual(azione, "lascia")
        self.assertIn("main", motivo)

    def test_decidi_unisce_se_main_non_e_rosso(self):
        self.assertEqual(decidi(2, False, True, main_rosso=False)[0], "unisci")

    def test_decidi_chiude_anche_con_main_rosso(self):
        self.assertEqual(decidi(0, False, True, main_rosso=True)[0], "chiudi")


if __name__ == "__main__":
    unittest.main()
