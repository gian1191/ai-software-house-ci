import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import tetto_runs


def _scrivi(percorso: Path, byte: int) -> None:
    percorso.parent.mkdir(parents=True, exist_ok=True)
    percorso.write_bytes(b"x" * byte)


def _sessione(runs: Path, nome: str, finita: bool = True) -> None:
    _scrivi(runs / nome / "worktree" / "f.txt", 100)
    _scrivi(runs / nome / "events.jsonl", 1)
    if finita:
        (runs / nome / "finished").write_text("")


class TettoRunsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = Path(self.tmp.name)
        self.runs = self.cwd / "runs"
        self.runs.mkdir()
        self.nessuna = lambda nome: False
        self.sicura = lambda copia: True

    def tearDown(self):
        self.tmp.cleanup()

    def _otto_sessioni(self):
        for i in range(8):
            _sessione(self.runs, f"Ai-Software-House-2026112{i}-000000")

    def test_sotto_il_tetto_nessun_piano(self):
        self._otto_sessioni()
        self.assertEqual(tetto_runs.piano(self.runs, self.nessuna, self.sicura, tetto=10**6), [])

    def test_prima_mypy_poi_le_sessioni_piu_vecchie(self):
        self._otto_sessioni()
        _scrivi(self.runs / ".cache-controlli" / "mypy" / "c.bin", 500)
        scelte = tetto_runs.piano(self.runs, self.nessuna, self.sicura, tetto=0)
        nomi = [p.parent.name if p.name == "worktree" else p.name for _, p, _ in scelte]
        self.assertEqual(nomi[0], "mypy")
        self.assertEqual(nomi[1:], [f"Ai-Software-House-2026112{i}-000000" for i in range(3)])

    def test_si_ferma_appena_sotto_il_tetto(self):
        self._otto_sessioni()
        totale = tetto_runs.peso_runs(self.runs)
        scelte = tetto_runs.piano(self.runs, self.nessuna, self.sicura, tetto=totale - 150)
        self.assertEqual(len(scelte), 2)

    def test_non_finita_o_protetta_non_si_tocca(self):
        self._otto_sessioni()
        _sessione(self.runs, "Ai-Software-House-20261100-000000", finita=False)
        sicura = lambda copia: copia.parent.name != "Ai-Software-House-20261120-000000"
        scelte = tetto_runs.piano(self.runs, self.nessuna, sicura, tetto=0)
        nomi = {p.parent.name for _, p, _ in scelte}
        self.assertNotIn("Ai-Software-House-20261100-000000", nomi)
        self.assertNotIn("Ai-Software-House-20261120-000000", nomi)

    def test_ultime_cinque_sempre_tenute(self):
        self._otto_sessioni()
        scelte = tetto_runs.piano(self.runs, self.nessuna, self.sicura, tetto=0)
        nomi = {p.parent.name for _, p, _ in scelte}
        self.assertEqual(len(nomi), 3)

    def test_cestino_con_sessione_protetta_si_salta(self):
        _scrivi(self.runs / "cestino-sessioni" / "20261121" / "sessA" / "f", 10)
        _scrivi(self.runs / "cestino-sessioni" / "20261122" / "sessB" / "f", 10)
        scelte = tetto_runs.piano(self.runs, lambda n: n == "sessA", self.sicura, tetto=0)
        self.assertEqual([p.name for _, p, _ in scelte], ["20261122"])

    def test_archivio_dal_piu_vecchio(self):
        _scrivi(self.runs / "archivio" / "b-nuova" / "f", 10)
        _scrivi(self.runs / "archivio" / "a-vecchia" / "f", 10)
        scelte = tetto_runs.piano(self.runs, self.nessuna, self.sicura, tetto=10)
        self.assertEqual([p.name for _, p, _ in scelte], ["a-vecchia"])

    def test_passo_elimina_davvero_e_simula_no(self):
        _scrivi(self.runs / ".cache-controlli" / "mypy" / "c.bin", 500)
        with mock.patch("tools.tetto_runs.pulizia_automatica.registra") as registra:
            righe = tetto_runs.passo(self.cwd, applica=False, protetta=self.nessuna, sicura=self.sicura, tetto=0)
            self.assertTrue(righe[0].startswith("Toglierei mypy"))
            self.assertTrue((self.runs / ".cache-controlli" / "mypy").exists())
            righe = tetto_runs.passo(self.cwd, applica=True, protetta=self.nessuna, sicura=self.sicura, tetto=0)
        self.assertTrue(righe[0].startswith("Tolgo mypy"))
        self.assertFalse((self.runs / ".cache-controlli" / "mypy").exists())
        registra.assert_called_once()

    def test_passo_sotto_il_tetto_non_scrive_niente(self):
        with mock.patch("tools.tetto_runs.pulizia_automatica.registra") as registra:
            self.assertEqual(tetto_runs.passo(self.cwd, protetta=self.nessuna, sicura=self.sicura), [])
        registra.assert_not_called()


class SenzaPerditeTest(unittest.TestCase):
    def _run(self, risposte):
        def finto(_cartella, comando, *_args, **_opzioni):
            esito = risposte.get(comando, (0, b""))
            return mock.Mock(returncode=esito[0], stdout=esito[1], stderr="")
        return mock.patch("tools.tetto_runs.workspace.lancia_git", side_effect=finto)

    def test_pulita_e_su_github(self):
        with self._run({"status": (0, ""), "rev-parse": (0, "abc\n"), "branch": (0, "  origin/x\n")}):
            self.assertTrue(tetto_runs.worktree_senza_perdite(Path("w"), Path("c")))

    def test_modifiche_non_salvate(self):
        with self._run({"status": (0, " M f.py\n"), "rev-parse": (0, "abc"), "branch": (0, "  origin/x")}):
            self.assertFalse(tetto_runs.worktree_senza_perdite(Path("w"), Path("c")))

    def test_commit_solo_locale(self):
        with self._run({"status": (0, ""), "rev-parse": (0, "abc"), "branch": (0, "")}):
            self.assertFalse(tetto_runs.worktree_senza_perdite(Path("w"), Path("c")))

    def test_git_non_risponde(self):
        with self._run({"status": (128, ""), "rev-parse": (0, "abc"), "branch": (0, "  origin/x")}):
            self.assertFalse(tetto_runs.worktree_senza_perdite(Path("w"), Path("c")))


if __name__ == "__main__":
    unittest.main()
