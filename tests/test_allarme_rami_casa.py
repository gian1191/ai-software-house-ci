"""Ordine G51: il campanello dei due rami principali suonato dalla casa a ogni giro (tools/allarme_rami_casa.py).

Le prove usano git vero (un «GitHub» finto in una cartella) e un `gh` finto: commit da richiesta unita = zitto,
commit diretto = avviso, push forzato indietro = avviso, ramo sparito = avviso, GitHub che non risponde = avviso,
stesso commit in due giri = un avviso solo.
"""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import allarme_rami_casa as ar
from tools import pulizia_tutta as pt

AMBIENTE_GIT = {"GIT_AUTHOR_NAME": "Prova", "GIT_AUTHOR_EMAIL": "prova@example.invalid",
                "GIT_COMMITTER_NAME": "Prova", "GIT_COMMITTER_EMAIL": "prova@example.invalid",
                "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def git(cartella, *argomenti):
    return subprocess.run(["git", *argomenti], cwd=str(cartella), capture_output=True, text=True, check=True,
                          timeout=60).stdout.strip()


class Mondo(unittest.TestCase):
    """Un «GitHub» (cartella nuda), una copia di chi scrive e la cartella della casa."""

    def setUp(self):
        patch = mock.patch.dict(os.environ, AMBIENTE_GIT)
        patch.start()
        self.addCleanup(patch.stop)
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        radice = Path(self._tmp.name)
        self.origin, self.scrive, self.casa = radice / "origin.git", radice / "scrive", radice / "casa"
        git(radice, "init", "-q", "--bare", "-b", "main", str(self.origin))
        git(radice, "clone", "-q", str(self.origin), str(self.scrive))
        git(self.scrive, "checkout", "-q", "-b", "main")
        self.commit("inizio")
        git(self.scrive, "push", "-q", "origin", "main", "main:sviluppo")
        git(radice, "clone", "-q", str(self.origin), str(self.casa))
        self.memoria = radice / "memoria" / "allarme-rami.json"
        self.risposte: dict[str, str | None] = {}  # sha → risposta di GitHub (None: GitHub non risponde)
        self.avvisi: list[tuple[str, str]] = []
        self.rotti: set[str] = set()  # comandi git che falliscono, per parola chiave

    def commit(self, titolo, ramo=None):
        if ramo:
            git(self.scrive, "checkout", "-q", ramo)
        git(self.scrive, "commit", "-q", "--allow-empty", "-m", titolo)
        return git(self.scrive, "rev-parse", "HEAD")

    def spingi(self, *argomenti):
        git(self.scrive, "push", "-q", "origin", *argomenti)

    def unita(self, sha, ramo):
        self.risposte[sha] = json.dumps([{"number": 7, "merged_at": "2026-12-22T00:00:00Z", "base": {"ref": ramo}}])

    def esegui(self, argomenti, **opzioni):
        if argomenti[0] == "gh":
            sha = argomenti[2].split("/")[-2]
            risposta = self.risposte.get(sha, "[]")
            if risposta is None:
                return subprocess.CompletedProcess(argomenti, 1, "", "HTTP 502")
            return subprocess.CompletedProcess(argomenti, 0, risposta, "")
        if argomenti[:3] == ["git", "remote", "get-url"]:
            return subprocess.CompletedProcess(argomenti, 0, "git@github.com:io/progetto.git\n", "")
        if any(parola in argomenti for parola in self.rotti):
            return subprocess.CompletedProcess(argomenti, 128, "", "rotto")
        return subprocess.run(argomenti, **opzioni)

    def giro(self):
        return ar.passo(self.casa, esegui=self.esegui, avvisa=lambda titolo, testo: self.avvisi.append((titolo, testo)),
                        memoria=self.memoria)

    def scritto(self):
        return "\n".join(testo for _, testo in self.avvisi)


class Campanello(Mondo):
    def test_primo_giro_ricorda_e_tace(self):
        righe = self.giro()
        self.assertEqual(self.avvisi, [])
        self.assertIn("comincio a guardare main", righe[0])
        visti = json.loads(self.memoria.read_text(encoding="utf-8"))["visti"]
        self.assertEqual(set(visti), {"main", "sviluppo"})

    def test_niente_di_nuovo_tace(self):
        self.giro()
        self.assertEqual(self.giro(), [])
        self.assertEqual(self.avvisi, [])

    def test_commit_da_richiesta_unita_tace(self):
        self.giro()
        sha = self.commit("Unisce la PR 7: lavoro", "sviluppo")
        self.unita(sha, "sviluppo")
        self.spingi("sviluppo")
        self.giro()
        self.assertEqual(self.avvisi, [])

    def test_commit_diretto_suona(self):
        self.giro()
        sha = self.commit("scritto a mano", "sviluppo")
        self.spingi("sviluppo")
        righe = self.giro()
        self.assertEqual(len(self.avvisi), 1)
        self.assertEqual(self.avvisi[0][0], ar.TITOLO)
        self.assertIn(f"commit {sha[:8]}", self.scritto())
        self.assertIn("non viene da una richiesta unita in sviluppo", self.scritto())
        self.assertTrue(any(sha[:8] in riga for riga in righe))

    def test_richiesta_unita_in_un_altro_ramo_suona(self):
        self.giro()
        sha = self.commit("lavoro di un altro ramo", "main")
        self.unita(sha, "sviluppo")
        self.spingi("main")
        self.giro()
        self.assertIn("non viene da una richiesta unita in main", self.scritto())

    def test_stesso_commit_due_giri_un_avviso_solo(self):
        self.giro()
        self.commit("scritto a mano", "main")
        self.spingi("main")
        self.giro()
        self.giro()
        self.assertEqual(len(self.avvisi), 1)

    def test_push_forzato_indietro_suona(self):
        self.giro()
        prima = git(self.scrive, "rev-parse", "main")
        sha = self.commit("lavoro", "main")
        self.unita(sha, "main")
        self.spingi("main")
        self.giro()
        self.assertEqual(self.avvisi, [])
        self.spingi("--force", f"{prima}:refs/heads/main")
        self.giro()
        self.assertIn("main è tornato indietro (push forzato)", self.scritto())

    def test_push_forzato_con_commit_nuovo_suona_due_volte(self):
        self.giro()
        git(self.scrive, "checkout", "-q", "main")
        git(self.scrive, "commit", "-q", "--amend", "--allow-empty", "-m", "riscritto")
        self.spingi("--force", "main")
        self.giro()
        self.assertIn("tornato indietro", self.scritto())
        self.assertIn("«riscritto» non viene da una richiesta unita", self.scritto())

    def test_ramo_sparito_suona_una_volta(self):
        self.giro()
        self.spingi("--delete", "sviluppo")
        self.giro()
        self.giro()
        self.assertEqual(len(self.avvisi), 1)
        self.assertIn("Il ramo sviluppo non c'è più su GitHub", self.scritto())

    def test_github_che_non_risponde_suona_una_volta(self):
        self.giro()
        sha = self.commit("lavoro", "sviluppo")
        self.risposte[sha] = None
        self.spingi("sviluppo")
        self.giro()
        self.giro()
        self.assertEqual(len(self.avvisi), 1)
        self.assertIn("non ho potuto chiedere a GitHub", self.scritto())

    def test_risposta_strana_suona(self):
        for strana in ("non json", '{"messaggio": "x"}', '[{"merged_at": "x", "base": "sviluppo"}]', "[3]"):
            with self.subTest(strana=strana):
                self.avvisi.clear()
                self.giro()
                sha = self.commit(f"lavoro {strana}", "sviluppo")
                self.risposte[sha] = strana
                self.spingi("sviluppo")
                self.giro()
                self.assertIn("non ho potuto chiedere a GitHub", self.scritto())

    def test_promozione_in_main_tace(self):
        self.giro()
        self.commit("Promozione da sviluppo 1234abcd: Unisce la PR 7", "main")
        self.spingi("main")
        self.giro()
        self.assertEqual(self.avvisi, [])

    def test_titolo_di_promozione_in_sviluppo_non_basta(self):
        self.giro()
        self.commit("Promozione da sviluppo 1234abcd: finta", "sviluppo")
        self.commit("Unisce main in sviluppo, ma senza unire niente", "sviluppo")
        self.spingi("sviluppo")
        self.giro()
        self.assertIn("«Promozione da sviluppo 1234abcd: finta» non viene", self.scritto())
        self.assertIn("«Unisce main in sviluppo, ma senza unire niente» non viene", self.scritto())

    def test_unione_di_main_in_sviluppo_tace(self):
        self.giro()
        self.commit("Promozione da sviluppo 1234abcd: Unisce la PR 7", "main")
        self.spingi("main")
        git(self.scrive, "checkout", "-q", "sviluppo")
        lavoro = self.commit("Unisce la PR 8: lavoro", "sviluppo")
        self.unita(lavoro, "sviluppo")
        git(self.scrive, "merge", "-q", "--no-ff", "-m", "Unisce main in sviluppo (promozioni)", "main")
        self.spingi("sviluppo")
        self.giro()
        self.assertEqual(self.avvisi, [])

    def test_commit_di_main_arrivato_in_sviluppo_senza_titolo_noto_tace(self):
        self.giro()
        sha = self.commit("lavoro unito in main", "main")
        self.unita(sha, "main")
        self.spingi("main")
        git(self.scrive, "checkout", "-q", "sviluppo")
        git(self.scrive, "merge", "-q", "--ff-only", "main")
        self.spingi("sviluppo")
        self.giro()
        self.assertEqual(self.avvisi, [])

    def test_troppi_commit_un_avviso_solo(self):
        self.giro()
        for n in range(4):
            self.commit(f"c{n}", "main")
        self.spingi("main")
        with mock.patch.object(ar, "TETTO_COMMIT", 3):
            self.giro()
        self.assertEqual(len(self.avvisi), 1)
        self.assertIn("main ha 4 commit nuovi tutti insieme", self.scritto())


class NelDubbioSuona(Mondo):
    def test_github_irraggiungibile_suona_una_volta(self):
        self.giro()
        self.rotti.add("ls-remote")
        self.giro()
        self.giro()
        self.assertEqual(len(self.avvisi), 1)  # una chiave per ramo, un avviso solo con le due righe
        self.assertIn("Non riesco a leggere main su GitHub", self.scritto())
        self.assertIn("Non riesco a leggere sviluppo su GitHub", self.scritto())

    def test_risposta_di_ls_remote_strana_suona(self):
        for uscita in ("zzz\trefs/heads/main\n", "solo-una-parola\n"):
            with self.subTest(uscita=uscita):
                finto = lambda argomenti, **_o: subprocess.CompletedProcess(argomenti, 0, uscita, "")  # noqa: E731
                self.assertEqual(ar._testa(self.casa, "main", finto), ("dubbio", None))

    def test_scaricare_non_riesce_suona(self):
        self.giro()
        self.commit("lavoro", "main")
        self.spingi("main")
        self.rotti.add("fetch")
        self.giro()
        self.assertIn("Non riesco a scaricare main da GitHub", self.scritto())

    def test_confronto_che_non_riesce_suona(self):
        self.giro()
        self.commit("lavoro", "main")
        self.spingi("main")
        self.rotti.add("merge-base")
        self.giro()
        self.assertIn("Non riesco a confrontare main", self.scritto())

    def test_commit_nuovi_che_non_si_leggono_suona(self):
        self.giro()
        self.commit("lavoro", "main")
        self.spingi("main")
        self.rotti.add("rev-list")
        self.giro()
        self.assertIn("Non riesco a leggere i commit nuovi di main", self.scritto())

    def test_commit_che_non_si_legge_suona(self):
        self.giro()
        sha = self.commit("lavoro", "main")
        self.spingi("main")
        self.rotti.add("--format=%P%x1f%an%x1f%s")
        self.giro()
        self.assertIn(f"main: il commit {sha[:8]} non si legge", self.scritto())

    def test_indirizzo_di_origin_sconosciuto_suona(self):
        self.assertIsNone(ar.repo_di(self.casa))  # origin è una cartella, non GitHub
        self.assertIsNone(ar.basi_unite(None, "a" * 40, self.casa))

    def test_programma_che_manca_vale_come_errore(self):
        def manca(_argomenti, **_opzioni):
            raise FileNotFoundError("gh")
        self.assertIsNone(ar.basi_unite("io/progetto", "a" * 40, self.casa, manca))

    def test_memoria_rotta_suona_e_riparte(self):
        for rotta in ("non json", '["lista"]', '{"visti": 3}', '{"avvisati": {}}'):
            with self.subTest(rotta=rotta):
                self.avvisi.clear()
                self.memoria.parent.mkdir(parents=True, exist_ok=True)
                self.memoria.write_text(rotta, encoding="utf-8")
                self.giro()
                self.assertIn("La memoria del campanello dei rami non si leggeva", self.scritto())
                self.giro()
                self.assertEqual(len(self.avvisi), 1)

    def test_memoria_che_non_si_salva_lo_dice(self):
        self.memoria.parent.mkdir(parents=True)
        self.memoria.mkdir()  # una cartella al posto del file: né leggere né scrivere
        righe = self.giro()
        self.assertTrue(any("non riesco a salvare la memoria" in riga for riga in righe))


class FaseDellaPulizia(unittest.TestCase):
    def test_la_fase_gira_solo_quando_la_pulizia_agisce(self):
        with mock.patch.object(ar, "passo", return_value=["Allarme rami: x"]) as passo, \
                mock.patch.object(pt.pulizia_automatica, "registra") as registra:
            self.assertEqual(pt._fase_allarme_rami(Path("."), "oggi", False, None), [])
            passo.assert_not_called()
            self.assertEqual(pt._fase_allarme_rami(Path("."), "oggi", True, "esegui"), ["Allarme rami: x"])
        passo.assert_called_once_with(Path("."), esegui="esegui")
        registra.assert_called_once_with(Path("."), ["Allarme rami: x"])

    def test_la_fase_e_nel_giro_subito_dopo_la_promozione(self):
        nomi = [nome for nome, _ in pt.FASI]
        self.assertEqual(nomi[:2], ["promozione", "allarme rami"])

    def test_memoria_fuori_dalla_repo(self):
        self.assertEqual(ar.MEMORIA, Path.home() / ".house-notify" / "allarme-rami.json")


if __name__ == "__main__":
    unittest.main()
