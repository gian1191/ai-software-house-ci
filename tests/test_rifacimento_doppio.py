import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from tools import rifacimento_doppio as d
from tools import rilavora_senza_esito

SESSIONE = "Casa-20260101-000000"
PIEZZO = "rilavora-pr-245-spezzato/1-dizionario.txt"
CORPO_681 = ("SPIEGAZIONE SEMPLICE: la PR 681 non è entrata in sviluppo perché: manca la documentazione.\n"
             "ORDINE ORIGINALE DELLA PR 681:\nTask: Rifare PR 245\n"
             f"Ordine della casa: non indicato (ramo ai-house/{SESSIONE}).\n<details>Rifare PR 999</details>")


class RifacimentoDoppioTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cartella = Path(tmp.name).resolve()
        self.scrivi(PIEZZO, "È il primo di tre passi per rifare la PR 245.")
        self.scrivi("rilavora-pr-681.txt", CORPO_681)
        self.scrivi("fila-rilavora-pr-245.log", f"Sessione: {SESSIONE}\n")
        self.scrivi("prima.txt", f"# nota\n{PIEZZO}\n")
        self.scrivi("fila.txt", f"# nota\n{PIEZZO}\nrilavora-pr-681.txt\n")
        self.scrivi("fila-stato.txt", "rilavora-pr-245: spezzato spezzato in 1 ordini\n")

    def scrivi(self, nome, testo):
        file = self.cartella / nome
        file.parent.mkdir(exist_ok=True)
        file.write_text(testo, encoding="utf-8")

    def leggi(self, nome):
        return (self.cartella / nome).read_text(encoding="utf-8")

    def test_origini_senza_i_log(self):
        self.assertEqual(d.origini(CORPO_681), {681, 245})

    def test_ritira_solo_il_nuovo_doppione(self):
        with contextlib.chdir(self.cartella), contextlib.redirect_stdout(io.StringIO()) as uscita:
            self.assertEqual(d.main(["x", ".", "prima.txt"]), 0)
        self.assertIn("rilavora-pr-681.txt non accodato", uscita.getvalue())
        self.assertEqual(self.leggi("fila.txt"), f"# nota\n{PIEZZO}\n")
        self.assertIn(PIEZZO, self.leggi(d.DOPPIONI))
        self.assertEqual(d.ritira(self.cartella, self.leggi("prima.txt")), [])

    def test_resta_se_l_altro_lavoro_non_e_piu_in_attesa(self):
        self.scrivi("fila-stato.txt", "rilavora-pr-245-spezzato-1-dizionario: finito 2026-01-01 ✅ approvato\n")
        self.assertEqual(d.ritira(self.cartella, self.leggi("prima.txt")), [])
        self.assertIn("rilavora-pr-681.txt", self.leggi("fila.txt"))

    def test_ordine_in_corso_e_ordine_originale_in_attesa(self):
        self.assertTrue(d.in_attesa("a", ["a: avviato 2026-01-01 10:00:00"]))
        self.assertEqual(d.doppione(self.cartella, 7, "", ["serie/1.txt"], [], "serie-1"), "serie/1.txt")
        self.assertEqual(d.doppione(self.cartella, 7, "", ["manca.txt", "rilavora-pr-7.txt"], [], ""), "")

    def test_il_rifacimento_di_un_pezzo_non_e_doppione_dei_fratelli(self):
        sorgente = "rilavora-pr-245-spezzato-2-chiavi"
        self.assertEqual(d.doppione(self.cartella, 690, "Rifare PR 245", [PIEZZO], [], sorgente), "")

    def test_due_nuovi_uguali_ne_resta_uno(self):
        self.scrivi("rilavora-pr-682.txt", "Rifare PR 245")
        self.scrivi("fila.txt", "rilavora-pr-681.txt\nrilavora-pr-682.txt\n")
        self.assertEqual(len(d.ritira(self.cartella, "")), 1)
        self.assertEqual(self.leggi("fila.txt"), "rilavora-pr-681.txt\n")

    def test_rilavora_senza_esito_non_accoda_il_doppione(self):
        self.scrivi("serie/1.txt", "SPIEGAZIONE SEMPLICE: Rifare PR 245")
        self.scrivi("fila.txt", f"serie/1.txt\n{PIEZZO}\n")
        self.scrivi("fila-serie-1.log", "Sessione: S-1\n")
        stato = ["serie-1: avviato 2026-01-01 09:00:00", "serie-1: finito 2026-01-01 10:00:00"] * 2
        self.assertEqual(rilavora_senza_esito.rilavora(self.cartella, stato, 700, "S-1"), "")
        self.assertFalse((self.cartella / "rilavora-pr-700.txt").exists())

    def test_riga_di_comando_sbagliata(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(d.main(["x"]), 2)
            self.assertEqual(d.main(["x", "/etc", "/etc/hosts"]), 1)
        self.assertEqual(d.ordine_della_sessione(self.cartella, "nessuna"), "")


if __name__ == "__main__":
    unittest.main()
