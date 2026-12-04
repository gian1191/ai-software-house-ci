"""Ultimi rami piccoli: avvii da riga di comando, revisore senza raccolta, piano con poche domande, worktree senza HEAD."""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

from tools import revisore_revisiona, squad, tetto_runs

RADICE = Path(__file__).resolve().parent.parent


def esegui_blocco_main(nome, globali):
    """Esegue il blocco `if __name__ == "__main__"` del file con i numeri di riga veri."""
    percorso = RADICE / nome
    righe = percorso.read_text().splitlines(keepends=True)
    prima = next(i for i, r in enumerate(righe, 1) if r.startswith('if __name__ == "__main__"'))
    exec(compile("\n" * (prima - 1) + "".join(righe[prima - 1:]), str(percorso), "exec"),
         {"__name__": "__main__", **globali})


class AvviiTest(unittest.TestCase):
    def test_strumenti_con_main_e_uscita(self):
        for nome in ("tools/land_checks.py", "tools/promuovi.py", "tools/sonar_conteggio.py", "tools/sonar_dopo_land.py"):
            with self.subTest(nome=nome):
                finto = mock.MagicMock(return_value=0)
                with self.assertRaises(SystemExit) as uscita:
                    esegui_blocco_main(nome, {"main": finto, "sys": sys})
                self.assertEqual(uscita.exception.code, 0)
                finto.assert_called_once()

    def test_hook_performance_esegue_da_evento(self):
        comune = mock.Mock()
        esegui_blocco_main("tools/hooks/performance.py", {"comune": comune, "da_evento": "ev"})
        comune.esegui.assert_called_once_with("ev")

    def test_promozione_giro_stampa_le_righe(self):
        with mock.patch("builtins.print") as stampa:
            esegui_blocco_main("tools/promozione_giro.py", {"passo": mock.Mock(return_value=["a", "b"]), "Path": Path})
        self.assertEqual(stampa.call_count, 2)

    def test_sonar_blocco_notte_esce_a_zero(self):
        esegui = mock.Mock()
        with self.assertRaises(SystemExit) as uscita:
            esegui_blocco_main("tools/sonar_blocco_notte.py", {"esegui": esegui, "Path": Path, "sys": sys, "__file__": str(RADICE / "tools/sonar_blocco_notte.py")})
        self.assertEqual(uscita.exception.code, 0)
        esegui.assert_called_once()

    def test_smistatore_stampa_il_risultato(self):
        with mock.patch("builtins.print") as stampa:
            esegui_blocco_main("tools/smistatore_sessioni.py", {"esegui": mock.Mock(return_value=["x", "y"]), "Path": Path})
        stampa.assert_called_once_with("x\ny")


class RevisoreRamiTest(unittest.TestCase):
    def patch(self):
        return [mock.patch.object(revisore_revisiona, "diff_del_ramo", return_value=("c", "diff")),
                mock.patch.object(revisore_revisiona.pr_solo_vuoti, "solo_file_vuoti", return_value=False),
                mock.patch.object(revisore_revisiona.revisore_testo, "messaggi", return_value=[])]

    def test_senza_raccogli_usa_quello_di_default(self):
        patch = self.patch() + [mock.patch.object(revisore_revisiona.revisore_controlli, "raccogli", return_value="prove")]
        for p in patch:
            p.start()
            self.addCleanup(p.stop)
        esito = revisore_revisiona.revisiona("r", "t", "q", chiama=mock.Mock(side_effect=RuntimeError("giù")))
        self.assertEqual(esito, (False, "Claude non risponde: nessuna revisione scritta"))
        revisore_revisiona.revisore_controlli.raccogli.assert_called_once()

    def test_verdetto_che_sparisce_alla_lettura_finale(self):
        patch = self.patch() + [
            mock.patch.object(revisore_revisiona, "ha_verdetto", return_value=True),
            mock.patch.object(revisore_revisiona.revisore_testo, "leggi_verdetto", side_effect=[{"x": 1}, None])]
        for p in patch:
            p.start()
            self.addCleanup(p.stop)
        esito = revisore_revisiona.revisiona("r", "t", "q", chiama=lambda *a: "testo", raccogli=lambda *a: "prove")
        self.assertEqual(esito, (False, "Claude non ha dato un verdetto: nessuna revisione scritta"))


class SquadPochiePianoTest(unittest.TestCase):
    def test_piano_con_due_domande_avvisa_ma_prosegue(self):
        def modello(ruolo, messaggi):
            if ruolo == "Planner":
                return json.dumps({"sotto_domande": ["Una domanda?", "Un'altra domanda?"]})
            raise RuntimeError("stop dopo il piano")
        with mock.patch.object(squad.log, "warning") as avviso:
            try:
                squad.run_squad(domanda="d", contesto="c", chiama_modello=modello)
            except RuntimeError:
                pass
        avviso.assert_called_once()


class TettoRunsWorktreeTest(unittest.TestCase):
    def test_worktree_senza_head_non_e_sicuro(self):
        pulito = mock.Mock(returncode=0, stdout="")
        senza_head = mock.Mock(returncode=128, stdout="")
        with mock.patch.object(tetto_runs.pulizia_automatica, "_run", side_effect=[pulito, senza_head]):
            self.assertFalse(tetto_runs.worktree_senza_perdite(Path("/c"), Path("/w")))
