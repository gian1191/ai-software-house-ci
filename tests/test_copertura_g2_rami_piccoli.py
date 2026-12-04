"""Rami rimasti scoperti in quindici moduli piccoli (modifica_per_*, qa_verdetto, pulizie, spezzatore, ...)."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import (funzioni_nominate, modifica_per_ancora, modifica_per_funzione, moduli_simili, pr_solo_vuoti,
                   promozione_verifica, pulizia_rami_inutili, pulizia_runs, pulizia_superate, qa_verdetto,
                   ricrea_cartella_lavoro, rilancio_utile, sessioni_superate_giro, spezzatore_auto, spezzatore_scrivi)


def esegui_blocco_main(modulo, **sostituti) -> None:
    """Esegue le righe di `if __name__ == "__main__"` del modulo, con le funzioni indicate sostituite."""
    righe = Path(modulo.__file__).read_text().splitlines(keepends=True)
    prima = next(i for i, r in enumerate(righe, 1) if r.startswith('if __name__ == "__main__"'))
    spazio = {"__name__": "__main__", "Path": Path, "print": print, "sys": __import__("sys")}
    spazio.update(sostituti)
    exec(compile("\n" * (prima - 1) + "".join(righe[prima - 1:]), modulo.__file__, "exec"), spazio)


def risposta(codice=0, uscita=""):
    return subprocess.CompletedProcess([], codice, stdout=uscita, stderr="")


class ModificheTest(unittest.TestCase):
    def test_ancora_che_non_c_e_o_e_unica(self):
        self.assertIsNone(modifica_per_ancora.sostituisci_riga("a\nb", "zzz", "x"))
        self.assertEqual(modifica_per_ancora.messaggio("alfa\nbeta", "alfa"), "")

    def test_funzione_senza_nome_e_sostituzione_che_non_trova(self):
        class SenzaParti(str):
            def split(self, *_a, **_k):
                return []
        self.assertIsNone(modifica_per_funzione.trova("def a():\n    pass\n", SenzaParti("a")))
        self.assertIsNone(modifica_per_funzione.sostituisci("def a():\n    pass\n", "b", "def b():\n    pass\n"))

    def test_funzione_citata_senza_parole(self):
        self.assertEqual(funzioni_nominate.nomi_citati("", Path("."), []), [])


class SimiliVuotiTest(unittest.TestCase):
    def test_modulo_con_sintassi_rotta(self):
        with tempfile.TemporaryDirectory() as t:
            rotto = Path(t) / "rotto.py"
            rotto.write_text("def (:\n")
            self.assertEqual(moduli_simili.prima_riga_doc(rotto), "")

    def test_git_che_va_in_timeout(self):
        with mock.patch.object(pr_solo_vuoti.subprocess, "run", side_effect=subprocess.TimeoutExpired("git", 60)):
            self.assertIsNone(pr_solo_vuoti._git("/x", "status"))


class PromozioneVerificaTest(unittest.TestCase):
    def test_diff_non_riuscito_ferma_senza_suite_intera(self):
        esegui = mock.MagicMock(return_value=risposta(1))
        argomenti, motivo = promozione_verifica.comando_prove("albero", Path("."), None, "origin/main", esegui)
        self.assertEqual(argomenti, [])
        self.assertIn("quali file", motivo)

    def test_estrazione_che_fallisce(self):
        esegui = mock.MagicMock(return_value=risposta(1))
        self.assertIn("estrarre", promozione_verifica.verifica("albero", esegui=esegui))
        esegui = mock.MagicMock(side_effect=[risposta(0), risposta(1)])
        self.assertIn("aprire", promozione_verifica.verifica("albero", esegui=esegui))


class PuliziaTest(unittest.TestCase):
    def test_poche_cartelle_non_se_ne_toglie_nessuna(self):
        cartelle = [("Ai-Software-House-20261116-135610", 100.0)]
        self.assertEqual(pulizia_runs.cartelle_da_togliere(cartelle, set(), set(), tieni=5), [])

    def test_rami_con_prefisso_origin(self):
        uscita = "origin/main\nfeature\n"
        with mock.patch.object(pulizia_runs.subprocess, "run", return_value=risposta(0, uscita)):
            self.assertEqual(pulizia_runs._get_branches(Path(".")), {"main", "feature"})

    def test_avvio_da_riga_di_comando_dei_passi(self):
        with mock.patch("builtins.print") as stampa:
            esegui_blocco_main(pulizia_rami_inutili, passo=lambda *a, **k: ["una riga"])
            esegui_blocco_main(pulizia_superate, passo=lambda *a, **k: ["due righe"])
        self.assertEqual(stampa.call_count, 2)

    def test_avvio_dello_spezzatore_automatico(self):
        with mock.patch("builtins.print") as stampa, self.assertRaises(SystemExit):
            esegui_blocco_main(spezzatore_auto, giro_auto=lambda: ["niente"])
        stampa.assert_called_once()


class SessioniRicreaTest(unittest.TestCase):
    def test_ramo_non_valido_e_gh_che_non_risponde(self):
        with mock.patch.object(sessioni_superate_giro, "_ramo_valido", return_value=False):
            self.assertFalse(sessioni_superate_giro._pulisci({"session": "x"}, Path("."), mock.MagicMock()))
        self.assertFalse(sessioni_superate_giro._pulisci({"session": "x"}, Path("."), lambda *a, **k: risposta(1)))

    def test_cartella_rotta_che_non_si_sposta(self):
        with tempfile.TemporaryDirectory() as t:
            cartella = Path(t) / "lavoro"
            (cartella / ".git").mkdir(parents=True)
            with mock.patch.object(Path, "rename", side_effect=OSError("no")):
                esito = ricrea_cartella_lavoro.ricrea(Path(t), cartella, "ai/x", lambda *a, **k: risposta(1))
        self.assertEqual(esito, "errore")


class TestiTest(unittest.TestCase):
    def test_firme_degli_errori(self):
        self.assertEqual(rilancio_utile.firma_errore("SEARCH non corrisponde"), "SEARCH")
        self.assertEqual(rilancio_utile.firma_errore("FAIL: test_uno (a.B)"), "test:test_uno")
        self.assertTrue(rilancio_utile.firma_errore("boh").startswith("altro:"))

    def test_ordini_dello_spezzatore_con_nome_e_testo_non_validi(self):
        buono = "SPIEGAZIONE SEMPLICE: x\nFILE NUOVO: tests/a.py\nunittest"
        difetti = spezzatore_scrivi.controlla([{"nome": "NOME MALE", "testo": buono},
                                               {"nome": "ok", "testo": buono + "x" * 7000}])
        self.assertTrue(any("nome non valido" in d for d in difetti))
        self.assertTrue(any("troppo lungo" in d for d in difetti))

    def test_verdetti_con_json_rotti(self):
        self.assertEqual(qa_verdetto.extract_list("[ rotto ] [1]"), [1])
        self.assertEqual(qa_verdetto.extract_json('{rotto} {"approved": true}'), {"approved": True})
        self.assertEqual(qa_verdetto.truncated_verdict("nessun verdetto"), {})
        self.assertFalse(qa_verdetto.parse_verdict("nessun verdetto qui")["approved"])
        self.assertTrue(qa_verdetto.parse_verdict('{"approved": "sì"}')["approved"])


if __name__ == "__main__":
    unittest.main()
