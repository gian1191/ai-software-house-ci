import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from types import SimpleNamespace

from tools import (land_automatico, pr_chiudi, pulizia_automatica, pulizia_rami_remoti, pulizia_sessioni_inutili,
                   rami_protetti, sessioni_superate_giro, unione_pr)


class ProtettiTest(unittest.TestCase):
    def test_protetti_in_ogni_forma(self):
        for r in ("main", "master", "HEAD", "sviluppo", "origin/sviluppo", "refs/heads/sviluppo", " Sviluppo ", ""):
            self.assertTrue(rami_protetti.protetto(r), r)

    def test_rami_normali(self):
        for r in ("ai/x", "ai-house/Ai-Software-House-1", "origin/ai/x"):
            self.assertFalse(rami_protetti.protetto(r), r)
        # K57: nome intero, così git non deve indovinare niente
        self.assertEqual(rami_protetti.comando_cancella("origin/ai/x"), ["git", "push", "origin", "--delete", "refs/heads/ai/x"])

    def test_protetti_scritti_in_modo_strano(self):
        """K57: `git push origin --delete heads/main` cancella davvero main: il guardiano deve riconoscerlo."""
        for r in ("heads/main", "heads/sviluppo", "/main", "remotes/origin/main", "HEADS/Main",
                  "refs/remotes/origin/sviluppo", "heads/heads/main", " /heads/sviluppo "):
            self.assertTrue(rami_protetti.protetto(r), r)
            with self.assertRaises(ValueError):
                rami_protetti.comando_cancella(r)

    def test_comando_finisce_col_nome_intero(self):
        for r in ("ai/x", "origin/ai/x", "refs/heads/ai/x", "heads/ai/x"):
            self.assertEqual(rami_protetti.comando_cancella(r)[-1], "refs/heads/ai/x", r)

    def test_comando_rifiutato(self):
        with self.assertRaises(ValueError):
            rami_protetti.comando_cancella("sviluppo")

    def test_pr_chiudi_non_tocca_sviluppo(self):
        chiamate = []
        ok, _ = pr_chiudi.chiudi(687, "sviluppo", "prova", lambda c, **k: chiamate.append(c) or SimpleNamespace(returncode=0))
        self.assertFalse(ok)
        self.assertEqual(chiamate, [])

    def test_unione_pr_rifiuta_head_sviluppo(self):
        with self.assertRaises(ValueError):
            unione_pr.passi_pr(687, "sviluppo", "/x", "r")

    def test_superate_non_valido(self):
        self.assertFalse(sessioni_superate_giro._ramo_valido("sviluppo"))

    def test_pulizia_automatica_salta_sviluppo(self):
        chiamate = []
        finto = lambda c, cwd=None, **k: chiamate.append(c) or SimpleNamespace(returncode=0, stdout="", stderr="")  # noqa: E731
        with mock.patch.object(pulizia_automatica, "_run", finto):
            righe = pulizia_automatica.esegui([{"ramo": "sviluppo", "azione": "chiudi_pr", "motivo": "x", "pr": 687}], Path("."), scrivi=lambda *_: None)
        self.assertFalse([c for c in chiamate if "close" in c or "--delete" in c])
        self.assertTrue(any("protetto" in r for r in righe))


def _git(cartella, *args):
    return subprocess.run(["git", *args], cwd=str(cartella), capture_output=True, text=True, check=False)


class GitVeroTest(unittest.TestCase):
    """K57 su un archivio finto: chiamati con «heads/main», i programmi non cancellano main; ai/… si cancella ancora."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.origine, self.lavoro = base / "origine.git", base / "lavoro"
        _git(base, "init", "-q", "--bare", "-b", "main", str(self.origine))
        _git(base, "clone", "-q", str(self.origine), str(self.lavoro))
        for chiave, valore in (("user.email", "prova@example.com"), ("user.name", "Prova"), ("commit.gpgsign", "false")):
            _git(self.lavoro, "config", chiave, valore)
        _git(self.lavoro, "checkout", "-q", "-b", "main")
        _git(self.lavoro, "commit", "-q", "--allow-empty", "-m", "primo")
        for ramo in ("main", "sviluppo", "ai/x", "ai-house/x", "riposo"):
            _git(self.lavoro, "push", "-q", "origin", f"HEAD:refs/heads/{ramo}")
        # il ramo «di casa» del finto è un altro: git da solo non rifiuta più di cancellare main (come su GitHub per sviluppo)
        _git(self.origine, "symbolic-ref", "HEAD", "refs/heads/riposo")
        self.sha = _git(self.lavoro, "rev-parse", "HEAD").stdout.strip()
        self.chiamate = []

    def tearDown(self):
        self._tmp.cleanup()

    def esegui(self, comando, cwd=None, **_):
        self.chiamate.append(list(comando))
        if comando[0] == "gh":  # niente GitHub: nessuna PR aperta, chiusure riuscite
            return SimpleNamespace(returncode=0, stdout="[]", stderr="")
        return subprocess.run(comando, cwd=str(cwd or self.lavoro), capture_output=True, text=True, check=False)

    def rami(self):
        uscita = _git(self.lavoro, "ls-remote", "--heads", "origin").stdout
        return {riga.split("\t")[1].removeprefix("refs/heads/") for riga in uscita.splitlines()}

    def cancellazioni(self):
        return [c for c in self.chiamate if "--delete" in c]

    def controlla_intatti(self, chi):
        self.assertIn("main", self.rami(), chi)
        self.assertIn("sviluppo", self.rami(), chi)
        self.assertEqual(self.cancellazioni(), [], chi)

    def test_git_cancella_davvero_main_col_nome_heads(self):
        """Il perché di K57: con il nome scritto a metà, git completa da solo e toglie main."""
        for ramo in ("main", "sviluppo"):
            _git(self.lavoro, "push", "-q", "origin", "--delete", f"heads/{ramo}")
            self.assertNotIn(ramo, self.rami())

    def test_nessun_programma_cancella_heads_main(self):
        pr_chiudi.chiudi(1, "heads/main", "prova", self.esegui)
        self.controlla_intatti("pr_chiudi")
        with mock.patch.object(pulizia_automatica, "_run", lambda c, cwd, check=False: self.esegui(c, cwd=cwd)):
            pulizia_automatica.esegui([{"ramo": "heads/main", "azione": "chiudi_pr", "motivo": "x"}], self.lavoro,
                                      scrivi=lambda *_: None)
        self.controlla_intatti("pulizia_automatica")
        fatti = lambda _n: {"cartella": False, "rif": True, "ramo": "heads/main", "sha": self.sha, "in_main": True}  # noqa: E731
        pulizia_sessioni_inutili._togli({"session": "s"}, self.lavoro, fatti, self.esegui)
        self.controlla_intatti("pulizia_sessioni_inutili")
        with mock.patch.object(sessioni_superate_giro, "PREFISSO", ""):
            self.assertFalse(sessioni_superate_giro._pulisci({"session": "heads/main", "motivo": "x"}, self.lavoro / "runs",
                                                             self.esegui))
        self.controlla_intatti("sessioni_superate_giro")
        with self.assertRaises(ValueError):
            unione_pr.passi_pr(1, "heads/main", str(self.lavoro), "r")
        self.assertFalse(land_automatico.togli_se_mio(self.lavoro, "heads/main", self.sha, esegui=self.esegui))
        self.controlla_intatti("land_automatico")
        self.assertIn("Non tolgo", pulizia_rami_remoti.togli(self.esegui, self.lavoro, "heads/main", self.sha, "x"))
        with self.assertRaises(ValueError):
            rami_protetti.comando_cancella("heads/main")
        self.controlla_intatti("pulizia_rami_remoti e comando_cancella")

    def test_un_ramo_ai_si_cancella_ancora(self):
        def tolto(ramo, chi):
            self.assertNotIn(ramo, self.rami(), chi)
            self.assertEqual(self.cancellazioni()[-1][-1], f"refs/heads/{ramo}", chi)
            _git(self.lavoro, "push", "-q", "origin", f"{self.sha}:refs/heads/{ramo}")  # lo rimetto per il prossimo

        self.assertTrue(pr_chiudi.chiudi(1, "ai-house/x", "prova", self.esegui)[0])
        tolto("ai-house/x", "pr_chiudi")
        with mock.patch.object(pulizia_automatica, "_run", lambda c, cwd, check=False: self.esegui(c, cwd=cwd)):
            pulizia_automatica.esegui([{"ramo": "ai/x", "azione": "chiudi_pr", "motivo": "x"}], self.lavoro,
                                      scrivi=lambda *_: None)
        tolto("ai/x", "pulizia_automatica")
        fatti = lambda _n: {"cartella": False, "rif": True, "ramo": "ai/x", "sha": self.sha, "in_main": True}  # noqa: E731
        pulizia_sessioni_inutili._togli({"session": "s"}, self.lavoro, fatti, self.esegui)
        tolto("ai/x", "pulizia_sessioni_inutili")
        self.assertTrue(sessioni_superate_giro._pulisci({"session": "x", "motivo": "x"}, self.lavoro / "runs", self.esegui))
        tolto("ai-house/x", "sessioni_superate_giro")
        ultimo = unione_pr.passi_pr(1, "ai/x", str(self.lavoro), "r")[-1]["comando"]
        self.esegui(ultimo)
        tolto("ai/x", "unione_pr")
        self.assertTrue(land_automatico.togli_se_mio(self.lavoro, "ai/x", self.sha, esegui=self.esegui))
        tolto("ai/x", "land_automatico")
        self.assertIn("Tolto il ramo", pulizia_rami_remoti.togli(self.esegui, self.lavoro, "ai/x", self.sha, "prova"))
        tolto("ai/x", "pulizia_rami_remoti")
        self.esegui(rami_protetti.comando_cancella("origin/ai/x"))
        tolto("ai/x", "comando_cancella")


class DuePrefissiTest(unittest.TestCase):
    def test_due_prefissi_uno_dentro_l_altro(self):
        """C69: serve un secondo giro quando il prefisso rimasto sta prima nell'elenco di quello appena tolto."""
        for r in ("refs/heads/heads/main", "heads/refs/heads/main", "origin/remotes/origin/sviluppo"):
            self.assertTrue(rami_protetti.protetto(r), r)


if __name__ == "__main__":
    unittest.main()
