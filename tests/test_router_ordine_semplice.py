"""Ordine S05: un ordine lungo non è per forza «complesso» (tools/router.py, orchestrator.py).

Un ordine che crea un solo file, o che cita uno o due file, è semplice anche se il testo è lungo:
parte subito, senza la Squadra PM. Se la squadra fallisce, nella stessa sessione non si richiama.
"""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import orchestrator as orch
from tools.router import classify

# Testo di runs/cotti-ordini/ux/2c-ruoli-css-bis.txt (uguale a 2c-ruoli-css.txt), copiato dal Mac il 7/12/2026.
TESTO_UX_2C = """SPIEGAZIONE SEMPLICE: terzo e ultimo pezzo di ux/2. Si scrive il foglio di stile con una variabile di colore per ogni ruolo, presa dall'elenco. L'ufficio non lo usa ancora: non cambia nulla a schermo.

PARTE TECNICA: crea SOLO il file NUOVO templates/office/app_ruoli.css con un blocco :root che per ogni ruolo di app_ruoli.json (già in main) definisce due variabili --ruolo-<id>-scena e --ruolo-<id>-scheda con gli stessi valori del json; per ogni riserva le stesse due variabili con il suo id (--ruolo-riserva-1-scena ecc.); più --ruolo-neutro-scena e --ruolo-neutro-scheda. Non modificare altri file.
Criterio di accettazione: nuovo file tests/test_office_ux_ruoli_css.py: ogni id del json (ruoli, riserve) ha le sue due variabili nel css con lo stesso valore del json, e ci sono le due del neutro. Passano anche tests.test_office_ux_ruoli_json e tests/test_office_ux_nonperdita.py.
"""


def _lungo(testo: str) -> str:
    """Allunga l'ordine con frasi neutre (niente parole chiave, niente percorsi) oltre i 500 caratteri."""
    riempitivo = " Spiegazione per chi legge: il lavoro va fatto con calma e con ordine."
    while len(testo) <= 600:
        testo += riempitivo
    return testo


class OrdineSempliceTest(unittest.TestCase):
    def test_il_testo_di_ux_2c_e_semplice(self):
        testo = TESTO_UX_2C
        self.assertGreater(len(testo), 500)
        self.assertEqual(classify(testo), "semplice")

    def test_crea_solo_il_file_e_semplice_anche_se_lungo(self):
        testo = _lungo("SCOPO: un foglio nuovo per la sicurezza del sistema. Crea SOLO il file indicato qui sotto.")
        self.assertEqual(classify(testo), "semplice")

    def test_uno_o_due_percorsi_sono_semplici_anche_se_lunghi(self):
        for percorsi in (["tools/a.py"], ["tools/a.py", "tests/test_a.py"]):
            testo = _lungo("Sistema " + " e ".join(percorsi) + " come spiegato.")
            self.assertEqual(classify(testo), "semplice", percorsi)

    def test_lo_stesso_percorso_ripetuto_conta_una_volta(self):
        testo = _lungo("Cambia tools/a.py. Poi rileggi tools/a.py e prova tests/test_a.py.")
        self.assertEqual(classify(testo), "semplice")

    def test_quattro_file_e_architettura_e_complesso(self):
        testo = ("Rivedi l'architettura: tocca tools/a.py, tools/b.py, templates/c.html "
                 "e tests/test_a.py.")
        self.assertEqual(classify(testo), "complesso")
        self.assertEqual(classify(_lungo(testo)), "complesso")

    def test_tre_file_lunghi_restano_complessi(self):
        testo = _lungo("Cambia tools/a.py, tools/b.py e tests/test_a.py.")
        self.assertEqual(classify(testo), "complesso")

    def test_file_fuori_da_tools_contano_anche_loro(self):
        testo = _lungo("Cambia orchestrator.py, tools/a.py e tools/b.py.")
        self.assertEqual(classify(testo), "complesso")
        testo = _lungo("Cambia .github/workflows/ci.yml, .claude/settings.json e tools/a.py.")
        self.assertEqual(classify(testo), "complesso")

    def test_la_frase_citata_non_basta(self):
        testo = _lungo("Se il testo contiene «crea SOLO il file» va bene. Cambia orchestrator.py, "
                       "tools/a.py e tools/b.py.")
        self.assertEqual(classify(testo), "complesso")

    def test_senza_percorsi_valgono_le_regole_di_prima(self):
        self.assertEqual(classify("x" * 600), "complesso")
        self.assertEqual(classify("Devo fare architettura del progetto"), "complesso")


def _nodi(tmp):
    config = orch.load_config(Path(tmp))
    config["memory"]["enabled"] = False
    config["workflow"]["squad_pm"] = True
    return orch.HouseNodes(config)


class SquadraFallitaTest(unittest.TestCase):
    def _pm(self, stato, risposta_squadra):
        with tempfile.TemporaryDirectory() as tmp:
            nodi = _nodi(tmp)
            with mock.patch.object(orch.router, "classify", return_value="complesso"), \
                    mock.patch.object(orch.squad_pm, "scrivi_con_squadra", return_value=risposta_squadra) as squadra, \
                    mock.patch.object(nodi, "ask", return_value="piano da solo"), \
                    mock.patch.object(nodi, "skills_for", return_value=""), \
                    mock.patch.object(nodi, "analisi_app", return_value=""), \
                    mock.patch.object(nodi, "past_sessions", return_value=""):
                update = nodi.product_manager(stato)
        return update, squadra

    def test_squadra_che_fallisce_viene_segnata(self):
        update, squadra = self._pm(orch.initial_state("fai x", "s"), None)
        squadra.assert_called_once()
        self.assertTrue(update["squadra_fallita"])
        self.assertEqual(update["dev_task"], "piano da solo")

    def test_squadra_fallita_non_si_richiama_nella_stessa_sessione(self):
        stato = {**orch.initial_state("fai x", "s"), "squadra_fallita": True}
        update, squadra = self._pm(stato, "piano di squadra")
        squadra.assert_not_called()
        self.assertEqual(update["dev_task"], "piano da solo")

    def test_squadra_riuscita_non_segna_nulla(self):
        update, squadra = self._pm(orch.initial_state("fai x", "s"), "piano di squadra")
        squadra.assert_called_once()
        self.assertNotIn("squadra_fallita", update)


if __name__ == "__main__":
    unittest.main()
