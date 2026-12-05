import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from tools import da_spezzare_elenco, fila_ripresa, ordine_da_eseguire, spezza_dopo_bocciature

ORA = datetime(2026, 12, 5, 12, 0, 0)


def senza_tentativi(nome, giorno="2026-12-01"):
    return [f"{nome}: avviato {giorno} 01:00:00", f"{nome}: finito {giorno} 01:30:00 ",
            f"{nome}: avviato {giorno} 02:00:00", f"{nome}: finito {giorno} 02:30:00 "]


class TestFilaRipresa(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cartella = Path(tmp.name).resolve() / "runs" / "cotti-ordini"
        self.cartella.mkdir(parents=True)
        self.stato = self.cartella / "fila-stato.txt"

    def prepara(self, ordini, righe):
        for nome in ordini:
            (self.cartella / f"{nome}.txt").write_text("fai una cosa", encoding="utf-8")
        (self.cartella / "fila.txt").write_text("".join(f"{n}.txt\n" for n in ordini), encoding="utf-8")
        self.stato.write_text("".join(f"{r}\n" for r in righe), encoding="utf-8")

    def righe(self):
        return self.stato.read_text(encoding="utf-8").splitlines()

    def fila(self):
        return (self.cartella / "fila.txt").read_text(encoding="utf-8")

    def test_senza_tentativi_torna_in_coda_con_tentativi_nuovi(self):
        self.prepara(["a"], senza_tentativi("a"))
        fila_ripresa.passo(self.cartella, ORA)
        self.assertIn("a: ripresa 2026-12-05 12:00:00", self.righe()[-1])
        self.assertTrue(ordine_da_eseguire.da_eseguire("a", self.righe(), 2))
        dopo = self.righe() + ["a: avviato 2026-12-05 13:00:00", "a: finito 2026-12-05 13:30:00 "]
        self.assertTrue(ordine_da_eseguire.da_eseguire("a", dopo, 2))

    def test_interrotto_vecchio_torna_in_coda(self):
        self.prepara(["a", "b"], ["a: avviato 2026-12-01 01:00:00", "b: avviato 2026-12-01 02:00:00",
                                  "b: finito 2026-12-01 02:30:00 ✅ approvato"])
        fila_ripresa.passo(self.cartella, ORA)
        self.assertIn("a: ripresa", self.righe()[-1])

    def test_appena_finito_aspetta(self):
        self.prepara(["a"], senza_tentativi("a", "2026-12-05")[:3] + ["a: finito 2026-12-05 11:30:00 "])
        self.assertEqual([], fila_ripresa.passo(self.cartella, ORA))

    def test_tetto_per_giro_e_per_giorno(self):
        nomi = ["a", "b", "c"]
        righe = [r for n in nomi for r in senza_tentativi(n)]
        self.prepara(nomi, righe)
        self.assertEqual(fila_ripresa.PER_GIRO, len(fila_ripresa.passo(self.cartella, ORA)))
        piene = righe + [f"x{i}: ripresa 2026-12-05 09:00:00" for i in range(fila_ripresa.PER_GIORNO)]
        self.prepara(nomi, piene)
        self.assertEqual([], fila_ripresa.passo(self.cartella, ORA))

    def test_riprese_esaurite_va_allo_spezzatore_e_non_si_ripete(self):
        righe = ["a: ripresa 2026-12-01 00:00:00", "a: ripresa 2026-12-01 00:30:00", *senza_tentativi("a")]
        self.prepara(["a"], righe)
        fila_ripresa.passo(self.cartella, ORA)
        self.assertIn("riprese esaurite", self.righe()[-1])
        self.assertEqual(["a"], da_spezzare_elenco.da_spezzare(self.stato))
        self.assertEqual([], fila_ripresa.passo(self.cartella, ORA))

    def test_fermo_da_troppo_tempo_si_archivia_con_copia(self):
        self.prepara(["a"], ["a: SALTATO 2026-11-01 00:00:00 riprese esaurite, va spezzato"])
        fila_ripresa.passo(self.cartella, ORA)
        self.assertNotIn("a.txt", self.fila())
        self.assertTrue((self.cartella / "archivio-ordini-inutili-20261205" / "a.txt").is_file())
        self.assertIn("non serve più", self.righe()[-1])

    def test_riga_senza_file_esce_dalla_fila(self):
        self.prepara([], ["a: finito 2026-12-01 02:30:00 "])
        (self.cartella / "fila.txt").write_text("a.txt\n", encoding="utf-8")
        fila_ripresa.passo(self.cartella, ORA)
        self.assertNotIn("a.txt", self.fila())

    def test_approvati_e_nuovi_non_si_toccano(self):
        self.prepara(["a", "b"], ["a: avviato 2026-12-01 01:00:00", "a: finito 2026-12-01 02:00:00 ✅ approvato"])
        self.assertEqual([], fila_ripresa.passo(self.cartella, ORA))

    def test_non_approvata_conta_come_bocciatura(self):
        riga = "a: finito 2026-12-04 17:20:29 ⚠️ Troppi passaggi nel ciclo: sessione chiusa come non approvata."
        self.assertEqual("spezza", spezza_dopo_bocciature.azione("a", [riga, riga]))


if __name__ == "__main__":
    unittest.main()
