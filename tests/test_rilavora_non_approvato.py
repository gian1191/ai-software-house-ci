import contextlib
import tempfile
import unittest
from pathlib import Path

from tools import da_spezzare_elenco, rilavora_senza_esito as r

SESSIONE = "Casa-20260101-000000"
NOME = "git_ora-1_dati"
NO = "⚠️ non approvato entro i cicli massimi dopo 7 cicli (sessione 'x')"


def stato(giri=2, esito=NO):
    return [riga for _ in range(giri)
            for riga in (f"{NOME}: avviato 2026-01-01 09:00:00", f"{NOME}: finito 2026-01-01 10:00:00 {esito}")]


class RilavoraNonApprovatoTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cartella = Path(tmp.name).resolve()
        (self.cartella / "git_ora").mkdir()
        (self.cartella / "git_ora" / "1_dati.txt").write_text("SPIEGAZIONE SEMPLICE: dati", encoding="utf-8")
        self.fila("git_ora/1_dati.txt")
        (self.cartella / f"fila-{NOME}.log").write_text(f"Sessione: {SESSIONE}\n", encoding="utf-8")

    def fila(self, *righe):
        (self.cartella / "fila.txt").write_text("\n".join(righe) + "\n", encoding="utf-8")

    def test_non_approvato_senza_tentativi_va_in_fila_e_non_si_spezza_due_volte(self):
        file = self.cartella / "fila-stato.txt"
        file.write_text("\n".join(stato()) + "\n", encoding="utf-8")
        self.assertIn(NOME, da_spezzare_elenco.da_spezzare(file))
        with contextlib.chdir(self.cartella):
            self.assertEqual(r.main(["x", ".", "fila-stato.txt", "677", f"ai-house/{SESSIONE}"]), 0)
        testo = (self.cartella / "rilavora-pr-677.txt").read_text(encoding="utf-8")
        self.assertIn("senza approvazione", testo)
        self.assertIn(f"{NOME}: non-spezzabile", file.read_text(encoding="utf-8"))
        self.assertEqual(r.motivo_abbandono(NOME, file.read_text(encoding="utf-8").splitlines()), "")

    def test_con_un_tentativo_libero_o_altro_esito_aspetta(self):
        self.assertEqual(r.rilavora(self.cartella, stato(1), 677, SESSIONE), "")
        self.assertEqual(r.rilavora(self.cartella, stato(2, "❌ errore"), 677, SESSIONE), "")

    def test_gia_spezzato_in_fila(self):
        self.fila("git_ora/1_dati.txt", "git-ora-1-dati-spezzato/1-modulo.txt")
        self.assertEqual(r.rilavora(self.cartella, stato(), 677, SESSIONE), "")


if __name__ == "__main__":
    unittest.main()
