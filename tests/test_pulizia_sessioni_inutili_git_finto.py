"""pulizia_sessioni_inutili con git e gh finti: processi, rami, cartelle, PR e riga di comando."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import pulizia_sessioni_inutili as inutili


def esito(codice=0, uscita=""):
    return subprocess.CompletedProcess([], codice, uscita, "")


def finto(risposte):
    """esegui finto: `risposte` mappa i primi argomenti git (o gh) a un esito; il resto vale esito(0)."""
    chiamate = []

    def esegui(cmd, **kw):
        chiamate.append(cmd)
        for chiave, r in risposte.items():
            if cmd[: len(chiave)] == list(chiave):
                return r(cmd) if callable(r) else r
        return esito(0, "")

    esegui.chiamate = chiamate
    return esegui


class TestVivo(unittest.TestCase):
    def test_processo_vivo_morto_e_senza_permesso(self):
        with mock.patch.object(inutili.os, "kill") as kill:
            self.assertTrue(inutili._vivo(123))
            kill.side_effect = ProcessLookupError
            self.assertFalse(inutili._vivo(123))
            kill.side_effect = PermissionError
            self.assertTrue(inutili._vivo(123))
        self.assertFalse(inutili._vivo("non-un-numero"))
        self.assertFalse(inutili._vivo(None))


class TestRamo(unittest.TestCase):
    def test_punta_a_prima_locale_poi_origin_poi_niente(self):
        e = finto({("git", "rev-parse", "--verify", "-q", "refs/heads/r"): esito(0, "abc\n")})
        self.assertEqual(inutili._punta_a(e, Path("."), "r"), ("refs/heads/r", "abc"))
        e = finto({("git", "rev-parse", "--verify", "-q", "refs/heads/r"): esito(1),
                   ("git", "rev-parse", "--verify", "-q", "refs/remotes/origin/r"): esito(0, "def\n")})
        self.assertEqual(inutili._punta_a(e, Path("."), "r"), ("refs/remotes/origin/r", "def"))
        e = finto({("git", "rev-parse"): esito(1)})
        self.assertEqual(inutili._punta_a(e, Path("."), "r"), ("", ""))

    def test_gia_in_main_per_cherry(self):
        self.assertFalse(inutili._ramo_gia_in_main(finto({("git", "cherry"): esito(1)}), Path("."), "r"))
        self.assertTrue(inutili._ramo_gia_in_main(finto({("git", "cherry"): esito(0, "- aaa\n")}), Path("."), "r"))

    def test_gia_in_main_per_albero_uguale_anche_con_squash(self):
        base = {("git", "cherry"): esito(0, "+ aaa\n")}
        uguale = finto({**base, ("git", "merge-tree"): esito(0, "tree1\n"),
                        ("git", "rev-parse", "origin/main^{tree}"): esito(0, "tree1\n")})
        self.assertTrue(inutili._ramo_gia_in_main(uguale, Path("."), "r"))
        diverso = finto({**base, ("git", "merge-tree"): esito(0, "tree2\n"),
                         ("git", "rev-parse", "origin/main^{tree}"): esito(0, "tree1\n")})
        self.assertFalse(inutili._ramo_gia_in_main(diverso, Path("."), "r"))
        conflitto = finto({**base, ("git", "merge-tree"): esito(1, "")})
        self.assertFalse(inutili._ramo_gia_in_main(conflitto, Path("."), "r"))
        vuoto = finto({**base, ("git", "merge-tree"): esito(0, "")})
        self.assertFalse(inutili._ramo_gia_in_main(vuoto, Path("."), "r"))

    def test_fatti_sessione(self):
        with tempfile.TemporaryDirectory() as t:
            cwd = Path(t)
            (cwd / "runs" / "s1" / "worktree").mkdir(parents=True)
            e = finto({("git", "rev-parse", "--verify", "-q", "refs/heads/" + inutili.PREFISSO + "s1"): esito(0, "abc"),
                       ("git", "cherry"): esito(0, "")})
            f = inutili.fatti_sessione(cwd, "s1", e)
            self.assertEqual((f["rif"], f["sha"], f["cartella"], f["in_main"]),
                             ("refs/heads/" + inutili.PREFISSO + "s1", "abc", True, True))
            senza = inutili.fatti_sessione(cwd, "s2", finto({("git", "rev-parse"): esito(1)}))
            self.assertEqual((senza["rif"], senza["cartella"], senza["in_main"]), ("", False, False))


class TestPrAperte(unittest.TestCase):
    def test_letture(self):
        ok = finto({("gh",): esito(0, json.dumps([{"headRefName": "a"}, {"headRefName": "b"}]))})
        self.assertEqual(inutili._pr_aperte(Path("."), ok), {"a", "b"})
        self.assertEqual(inutili._pr_aperte(Path("."), finto({("gh",): esito(0, "")})), set())
        self.assertIsNone(inutili._pr_aperte(Path("."), finto({("gh",): esito(1)})))
        self.assertIsNone(inutili._pr_aperte(Path("."), finto({("gh",): esito(0, "non json")})))
        self.assertIsNone(inutili._pr_aperte(Path("."), finto({("gh",): esito(0, '[{"altro": 1}]')})))


class TestTogli(unittest.TestCase):
    def fatti(self, **kw):
        base = {"ramo": "ai-house/s", "rif": "", "sha": "", "cartella": False, "in_main": False}
        return lambda _n: {**base, **kw}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cwd = Path(self.tmp.name)
        self.voce = {"session": "s", "motivo": "m"}

    def test_cartella_non_sua(self):
        self.assertTrue(inutili._cartella_non_sua(finto({("git", "rev-parse"): esito(1)}), Path("."), "r"))
        self.assertTrue(inutili._cartella_non_sua(finto({("git", "rev-parse"): esito(0, "altro\n")}), Path("."), "r"))
        self.assertFalse(inutili._cartella_non_sua(finto({("git", "rev-parse"): esito(0, "r\n")}), Path("."), "r"))
        self.assertFalse(inutili._cartella_non_sua(finto({("git", "rev-parse"): esito(0, "\n")}), Path("."), "r"))

    def test_senza_cartella_e_senza_ramo(self):
        self.assertEqual(inutili._togli(self.voce, self.cwd, self.fatti(), finto({})), "")

    def test_cartella_rotta_si_pota_e_il_ramo_in_main_si_cancella(self):
        e = finto({("git", "rev-parse", "--abbrev-ref"): esito(1)})
        nota = inutili._togli(self.voce, self.cwd, self.fatti(cartella=True, rif="refs/heads/ai-house/s", sha="abc",
                                                              in_main=True), e)
        self.assertEqual(nota, " [ramo ai-house/s a abc]")
        comandi = [c[1:3] for c in e.chiamate]
        self.assertIn(["worktree", "prune"], comandi)
        self.assertIn(["branch", "-D"], comandi)
        self.assertIn(["push", "origin"], comandi)

    def test_cartella_con_modifiche_non_si_tocca(self):
        e = finto({("git", "rev-parse", "--abbrev-ref"): esito(0, "ai-house/s\n"), ("git", "status"): esito(0, " M f.py\n")})
        self.assertIsNone(inutili._togli(self.voce, self.cwd, self.fatti(cartella=True), e))
        e = finto({("git", "rev-parse", "--abbrev-ref"): esito(0, "ai-house/s\n"), ("git", "status"): esito(1)})
        self.assertIsNone(inutili._togli(self.voce, self.cwd, self.fatti(cartella=True), e))

    def test_cartella_pulita_si_toglie_ma_non_si_toglie_se_git_rifiuta(self):
        pulita = {("git", "rev-parse", "--abbrev-ref"): esito(0, "ai-house/s\n"), ("git", "status"): esito(0, "")}
        e = finto(pulita)
        self.assertEqual(inutili._togli(self.voce, self.cwd, self.fatti(cartella=True), e), "")
        self.assertIn(["git", "worktree", "remove"], [c[:3] for c in e.chiamate])
        rifiuta = finto({**pulita, ("git", "worktree", "remove"): esito(1)})
        self.assertIsNone(inutili._togli(self.voce, self.cwd, self.fatti(cartella=True), rifiuta))

    def test_ramo_con_lavoro_non_in_main_resta(self):
        e = finto({})
        nota = inutili._togli(self.voce, self.cwd, self.fatti(rif="refs/heads/ai-house/s", sha="abc"), e)
        self.assertEqual(nota, " [ramo ai-house/s a abc]")
        self.assertNotIn("branch", [c[1] for c in e.chiamate])


class TestPasso(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cwd = Path(self.tmp.name)

    def sommario(self, nome="s"):
        return {"session": nome, "project": "p", "task": "Ordine", "status": "non approvata",
                "last": 1_000_000.0, "started": 1_000_000.0}

    def test_senza_gh_non_tocca_niente(self):
        righe = inutili.passo(self.cwd, "20261127", sommari=[], esegui=finto({("gh",): esito(1)}))
        self.assertEqual(righe, ["Non riesco a leggere le PR con gh: non tocco nessuna sessione."])

    def test_legge_le_sessioni_dall_ufficio_e_costruisce_fatti(self):
        ufficio = mock.Mock()
        ufficio.summaries.return_value = [self.sommario()]
        e = finto({("gh",): esito(0, "[]"), ("git", "rev-parse", "--verify", "-q"): esito(1)})
        with mock.patch("tools.visual_office.Office", return_value=ufficio):
            righe = inutili.passo(self.cwd, "20261127", esegui=e, adesso=2_000_000.0)
        ufficio.scan.assert_called_once_with()
        self.assertEqual(len(righe), 1)
        self.assertIn("Toglierei la sessione s", righe[0])
        self.assertIn(["git", "fetch", "-q", "origin", "main"], e.chiamate)

    def test_applica_con_cartella_che_non_si_puo_togliere(self):
        fatti = lambda n: {"ramo": "ai-house/" + n, "rif": "", "sha": "", "cartella": True, "in_main": False}  # noqa: E731
        (self.cwd / "runs" / "s" / "worktree").mkdir(parents=True)
        e = finto({("git", "rev-parse", "--abbrev-ref"): esito(0, "ai-house/s\n"), ("git", "status"): esito(0, " M x\n")})
        registrate = []
        with mock.patch.object(inutili, "da_togliere", return_value=([{"session": "s", "motivo": "m"}], [])):
            righe = inutili.passo(self.cwd, "20261127", applica=True, sommari=[self.sommario()], fatti=fatti,
                                  pr_aperte=set(), esegui=e, registra=registrate.append)
        self.assertEqual(len(righe), 1)
        self.assertIn("Non ho potuto togliere la sessione s", righe[0])
        self.assertEqual(registrate, [righe])

    def test_applica_registra_con_la_funzione_di_default(self):
        with mock.patch.object(inutili, "da_togliere", return_value=([], [{"session": "v", "motivo": "vecchia"}])), \
                mock.patch.object(inutili.pulizia_automatica, "registra") as registra:
            righe = inutili.passo(self.cwd, "20261127", applica=True, sommari=[], fatti=lambda n: {}, pr_aperte=set())
        self.assertEqual(righe, ["Tengo la sessione v: vecchia."])
        registra.assert_called_once_with(self.cwd, righe)

    def test_main(self):
        with mock.patch.object(inutili, "passo", return_value=["una riga"]) as passo, mock.patch("builtins.print") as stampa:
            self.assertEqual(inutili.main(["--esegui", "--cwd", str(self.cwd)]), 0)
        self.assertTrue(passo.call_args.kwargs["applica"])
        stampa.assert_called_once_with("una riga")
        with mock.patch.object(inutili, "passo", return_value=[]), mock.patch("builtins.print") as stampa:
            self.assertEqual(inutili.main(["--cwd", str(self.cwd)]), 0)
        stampa.assert_called_once_with("Niente da togliere.")


if __name__ == "__main__":
    unittest.main()
