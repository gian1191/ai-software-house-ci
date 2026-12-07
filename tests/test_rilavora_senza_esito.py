import contextlib
import tempfile
import unittest
from pathlib import Path

from tools import doc_obbligatoria, rifacimento_doppio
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

    def test_lavoro_buono_fermo_solo_per_la_documentazione_scrive_documenta(self):
        esito = r.rilavora(self.cartella, stato("✅ approvato"), 7, SESSIONE, motivo_blocco="manca la documentazione")
        self.assertIn("documenta-pr-7.txt", esito)
        self.assertTrue(self.leggi("fila.txt").endswith("serie/1-pezzo.txt\ndocumenta-pr-7.txt\n"))
        self.assertFalse((self.cartella / "rilavora-pr-7.txt").exists())
        self.assertIn("docs/guida/pr-7-novita.md", self.leggi("documenta-pr-7.txt"))
        # chiamata due volte: un solo ordine in fila, e niente rilavora accanto
        self.assertEqual(r.rilavora(self.cartella, stato("✅ approvato"), 7, SESSIONE,
                                    motivo_blocco="manca la documentazione"), "")
        self.assertEqual(r.rilavora(self.cartella, stato(), 7, SESSIONE), "")
        self.assertEqual(self.leggi("fila.txt").count("-pr-7.txt"), 1)

    def test_documentazione_dai_file_cambiati_con_codice_verde(self):
        esito = r.rilavora(self.cartella, stato("✅ approvato"), 7, SESSIONE,
                           file_cambiati=["tools/x.py", "docs/architettura/x.md"], codice_verde=True)
        self.assertIn("documenta-pr-7.txt", esito)
        testo = self.leggi("documenta-pr-7.txt")
        self.assertIn("docs/guida/pr-7-novita.md", testo)
        self.assertNotIn("docs/architettura/pr-7-novita.md", testo)

    def test_documenti_citati_nell_ordine_non_contano_come_fatti(self):
        (self.cartella / "serie" / "1-pezzo.txt").write_text(
            "SPIEGAZIONE SEMPLICE: pezzo in tools/x.py, aggiorna docs/guida/x.md", encoding="utf-8")
        for motivo in ("manca la guida", doc_obbligatoria.manca_documentazione(["tools/x.py", "docs/architettura/a"])[0]):
            self.fila("serie/1-pezzo.txt")
            self.assertIn("documenta-pr-7.txt", r.rilavora(self.cartella, stato("✅ approvato"), 7, SESSIONE,
                                                            motivo_blocco=motivo))
            testo = self.leggi("documenta-pr-7.txt")
            self.assertIn("docs/guida/pr-7-novita.md", testo)
            self.assertIn("- tools/x.py", testo)
            self.assertNotIn("- docs/guida/x.md", testo)

    def test_codice_rosso_o_documenti_presenti_non_bastano(self):
        self.assertEqual(r.rilavora(self.cartella, stato("✅ approvato"), 7, SESSIONE,
                                    file_cambiati=["tools/x.py"], codice_verde=False), "")
        self.assertEqual(r.rilavora(self.cartella, stato("✅ approvato"), 7, SESSIONE,
                                    file_cambiati=["tools/x.py", "docs/guida/a.md", "docs/architettura/a.md"],
                                    codice_verde=True), "")
        self.assertEqual(r.rilavora(self.cartella, stato("✅ approvato"), 7, SESSIONE,
                                    motivo_blocco="senza documentazione di test"), "")

    def test_prove_rosse_resta_rilavora_come_oggi(self):
        self.assertIn("rilavora-pr-7.txt", r.rilavora(self.cartella, stato(), 7, SESSIONE, motivo_blocco="test rossi"))
        self.assertFalse((self.cartella / "documenta-pr-7.txt").exists())
        self.assertEqual(r.rilavora(self.cartella, stato("✅ approvato"), 7, SESSIONE, motivo_blocco="test rossi"), "")

    def test_lavoro_non_approvato_si_rifà_anche_se_manca_solo_la_documentazione(self):
        esito = r.rilavora(self.cartella, stato(), 7, SESSIONE, motivo_blocco="manca la documentazione")
        self.assertIn("rilavora-pr-7.txt", esito)
        self.assertFalse((self.cartella / "documenta-pr-7.txt").exists())

    def test_documenta_gia_in_fila_ferma_anche_il_rifacimento(self):
        (self.cartella / "documenta-pr-7.txt").write_text("x", encoding="utf-8")
        self.fila("serie/1-pezzo.txt", "documenta-pr-7.txt")
        self.assertEqual(r.rilavora(self.cartella, stato(), 7, SESSIONE), "")

    def test_rilavora_aggiunto_da_fuori_dopo_documenta_e_un_doppione(self):
        (self.cartella / "fila-stato.txt").write_text("\n".join(stato("✅ approvato")) + "\n", encoding="utf-8")
        r.rilavora(self.cartella, stato("✅ approvato"), 7, SESSIONE, motivo_blocco="manca la documentazione")
        prima = self.leggi("fila.txt")
        (self.cartella / "rilavora-pr-7.txt").write_text(f"La PR 7 non è entrata (ramo {RAMO})", encoding="utf-8")
        (self.cartella / "fila.txt").write_text(prima + "rilavora-pr-7.txt\n", encoding="utf-8")
        self.assertEqual(len(rifacimento_doppio.ritira(self.cartella, prima)), 1)
        self.assertEqual(self.leggi("fila.txt"), prima)

    def test_riga_di_comando_con_motivo(self):
        (self.cartella / "stato.txt").write_text("\n".join(stato("✅ approvato")), encoding="utf-8")
        with contextlib.chdir(self.cartella):
            self.assertEqual(r.main(["x", ".", "stato.txt", "7", RAMO, "Manca la documentazione."]), 0)
        self.assertIn("documenta-pr-7.txt", self.leggi("fila.txt"))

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
