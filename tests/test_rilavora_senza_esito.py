import contextlib
import io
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

    def test_lavoro_approvato_che_e_ripartito_non_crea_niente_mentre_gira(self):
        nuovo_avvio = stato("✅ approvato") + ["serie-1-pezzo: avviato 2026-01-01 11:00:00"]
        for motivo in ("manca la documentazione", "test rossi", ""):
            self.assertEqual(r.rilavora(self.cartella, nuovo_avvio, 7, SESSIONE, motivo_blocco=motivo), "")
        self.assertEqual(r.rilavora(self.cartella, nuovo_avvio, 7, SESSIONE,
                                    file_cambiati=["tools/x.py"], codice_verde=True), "")
        self.assertEqual(self.leggi("fila.txt"), "serie/1-pezzo.txt\n")
        self.assertFalse((self.cartella / "documenta-pr-7.txt").exists())
        self.assertFalse((self.cartella / "rilavora-pr-7.txt").exists())

    def test_approvato_e_abbandono_leggono_la_stessa_riga(self):
        nome = "serie-1-pezzo"
        finito_ok = [f"{nome}: avviato 2026-01-01 09:00:00", f"{nome}: finito 2026-01-01 10:00:00 ✅ approvato"]
        self.assertTrue(r.approvato(nome, finito_ok))
        self.assertFalse(r.approvato(nome, finito_ok + [f"{nome}: avviato 2026-01-01 11:00:00"]))
        self.assertTrue(r.in_corso(nome, finito_ok + [f"{nome}: avviato 2026-01-01 11:00:00"]))
        self.assertFalse(r.in_corso(nome, finito_ok))
        # tutte le domande guardano la stessa riga: l'ultima dell'ordine, qualunque sia
        self.assertEqual(r.ultima_riga(nome, finito_ok), finito_ok[-1])
        self.assertEqual(r.ultima_riga("altro", finito_ok), "")

    def test_approvato_all_ultima_riga_con_motivo_di_sola_documentazione_crea_documenta(self):
        stato_ok = stato("✅ approvato")
        self.assertIn("documenta-pr-7.txt", r.rilavora(self.cartella, stato_ok, 7, SESSIONE,
                                                       motivo_blocco="manca la documentazione"))

    def test_riga_di_comando_con_file_cambiati_e_codice_verde(self):
        (self.cartella / "stato.txt").write_text("\n".join(stato("✅ approvato")), encoding="utf-8")
        with contextlib.chdir(self.cartella):
            self.assertEqual(r.main(["x", ".", "stato.txt", "7", RAMO, "--file-cambiati",
                                     "tools/x.py,docs/architettura/y.md", "--codice-verde"]), 0)
        testo = self.leggi("documenta-pr-7.txt")
        self.assertIn("docs/guida/pr-7-novita.md", testo)
        self.assertNotIn("docs/architettura/pr-7-novita.md", testo)
        self.assertIn("File di codice cambiati dalla PR", testo)

    def test_riga_di_comando_opzioni_dopo_il_motivo_e_forma_con_uguale(self):
        (self.cartella / "stato.txt").write_text("\n".join(stato("✅ approvato")), encoding="utf-8")
        with contextlib.chdir(self.cartella):
            self.assertEqual(r.main(["x", ".", "stato.txt", "7", RAMO, "test rossi",
                                     "--file-cambiati=tools/x.py,docs/guida/y.md", "--codice-verde"]), 0)
        self.assertIn("docs/architettura/pr-7-novita.md", self.leggi("documenta-pr-7.txt"))

    def test_riga_di_comando_senza_codice_verde_non_basta(self):
        (self.cartella / "stato.txt").write_text("\n".join(stato("✅ approvato")), encoding="utf-8")
        with contextlib.chdir(self.cartella):
            self.assertEqual(r.main(["x", ".", "stato.txt", "7", RAMO, "--file-cambiati", "tools/x.py"]), 0)
        self.assertFalse((self.cartella / "documenta-pr-7.txt").exists())

    def test_riga_di_comando_opzione_sconosciuta_o_senza_valore(self):
        for extra in (["--boh"], ["--file-cambiati"], ["motivo", "altro"]):
            self.assertEqual(r.main(["x", ".", "stato.txt", "7", RAMO, *extra]), 2, extra)

    # --- C30: un rifacimento finito nel nulla avvisa una volta sola ---
    SESSIONE_RIF = "Casa-20260102-000000"

    def con_rifacimento(self, nome="documenta-pr-7", esito="", volte=2):
        """La fila ha il rifacimento, il suo registro nomina la sessione, e lo stato dice come è andato."""
        (self.cartella / f"{nome}.txt").write_text("rifacimento", encoding="utf-8")
        self.fila("serie/1-pezzo.txt", f"{nome}.txt")
        (self.cartella / f"fila-{nome}.log").write_text(f"Sessione: {self.SESSIONE_RIF}\n", encoding="utf-8")
        riga = f"{nome}: finito 2026-01-02 10:00:00 {esito}"
        avvio = f"{nome}: avviato 2026-01-02 09:00:00"
        return [x for _ in range(volte) for x in (avvio, riga)]

    def avvisi(self):
        file = self.cartella / "runs" / "avvisi" / "rifacimento-fermo.txt"
        return file.read_text(encoding="utf-8").splitlines() if file.is_file() else []

    def test_rifacimento_finito_senza_esito_e_senza_tentativi_avvisa_una_volta_sola(self):
        righe = self.con_rifacimento("documenta-pr-7")
        frase = "PR 7: anche il rifacimento è finito senza risultato, serve una persona"
        self.assertEqual(r.rilavora(self.cartella, righe, 7, self.SESSIONE_RIF), frase)
        self.assertEqual(len(self.avvisi()), 1)
        self.assertIn("PR 7: anche il rifacimento è finito senza risultato", self.avvisi()[0])
        self.assertEqual(r.rilavora(self.cartella, righe, 7, self.SESSIONE_RIF), frase)
        self.assertEqual(len(self.avvisi()), 1, "la riga per la stessa richiesta non si scrive due volte")
        self.assertEqual(self.leggi("fila.txt"), "serie/1-pezzo.txt\ndocumenta-pr-7.txt\n", "niente di nuovo in fila")

    def test_anche_rilavora_non_approvato_e_senza_tentativi_avvisa(self):
        righe = self.con_rifacimento("rilavora-pr-7", esito="non approvato entro i cicli massimi")
        self.assertIn("PR 7: anche il rifacimento", r.rilavora(self.cartella, righe, 7, self.SESSIONE_RIF))
        self.assertEqual(len(self.avvisi()), 1)

    def test_richieste_diverse_hanno_una_riga_ciascuna(self):
        r.rilavora(self.cartella, self.con_rifacimento("documenta-pr-7"), 7, self.SESSIONE_RIF)
        (self.cartella / "fila-documenta-pr-17.log").write_text("Sessione: Casa-20260103-000000\n", encoding="utf-8")
        righe = [f"documenta-pr-17: {x} 2026-01-03 10:00:00" for x in ("avviato", "finito", "avviato", "finito")]
        r.rilavora(self.cartella, righe, 17, "Casa-20260103-000000")
        self.assertEqual(len(self.avvisi()), 2)

    def test_rifacimento_con_ancora_tentativi_non_avvisa(self):
        righe = self.con_rifacimento("documenta-pr-7", volte=1)
        self.assertEqual(r.rilavora(self.cartella, righe, 7, self.SESSIONE_RIF), "")
        self.assertEqual(self.avvisi(), [])

    def test_rifacimento_approvato_o_in_corso_non_avvisa(self):
        self.assertEqual(r.rilavora(self.cartella, self.con_rifacimento("documenta-pr-7", "✅ approvato"), 7,
                                    self.SESSIONE_RIF), "")
        righe = self.con_rifacimento("documenta-pr-7") + ["documenta-pr-7: avviato 2026-01-02 11:00:00"]
        self.assertEqual(r.rilavora(self.cartella, righe, 7, self.SESSIONE_RIF), "")
        self.assertEqual(self.avvisi(), [])

    def test_un_ordine_normale_resta_come_oggi_e_non_scrive_avvisi(self):
        self.assertIn("rilavora-pr-7.txt", r.rilavora(self.cartella, stato(), 7, SESSIONE))
        self.assertEqual(self.avvisi(), [])
        self.assertFalse((self.cartella / "runs").exists())

    def test_l_avviso_non_esce_dalla_cartella(self):
        with tempfile.TemporaryDirectory() as fuori:
            (self.cartella / "runs").symlink_to(fuori)
            with self.assertRaises(ValueError):
                r.rilavora(self.cartella, self.con_rifacimento("documenta-pr-7"), 7, self.SESSIONE_RIF)
            self.assertEqual(list(Path(fuori).iterdir()), [])

    def test_la_riga_di_comando_stampa_la_frase(self):
        righe = self.con_rifacimento("documenta-pr-7")
        (self.cartella / "stato.txt").write_text("\n".join(righe), encoding="utf-8")
        with contextlib.chdir(self.cartella), contextlib.redirect_stdout(io.StringIO()) as uscita:
            self.assertEqual(r.main(["x", ".", "stato.txt", "7", f"ai-house/{self.SESSIONE_RIF}"]), 0)
        self.assertIn("PR 7: anche il rifacimento è finito senza risultato, serve una persona", uscita.getvalue())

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
