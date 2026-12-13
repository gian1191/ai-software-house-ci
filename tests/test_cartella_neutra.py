"""Dopo una pubblicazione in main il giro di pulizia aggiorna la cartella della casa, se non disturba un lavoro."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import cartella_neutra

SCRIPT = Path(__file__).parent.parent / "tools" / "session_sync.sh"
AUTORE = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}


def git(cwd, *a):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class CartellaIndietro(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        base = Path(d.name)
        self.origin, self.repo, self.altro = base / "origin.git", base / "repo", base / "altro"
        ambiente = mock.patch.dict(os.environ, {**AUTORE, "RAMO_BASE": "sviluppo"})
        ambiente.start()
        self.addCleanup(ambiente.stop)
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.origin)], check=True)
        subprocess.run(["git", "clone", "-q", str(self.origin), str(self.altro)], check=True, capture_output=True)
        git(self.altro, "checkout", "-q", "-b", "main")
        (self.altro / "tools").mkdir()
        (self.altro / "tools" / "session_sync.sh").write_text(SCRIPT.read_text())
        self.pubblica("primo")
        subprocess.run(["git", "clone", "-q", str(self.origin), str(self.repo)], check=True, capture_output=True)
        git(self.repo, "switch", "-q", "-c", "cartella-condivisa")
        git(self.repo, "branch", "-q", "--set-upstream-to=origin/main")
        cartella_neutra.installa(self.repo)
        self.pubblica("secondo")  # la cartella resta indietro di una pubblicazione

    def pubblica(self, nome):
        (self.altro / nome).write_text(nome)
        git(self.altro, "add", "-A")
        git(self.altro, "commit", "-q", "-m", nome)
        git(self.altro, "push", "-q", "-u", "origin", "main")

    def stato(self, *righe):
        cartella = self.repo / "runs" / "cotti-ordini"
        cartella.mkdir(parents=True, exist_ok=True)
        (cartella / "fila-stato.txt").write_text("".join(r + "\n" for r in righe), encoding="utf-8")

    def passo(self, viva=True, **altro):
        return cartella_neutra.passo(self.repo, applica=True, viva=lambda: viva, **altro)

    def aggiornata(self):
        return (self.repo / "secondo").exists()

    def test_nessuna_sessione_si_allinea(self):
        self.stato("uno: avviato 2026-12-13 10:00:00", "uno: finito 2026-12-13 11:00:00 ✅")
        righe = self.passo()
        self.assertTrue(self.aggiornata())
        self.assertIn("aggiornata", righe[-1])
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), git(self.altro, "rev-parse", "HEAD"))
        self.assertEqual(self.passo(), [])  # già a posto: tace

    def test_senza_registro_della_fila_si_allinea(self):
        self.passo()
        self.assertTrue(self.aggiornata())

    def test_sessione_in_corso_non_si_tocca_e_dice_il_nome(self):
        self.stato("rilavora-pr-750: avviato 2026-12-13 10:44:00")
        righe = self.passo()
        self.assertFalse(self.aggiornata())
        self.assertIn("indietro di 1 pubblicazione", righe[-1])
        self.assertIn("quando finisce rilavora-pr-750", righe[-1])
        self.assertTrue(righe[-1].startswith("Lascio "))  # così il registro non la ripete ogni dieci minuti

    def test_avviato_rimasto_appeso_con_casa_spenta_non_blocca(self):
        self.stato("uno: avviato 2026-12-08 10:00:00")
        self.passo(viva=False)
        self.assertTrue(self.aggiornata())

    def test_con_modifiche_non_si_tocca(self):
        (self.repo / "primo").write_text("lavoro a metà")
        righe = self.passo()
        self.assertFalse(self.aggiornata())
        self.assertIn("modifiche non salvate", righe[-1])
        self.assertEqual((self.repo / "primo").read_text(), "lavoro a metà")

    def test_pull_che_fallisce_dice_il_motivo(self):
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "solo qui")  # non si può più andare solo avanti
        righe = self.passo()
        self.assertFalse(self.aggiornata())
        self.assertIn("fast-forward", righe[-1].lower())

    def test_rete_assente_dice_il_motivo(self):
        git(self.repo, "remote", "set-url", "origin", str(self.origin) + "-sparito")
        righe = self.passo()
        self.assertIn("non riesco a leggere le novità", righe[-1])
        self.assertIn("fatal", righe[-1])

    def test_comando_che_scade_non_solleva(self):
        def lento(comando, **altro):
            if comando[0] == "bash":
                raise subprocess.TimeoutExpired(comando, 1)
            return subprocess.run(comando, **altro)
        righe = self.passo(esegui=lento)
        self.assertIn("non riuscito", righe[-1])

    def test_pubblicazione_in_corso_aspetta(self):
        blocco = self.repo / ".git" / "session-sync.lock"
        blocco.mkdir()
        (blocco / "pid").write_text(str(os.getpid()))
        righe = self.passo()
        self.assertFalse(self.aggiornata())
        self.assertIn("pubblicazione in corso", righe[-1])
        (blocco / "pid").write_text("999999999")  # chi lo teneva non c'è più: il blocco vecchio non ferma
        self.passo()
        self.assertTrue(self.aggiornata())

    def test_senza_applica_solo_avvisa(self):
        git(self.repo, "fetch", "-q")
        righe = cartella_neutra.passo(self.repo)
        self.assertIn("Aggiornerei", righe[-1])
        self.assertFalse(self.aggiornata())

    def test_due_pubblicazioni_al_plurale(self):
        self.pubblica("terzo")
        self.stato("uno: avviato 2026-12-13 10:00:00")
        self.assertIn("indietro di 2 pubblicazioni", self.passo()[-1])

    def test_su_un_altro_ramo_non_fa_niente(self):
        git(self.repo, "switch", "-q", "-c", "appoggio")
        self.assertEqual(self.passo(), [])


if __name__ == "__main__":
    unittest.main()
