"""Prove delle fasi di pulizia_tutta e della coda di pubblicazione con dati finti."""
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools import coda_pubblicazione as coda
from tools import pulizia_tutta as pt


class FasiTest(unittest.TestCase):
    cwd = Path("/finto")

    def test_pr_superate_solo_se_si_applica(self):
        self.assertEqual(pt._fase_pr_superate(self.cwd, "20261127", False, None), [])
        with mock.patch.object(pt.pulizia_superate, "passo", return_value=["una"]) as passo, \
                mock.patch.object(pt.pulizia_automatica, "registra") as registra:
            self.assertEqual(pt._fase_pr_superate(self.cwd, "20261127", True, None), ["una"])
        passo.assert_called_once()
        registra.assert_called_once_with(self.cwd, ["una"])

    def test_rami_e_pr_mostra_oppure_esegue(self):
        lavori = [{"pr": 5, "ramo": "a", "motivo": "m1"}, {"ramo": "b", "motivo": "m2"}]
        with mock.patch.object(pt.pulizia_automatica, "piano", return_value=lavori):
            righe = pt._fase_rami_e_pr(self.cwd, "o", False, None)
        self.assertEqual(righe, ["Toglierei la PR #5 e il ramo a: m1.", "Toglierei il ramo b: m2."])
        with mock.patch.object(pt.pulizia_automatica, "piano", return_value=lavori), \
                mock.patch.object(pt.pulizia_automatica, "esegui", return_value=["fatto"]) as esegui:
            self.assertEqual(pt._fase_rami_e_pr(self.cwd, "o", True, None), ["fatto"])
        esegui.assert_called_once_with(lavori, self.cwd)
        with mock.patch.object(pt.pulizia_automatica, "piano", return_value=[]):
            self.assertEqual(pt._fase_rami_e_pr(self.cwd, "o", True, None), [])

    def test_promozione_solo_se_si_applica_e_registra(self):
        self.assertEqual(pt._fase_promozione(self.cwd, "o", False, None), [])
        with mock.patch.object(pt.promozione_giro, "passo", return_value=["promosso"]) as passo, \
                mock.patch.object(pt.pulizia_automatica, "registra") as registra:
            self.assertEqual(pt._fase_promozione(self.cwd, "o", True, None), ["promosso"])
        passo.assert_called_once_with(self.cwd)
        registra.assert_called_once_with(self.cwd, ["promosso"])

    def test_fasi_rami_locali_e_inutili_passano_applica(self):
        for nome, modulo in (("_fase_rami_locali", "pulizia_rami_locali"), ("_fase_rami_inutili", "pulizia_rami_inutili")):
            for applica in (False, True):
                with self.subTest(nome, applica=applica), mock.patch.object(getattr(pt, modulo), "passo", return_value=["r"]) as passo:
                    self.assertEqual(getattr(pt, nome)(self.cwd, "o", applica, None), ["r"])
                passo.assert_called_once_with(self.cwd, applica=applica)

    def test_cartelle_runs_mostra_oppure_toglie(self):
        with mock.patch.object(pt.pulizia_runs, "piano_runs", return_value=["a", "b"]):
            self.assertEqual(pt._fase_cartelle_runs(self.cwd, "o", False, None),
                             ["Toglierei la cartella runs/a.", "Toglierei la cartella runs/b."])
        with mock.patch.object(pt.pulizia_runs, "piano_runs", return_value=["a"]), \
                mock.patch.object(pt.pulizia_runs, "esegui_runs", return_value=["Tolgo la cartella runs/a."]) as esegui:
            self.assertEqual(pt._fase_cartelle_runs(self.cwd, "o", True, None), ["Tolgo la cartella runs/a."])
        self.assertEqual(esegui.call_args.args[:2], (["a"], self.cwd))
        with mock.patch.object(pt.pulizia_runs, "piano_runs", return_value=[]), \
                mock.patch.object(pt.pulizia_runs, "esegui_runs") as esegui:
            self.assertEqual(pt._fase_cartelle_runs(self.cwd, "o", True, None), [])
        esegui.assert_not_called()

    def test_non_pronti_passa_applica(self):
        for applica in (False, True):
            with mock.patch.object(pt.pulizia_non_pronti, "passo", return_value=["r"]) as passo:
                self.assertEqual(pt._fase_non_pronti(self.cwd, "oggi", applica, None), ["r"])
            passo.assert_called_once_with(self.cwd, "oggi", applica=applica)

    def test_elenco_fasi_ha_promozione_rami_archivia_e_tetto(self):
        nomi = [n for n, _ in pt.FASI]
        for atteso in ("promozione", "rami locali già in main", "rami locali inutili", "sessioni da archiviare", "tetto di runs/",
                        "cartelle runs/ senza ramo", "ordini non pronti", "PR superate", "cestino vecchio", "ordini già in main"):
            self.assertIn(atteso, nomi)
        self.assertEqual(nomi[0], "promozione")

    def test_le_altre_fasi_passano_i_parametri(self):
        for nome, modulo, funzione in (("_fase_sessioni_superate", "pulizia_sessioni_superate", "passo"),
                                       ("_fase_ordini_in_main", "pulizia_fila", "passo"),
                                       ("_fase_sessioni_inutili", "pulizia_sessioni_inutili", "passo"),
                                       ("_fase_cestino", "pulizia_cestino", "passo")):
            with self.subTest(nome), mock.patch.object(getattr(pt, modulo), funzione, return_value=["r"]) as passo:
                self.assertEqual(getattr(pt, nome)(self.cwd, "oggi", True, None), ["r"])
            self.assertTrue(passo.called)

    def test_main_stampa_e_non_fa_niente_di_default(self):
        buf = io.StringIO()
        with mock.patch.object(pt, "passo_tutto", return_value=["riga"]) as passo, redirect_stdout(buf):
            self.assertEqual(pt.main(["--cwd", "."]), 0)
        self.assertIn("riga", buf.getvalue())
        self.assertFalse(passo.call_args.kwargs["applica"])
        buf = io.StringIO()
        with mock.patch.object(pt, "passo_tutto", return_value=[]) as passo, \
                mock.patch.object(pt.pulizia_automatica, "registra"), redirect_stdout(buf):  # niente righe nel registro vero
            pt.main(["--esegui"])
        self.assertIn("Niente da fare", buf.getvalue())
        self.assertTrue(passo.call_args.kwargs["applica"])


class CodaTest(unittest.TestCase):
    def test_filtra_coda_con_file_dei_rifiutati(self):
        stati = {297: "MERGED", 300: "CLOSED", 310: "OPEN", 390: "OPEN"}
        with tempfile.TemporaryDirectory() as d:
            file = Path(d) / "pr-da-rivedere.txt"
            file.write_text("pr-310\npr-xx\naltro\n", encoding="utf-8")
            da_pub, ferme = coda.filtra_coda(["pr-297", "pr-300", "pr-310", "doc-tutto", "pr-390"],
                                             lambda n: stati[n], file)
        self.assertEqual(da_pub, ["doc-tutto", "pr-390"])
        self.assertEqual(ferme, ["pr-297", "pr-300", "pr-310"])

    def test_filtra_coda_senza_file_e_con_percorso_predefinito(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(coda, "cartella_ordini", return_value=Path(d)):
            self.assertEqual(coda.filtra_coda(["pr-1"], lambda _n: "OPEN"), (["pr-1"], []))

    def test_esito_giro(self):
        righe = ["PR 393 unita", "", "FINITO", "PR 394 rifiutata", "PR 395 ferma", "qualcosa bloccata", "PR 396 UNITA", "altro"]
        self.assertEqual(coda.esito_giro(righe), "unite 2, rifiutate 1, ferme 2")
        self.assertEqual(coda.esito_giro([]), "unite 0, rifiutate 0, ferme 0")


if __name__ == "__main__":
    unittest.main()
