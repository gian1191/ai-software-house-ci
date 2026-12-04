"""Test per tools.revisore_testo."""
import unittest
from tools.revisore_testo import taglia_diff, filtra_diff, messaggi, leggi_verdetto, MAX_DIFF


class TestTagliaDiff(unittest.TestCase):
    def test_corto_non_tagliato(self):
        diff = "piccolo diff"
        risultato, troncato = taglia_diff(diff)
        self.assertEqual(risultato, diff)
        self.assertFalse(troncato)

    def test_lungo_tagliato(self):
        diff = "x" * (MAX_DIFF + 100)
        risultato, troncato = taglia_diff(diff)
        self.assertTrue(troncato)
        self.assertEqual(len(risultato), MAX_DIFF)
        self.assertEqual(risultato, diff[:MAX_DIFF])


def _pezzo(percorso, corpo="@@ -1 +1 @@\n-a\n+b\n"):
    return f"diff --git a/{percorso} b/{percorso}\nindex 1..2 100644\n--- a/{percorso}\n+++ b/{percorso}\n{corpo}"


class TestFiltraDiff(unittest.TestCase):
    def test_tiene_il_codice_toglie_lockfile_e_generati(self):
        diff = (_pezzo("app.py") + _pezzo("package-lock.json") + _pezzo("web/yarn.lock")
                + _pezzo("dist/app.min.js") + _pezzo("dist/app.js.map")
                + _pezzo("tests/__snapshots__/vista.snap") + _pezzo("go.sum"))
        filtrato, tolti = filtra_diff(diff)
        self.assertEqual(filtrato, _pezzo("app.py"))
        self.assertEqual(tolti, ["package-lock.json", "web/yarn.lock", "dist/app.min.js",
                                 "dist/app.js.map", "tests/__snapshots__/vista.snap", "go.sum"])

    def test_toglie_i_binari(self):
        binario = "diff --git a/logo.png b/logo.png\nindex 1..2\nBinary files a/logo.png and b/logo.png differ\n"
        filtrato, tolti = filtra_diff(_pezzo("a.py") + binario)
        self.assertEqual(filtrato, _pezzo("a.py"))
        self.assertEqual(tolti, ["logo.png"])

    def test_nomi_simili_restano(self):
        diff = _pezzo("lockfile.py") + _pezzo("docs/map.md") + _pezzo("snapshot.js") + _pezzo("minimo.js")
        filtrato, tolti = filtra_diff(diff)
        self.assertEqual(filtrato, diff)
        self.assertEqual(tolti, [])

    def test_diff_vuoto_o_senza_intestazioni(self):
        self.assertEqual(filtra_diff(""), ("", []))
        self.assertEqual(filtra_diff("testo libero"), ("testo libero", []))

    def test_file_rinominato_usa_il_nome_nuovo(self):
        diff = "diff --git a/vecchio.txt b/yarn.lock\nsimilarity index 100%\n"
        self.assertEqual(filtra_diff(diff), ("", ["yarn.lock"]))


class TestMessaggiConFiltro(unittest.TestCase):
    def test_elenca_i_file_tolti_e_non_ne_mostra_il_contenuto(self):
        diff = _pezzo("app.py") + _pezzo("package-lock.json", "@@ -1 +1 @@\n-SEGRETO_LOCK\n+x\n")
        user = messaggi("t", diff, "ok")[1]["content"]
        self.assertIn("app.py", user)
        self.assertNotIn("SEGRETO_LOCK", user)
        self.assertIn("1 file generati o binari", user)
        self.assertIn("package-lock.json", user)

    def test_il_taglio_conta_solo_il_codice(self):
        # Un lockfile enorme non deve più spingere fuori il codice.
        diff = _pezzo("package-lock.json", "+x\n" * MAX_DIFF) + _pezzo("app.py")
        user = messaggi("t", diff, "ok")[1]["content"]
        self.assertIn("diff --git a/app.py", user)
        self.assertNotIn("diff troncato", user)

    def test_elenco_lungo_accorciato(self):
        diff = "".join(_pezzo(f"m{i}/yarn.lock") for i in range(25))
        user = messaggi("t", diff, "ok")[1]["content"]
        self.assertIn("25 file generati", user)
        self.assertIn("m19/yarn.lock, ...", user)
        self.assertNotIn("m20/yarn.lock", user)

    def test_senza_file_tolti_nessuna_nota(self):
        self.assertNotIn("generati o binari", messaggi("t", _pezzo("a.py"), "ok")[1]["content"])


class TestMessaggi(unittest.TestCase):
    def test_due_messaggi_contenuto_system(self):
        msgs = messaggi("tema prova", "diff breve", "controlli ok")
        self.assertEqual(len(msgs), 2)
        self.assertEqual(msgs[0]["role"], "system")
        self.assertIn("Revisore", msgs[0]["content"])
        self.assertIn("Checklist di revisione", msgs[0]["content"])

    def test_messaggio_user_contiene_tema_diff_controlli(self):
        msgs = messaggi("tema prova", "diff breve", "controlli ok")
        user = msgs[1]["content"]
        self.assertEqual(msgs[1]["role"], "user")
        self.assertIn("tema prova", user)
        self.assertIn("diff breve", user)
        self.assertIn("controlli ok", user)

    def test_controlli_vuoti_diventa_nessun_problema(self):
        msgs = messaggi("tema prova", "diff breve", "")
        user = msgs[1]["content"]
        self.assertIn("nessun problema", user)

    def test_diff_lungo_aggiunge_troncato(self):
        diff_lungo = "x" * (MAX_DIFF + 100)
        msgs = messaggi("tema prova", diff_lungo, "controlli")
        user = msgs[1]["content"]
        self.assertIn("troncato", user)
        self.assertIn("giudica solo ciò che vedi", user)


class TestLeggiVerdetto(unittest.TestCase):
    def test_json_approvato_true_issues_vuoto(self):
        testo = '{"approved": true, "feedback": "tutto ok", "issues": []}'
        risultato = leggi_verdetto(testo)
        self.assertIsNotNone(risultato)
        self.assertTrue(risultato["approvato"])
        self.assertEqual(risultato["feedback"], "tutto ok")
        self.assertEqual(risultato["problemi"], [])

    def test_approved_true_ma_problema_ALTO_diventa_false(self):
        testo = '{"approved": true, "feedback": "c\'è un alto", "issues": [{"gravita": "ALTO", "problema": "file:1, bug"}]}'
        risultato = leggi_verdetto(testo)
        self.assertIsNotNone(risultato)
        self.assertFalse(risultato["approvato"])
        self.assertEqual(len(risultato["problemi"]), 1)

    def test_approved_true_con_solo_MEDIO_resta_true(self):
        testo = '{"approved": true, "feedback": "solo medio", "issues": [{"gravita": "MEDIO", "problema": "file:1, stile"}]}'
        risultato = leggi_verdetto(testo)
        self.assertIsNotNone(risultato)
        self.assertTrue(risultato["approvato"])

    def test_json_dentro_prosa_viene_letto(self):
        testo = "Ecco il verdetto: {\"approved\": false, \"feedback\": \"no\", \"issues\": [{\"gravita\": \"CRITICO\", \"problema\": \"x\"}]} fine."
        risultato = leggi_verdetto(testo)
        self.assertIsNotNone(risultato)
        self.assertFalse(risultato["approvato"])

    def test_prosa_senza_json_restituisce_none(self):
        testo = "Questo è solo testo senza JSON."
        risultato = leggi_verdetto(testo)
        self.assertIsNone(risultato)

    def test_json_senza_approved_restituisce_none(self):
        testo = '{"feedback": "manca approved", "issues": []}'
        risultato = leggi_verdetto(testo)
        self.assertIsNone(risultato)


if __name__ == "__main__":
    unittest.main()
