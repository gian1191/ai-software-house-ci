"""Product_Manager con feedback del QA, squad e analisi REA (orchestrator.py)."""
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import orchestrator as orch
from tools import rea_tool


def _nodi(tmp, **workflow):
    config = orch.load_config(Path(tmp))
    config["memory"]["enabled"] = False
    config["workflow"].update(workflow)
    return orch.HouseNodes(config)


class ProductManagerTest(unittest.TestCase):
    def test_feedback_del_qa_chiede_un_passo_alla_volta(self):
        with tempfile.TemporaryDirectory() as tmp:
            nodi = _nodi(tmp)
            stato = {**orch.initial_state("fai x", "s"), "feedback": "manca il test", "cycle": 2}
            with mock.patch.object(nodi, "ask", return_value="piano") as ask, \
                    mock.patch.object(nodi, "skills_for", return_value=""):
                update = nodi.product_manager(stato)
        istruzione = "\n".join(m["content"] for m in ask.call_args.args[1] if isinstance(m.get("content"), str))
        self.assertIn("Il QA ha respinto il lavoro: manca il test", istruzione)
        self.assertEqual(update["dev_task"], "piano")
        self.assertEqual(update["cycle"], 3)

    def test_task_complesso_usa_la_squadra(self):
        with tempfile.TemporaryDirectory() as tmp:
            nodi = _nodi(tmp, squad_pm=True)
            stato = orch.initial_state("fai x", "s")
            with mock.patch.object(orch.router, "classify", return_value="complesso"), \
                    mock.patch.object(orch.squad_pm, "scrivi_con_squadra", return_value="piano di squadra") as squadra, \
                    mock.patch.object(nodi, "skills_for", return_value=""), \
                    mock.patch.object(nodi, "analisi_app", return_value=""), \
                    mock.patch.object(nodi, "past_sessions", return_value=""):
                update = nodi.product_manager(stato)
        squadra.assert_called_once()
        self.assertEqual(update["dev_task"], "piano di squadra")


class AnalisiAppTest(unittest.TestCase):
    def _stato(self, tmp):
        return {**orch.initial_state("copia l'app", "s"), "run_dir": tmp}

    def test_riassunto_dell_analisi(self):
        with tempfile.TemporaryDirectory() as tmp:
            nodi = _nodi(tmp)
            with mock.patch.object(rea_tool, "percorso_da_analizzare", return_value="/app"), \
                    mock.patch.object(rea_tool, "analizza_app", return_value={"ok": True, "riassunto": "ecco"}), \
                    mock.patch.object(orch.visual_office, "emit"):
                testo = nodi.analisi_app(self._stato(tmp))
        self.assertIn("Rapporto di analisi dell'app (REA)", testo)
        self.assertIn("ecco", testo)

    def test_analisi_non_riuscita_dichiara_i_limiti(self):
        with tempfile.TemporaryDirectory() as tmp:
            nodi = _nodi(tmp)
            with mock.patch.object(rea_tool, "percorso_da_analizzare", return_value="/app"), \
                    mock.patch.object(rea_tool, "analizza_app", return_value={"ok": False, "errore": "boom"}), \
                    mock.patch.object(orch.visual_office, "emit") as emit:
                testo = nodi.analisi_app(self._stato(tmp))
        self.assertIn("Analisi REA non riuscita (boom)", testo)
        self.assertEqual(emit.call_count, 2)

    def test_senza_percorso_non_c_e_analisi(self):
        with tempfile.TemporaryDirectory() as tmp:
            nodi = _nodi(tmp)
            with mock.patch.object(rea_tool, "percorso_da_analizzare", return_value=None):
                self.assertEqual(nodi.analisi_app(self._stato(tmp)), "")


class SkillsConSkillTest(unittest.TestCase):
    def test_with_skills_senza_testo_non_cambia_i_messaggi(self):
        messaggi = [{"role": "system", "content": "a"}, {"role": "user", "content": "b"}]
        self.assertEqual(orch.HouseNodes.with_skills(messaggi, ""), messaggi)
        con = orch.HouseNodes.with_skills(messaggi, "skill")
        self.assertEqual([m["content"] for m in con], ["a", "skill", "b"])


if __name__ == "__main__":
    unittest.main()
