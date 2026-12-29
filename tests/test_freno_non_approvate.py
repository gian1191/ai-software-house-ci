"""Il freno della fila: tre lavori andati male sugli ultimi sei e la fila si ferma davvero (ordine C92)."""
from __future__ import annotations

import contextlib
import io
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from tools import freno_non_approvate as freno

RADICE = Path(__file__).resolve().parent.parent
ADESSO = datetime(2026, 12, 29, 15, 0, 0)
BENE = "✅ approvato dopo 2 cicli"
MALE = "⚠️ non approvato entro i cicli massimi dopo 6 cicli"

# Le righe di fila-unica.sh che chiamano il freno (lette sul Mac il 29/12/2026), senza l'attesa di 20 minuti:
# conta solo se la risposta stampata è vuota, il codice d'uscita non lo guarda.
FILA = """
STATO=runs/cotti-ordini/fila-stato.txt
freno=$(PYTHONPATH="$2" "$1" -m tools.freno_non_approvate $STATO 2>/dev/null)
if [ -n "$freno" ]; then echo "$freno" > runs/cotti-ordini/fila-ferma.txt; echo FERMA; exit 0; fi
echo AVVIO
"""


def registro(*esiti: str, giorno: str = "2026-12-08") -> list[str]:
    """Un registro finto: per ogni esito una riga «avviato» e una «finito», un'ora dopo l'altra."""
    righe = []
    for n, esito in enumerate(esiti):
        righe += [f"ordine-{n}: avviato {giorno} {n:02d}:00:00", f"ordine-{n}: finito {giorno} {n:02d}:30:00 {esito}".rstrip()]
    return righe


class RegolaTest(unittest.TestCase):
    def test_due_su_sei_non_scatta(self):
        self.assertFalse(freno.scattato(registro(BENE, MALE, BENE, MALE, BENE, BENE)))

    def test_tre_su_sei_scatta(self):
        self.assertTrue(freno.scattato(registro(BENE, MALE, BENE, MALE, BENE, MALE)))

    def test_guarda_solo_gli_ultimi_sei(self):
        self.assertFalse(freno.scattato(registro(MALE, MALE, MALE, BENE, BENE, BENE, BENE, BENE, BENE)))

    def test_interrotto_e_senza_esito_contano_come_andati_male(self):
        self.assertTrue(freno.scattato(registro("⛔ interrotta: tempo scaduto", "", "❌ errore")))

    def test_servizi_non_pronti_e_non_serve_piu_non_contano(self):
        righe = registro(MALE, "❌ Servizi non pronti", "non serve più", MALE, "❌ Servizi non pronti")
        self.assertFalse(freno.scattato(righe))

    def test_registro_vuoto_non_scatta(self):
        self.assertFalse(freno.scattato([]))

    def test_dopo_ripartito_si_ricomincia_a_contare(self):
        righe = [*registro(MALE, MALE, MALE), "RIPARTITO 2026-12-08 12:00:00"]
        self.assertFalse(freno.scattato(righe))
        self.assertTrue(freno.scattato([*righe, *registro(MALE, MALE, MALE, giorno="2026-12-09")]))


class ViaLiberaTest(unittest.TestCase):
    def test_vale_per_le_sessioni_fino_a_quel_momento(self):
        righe = registro(MALE, MALE, MALE)
        self.assertFalse(freno.scattato(righe, datetime(2026, 12, 8, 2, 30, 0)))
        self.assertTrue(freno.scattato([*righe, *registro(MALE, MALE, MALE, giorno="2026-12-09")],
                                       datetime(2026, 12, 8, 2, 30, 0)))

    def test_una_via_libera_piu_vecchia_delle_sessioni_non_toglie_niente(self):
        self.assertTrue(freno.scattato(registro(MALE, MALE, MALE), datetime(2026, 12, 7, 9, 0, 0)))

    def test_legge_l_ultima_data_scritta(self):
        testo = "2026-12-01 08:00 Titolare\n2026-12-29 14:30 Titolare\n"
        self.assertEqual(freno.leggi_via_libera(testo, ADESSO), datetime(2026, 12, 29, 14, 30))
        self.assertEqual(freno.leggi_via_libera("2026-12-29 14:30:15", ADESSO), datetime(2026, 12, 29, 14, 30, 15))

    def test_senza_ora_sbagliata_o_nel_futuro_non_vale(self):
        for testo in ("", "vai pure", "2026-12-29", "2026-13-40 10:00", "2027-01-01 10:00", "2026-12-29 15:01"):
            with self.subTest(testo=testo):
                self.assertIsNone(freno.leggi_via_libera(testo, ADESSO))

    def test_una_riga_nuova_sbagliata_non_fa_valere_quella_vecchia(self):
        self.assertIsNone(freno.leggi_via_libera("2026-12-01 08:00\n2099-01-01 08:00\n", ADESSO))


class ComandoTest(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.base = Path(cartella.name)
        self.enterContext(contextlib.chdir(self.base))  # come la fila: si lancia dalla cartella della casa
        self.stato = self.base / "runs" / "cotti-ordini" / "fila-stato.txt"
        self.stato.parent.mkdir(parents=True)
        self.via = self.base / "runs" / "freno-via-libera.txt"

    def scrivi(self, *esiti: str) -> None:
        self.stato.write_text("\n".join(registro(*esiti)) + "\n", encoding="utf-8")

    def lancia(self, *argomenti: str) -> tuple[int, str, str]:
        fuori, errori = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(fuori), contextlib.redirect_stderr(errori):
            codice = freno.main(list(argomenti), ADESSO)
        return codice, fuori.getvalue(), errori.getvalue()

    def fila(self) -> str:
        esito = subprocess.run(["bash", "-c", FILA, "fila", sys.executable, str(RADICE)], cwd=self.base,
                               env=dict(os.environ), capture_output=True, text=True, check=True, timeout=60)
        return esito.stdout.strip()

    def test_scattato_stampa_una_riga_sola_con_il_conto_e_come_ripartire(self):
        self.scrivi(MALE, BENE, MALE, MALE)
        codice, fuori, errori = self.lancia(str(self.stato))
        self.assertEqual((codice, errori), (0, ""))
        self.assertEqual(len(fuori.splitlines()), 1)
        self.assertIn("3 degli ultimi 4", fuori)
        self.assertIn("runs/freno-via-libera.txt", fuori)

    def test_non_scattato_non_stampa_niente(self):
        self.scrivi(BENE, MALE, MALE, BENE)
        self.assertEqual(self.lancia(str(self.stato)), (0, "", ""))

    def test_registro_mancante_o_vuoto_non_scatta_e_lo_dice(self):
        for prepara in (lambda: None, lambda: self.stato.write_text("", encoding="utf-8"),
                        lambda: (self.stato.unlink(), self.stato.mkdir())):
            prepara()
            codice, fuori, errori = self.lancia(str(self.stato))
            self.assertEqual((codice, fuori), (0, ""))
            self.assertIn("il freno non può contare", errori)

    def test_un_registro_fuori_dalla_cartella_non_si_apre(self):
        self.scrivi(MALE, MALE, MALE)
        with contextlib.chdir(self.via.parent / "cotti-ordini"):
            self.assertIn("fila ferma", self.lancia("fila-stato.txt")[1])
            fuori_cartella = self.base / "altro.txt"
            fuori_cartella.write_text(self.stato.read_text(encoding="utf-8"), encoding="utf-8")
            codice, fuori, errori = self.lancia(str(fuori_cartella))
        self.assertEqual((codice, fuori), (0, ""))
        self.assertIn("il freno non può contare", errori)

    def test_byte_rovinati_non_spengono_il_freno(self):
        self.scrivi(MALE, MALE, MALE)
        self.stato.write_bytes(b"\xff\xfe rovinata\n" + self.stato.read_bytes())
        self.assertIn("fila ferma", self.lancia(str(self.stato))[1])

    def test_via_libera_non_valida_tiene_il_freno_e_lo_spiega(self):
        self.scrivi(MALE, MALE, MALE)
        self.via.write_text("2026-12-29\n", encoding="utf-8")
        self.assertIn("non è valida", self.lancia(str(self.stato))[1])

    def test_senza_argomento_spiega_l_uso(self):
        codice, fuori, errori = self.lancia()
        self.assertEqual((codice, fuori), (2, ""))
        self.assertIn("Uso:", errori)

    def test_lanciato_come_programma(self):
        self.scrivi(MALE, MALE, MALE)
        fuori = io.StringIO()
        with mock.patch.object(sys, "argv", ["freno", str(self.stato)]), contextlib.redirect_stdout(fuori):
            with self.assertRaises(SystemExit) as uscita:
                runpy.run_path(freno.__file__, run_name="__main__")
        self.assertEqual(uscita.exception.code, 0)
        self.assertIn("fila ferma", fuori.getvalue())

    def test_la_fila_vera_si_ferma_e_riparte_con_la_via_libera(self):
        self.scrivi(BENE, MALE, BENE, MALE, BENE, BENE)
        self.assertEqual(self.fila(), "AVVIO")
        self.scrivi(BENE, MALE, BENE, MALE, BENE, MALE)
        self.assertEqual(self.fila(), "FERMA")
        self.assertIn("fila ferma", (self.stato.parent / "fila-ferma.txt").read_text(encoding="utf-8"))
        self.via.write_text("2026-12-08 06:00 Titolare\n", encoding="utf-8")
        self.assertEqual(self.fila(), "AVVIO")


if __name__ == "__main__":
    unittest.main()
