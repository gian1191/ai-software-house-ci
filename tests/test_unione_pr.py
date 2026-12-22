import subprocess
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest import mock

from tools import unione_pr
from tools import verde_per_unire as vpu

TESTA = "a" * 40


class TestUnionePr(unittest.TestCase):
    def test_ricetta_funziona_con_qualunque_nome_di_ramo(self):
        passi = unione_pr.passi_pr(211, "claude/project-thread-ixehky", "/r", "Revisione", testa=TESTA)
        self.assertEqual(passi[0]["nome"], "verde della copia pubblica")  # S12: prima di tutto il «sì»
        self.assertEqual(passi[1]["comando"], ["tools/session_sync.sh", "start", "pr-211"])
        self.assertIn(["git", "merge", "--squash", TESTA], [p["comando"] for p in passi])
        self.assertEqual(passi[-1]["comando"], ["git", "push", "origin", "--delete", "refs/heads/claude/project-thread-ixehky"])
        nomi = [p["nome"] for p in passi]
        self.assertLess(nomi.index("revisione firmata"), nomi.index("pubblica"))
        self.assertLess(nomi.index("pubblica"), nomi.index("chiudi la richiesta"))

    def test_main_master_e_ramo_base_mai_uniti(self):
        for ramo in ("main", "master", "sviluppo"):
            with self.assertRaises(ValueError):
                unione_pr.passi_pr(1, ramo, "/r", "Revisione")

    def test_ricetta_non_legge_i_controlli_del_privato(self):
        comandi = str([p["comando"] for p in unione_pr.passi_pr(1, "claude/x", "/r", "Revisione")])
        self.assertNotIn("statusCheckRollup", comandi)
        self.assertNotIn("checks", comandi.replace("land_checks", ""))

    def test_tema_della_richiesta(self):
        self.assertEqual(unione_pr.tema_pr("12"), "pr-12")

    def test_stop_se_sonar_peggiora(self):
        ok = {"gate": "OK", "nuove": 0}
        self.assertIsNone(unione_pr.sonar_peggiorato(ok, ok))
        self.assertIn("Quality Gate", unione_pr.sonar_peggiorato(ok, {"gate": "ERROR", "nuove": 0}))
        self.assertIn("issue nuove", unione_pr.sonar_peggiorato(ok, {"gate": "OK", "nuove": 2}))
        rosso = {"gate": "ERROR", "nuove": 14}
        self.assertIsNone(unione_pr.sonar_peggiorato(rosso, rosso))

    def test_ramo_non_valido_solleva_errore(self):
        with self.assertRaises(ValueError) as ctx:
            unione_pr.passi_pr(1, "main; rm -rf /", "/tmp", "test")
        self.assertEqual(str(ctx.exception), "nome ramo non valido")
        with self.assertRaises(ValueError):
            unione_pr.passi_pr(1, "main && malicious", "/tmp", "test")
        with self.assertRaises(ValueError):
            unione_pr.passi_pr(1, "main|evil", "/tmp", "test")
        # Rami validi non sollevano errore
        unione_pr.passi_pr(1, "claude/feature", "/tmp", "test")
        unione_pr.passi_pr(1, "ai-house/123", "/tmp", "test")
        unione_pr.passi_pr(1, "feature_branch-1", "/tmp", "test")


def _git(cartella, *argomenti):
    fatto = subprocess.run(["git", "-c", "user.name=p", "-c", "user.email=p@example.com", "-c", "commit.gpgsign=false",
                            *argomenti], cwd=cartella, capture_output=True, text=True, check=True)
    return fatto.stdout.strip()


class SiUnisceLoShaControllato(unittest.TestCase):
    """G35 (3): il passo che unisce usa lo sha del «sì», e se la richiesta cambia nel frattempo la ricetta si ferma."""

    def test_il_passo_che_unisce_ha_lo_sha_e_non_il_nome_del_ramo(self):
        passi = unione_pr.passi_pr(12, "ai/l93-prova", "/r", "Revisione", testa=TESTA)
        unisce = next(p for p in passi if p["nome"] == "porta il lavoro")
        self.assertEqual(unisce["comando"], ["git", "merge", "--squash", TESTA])
        self.assertNotIn("ai/l93-prova", str(unisce))
        self.assertEqual(passi[0]["comando"][-2:], ["--testa", TESTA])

    def test_i_controlli_della_testa_stanno_fra_lo_scarico_e_l_unione(self):
        nomi = [p["nome"] for p in unione_pr.passi_pr(12, "ai/l93-prova", "/r", "Revisione", testa=TESTA)]
        scarica, unisce = nomi.index("scarica il ramo"), nomi.index("porta il lavoro")
        self.assertEqual(nomi[scarica + 1:unisce], list(unione_pr.CONTROLLI_TESTA))

    def test_senza_lo_sha_controllato_non_c_e_niente_da_unire(self):
        passi = unione_pr.passi_pr(12, "ai/l93-prova", "/r", "Revisione")
        unisce = next(p for p in passi if p["nome"] == "porta il lavoro")
        self.assertEqual(unisce["comando"][-1], unione_pr.NON_LETTA)
        self.assertNotIn("ai/l93-prova", str(unisce))
        self.assertNotIn("--testa", passi[0]["comando"])

    def test_sha_scritto_male_non_entra_nella_ricetta(self):
        for testa in ("abc", "--upload-pack=x", "A" * 40):
            with self.subTest(testa), self.assertRaises(ValueError):
                unione_pr.passi_pr(12, "ai/l93-prova", "/r", "Revisione", testa=testa)

    def test_ricetta_con_lo_sha_letto_dalla_richiesta(self):
        quando = datetime(2026, 12, 9, tzinfo=UTC)
        letta = []

        def leggi(numero):
            letta.append(numero)
            return vpu.Richiesta(numero, "ai/l93-prova", TESTA, "sviluppo", quando)

        passi = unione_pr.ricetta(12, "ai/l93-prova", "/r", "Revisione", leggi=leggi)
        self.assertEqual(letta, [12])
        self.assertIn(["git", "merge", "--squash", TESTA], [p["comando"] for p in passi])
        with self.assertRaises(ValueError):
            unione_pr.ricetta(12, "ai/altro", "/r", "Revisione", leggi=leggi)

    def test_ricetta_legge_con_verde_per_unire(self):
        quando = datetime(2026, 12, 9, tzinfo=UTC)
        with mock.patch.object(vpu, "richiesta", return_value=vpu.Richiesta(5, "ai/x", TESTA, "sviluppo", quando)):
            passi = unione_pr.ricetta(5, "ai/x", "/r", "Revisione")
        self.assertEqual(passi[0]["comando"][-1], TESTA)


class TestaCambiataDaVero(unittest.TestCase):
    """La ricetta lanciata davvero, con git: origin, il ramo della richiesta e la cartella di chi unisce."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        radice = Path(tmp.name)
        self.origine, self.casa, self.altro = radice / "origine.git", radice / "casa", radice / "altro"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "sviluppo", str(self.origine)], check=True)
        subprocess.run(["git", "clone", "-q", str(self.origine), str(self.altro)], check=True, capture_output=True)
        (self.altro / "a.txt").write_text("uno\n", encoding="utf-8")
        _git(self.altro, "add", "a.txt")
        _git(self.altro, "commit", "-q", "-m", "base")
        _git(self.altro, "push", "-q", "origin", "HEAD:refs/heads/sviluppo", "HEAD:refs/heads/ai/x")
        self.testa = _git(self.altro, "rev-parse", "HEAD")
        subprocess.run(["git", "clone", "-q", str(self.origine), str(self.casa)], check=True, capture_output=True)

    def lancia_fino_all_unione(self, testa="letta"):
        """Come chi esegue la ricetta: i passi in fila dallo scarico all'unione, fermi al primo che non riesce."""
        passi = unione_pr.passi_pr(1, "ai/x", str(self.casa), "Revisione", testa=self.testa if testa == "letta" else testa)
        nomi = [p["nome"] for p in passi]
        fatti = []
        for passo in passi[nomi.index("scarica il ramo"):nomi.index("porta il lavoro")]:
            fatto = subprocess.run(passo["comando"], cwd=passo["cartella"], capture_output=True, check=False)
            fatti.append(passo["nome"])
            if fatto.returncode != 0:
                return fatti, False
        return fatti, True

    def test_richiesta_uguale_la_ricetta_va_avanti(self):
        self.assertEqual(self.lancia_fino_all_unione(), (["scarica il ramo", *unione_pr.CONTROLLI_TESTA], True))

    def test_commit_aggiunto_dopo_il_si_ferma_la_ricetta(self):
        (self.altro / "a.txt").write_text("due\n", encoding="utf-8")
        _git(self.altro, "commit", "-q", "-am", "aggiunto dopo il sì")
        _git(self.altro, "push", "-q", "origin", "HEAD:refs/heads/ai/x")
        fatti, avanti = self.lancia_fino_all_unione()
        self.assertFalse(avanti)
        self.assertNotIn("porta il lavoro", fatti)

    def test_ramo_riportato_indietro_dopo_il_si_ferma_la_ricetta(self):
        (self.altro / "a.txt").write_text("due\n", encoding="utf-8")
        _git(self.altro, "commit", "-q", "-am", "controllato")
        _git(self.altro, "push", "-q", "origin", "HEAD:refs/heads/ai/x")
        self.testa = _git(self.altro, "rev-parse", "HEAD")
        _git(self.casa, "fetch", "-q", "origin")  # il «sì» l'ha scaricato e controllato
        _git(self.altro, "push", "-q", "-f", "origin", "HEAD~1:refs/heads/ai/x")
        fatti, avanti = self.lancia_fino_all_unione()
        self.assertFalse(avanti)
        self.assertEqual(fatti[-1], unione_pr.CONTROLLI_TESTA[-1])

    def test_etichetta_col_nome_del_segnaposto_vecchio_non_fa_unire(self):
        """Il segnaposto vecchio era un nome valido: un'etichetta con quel nome sulla testa del ramo faceva passare
        i controlli della ricetta senza sha. Con il segnaposto di adesso tutti e due i controlli falliscono."""
        _git(self.casa, "fetch", "-q", "origin")
        _git(self.casa, "tag", "sha-non-letto-dal-verde", "origin/ai/x")
        passi = unione_pr.passi_pr(1, "ai/x", str(self.casa), "Revisione")
        for passo in (p for p in passi if p["nome"] in unione_pr.CONTROLLI_TESTA):
            with self.subTest(passo["nome"]):
                fatto = subprocess.run(passo["comando"], cwd=passo["cartella"], capture_output=True, check=False)
                self.assertNotEqual(fatto.returncode, 0)
        fatti, avanti = self.lancia_fino_all_unione(testa=None)
        self.assertFalse(avanti)
        self.assertNotIn("porta il lavoro", fatti)

    def test_git_rifiuta_il_segnaposto_come_nome(self):
        for nome in (["--branch", unione_pr.NON_LETTA], [f"refs/heads/{unione_pr.NON_LETTA}"],
                     [f"refs/tags/{unione_pr.NON_LETTA}"]):
            with self.subTest(nome):
                fatto = subprocess.run(["git", "check-ref-format", *nome], cwd=self.casa, capture_output=True, check=False)
                self.assertNotEqual(fatto.returncode, 0)


if __name__ == "__main__":
    unittest.main()
