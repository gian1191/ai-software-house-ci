"""Prove di orchestrator.run con grafo, database e ufficio finti: tutti i modi in cui una sessione parte e finisce."""
import contextlib
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace as R
from unittest import mock

import orchestrator as orch


class AppFinta:
    def __init__(self, esistente=None, prossimo=(), eventi=None, errori=(), finale=None):
        self.esistente, self.prossimo = esistente or {}, prossimo
        self.eventi = eventi if eventi is not None else [{"nodo": {"conversation": [{"agent": "QA", "content": "ciao"}]}}]
        self.errori = list(errori)
        self.finale = finale or {"approved": True, "cycle": 2}
        self.visto_stream = 0

    def get_state(self, _cfg):
        valori = self.finale if self.visto_stream else self.esistente
        return R(values=valori, next=self.prossimo)

    def stream(self, _initial, _cfg, stream_mode=None):
        if self.errori:
            raise self.errori.pop(0)
        self.visto_stream += 1
        yield from self.eventi


def config(**workflow):
    return {"project": {"name": "P", "path": "/p"}, "models": {}, "memory": {}, "mobile": {},
            "workflow": {"auto_resume": 1, "resume_wait": 60, **workflow}}


class RunTest(unittest.TestCase):
    def corri(self, app, task="fai", cfg=None, **patch):
        guard = mock.MagicMock()
        saver = mock.MagicMock()
        saver.__enter__.return_value = mock.MagicMock()
        grafo = mock.MagicMock()
        grafo.compile.return_value = app
        patcher = {
            "PostgresSaver": mock.MagicMock(from_conn_string=mock.MagicMock(return_value=saver)),
            "build_graph": mock.MagicMock(return_value=grafo),
            "database_url": mock.MagicMock(return_value="postgresql://x"),
            "visual_office": mock.MagicMock(),
            "model_gateway": mock.MagicMock(usage_summary=mock.MagicMock(return_value="consumi")),
            "load_guard": mock.MagicMock(acquire=mock.MagicMock(return_value=guard)),
            "memory": mock.MagicMock(remember=mock.MagicMock(return_value=True)),
            "learn": mock.MagicMock(return_value=["lezione"]),
            "ordine_dipendenze": mock.MagicMock(file_mancanti=mock.MagicMock(return_value=[]),
                                                gia_fatto=mock.MagicMock(return_value=False)),
            "ordine_import_mancanti": mock.MagicMock(moduli_mancanti=mock.MagicMock(return_value=[])),
            "controllo_ordine": mock.MagicMock(avvisi=mock.MagicMock(return_value=["attenzione"])),
            "research": mock.MagicMock(is_research=mock.MagicMock(return_value=False)),
            "setup_logging": mock.MagicMock(),
            "time": mock.MagicMock(strftime=mock.MagicMock(return_value="ora")),
        }
        patcher.update(patch)
        with contextlib.ExitStack() as pila:
            for nome, finto in patcher.items():
                pila.enter_context(mock.patch.object(orch, nome, finto))
            buf = io.StringIO()
            try:
                with redirect_stdout(buf):
                    esito = orch.run(cfg or config(), task, "T-1")
            except SystemExit as uscita:
                esito = uscita
        return esito, buf.getvalue(), patcher, guard

    def test_sessione_approvata(self):
        with tempfile.TemporaryDirectory() as d:
            finale = {"approved": True, "cycle": 2, "run_dir": d, "worktree": "/w", "branch": "b", "pr_url": "http://pr"}
            esito, testo, p, guard = self.corri(AppFinta(finale=finale))
            self.assertTrue((Path(d) / "finished").exists())
        self.assertEqual(esito["cycle"], 2)
        for atteso in ("approvato dopo 2 cicli", "Pull Request: http://pr", "Lezione: lezione", "Sessione salvata",
                       "Ordine: attenzione", "Codice della sessione"):
            self.assertIn(atteso, testo)
        guard.release.assert_called_once()
        p["visual_office"].end_session.assert_called_once()

    def test_l_ufficio_dice_che_cosa_non_si_e_seguito_nel_foglio(self):
        for avviso, quante in (("vale la casa", 1), (None, 0)):
            with self.subTest(avviso=avviso):
                _, _, p, _ = self.corri(AppFinta(), cfg={**config(), "avviso_foglio": avviso})
                detti = p["visual_office"].emit.call_args_list
                self.assertEqual(detti.count(mock.call("Orchestratore", "say", f"🔒 {avviso}")), quante)

    def test_non_approvata_e_ferma_per_famiglia(self):
        finale = {"approved": False, "cycle": 5, "famiglie_errori": ["x"]}
        with mock.patch.object(orch.errori_famiglie, "da_fermare", return_value=True), \
                mock.patch.object(orch.errori_famiglie, "causa", return_value="stesso errore"):
            esito, testo, _, _ = self.corri(AppFinta(finale=finale))
        self.assertIn("non approvato entro i cicli massimi", testo)
        self.assertIn("Fermata: stesso errore", testo)

    def test_ricerca_forzata_e_dedotta(self):
        finale = {"approved": True, "mode": "ricerca", "report_path": "r.md"}
        esito, testo, _, _ = self.corri(AppFinta(finale=finale), cfg=config(mode="ricerca"))
        self.assertIn("Ricerca finita: rapporto in r.md", testo)
        self.assertIn("Richiesta di ricerca", testo)
        ricerca = mock.MagicMock(is_research=mock.MagicMock(return_value=True))
        esito, testo, _, _ = self.corri(AppFinta(finale=finale), research=ricerca)
        self.assertIn("Richiesta di ricerca", testo)

    def test_modo_sviluppo_forzato(self):
        esito, _, _, _ = self.corri(AppFinta(), cfg=config(mode="sviluppo"))
        self.assertTrue(esito["approved"])

    def test_sessione_esistente_non_si_riapre(self):
        esito, _, _, _ = self.corri(AppFinta(esistente={"task": "vecchio"}))
        self.assertIsInstance(esito, SystemExit)
        self.assertIn("esiste già", str(esito.code))

    def test_ordini_che_non_partono(self):
        casi = [{"ordine_dipendenze": mock.MagicMock(file_mancanti=mock.MagicMock(return_value=["a.py"]),
                                                     gia_fatto=mock.MagicMock(return_value=False))},
                {"ordine_import_mancanti": mock.MagicMock(moduli_mancanti=mock.MagicMock(return_value=["m"]))},
                {"ordine_dipendenze": mock.MagicMock(file_mancanti=mock.MagicMock(return_value=[]),
                                                     gia_fatto=mock.MagicMock(return_value=True))}]
        for patch in casi:
            with self.subTest(list(patch)):
                esito, _, _, _ = self.corri(AppFinta(), **patch)
                self.assertIsInstance(esito, SystemExit)
                self.assertIn("Ordine non partito", str(esito.code))

    def test_ripresa_e_niente_da_riprendere(self):
        esito, _, _, _ = self.corri(AppFinta(esistente={"task": "t"}, prossimo=("nodo",)), task=None)
        self.assertTrue(esito["approved"])
        esito, _, _, _ = self.corri(AppFinta(), task=None)
        self.assertIn("niente da riprendere", str(esito.code))

    def test_modelli_esauriti_poi_riprende(self):
        app = AppFinta(errori=[orch.AllModelsFailed("tutti")])
        esito, testo, p, _ = self.corri(app)
        self.assertIn("riprendo da solo tra 1 minuti", testo)
        p["time"].sleep.assert_called_once_with(60)
        self.assertTrue(esito["approved"])

    def test_modelli_esauriti_troppe_volte_interrompe(self):
        app = AppFinta(errori=[orch.AllModelsFailed("tutti")] * 3)
        esito, testo, p, guard = self.corri(app, cfg=config(auto_resume=0))
        self.assertIn("Interrotto", testo)
        self.assertIn("interrupted", esito)
        guard.release.assert_called_once()

    def test_modello_non_ammesso_si_ferma_subito(self):
        errore = orch.AllModelsFailed("il progetto è di un cliente")
        errore.definitivo = True
        esito, testo, p, _ = self.corri(AppFinta(errori=[errore]))
        p["time"].sleep.assert_not_called()
        self.assertIn("di un cliente", esito["interrupted"])
        self.assertIn("Interrotto", testo)

    def test_errore_di_infrastruttura(self):
        esito, testo, _, _ = self.corri(AppFinta(errori=[orch.InfraError("GitHub giù")]))
        self.assertEqual(esito["interrupted"], "GitHub giù")

    def test_troppi_passaggi(self):
        esito, testo, _, _ = self.corri(AppFinta(errori=[orch.GraphRecursionError()]))
        self.assertEqual(esito["interrupted"], "troppi passaggi nel ciclo")
        self.assertIn("Troppi passaggi", testo)

    def test_errore_imprevisto_si_propaga_dopo_aver_chiuso(self):
        with self.assertRaises(KeyError):
            self.corri(AppFinta(errori=[KeyError("bug")]))


if __name__ == "__main__":
    unittest.main()
