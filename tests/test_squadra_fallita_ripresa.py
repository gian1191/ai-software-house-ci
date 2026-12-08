"""Ordine S08: la squadra che ha fallito non si richiama, nemmeno dopo una pausa.

Il segno «squadra fallita» si scrive subito in un foglio nella cartella della sessione
(squadra-fallita.txt), prima di chiedere al PM di scrivere da solo. Così, se la casa si ferma
lì (finiscono i modelli), alla ripresa il segno c'è e la squadra non viene richiamata.
"""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import orchestrator as orch
from tools import squad_pm


class FoglioSquadraFallitaTest(unittest.TestCase):
    def test_gia_fallita_falso_prima_e_vero_dopo(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(squad_pm.gia_fallita(tmp))
            squad_pm.segna_fallita(tmp)
            self.assertTrue(squad_pm.gia_fallita(tmp))
            self.assertTrue((Path(tmp) / "squadra-fallita.txt").exists())

    def test_cartella_che_non_esiste_nessun_errore(self):
        with tempfile.TemporaryDirectory() as tmp:
            assente = str(Path(tmp) / "non-c-e")
            squad_pm.segna_fallita(assente)
            self.assertFalse(Path(assente).exists())
            self.assertFalse(squad_pm.gia_fallita(assente))

    def test_cartella_vuota_nessun_errore(self):
        squad_pm.segna_fallita("")
        self.assertFalse(squad_pm.gia_fallita(""))


class ModelliFinitiDopoLaSquadraTest(unittest.TestCase):
    def _nodi(self, tmp):
        config = orch.load_config(Path(tmp))
        config["memory"]["enabled"] = False
        config["workflow"]["squad_pm"] = True
        return orch.HouseNodes(config)

    def _pm(self, nodi, stato, ask):
        with mock.patch.object(orch.router, "classify", return_value="complesso"), \
                mock.patch.object(orch.squad_pm, "scrivi_con_squadra", return_value=None) as squadra, \
                mock.patch.object(nodi, "ask", side_effect=ask), \
                mock.patch.object(nodi, "skills_for", return_value=""), \
                mock.patch.object(nodi, "analisi_app", return_value=""), \
                mock.patch.object(nodi, "past_sessions", return_value=""):
            esito = nodi.product_manager(stato)
        return esito, squadra

    def test_il_segno_resta_anche_se_il_pm_si_ferma(self):
        with tempfile.TemporaryDirectory() as tmp:
            nodi = self._nodi(tmp)
            run_dir = Path(tmp) / "runs" / "s"
            run_dir.mkdir(parents=True)
            stato = {**orch.initial_state("fai x", "s"), "run_dir": str(run_dir)}

            # Prima volta: la squadra fallisce, poi finiscono i modelli e il PM dà errore.
            with self.assertRaises(RuntimeError):
                self._pm(nodi, stato, RuntimeError("modelli finiti"))
            self.assertTrue((run_dir / "squadra-fallita.txt").exists())

            # Ripresa con lo stato di prima (senza il segno nello stato): la squadra non si richiama.
            self.assertFalse(stato.get("squadra_fallita"))
            esito, squadra = self._pm(nodi, stato, lambda *a, **k: "piano da solo")
            squadra.assert_not_called()
            self.assertEqual(esito["dev_task"], "piano da solo")


if __name__ == "__main__":
    unittest.main()
