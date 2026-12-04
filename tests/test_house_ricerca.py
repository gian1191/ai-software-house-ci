"""Test della ricerca su YouTube chiesta a parole (spostati da test_house.py senza cambiarli)."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HOUSE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOUSE))
# Nei test la cascata fa un solo giro: niente attese tra un giro e l'altro.
os.environ["GATEWAY_RETRY_DELAYS"] = ""
os.environ["GATEWAY_PROVIDER_STATUS"] = "0"  # niente chiamate a FreeLLMAPI nei test

import orchestrator as orch  # noqa: E402


class ResearchTest(unittest.TestCase):
    """Ricerca su YouTube chiesta a parole: classificazione, piano, video, riassunti e rapporto."""

    def setUp(self):
        from tools import research
        self.research = research
        pause = mock.patch.object(research, "PAUSE_BETWEEN_VIDEOS", 0)
        pause.start()
        self.addCleanup(pause.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "sessione"
        self.root.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def fake_tools(self, transcripts=None):
        calls = []
        navigate = SimpleNamespace(
            channel_videos=lambda url, n: calls.append(("canale", url)) or [
                {"id": f"v{i}", "url": f"https://youtu.be/v{i}", "title": f"Video {i}"} for i in range(3)],
            playlist_videos=lambda url, n: [],
            search=lambda q, n: [{"id": "v1", "url": "https://youtu.be/v1", "title": "Video 1"},
                                 {"id": "s9", "url": "https://youtu.be/s9", "title": "Trovato"}],
            video_info=lambda url: {"title": "T " + url[-2:], "channel": "C", "description": "d"})
        transcripts = transcripts or {}

        def get_transcript(url):
            if url in transcripts:
                return transcripts[url]
            raise RuntimeError("niente sottotitoli")

        transcript = SimpleNamespace(get_transcript=get_transcript)
        visual = SimpleNamespace(describe_video=lambda url, q: "si vede una lavagna con uno schema")
        return (navigate, transcript, visual), calls

    def test_classification_only_asks_when_the_task_talks_about_videos(self):
        ask = mock.Mock(return_value="RICERCA")
        self.assertFalse(self.research.is_research("Aggiungi il login", ask))
        ask.assert_not_called()
        self.assertTrue(self.research.is_research("Guardati i video del canale X", ask))
        self.assertFalse(self.research.is_research("Crea uno strumento per i video", mock.Mock(return_value="SVILUPPO")))
        self.assertTrue(self.research.is_research("Guarda il canale X", mock.Mock(side_effect=RuntimeError("giù"))))
        self.assertFalse(self.research.is_research("Crea uno strumento per i video", mock.Mock(side_effect=RuntimeError())))
        # Modello che ragiona ad alta voce: conta la conclusione, cioè l'ultima parola chiave.
        thinking = mock.Mock(return_value="Potrebbe essere SVILUPPO? No, chiede di guardare video: RICERCA")
        self.assertTrue(self.research.is_research("Guardati i video del canale X", thinking))

    def test_plan_keeps_the_links_of_the_task_even_if_the_model_loses_them(self):
        ask = mock.Mock(return_value='{"domanda": "cosa applicare", "canali": [], "max_video": 999}')
        plan = self.research.make_plan("Vediti https://www.youtube.com/@canale e "
                                       "https://www.youtube.com/watch?v=abc.", ask)
        self.assertEqual(plan["canali"], ["https://www.youtube.com/@canale"])
        self.assertEqual(plan["video"], ["https://www.youtube.com/watch?v=abc"])
        self.assertEqual(plan["max_video"], self.research.MAX_VIDEOS)
        broken = self.research.make_plan("cerca video su python", mock.Mock(return_value="non è json"))
        self.assertEqual(broken["ricerche"], ["cerca video su python"])
        self.assertEqual(broken["max_video"], self.research.DEFAULT_MAX_VIDEOS)

    def test_plan_with_links_does_not_add_what_was_not_asked(self):
        invented = ('{"domanda": "Analizzare il canale di Michele Cottini e FreeLLMAPI", "canali": ["Michele Cottini"], '
                    '"ricerche": ["Michele Cottini RAG"], "max_video": 50}')
        task = "Guarda tutti i video del canale https://m.youtube.com/@michelecottiai e dimmi cosa consiglia"
        plan = self.research.make_plan(task, mock.Mock(return_value=invented))
        self.assertEqual(plan["canali"], ["https://m.youtube.com/@michelecottiai"])
        self.assertEqual(plan["ricerche"], [])
        self.assertEqual(plan["domanda"], task)  # parola per parola, niente dettagli inventati
        searched = self.research.make_plan("Guarda https://youtu.be/v0 e cerca anche video simili",
                                           mock.Mock(return_value='{"ricerche": ["simili"]}'))
        self.assertEqual(searched["ricerche"], ["simili"])

    def test_cut_section_is_completed(self):
        summaries = [{"title": "V", "channel": "C", "url": "u", "summary": "punto"}]
        replies = {"first": True}

        def ask(messages, **kw):
            if messages[0]["content"] == self.research.SECTION_PROMPT:
                if messages[-1]["role"] == "user" and messages[-1]["content"].startswith("Ti sei fermato"):
                    return "di Cotti [V1]."
                return "Prompt Engineering: le Costituzioni"
            return self.report_writer(None)(messages, **kw)

        self.assertIn("le Costituzioni di Cotti [V1].", self.research.write_report("q", summaries, ask))

    def test_whole_research_with_cache_and_sources(self):
        tools, calls = self.fake_tools({"https://youtu.be/v0": "trascrizione del video zero"})
        answers = iter(['{"domanda": "tecniche", "canali": ["@canale"], "ricerche": ["agenti"], "max_video": 4}']
                       + ["riassunto utile"] * 3 + ["NON PERTINENTE"])
        ask = mock.Mock(side_effect=self.report_writer(lambda: next(answers)))
        said = []
        result = self.research.run_research("Analizza il canale @canale", self.root, ask, said.append, tools)
        self.assertEqual(calls, [("canale", "https://www.youtube.com/@canale/videos")])
        self.assertEqual(result["videos"], 4)  # 3 dal canale + 1 dalla ricerca, v1 non si ripete
        self.assertEqual(result["useful"], 3)
        report = (self.root / "rapporto.md").read_text()
        self.assertTrue(report.startswith("# Ricerca"))
        self.assertIn("## Tecniche\n\nPunto [V1]", report)  # il titolo ripetuto dal modello si toglie
        self.assertIn("**Richiesta:** Analizza il canale @canale", report)  # le parole dell'utente, non del piano
        self.assertIn("## Fonti", report)
        self.assertTrue(any("(immagini)" in line for line in said))  # senza sottotitoli si guarda il video
        # Ripresa: i video già riassunti non richiamano il modello.
        plans = iter(['{"canali": ["@canale"], "max_video": 4}'])
        again = mock.Mock(side_effect=self.report_writer(lambda: next(plans)))
        self.research.run_research("Analizza il canale @canale", self.root, again, said.append, tools)
        self.assertEqual(again.call_count, 5)  # piano, sezioni, una sezione, sintesi, confronto con la casa: i video sono in cache

    def test_missing_transcripts_are_retried_after_a_pause(self):
        tools, _ = self.fake_tools()
        attempts = {"n": 0}

        def flaky(url):
            attempts["n"] += 1
            if attempts["n"] == 1:
                raise RuntimeError("YouTube: troppe richieste")
            return "trascrizione arrivata al secondo giro"

        tools = (tools[0], SimpleNamespace(get_transcript=flaky), tools[2])
        answers = iter(['{"video": ["https://youtu.be/v0"], "max_video": 1}', "dalle immagini", "dalla trascrizione"])
        said = []
        self.research.run_research("Guarda https://youtu.be/v0", self.root, mock.Mock(side_effect=self.report_writer(lambda: next(answers))),
                                   said.append, tools)
        self.assertTrue(any("🔁 Recuperate 1 trascrizioni su 1" in line for line in said))
        saved = json.loads(next((self.root.parent / self.research.SHARED_CACHE).glob("*/*v0*.json")).read_text())
        self.assertEqual((saved["source"], saved["summary"]), ("trascrizione", "dalla trascrizione"))

    def test_new_session_resumes_the_research_and_reuses_transcripts(self):
        tools, _ = self.fake_tools({"https://youtu.be/v0": "trascrizione lunga da whisper"})
        fetched = []
        get = tools[1].get_transcript
        tools = (tools[0], SimpleNamespace(get_transcript=lambda url: fetched.append(url) or get(url)), tools[2])
        plan = '{"video": ["https://youtu.be/v0"], "max_video": 1}'
        first = iter([plan, "riassunto"])
        self.research.run_research("Guarda https://youtu.be/v0", self.root,
                                   mock.Mock(side_effect=self.report_writer(lambda: next(first))), print, tools)
        # La sessione si interrompe; quella nuova, nella stessa cartella runs/, non rifà nulla.
        second_root = self.root.parent / "sessione-2"
        said = []
        again = mock.Mock(side_effect=self.report_writer(lambda: plan))
        self.research.run_research("Guarda  https://youtu.be/v0", second_root, again, said.append, tools)
        self.assertEqual(fetched, ["https://youtu.be/v0"])
        self.assertTrue(any("già riassunti" in line for line in said))
        self.assertTrue((second_root / "rapporto.md").is_file())
        # Con un'altra domanda il riassunto si rifà, ma la trascrizione è già in cache.
        other = iter([plan, "altro riassunto"])
        self.research.run_research("Riassumi https://youtu.be/v0", self.root.parent / "sessione-3",
                                   mock.Mock(side_effect=self.report_writer(lambda: next(other))), print, tools)
        self.assertEqual(fetched, ["https://youtu.be/v0"])

    def report_writer(self, other):
        """Finto modello per il rapporto: risponde in base al prompt, il resto lo chiede a other."""
        def answer(messages, **kw):
            system = messages[0]["content"]
            if system == self.research.NOTES_PROMPT:
                return "appunti"
            if system == self.research.OUTLINE_PROMPT:
                return '{"sezioni": ["Tecniche"]}'
            if system == self.research.SECTION_PROMPT:
                return "### Titolo ripetuto\nPunto [V1]"
            if system == self.research.SUMMARY_PROMPT:
                return "In breve."
            return other()
        return answer

    def test_report_in_batches_and_one_section_per_call(self):
        summaries = [{"title": f"V{i}", "channel": "Michele Cotti", "url": f"u{i}", "summary": "punto"}
                     for i in range(20)]
        sections = iter(['{"sezioni": ["Idee", "Skill", "Repository GitHub"]}'])
        ask = mock.Mock(side_effect=lambda m, **k: next(sections) if m[0]["content"] == self.research.OUTLINE_PROMPT
                        else self.report_writer(None)(m, **k))
        report = self.research.write_report("q", summaries, ask)
        self.assertEqual(ask.call_count, 3 + 1 + 3 + 1 + 1)  # 3 blocchi di appunti, sezioni, 3 sezioni, sintesi, confronto con la casa
        self.assertTrue(report.startswith("# Ricerca: Michele Cotti"))
        for title in ("## Sintesi", "## Idee", "## Skill", "## Repository GitHub", "## Fonti", "[V20] [V19](u19)"):
            self.assertIn(title, report)
        # Il nome del canale arriva al modello in ogni sezione, da scrivere esattamente.
        self.assertTrue(all("Michele Cotti" in c.args[0][1]["content"] for c in ask.call_args_list
                            if c.args[0][0]["content"] not in (self.research.OUTLINE_PROMPT,
                                                               self.research.SEZIONE_CASA_PROMPT)))
        self.assertIn("Nessun video utile", self.research.write_report("q", [], ask))

    def test_leaked_reasoning_is_retried_on_another_model(self):
        summaries = [{"title": "V", "channel": "C", "url": "u", "summary": "punto"}]
        leak = "The user wants a specific section.\nConstraints:\n1. Language: Italian."
        calls = []

        def ask(messages, **kw):
            if messages[0]["content"] == self.research.SECTION_PROMPT:
                calls.append(kw.get("other_model", False))
                return "Il punto principale della sezione [V1]." if kw.get("other_model") else leak
            return self.report_writer(None)(messages, **kw)

        report = self.research.write_report("q", summaries, ask)
        self.assertEqual(calls, [False, False, True])
        self.assertNotIn("The user wants", report)
        self.assertIn("Il punto principale della sezione [V1].", report)
        # Se nessun modello risponde bene, meglio una sezione vuota che il ragionamento.
        self.assertEqual(self.research._answer(mock.Mock(return_value=leak), [{"role": "system", "content": "s"},
                                                                             {"role": "user", "content": "u"}], 10), "")

    def test_off_topic_sections_are_dropped(self):
        outline = '{"sezioni": ["Limitazione accesso YouTube", "Template analisi", "Skill consigliate"]}'
        self.assertEqual(self.research._outline("q", mock.Mock(return_value=outline)), ["Skill consigliate"])
        refused = '{"sezioni": ["Impossibile accedere a YouTube"]}'
        self.assertEqual(self.research._outline("q", mock.Mock(return_value=refused)), ["Punti principali"])

    def test_report_survives_a_broken_outline(self):
        summaries = [{"title": "V", "channel": "", "url": "u", "summary": "punto"}]
        ask = mock.Mock(side_effect=lambda m, **k: "non json" if m[0]["content"] == self.research.OUTLINE_PROMPT
                        else self.report_writer(None)(m, **k))
        self.assertIn("## Punti principali\n\nPunto [V1]", self.research.write_report("q", summaries, ask))

    def test_leaked_reasoning_is_retried_on_another_model(self):  # type: ignore[no-redef]
        from langgraph.checkpoint.memory import MemorySaver
        config = orch.load_config(self.root)
        config["memory"]["enabled"] = False
        state = {**orch.initial_state("Guarda il canale X", "s-ric"), "mode": "ricerca",
                 "run_dir": str(self.root / "runs" / "s-ric")}
        fake = {"report": "# R", "path": str(self.root / "rapporto.md"), "videos": 2, "useful": 1}
        with mock.patch.object(orch.research, "run_research", return_value=fake) as run:
            app = orch.build_graph(config).compile(checkpointer=MemorySaver())
            final = app.invoke(state, {"configurable": {"thread_id": "s-ric"}})
        run.assert_called_once()
        self.assertTrue(final["approved"])
        self.assertEqual(final["report_path"], fake["path"])
        self.assertEqual(final["conversation"][-1]["agent"], orch.RESEARCHER)
        self.assertEqual(final["worktree"], "")  # niente worktree né codice
        # I modelli della ricerca non ricevono la descrizione del progetto, che finiva nel rapporto.
        ask = run.call_args.args[2]
        with mock.patch.object(orch, "call_free_model", return_value="ok") as model:
            ask([{"role": "user", "content": "x"}], max_tokens=10)
        self.assertIsNone(model.call_args.args[1])
        with mock.patch.object(orch, "call_free_model", return_value="ok") as model:
            ask([{"role": "user", "content": "x"}], other_model=True)
        self.assertEqual(model.call_args.kwargs["chain"], orch.model_gateway.MODEL_CHAIN[1:])

    def test_database_url_returns_DATABASE_URL_when_set(self):
        with mock.patch.dict(os.environ, {"DATABASE_URL": "postgresql://custom:secret@localhost:5432/mydb"}, clear=True):
            self.assertEqual(orch.database_url(), "postgresql://custom:secret@localhost:5432/mydb")

    def test_database_url_builds_from_parts_with_POSTGRES_PASSWORD(self):
        with mock.patch.dict(os.environ, {"POSTGRES_PASSWORD": "mypassword"}, clear=True):
            url = orch.database_url()
            self.assertEqual(url, "postgresql://langgraph:mypassword@localhost:5432/langgraph")

    def test_database_url_raises_ValueError_when_no_DATABASE_URL_and_no_POSTGRES_PASSWORD(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ValueError) as cm:
                orch.database_url()
            self.assertEqual(str(cm.exception), "Imposta DATABASE_URL nel file .env")

if __name__ == "__main__":
    unittest.main()
