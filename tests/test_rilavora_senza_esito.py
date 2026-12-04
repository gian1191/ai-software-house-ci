import contextlib
import tempfile
import unittest
from pathlib import Path

from tools import rilavora_senza_esito as r

SESSIONE = "Casa-20260101-000000"
RAMO = f"ai-house/{SESSIONE}"


def stato(esito=""):
    riga = f"serie-1-pezzo: finito 2026-01-01 10:00:00 {esito}"
    avvio = "serie-1-pezzo: avviato 2026-01-01 09:00:00"
    return [avvio, riga, avvio, riga]


class RilavoraSenzaEsitoTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cartella = Path(tmp.name).resolve()
        (self.cartella / "serie").mkdir()
        (self.cartella / "serie" / "1-pezzo.txt").write_text("SPIEGAZIONE SEMPLICE: pezzo", encoding="utf-8")
        self.fila("serie/1-pezzo.txt")
        (self.cartella / "fila-serie-1-pezzo.log").write_text(f"Sessione: {SESSIONE}\n", encoding="utf-8")

    def fila(self, *righe):
        (self.cartella / "fila.txt").write_text("\n".join(righe) + "\n", encoding="utf-8")

    def leggi(self, nome):
        return (self.cartella / nome).read_text(encoding="utf-8")

    def test_senza_esito_e_senza_tentativi_va_in_fila_una_volta(self):
        self.assertIn("rilavora-pr-7.txt", r.rilavora(self.cartella, stato(), 7, SESSIONE))
        self.assertTrue(self.leggi("fila.txt").endswith("serie/1-pezzo.txt\nrilavora-pr-7.txt\n"))
        self.assertIn("ORDINE ORIGINALE:\nSPIEGAZIONE SEMPLICE: pezzo", self.leggi("rilavora-pr-7.txt"))
        self.assertEqual(r.rilavora(self.cartella, stato(), 7, SESSIONE), "")

    def test_con_esito_o_con_tentativi_liberi_non_fa_niente(self):
        self.assertEqual(r.rilavora(self.cartella, stato("❌ no"), 7, SESSIONE), "")
        self.assertEqual(r.rilavora(self.cartella, stato()[:2], 7, SESSIONE), "")

    def test_rifacimento_gia_in_fila_o_sessione_ignota(self):
        self.assertEqual(r.rilavora(self.cartella, stato(), 7, "Casa-20260101-0000"), "")
        self.fila("serie/1-pezzo.txt", "serie/1-pezzo-bis.txt")
        self.assertEqual(r.rilavora(self.cartella, stato(), 7, SESSIONE), "")

    def test_non_scrive_fuori_dalla_cartella_degli_ordini(self):
        with tempfile.TemporaryDirectory() as fuori:
            bersaglio = Path(fuori) / "intatto.txt"
            bersaglio.write_text("intatto", encoding="utf-8")
            (self.cartella / "rilavora-pr-7.txt").symlink_to(bersaglio)
            with self.assertRaises(ValueError):
                r.rilavora(self.cartella, stato(), 7, SESSIONE)
            self.assertEqual(bersaglio.read_text(encoding="utf-8"), "intatto")

    def test_riga_di_comando(self):
        (self.cartella / "stato.txt").write_text("\n".join(stato()), encoding="utf-8")
        with contextlib.chdir(self.cartella):
            self.assertEqual(r.main(["x", ".", "stato.txt", "7", RAMO]), 0)
            self.assertEqual(r.main(["x", ".", "manca.txt", "7", RAMO]), 1)
            self.assertEqual(r.main(["x", "..", "stato.txt", "7", RAMO]), 1)
        self.assertEqual(r.main(["x", ".", "stato.txt", "7", "main"]), 2)
        self.assertIn("rilavora-pr-7.txt", self.leggi("fila.txt"))


if __name__ == "__main__":
    unittest.main()
