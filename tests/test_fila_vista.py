import datetime
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import fila_prossimo, fila_vista, ordine_semplice, spezzatore, spezzatore_tetto

TROPPI = "SALTATO 2026-12-03 11:27:26 L'ordine cita 6 file diversi (massimo 5): spezzalo."
SEI_CON_DOCUMENTI = "SPIEGAZIONE SEMPLICE: prova. tools/a.py tests/test_a.py docs/a.md docs/b.md docs/c.md docs/d.md"


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.runs = Path(tmp.name) / "runs"
        self.cartella = self.runs / "cotti-ordini"
        self.cartella.mkdir(parents=True)

    def scrivi(self, fila, stato, testi=None):
        (self.cartella / "fila.txt").write_text("\n".join(fila) + "\n", encoding="utf-8")
        (self.cartella / "fila-stato.txt").write_text("\n".join(stato) + "\n", encoding="utf-8")
        for riga in fila:
            if not riga.startswith("#"):
                (self.cartella / riga).write_text((testi or {}).get(riga, "SPIEGAZIONE SEMPLICE: prova. x"), encoding="utf-8")


class VistaTest(Base):
    def test_solo_cio_che_parte_sta_in_coda(self):
        self.scrivi(
            ["diviso.txt", "bocciato.txt", "saltato.txt", "riprova.txt", "nuovo.txt", "rilavora-x.txt", "freno.txt",
             "fatto.txt", "main.txt", "appeso.txt", "altro.txt"],
            ["diviso: spezzato spezzato in 2 ordini",
             "bocciato: avviato 2026-12-01 10:00:00", "bocciato: finito 2026-12-01 11:00:00 ⚠️ non approvato",
             "bocciato: avviato 2026-12-01 12:00:00", "bocciato: finito 2026-12-01 13:00:00 ⚠️ non approvato",
             "saltato: SALTATO 2026-12-03 06:37:31 bocciato troppe volte, va spezzato",
             "riprova: avviato 2026-12-02 10:00:00", "riprova: finito 2026-12-02 11:00:00 ⚠️ non approvato",
             "freno: SALTATO 2026-12-03 06:37:31 freno serie, bocciati",
             "fatto: avviato 2026-12-02 12:00:00", "fatto: finito 2026-12-02 13:00:00 ✅ approvato",
             "appeso: avviato 2026-11-23 09:00:00",
             "altro: boh",
             "tolto: avviato 2026-12-05 10:00:00"],
            {"main.txt": "crea tools/gia.py"})
        (self.runs.parent / "tools").mkdir()
        (self.runs.parent / "tools" / "gia.py").write_text("", encoding="utf-8")
        (self.cartella / "tolto.txt").write_text("SPIEGAZIONE SEMPLICE: gira adesso. x", encoding="utf-8")
        voci = fila_vista.elenco(self.runs, viva=True)
        per_stato = {s: [v["nome"] for v in voci if v["stato"] == s] for s in ("in corso", "in coda", "da riprovare", "fermo", "finito")}
        self.assertEqual(per_stato["in corso"], ["tolto"])
        self.assertEqual(voci[0]["descrizione"], "gira adesso")
        self.assertEqual(voci[1]["nome"], "rilavora-x")
        self.assertEqual(per_stato["in coda"], ["rilavora-x", "nuovo"])
        self.assertEqual(sorted(per_stato["da riprovare"]), ["freno", "riprova"])
        self.assertEqual(per_stato["fermo"], ["bocciato", "saltato", "appeso", "altro"])
        self.assertEqual(per_stato["finito"], ["fatto"])
        motivi = {v["nome"]: v["motivo"] for v in voci if v["stato"] == "fermo"}
        self.assertIn("Bocciato", motivi["bocciato"])
        self.assertEqual(motivi["saltato"], "Saltato: bocciato troppe volte, va spezzato")
        self.assertIn("mai chiuso", motivi["appeso"])
        self.assertIn("non lo rilancia", motivi["altro"])

    def test_l_ordine_in_corso_della_fila_resta_in_testa(self):
        self.scrivi(["nuovo.txt", "gira.txt"], ["gira: avviato 2026-12-05 10:00:00"])
        voci = fila_vista.elenco(self.runs, viva=True)
        self.assertEqual([(v["nome"], v["stato"]) for v in voci], [("gira", "in corso"), ("nuovo", "in coda")])

    def test_file_mancante_e_percorso_fuori(self):
        self.scrivi([], [])
        for ordine in ("manca.txt", "../../fuori.txt"):
            self.assertEqual(fila_vista.sorte({"nome": "x", "ordine": ordine, "stato": "in coda"}, [], self.runs),
                             ("fermo", "Manca il file dell'ordine"))

    def test_senza_stato_e_senza_file(self):
        with mock.patch.object(fila_vista.fila_casa, "casa_viva", return_value=False):
            self.assertEqual(fila_vista.elenco(self.runs), [])


class RiammessiTest(Base):
    def test_i_documenti_non_contano(self):
        self.assertIsNone(ordine_semplice.messaggio(SEI_CON_DOCUMENTI))
        self.assertTrue(ordine_semplice.riammesso("a", SEI_CON_DOCUMENTI, ["a: " + TROPPI]))
        self.assertFalse(ordine_semplice.riammesso("a", SEI_CON_DOCUMENTI, []))

    def test_la_fila_rilancia_il_riammesso(self):
        self.scrivi(["a.txt", "sparito.txt"], ["sparito: " + TROPPI, "a: " + TROPPI], {"a.txt": SEI_CON_DOCUMENTI})
        (self.cartella / "sparito.txt").unlink()
        fila, stato = self.cartella / "fila.txt", self.cartella / "fila-stato.txt"
        fila.write_text("sparito.txt\na.txt\n", encoding="utf-8")
        with mock.patch.object(fila_prossimo.percorso_sicuro, "dentro", side_effect=Path), \
                mock.patch("builtins.print") as stampa:
            self.assertEqual(fila_prossimo.main(["x", str(fila), str(stato)]), 0)
        stampa.assert_called_once_with("a.txt")

    def test_lo_spezzatore_sceglie(self):
        self.scrivi(["lungo.txt", "rilavora-y.txt", "a.txt"], ["a: " + TROPPI], {"a.txt": SEI_CON_DOCUMENTI})
        (self.cartella / "archiviato.txt").write_text("x", encoding="utf-8")
        righe = ["a: " + TROPPI]
        nomi = ["lungo", "archiviato", "rilavora-y", "a"]
        self.assertEqual(spezzatore.scegli(nomi, self.cartella, righe), ["rilavora-y", "lungo"])
        tetto = self.cartella / "spezzatore-tetto"
        spezzatore_tetto.registra_fallito(tetto, "rilavora-y")
        self.assertEqual(spezzatore.scegli(nomi, self.cartella, righe), ["lungo", "rilavora-y"])
        for _ in range(2):
            spezzatore_tetto.registra_fallito(tetto, "rilavora-y")
        self.assertEqual(spezzatore.scegli(nomi, self.cartella, righe), ["lungo"])
        domani = datetime.date.today() + datetime.timedelta(days=1)
        self.assertEqual(spezzatore_tetto.falliti(tetto, "rilavora-y", domani), 0)

    def test_il_giro_segna_i_fallimenti(self):
        self.scrivi(["lungo.txt"], [])
        stato = self.cartella / "fila-stato.txt"
        with mock.patch.object(spezzatore.percorso_sicuro, "dentro", side_effect=lambda p, *a: Path(p)), \
                mock.patch.object(spezzatore.da_spezzare_elenco, "da_spezzare", return_value=["lungo"]), \
                mock.patch.object(spezzatore, "giro", return_value=[("lungo", "non spezzato (troppo lungo)")]), \
                mock.patch("builtins.print"):
            spezzatore.main(["x", "--modello", str(self.cartella), str(stato)])
        self.assertEqual(spezzatore_tetto.falliti(self.cartella / "spezzatore-tetto", "lungo"), 1)


if __name__ == "__main__":
    unittest.main()
