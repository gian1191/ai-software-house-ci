"""pulizia_rami_inutili con git e gh finti: letture, rami superati, errori di git."""
import json
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tools import pulizia_rami_inutili as pri


def esito(codice=0, uscita=""):
    return subprocess.CompletedProcess([], codice, uscita, "")


def finto(risposte):
    chiamate = []

    def esegui(cmd, **kw):
        chiamate.append(cmd)
        for chiave, r in risposte.items():
            if cmd[: len(chiave)] == list(chiave):
                return r
        return esito(0, "")

    esegui.chiamate = chiamate
    return esegui


class LettureTest(unittest.TestCase):
    def test_unioni_ignora_righe_che_non_sono_unioni(self):
        e = finto({("git", "log"): esito(0, "100\tUnione PR 5 (ramo-a)\nxx\tUnione PR 6 (b)\n200\taltro commit\n")})
        self.assertEqual(pri.unioni_in_main(Path("."), e), {5: ("ramo-a", 100)})

    def test_leggi_pr(self):
        self.assertIsNone(pri.leggi_pr(Path("."), finto({("gh",): esito(1)})))
        self.assertEqual(pri.leggi_pr(Path("."), finto({("gh",): esito(0, "")})), [])
        self.assertIsNone(pri.leggi_pr(Path("."), finto({("gh",): esito(0, "no json")})))
        self.assertEqual(pri.leggi_pr(Path("."), finto({("gh",): esito(0, json.dumps([{"number": 1}]))})), [{"number": 1}])

    def test_ore_da(self):
        self.assertEqual(pri._ore_da(None), 0.0)
        self.assertEqual(pri._ore_da("ieri"), 0.0)
        self.assertAlmostEqual(pri._ore_da("1970-01-01T01:00:00Z", adesso=7200.0), 1.0)
        self.assertGreater(pri._ore_da("1970-01-01T01:00:00Z"), 1000)

    def test_cartella_runs(self):
        e = finto({("git", "rev-parse", "--path-format=absolute"): esito(0, "/repo/.git\n")})
        self.assertEqual(pri._cartella_runs(Path("/x"), e), Path("/repo/runs"))
        e = finto({("git", "rev-parse", "--path-format=absolute"): esito(0, "")})
        self.assertEqual(pri._cartella_runs(Path("/x"), e), Path("/x/runs"))

    def test_ordini_in_fila(self):
        with tempfile.TemporaryDirectory() as t:
            runs = Path(t)
            base = runs / "ordini"
            base.mkdir()
            (base / "uno.md").write_text("cita ai/ramo-x")
            with mock.patch("tools.fila_casa.leggi_fila", return_value=["uno.md", "manca.md"]), \
                    mock.patch("tools.percorsi_ordini.cartella_ordini", return_value=base):
                self.assertEqual(pri.ordini_in_fila(runs), "cita ai/ramo-x")
            with mock.patch("tools.fila_casa.leggi_fila", side_effect=OSError("no")):
                self.assertEqual(pri.ordini_in_fila(runs), "")


class MotivoTest(unittest.TestCase):
    def test_gh_non_risponde(self):
        self.assertEqual(pri._motivo_per_togliere("ai/x", 1, {}, None, ""), (None, "gh non risponde"))

    def test_ramo_senza_pr_superato(self):
        vecchio = int(time.time()) - 10 * 24 * 3600
        togli, lascia = pri._motivo_per_togliere("ai/x", vecchio, {}, [], "", superato=lambda r: "superato (x)")
        self.assertEqual((togli, lascia), ("superato (x)", None))
        togli, lascia = pri._motivo_per_togliere("ai/x", vecchio, {}, [], "", superato=lambda r: None)
        self.assertIsNone(togli)
        self.assertIn("senza PR", lascia)

    def test_pr_chiusa_da_poco_o_citata(self):
        pr = [{"number": 5, "state": "CLOSED", "headRefName": "ai/x", "closedAt": "2999-01-01T00:00:00Z", "mergedAt": None}]
        togli, lascia = pri._motivo_per_togliere("ai/x", 1, {}, pr, "")
        self.assertIsNone(togli)
        self.assertIn("chiusa da poco", lascia)


class PassoFintoTest(unittest.TestCase):
    VECCHIO = str(int(time.time()) - 10 * 24 * 3600)

    def passo(self, risposte, **kw):
        base = {("git", "rev-parse", "--verify", "origin/main"): esito(0, "abc"),
                ("git", "rev-parse", "--show-toplevel"): esito(0, "/altrove\n"),
                ("git", "rev-parse", "--path-format=absolute"): esito(0, "/altrove/.git\n"),
                ("git", "rev-parse", "--verify", "-q"): esito(0, "c0c0c0c0c0\n"),  # punta del ramo, e copia già uguale
                ("gh",): esito(0, "[]")}
        e = finto(dict(sorted({**base, **risposte}.items(), key=lambda v: -len(v[0]))))  # prima le più precise
        with mock.patch.object(pri.locali, "_worktree_per_ramo", return_value=kw.pop("worktree", {})), \
                mock.patch.object(pri.locali, "_sessione_viva", return_value=kw.pop("viva", False)), \
                mock.patch.object(pri, "ordini_in_fila", return_value=""):
            return pri.passo(Path("/altrove"), e, **kw), e

    def elenco(self, *rami):
        return {("git", "for-each-ref"): esito(0, "\n".join(f"{r} {self.VECCHIO}" for r in rami))}

    def test_origin_main_mancante(self):
        righe, _ = self.passo({("git", "rev-parse", "--verify", "origin/main"): esito(1)})
        self.assertIn("origin/main non trovato", righe[0])

    def test_rami_locali_illeggibili(self):
        righe, _ = self.passo({("git", "for-each-ref"): esito(1)})
        self.assertIn("non riesco a leggere i rami", righe[0])

    def test_cartella_in_uso_resta(self):
        righe, _ = self.passo(self.elenco("ai/x"), worktree={"ai/x": "/altrove"})
        self.assertEqual(righe, ["Lascio 1 rami (cartella in uso): ai/x"])

    def test_sessione_viva_resta(self):
        righe, _ = self.passo(self.elenco("ai/x"), viva=True)
        self.assertEqual(righe, ["Lascio 1 rami (sessione viva): ai/x"])

    def test_ramo_con_data_illeggibile_conta_come_recente(self):
        righe, _ = self.passo({("git", "for-each-ref"): esito(0, "ai/x senzadata")})
        self.assertIn("lavoro recente", righe[0])

    def test_ramo_superato_fa_la_copia_di_sicurezza(self):
        pr = {("git", "for-each-ref"): esito(0, f"ai/x {self.VECCHIO}"),
              ("git", "rev-parse", "--verify", "-q", "refs/tags/archivio/ai/x^{commit}"): esito(1)}
        with mock.patch.object(pri.ramo_superato, "ramo_superato", return_value="il lavoro è superato (superato)"):
            righe, e = self.passo(pr)
        self.assertIn(["git", "tag", "archivio/ai/x", "c0c0c0c0c0"], [c[:4] for c in e.chiamate])
        self.assertTrue(any("Cancellato il ramo locale ai/x" in r for r in righe))

    def test_copia_di_sicurezza_fallita_lascia_il_ramo(self):
        risposte = {("git", "for-each-ref"): esito(0, f"ai/x {self.VECCHIO}"), ("git", "tag"): esito(1),
                    ("git", "rev-parse", "--verify", "-q", "refs/tags/archivio/ai/x^{commit}"): esito(1)}
        with mock.patch.object(pri.ramo_superato, "ramo_superato", return_value="superato (superato)"):
            righe, e = self.passo(risposte)
        self.assertEqual(righe, ["Lascio 1 rami (non riesco a fare la copia di sicurezza): ai/x"])
        self.assertNotIn("branch", [c[1] for c in e.chiamate])

    def test_punta_illeggibile_lascia_il_ramo(self):
        risposte = {**self.unito(), ("git", "rev-parse", "--verify", "-q", "refs/heads/ai/pr-9"): esito(1)}
        righe, e = self.passo(risposte)
        self.assertEqual(righe, ["Lascio 1 rami (non riesco a fare la copia di sicurezza): ai/pr-9"])
        self.assertNotIn("branch", [c[1] for c in e.chiamate])

    def unito(self):
        return {("git", "for-each-ref"): esito(0, f"ai/pr-9 {self.VECCHIO}"),
                ("git", "log"): esito(0, f"{int(self.VECCHIO) + 5}\tUnione PR 9 (x)\n")}

    def test_cartella_non_si_toglie(self):
        righe, _ = self.passo({**self.unito(), ("git", "status"): esito(0, ""), ("git", "worktree", "remove"): esito(1)},
                              worktree={"ai/pr-9": "/w"})
        self.assertEqual(righe, ["Lascio 1 rami (non riesco a togliere la cartella): ai/pr-9"])

    def test_cartella_tolta_e_poi_branch_che_git_rifiuta(self):
        righe, _ = self.passo({**self.unito(), ("git", "status"): esito(0, ""), ("git", "branch"): esito(1)},
                              worktree={"ai/pr-9": "/w"})
        self.assertIn("Tolta la cartella /w.", righe)
        self.assertIn("Lascio 1 rami (git non lo cancella): ai/pr-9", righe)

    def test_senza_applica_dice_cosa_toglierebbe_con_la_cartella(self):
        righe, _ = self.passo({**self.unito(), ("git", "status"): esito(0, "")}, worktree={"ai/pr-9": "/w"}, applica=False)
        self.assertEqual(len(righe), 1)
        self.assertTrue(righe[0].startswith("Toglierei la cartella /w e il ramo ai/pr-9"))


if __name__ == "__main__":
    unittest.main()
