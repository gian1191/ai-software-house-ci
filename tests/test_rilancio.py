"""Il rilancio delle sessioni ferme dall'ufficio: quando si può, dove riparte e che non parta due volte."""

import json
import tempfile
import unittest
from pathlib import Path

from tools import rilancio


class TestRilancio(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.runs = base / "runs"
        self.progetto = base / "progetto"
        self.progetto.mkdir()
        (self.runs / "s1").mkdir(parents=True)
        self.lanci = []

    def lancia(self, argv, **kw):
        self.lanci.append(argv)

    def scrivi_eventi(self, *eventi):
        (self.runs / "s1" / "events.jsonl").write_text("\n".join(json.dumps(e) for e in eventi), encoding="utf-8")

    def test_solo_errore_ferma_interrotta(self):
        for stato in ("errore", "non approvata", "ferma?", "interrotta", "interrotta?"):
            self.assertTrue(rilancio.si_puo_rilanciare(stato))
        for stato in ("approvata", "finita", "in corso", None):
            self.assertFalse(rilancio.si_puo_rilanciare(stato))

    def test_progetto_dagli_eventi(self):
        self.scrivi_eventi({"phase": "say"}, {"phase": "session_start", "project_path": str(self.progetto)})
        self.assertEqual(rilancio.progetto_della_sessione(self.runs, "s1"), self.progetto)

    def test_progetto_dalla_cartella_di_lavoro(self):
        lavoro = self.runs / "s1" / "worktree"
        lavoro.mkdir()
        (lavoro / ".git").write_text(f"gitdir: {self.progetto}/.git/worktrees/worktree\n", encoding="utf-8")
        self.assertEqual(rilancio.progetto_della_sessione(self.runs, "s1"), self.progetto)

    def test_progetto_sconosciuto(self):
        self.assertIsNone(rilancio.progetto_della_sessione(self.runs, "s1"))

    def test_parte_con_il_comando_giusto(self):
        self.scrivi_eventi({"phase": "session_start", "project_path": str(self.progetto)})
        esito = rilancio.rilancia(self.runs, "s1", "errore", 0, lancia=self.lancia)
        self.assertTrue(esito["ok"])
        argv = self.lanci[0]
        self.assertEqual(argv[argv.index("--thread-id") + 1], "s1")
        self.assertEqual(argv[argv.index("--project-path") + 1], str(self.progetto))
        self.assertIn("--free", argv)
        self.assertIn("--sfondo", argv)

    def test_non_parte_due_volte(self):
        self.scrivi_eventi({"phase": "session_start", "project_path": str(self.progetto)})
        rilancio.rilancia(self.runs, "s1", "errore", 0, lancia=self.lancia)
        esito = rilancio.rilancia(self.runs, "s1", "errore", 0, lancia=self.lancia)
        self.assertFalse(esito["ok"])
        self.assertEqual(len(self.lanci), 1)

    def test_sessione_finita_non_parte(self):
        self.scrivi_eventi({"phase": "session_start", "project_path": str(self.progetto)})
        esito = rilancio.rilancia(self.runs, "s1", "approvata", 0, lancia=self.lancia)
        self.assertFalse(esito["ok"])
        self.assertEqual(self.lanci, [])

    def test_senza_progetto_non_parte(self):
        esito = rilancio.rilancia(self.runs, "s1", "errore", 0, lancia=self.lancia)
        self.assertFalse(esito["ok"])
        self.assertEqual(self.lanci, [])

    def test_con_altri_lavori_in_corso_lo_dice(self):
        self.scrivi_eventi({"phase": "session_start", "project_path": str(self.progetto)})
        esito = rilancio.rilancia(self.runs, "s1", "ferma?", 2, lancia=self.lancia)
        self.assertTrue(esito["ok"])
        self.assertIn("si libera un posto", esito["testo"])

    def test_se_il_lancio_fallisce_si_puo_riprovare(self):
        self.scrivi_eventi({"phase": "session_start", "project_path": str(self.progetto)})

        def rotto(argv, **kw):
            raise OSError("no")

        self.assertFalse(rilancio.rilancia(self.runs, "s1", "errore", 0, lancia=rotto)["ok"])
        self.assertTrue(rilancio.rilancia(self.runs, "s1", "errore", 0, lancia=self.lancia)["ok"])


if __name__ == "__main__":
    unittest.main()
