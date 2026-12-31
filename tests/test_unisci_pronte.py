"""O37: il Mac unisce da solo in sviluppo i lavori già pronti e già provati, una volta sola, e nel dubbio non unisce."""
import contextlib
import io
import json
import re
import runpy
import subprocess
import sys
import unittest
import warnings
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tests import test_prova_da_sola as oracle
from tests.github_dei_giri import INIZIO, SONAR_PULITO, GitHubFinto
from tools import giri_da_soli, prova_da_sola, unisci_pronte, verde_per_unire
from tools.unisci_pronte import AIUTANTE

INTRUSO = "gian1191"


class GitHubConAutori(GitHubFinto):
    """I commenti hanno un autore. Quelli mandati con POST li firma Titolare, come sul Mac."""

    def __init__(self):
        super().__init__()
        self.autori: dict[int, list[str]] = {}

    def commenta(self, numero, testo, chi=AIUTANTE):
        self.commenti.setdefault(numero, []).append(testo)
        self.autori.setdefault(numero, []).append(chi)

    def risposta(self, percorso):
        if trovato := re.search(r"/issues/(\d+)/comments\?per_page=100&page=(\d+)$", percorso):
            numero, da = int(trovato[1]), (int(trovato[2]) - 1) * 100
            testi, chi = self.commenti.get(numero, []), self.autori.get(numero, [])
            return [{"body": testo, "user": {"login": chi[posto] if posto < len(chi) else INTRUSO}} for posto, testo in enumerate(testi)][da:da + 100]
        return super().risposta(percorso)

    def miei(self, numero=1):
        return [testo for testo in self.commenti.get(numero, []) if "unisci-pronte" in testo]


class Scena(oracle.Scena):
    """`fonte` è GitHub (qui si può spingere), il deposito è la cartella della casa sul Mac. I commit e l'invio sono veri."""

    def setUp(self):
        super().setUp()
        self.git(self.fonte, "config", "receive.denyCurrentBranch", "ignore")
        self.salva("tools/produzione_manifesto.txt", "tools/\nfile*\n")
        self.promuovi()
        self.casa, self.github = self.deposito, GitHubConAutori()
        for dove, nome, valore in ((giri_da_soli, "_stessi_file", lambda *_: True), (verde_per_unire, "CASA", self.casa)):
            pezzo = mock.patch.object(dove, nome, valore)
            pezzo.start()
            self.addCleanup(pezzo.stop)

    def promuovi(self):
        """La casa porta sviluppo in main, con il suo solito titolo."""
        punta = self.git(self.fonte, "rev-parse", "sviluppo")
        commit = self.git(self.fonte, "commit-tree", "sviluppo^{tree}", "-m", f"Promozione da sviluppo {punta[:8]}: x")
        self.git(self.fonte, "update-ref", "refs/heads/main", commit)

    def pronta(self, numero, titolo="Per: provare", **scelte):
        sha = self.richiesta(numero, **scelte)
        self.github.richieste[-1]["title"] = titolo
        return sha

    def albero(self, *punte):
        """L'albero che viene mettendo quelle punte, in ordine, su sviluppo di adesso."""
        cima = self.git(self.fonte, "rev-parse", "sviluppo")
        for punta in punte:
            albero = self.git(self.fonte, "merge-tree", "--write-tree", cima, punta)
            cima = self.git(self.fonte, "commit-tree", albero, "-p", cima, "-p", punta, "-m", "x")
        return self.git(self.fonte, "rev-parse", f"{cima}^{{tree}}")

    def provate(self, punte, verde=True, albero=None, chi=AIUTANTE, righe="PROVE VERDI"):
        """Il commento vero di O26 su ognuna di quelle richieste: lo scrive il suo codice, non una copia."""
        gruppo = [prova_da_sola.Pronta(numero, "ai/x", sha) for numero, sha in punte.items()]
        verdetto = prova_da_sola.Verdetto(verde, 0 if verde else 1, albero or self.albero(*punte.values()), "1" * 40, "2" * 40, "/r.log", righe)
        testo = prova_da_sola.racconta(gruppo, verdetto, "", [])
        self.adesso += 1
        for numero, sha in punte.items():
            self.github.commenta(numero, f"<!-- giri-da-soli {sha} prova-unione-{int(self.adesso)} -->\n{testo}", chi)

    def gira(self, solo=None, esegui=None):
        self.adesso += 600
        giro = giri_da_soli.Giro(esegui or self.github, self.radice / "unisci.json", self.adesso, casa=self.casa, mac=True)
        unisci_pronte.un_giro(giro, solo)
        return giro

    def sviluppo(self):
        return self.git(self.fonte, "rev-parse", "sviluppo")

    def titoli(self, quanti=3):
        return self.git(self.fonte, "log", "--first-parent", f"-{quanti}", "--format=%s", "sviluppo").splitlines()

    def resta_fuori(self, frase, numero=1, scritto=0, **scelte):
        """Non unisce, dice perché, e scrive sulla richiesta solo se serve qualcuno (una volta sola)."""
        prima = self.sviluppo()
        for _ in range(2):
            giro = self.gira(**scelte)
            self.assertIn(frase, " ".join(giro.dette))
        self.assertEqual(self.sviluppo(), prima)
        self.assertEqual(len(self.github.miei(numero)), scritto)
        self.assertNotIn("in_corso", giro.voci)
        return giro


class TuttoAPosto(Scena):
    def test_unisce_una_volta_sola(self):
        sha = self.pronta(1)
        prima, albero = self.sviluppo(), self.albero(sha)
        self.provate({1: sha})
        giro = self.gira()
        nuovo = self.sviluppo()
        self.assertEqual(self.git(self.fonte, "rev-parse", f"{nuovo}^1", f"{nuovo}^2", f"{nuovo}^{{tree}}").split(), [prima, sha, albero])
        self.assertEqual(self.titoli(1), ["Unisce la PR 1: Per: provare"])
        self.assertFalse(giro.guai)
        self.assertEqual([(una["numero"], una["sha"], una["commit"], una["detto"]) for una in giro.voci["unite"]], [(1, sha, nuovo, True)])
        detto, = self.github.miei()
        self.assertIn("verde della copia pubblica: sì (https://github.com/", detto)
        self.assertIn(albero, detto)
        # GitHub può metterci un po' a chiudere la richiesta
        self.assertIn(f"è già dentro {unisci_pronte.BASE}", self.gira().dette[0])
        self.github.richieste.clear()
        self.assertEqual(self.gira().dette, [])
        self.assertEqual((self.sviluppo(), len(self.github.miei())), (nuovo, 1))

    def test_main_non_si_tocca(self):
        prima = self.git(self.fonte, "rev-parse", "main")
        self.provate({1: self.pronta(1)})
        self.gira()
        self.assertEqual(self.git(self.fonte, "rev-parse", "main"), prima)

    def test_provate_insieme_si_uniscono_insieme(self):
        uno, due = self.pronta(1), self.pronta(2)
        self.provate({2: due, 1: uno})
        mandati = []
        vero = unisci_pronte.promozione_allinea._git
        with mock.patch.object(unisci_pronte.promozione_allinea, "_git", lambda casa, parole: mandati.append(parole) or vero(casa, parole)):
            giro = self.gira()
        self.assertEqual(self.titoli(2), ["Unisce la PR 1: Per: provare", "Unisce la PR 2: Per: provare"])
        self.assertEqual([una["numero"] for una in giro.voci["unite"]], [2, 1])
        self.assertEqual(mandati, [["push", "-q", "origin", f"{self.sviluppo()}:refs/heads/sviluppo"]])

    def test_uno_sviluppo_nuovo_con_gli_stessi_file_va_bene(self):
        self.provate({1: self.pronta(1)})
        self.git(self.fonte, "commit", "-q", "--allow-empty", "-m", "Unisce main in sviluppo")
        self.gira()
        self.assertEqual(self.titoli(1), ["Unisce la PR 1: Per: provare"])

    def test_guarda_una_richiesta_sola(self):
        for numero in (1, 2):
            self.provate({numero: self.pronta(numero)})
        self.assertEqual(self.gira(solo=3).dette, [])
        giro = self.gira(solo=2)
        self.assertEqual([una["numero"] for una in giro.voci["unite"]], [2])
        self.assertNotIn("1:", " ".join(giro.dette))


class NonUnisce(Scena):
    def test_etichetta_mancante_o_vecchia(self):
        for etichetta in (None, "pronta-" + "0" * 8, "giro-mac"):
            with self.subTest(etichetta):
                self.git(self.fonte, "branch", "-q", "-D", "ai/l1-tema") if etichetta else None
                self.github = GitHubConAutori()
                self.provate({1: self.pronta(1, etichetta=etichetta)})
                prima = self.sviluppo()
                self.assertEqual((self.gira().dette, self.sviluppo(), self.github.miei()), ([], prima, []))

    def test_riservata(self):
        for titolo in ("Per (riservato): x", "Per ( Riservato ) : x", "lavoro RISERVATO", None):
            with self.subTest(titolo):
                self.github.richieste.clear()
                self.provate({1: self.pronta(1, titolo=titolo)})
                self.resta_fuori("riservata")
                self.git(self.fonte, "branch", "-q", "-D", "ai/l1-tema")

    def test_giro_pubblico(self):
        sha = self.pronta(1, verde=False)
        self.provate({1: sha})
        self.resta_fuori("non c'è ancora")
        for scelte, frase, scritto in (
                ({"quando": INIZIO - 5}, "non c'è ancora", 0), ({"fine": "failure"}, "non è verde", 0), ({"stato": "in_progress"}, "non è verde", 0),
                ({"sonar": SONAR_PULITO.replace("0 New issues", "2 New issues")}, "2 segnalazioni", 0), ({"voto": "failure"}, "Sonar dice di no", 0),
                ({"sonar": SONAR_PULITO.replace("100.0%", "99.0%")}, "100%", 1)):
            with self.subTest(frase, **scelte):
                self.github.giri.clear()
                self.github.giro(commit="7" * 40, **scelte)
                self.resta_fuori(frase, scritto=scritto)

    def test_il_giro_ha_provato_altri_file(self):
        self.provate({1: self.pronta(1)})
        with mock.patch.object(giri_da_soli, "_stessi_file", return_value=False):
            self.resta_fuori("file diversi", scritto=1)

    def test_prova_di_unione(self):
        sha = self.pronta(1)
        self.resta_fuori("non c'è ancora")
        self.provate({1: sha}, chi=INTRUSO)
        self.resta_fuori("non c'è ancora")
        self.provate({1: "9" * 40}, albero="8" * 40)  # di un altro salvataggio
        self.resta_fuori("non c'è ancora")
        self.provate({1: sha})
        self.provate({1: sha}, verde=False)  # vale l'ultima
        self.resta_fuori("non è verde")
        self.provate({1: sha}, verde=False, righe=f"**Prova di unione: verde.**\nprova di unione: exit 0, albero {self.albero(sha)}")
        self.resta_fuori("non è verde")
        self.provate({7: sha, 8: sha}, albero="8" * 40)
        self.github.commenti[1], self.github.autori[1] = self.github.commenti[7], [AIUTANTE]
        self.resta_fuori("non capisco quali richieste")

    def test_le_prove_che_github_non_fa_sono_rosse(self):
        sha = self.pronta(1)
        self.provate({1: sha})
        self.github.commenta(1, f"<!-- giri-da-soli {sha} prove-mac -->\n**Prove del Mac: rosse.**", INTRUSO)
        self.resta_fuori("non sono verdi")

    def test_albero_diverso(self):
        self.provate({1: self.pronta(1)})
        self.salva("file-nuovo.txt")
        self.resta_fuori("non sono quelli provati", scritto=1)
        self.assertIn("rimettila", self.github.miei()[0])

    def test_albero_diverso_di_un_gruppo_si_dice_su_tutte(self):
        self.provate({1: self.pronta(1), 2: self.pronta(2)})
        self.salva("file-nuovo.txt")
        self.resta_fuori("2: non unisco, sviluppo è cambiato", numero=2, scritto=1)
        self.assertEqual(len(self.github.miei(1)), 1)

    def test_in_conflitto(self):
        self.provate({1: self.pronta(1, nome="file1.txt")})
        self.salva("file1.txt", "altro\n")
        self.resta_fuori("in conflitto", scritto=1)

    def test_la_compagna_di_prova_non_e_pronta(self):
        punte = {1: self.pronta(1), 2: self.pronta(2)}
        self.provate(punte)
        self.github.richieste[1]["title"] = "Per (riservato): x"
        self.resta_fuori("provata insieme alla 2")
        self.github.richieste.pop()  # chiusa: non tornerà da sola
        self.resta_fuori("provata insieme alla 2", scritto=1)

    def test_le_compagne_hanno_prove_diverse(self):
        punte = {1: self.pronta(1), 2: self.pronta(2)}
        self.provate(punte)
        self.provate({2: punte[2]})  # rifatta da sola: la 2 può entrare, il gruppo no
        giro = self.gira()
        self.assertEqual([una["numero"] for una in giro.voci["unite"]], [2])
        self.assertIn("provata insieme alla 2", " ".join(giro.dette))

    def test_la_casa_e_ferma_o_sonar_e_peggiorato(self):
        self.provate({1: self.pronta(1)})
        (self.casa / "runs").mkdir()
        for nome, frase in (("ferma-tutto.txt", "interruttore"), ("sonar-blocco.txt", "Sonar su main")):
            foglio = self.casa / "runs" / nome
            foglio.write_text("fermo\n")
            self.resta_fuori(frase)
            foglio.unlink()
        self.gira()
        self.assertEqual(self.titoli(1), ["Unisce la PR 1: Per: provare"])

    def test_cambia_qualcosa_un_attimo_prima(self):
        sha = self.pronta(1)
        self.provate({1: sha})
        vera, etichette = unisci_pronte.costruisci, self.github.richieste[0]["labels"]

        def togli(*parole):
            self.github.richieste[0]["labels"] = []
            return vera(*parole)

        def ferma(*parole):
            (self.casa / "runs").mkdir()
            (self.casa / "runs" / "ferma-tutto.txt").write_text("fermo\n")
            return vera(*parole)

        prima = self.sviluppo()
        for succede, frase in ((togli, "cambiata proprio adesso"), (ferma, "interruttore")):
            self.github.richieste[0]["labels"] = etichette
            with mock.patch.object(unisci_pronte, "costruisci", succede):
                self.assertIn(frase, " ".join(self.gira().dette))
        self.assertEqual(self.sviluppo(), prima)

    def test_arriva_altro_lavoro_mentre_guarda(self):
        self.provate({1: self.pronta(1)})
        altra = verde_per_unire.Richiesta(1, "ai/l1-tema", "9" * 40, "sviluppo", verde_per_unire._ora("2026-12-31T00:00:00Z"))
        with mock.patch.object(verde_per_unire, "richiesta", return_value=altra):
            self.resta_fuori("altro lavoro")

    def test_una_che_non_si_legge_non_ferma_le_altre(self):
        for numero in (1, 2):
            self.provate({numero: self.pronta(numero)})
        self.github.guasti = {"issues/1/comments"}
        giro = self.gira()
        self.assertTrue(giro.guai)
        self.assertIn("1: non unisco, non riesco a leggere", giro.dette[0])
        self.assertEqual([una["numero"] for una in giro.voci["unite"]], [2])

    def test_troppi_commenti(self):
        self.provate({1: self.pronta(1)})
        self.github.commenti[1] = ["x"] * 100 + self.github.commenti[1]
        self.github.autori[1] = [INTRUSO] * 100 + self.github.autori[1]
        with mock.patch.object(giri_da_soli, "PAGINE", 1):
            self.resta_fuori("troppi commenti")
        self.gira()  # con le altre pagine la prova si trova
        self.assertEqual(self.titoli(1), ["Unisce la PR 1: Per: provare"])


class AspettaMain(Scena):
    def test_con_tre_lavori_aspetta_poi_unisce_insieme(self):
        for posto in range(3):
            self.salva(f"file-prima{posto}.txt")
        self.provate({1: self.pronta(1), 2: self.pronta(2)})
        self.resta_fuori("3 lavori aspettano già main")
        self.promuovi()
        self.git(self.fonte, "commit", "-q", "--allow-empty", "-m", "Unisce main in sviluppo")
        self.gira()
        self.assertEqual(self.titoli(2), ["Unisce la PR 2: Per: provare", "Unisce la PR 1: Per: provare"])

    def test_chi_non_porta_niente_in_main_non_conta(self):
        for posto in range(4):
            self.salva(f"altro{posto}.md")
        self.salva("file-a.txt")
        self.salva("file-b.txt")
        self.provate({1: self.pronta(1)})
        self.assertEqual(unisci_pronte.in_attesa(self.fonte_vista(), self.sviluppo()), 2)
        self.gira()
        self.assertEqual(self.titoli(1), ["Unisce la PR 1: Per: provare"])

    def fonte_vista(self):
        unisci_pronte._aggiorna(self.casa, [])
        return self.casa

    def test_se_non_si_capisce_main_non_unisce(self):
        self.provate({1: self.pronta(1)})
        self.git(self.fonte, "update-ref", "refs/heads/main", self.git(self.fonte, "commit-tree", "sviluppo^{tree}", "-m", "a mano"))
        prima = self.sviluppo()
        with self.assertRaisesRegex(verde_per_unire.NonLetto, "fin dove è arrivato main"):
            self.gira()
        self.assertEqual(self.sviluppo(), prima)


class SpentoAMeta(Scena):
    def spegni(self, quando):
        """Il computer si spegne prima o dopo che l'invio è arrivato."""
        vero = unisci_pronte.promozione_allinea._git

        def invio(casa, parole):
            if quando == "dopo":
                vero(casa, parole)
            raise KeyboardInterrupt
        with mock.patch.object(unisci_pronte.promozione_allinea, "_git", invio), self.assertRaises(KeyboardInterrupt):
            self.gira()

    def test_dopo_l_invio_non_unisce_due_volte(self):
        self.provate({1: self.pronta(1)})
        self.spegni("dopo")
        nuovo = self.sviluppo()
        self.assertEqual(self.github.miei(), [])
        giro = self.gira()
        self.assertEqual(self.sviluppo(), nuovo)
        self.assertEqual([una["commit"] for una in giro.voci["unite"]], [nuovo])
        self.assertNotIn("in_corso", giro.voci)
        self.gira()
        self.assertEqual((self.sviluppo(), len(self.github.miei())), (nuovo, 1))

    def test_prima_dell_invio_riparte_da_capo(self):
        self.provate({1: self.pronta(1)})
        self.spegni("prima")
        giro = self.gira()
        self.assertIn("non ha preso", giro.dette[0])
        self.assertEqual((self.titoli(1), len(giro.voci["unite"])), (["Unisce la PR 1: Per: provare"], 1))

    def test_se_sviluppo_si_muove_github_rifiuta_e_non_si_forza(self):
        self.provate({1: self.pronta(1)})
        vera = unisci_pronte._ancora_pronte

        def intanto(*parole):
            vera(*parole)
            self.salva("file-di-altri.txt")
        with mock.patch.object(unisci_pronte, "_ancora_pronte", intanto):
            giro = self.gira()
        self.assertEqual(self.titoli(1), ["file-di-altri.txt"])
        self.assertTrue(giro.guai)
        self.assertNotIn("unite", giro.voci)

    def test_unita_ma_il_commento_non_parte(self):
        self.provate({1: self.pronta(1)})

        def senza_post(comando, **altro):
            if "POST" in comando:
                return SimpleNamespace(returncode=1, stdout="", stderr="HTTP 502")
            return self.github(comando, **altro)
        with self.assertRaisesRegex(verde_per_unire.NonLetto, "non ha preso il commento"):
            self.gira(esegui=senza_post)
        nuovo = self.sviluppo()

        def muto(comando, **altro):
            if "POST" in comando:
                raise subprocess.TimeoutExpired("gh", 1)
            return self.github(comando, **altro)
        with self.assertRaisesRegex(verde_per_unire.NonLetto, "TimeoutExpired"):
            self.gira(esegui=muto)
        self.gira()
        self.assertEqual((self.sviluppo(), len(self.github.miei())), (nuovo, 1))

    def test_git_non_sa_rispondere(self):
        with self.assertRaisesRegex(verde_per_unire.NonLetto, "non sa dire"):
            unisci_pronte._contiene(self.casa, "f" * 40, "sviluppo")


class Dove(Scena):
    def perche(self, computer, chi="mac", prove=False):
        with mock.patch.object(unisci_pronte.sistema, "nome", return_value=computer), \
                mock.patch.object(unisci_pronte, "chi_lavora", return_value=chi):
            return unisci_pronte.perche_non_qui(lambda: prove)

    def test_solo_sul_mac_e_solo_se_la_casa_lavora_li(self):
        self.assertIsNone(self.perche("mac"))
        for chi in ("mac", "linux"):  # anche dopo il trasloco: la porta la apre l'ordine O08b, non un file
            self.assertIn("controllo di sicurezza", self.perche("linux", chi))
        self.assertIn("altra macchina", self.perche("mac", "linux"))
        self.assertIn("prove", self.perche("mac", prove=True))

    def chiama(self, *parole, fermo=None):
        uscita = io.StringIO()
        with mock.patch.object(unisci_pronte, "perche_non_qui", return_value=fermo), contextlib.redirect_stdout(uscita), \
                contextlib.redirect_stderr(uscita):
            return unisci_pronte.main(list(parole), self.radice), uscita.getvalue()

    def battito(self):
        return json.loads((self.radice / unisci_pronte.BATTITO).read_text())

    def test_dal_comando_e_il_battito(self):
        self.assertEqual(self.chiama("x")[0], 2)
        codice, detto = self.chiama(fermo="qui no")
        self.assertEqual(codice, 1)
        self.assertIn("NON FATTO: qui no", detto)
        self.assertFalse((self.radice / unisci_pronte.BATTITO).exists())
        with mock.patch.object(unisci_pronte._qui, "__defaults__", (self.github,)):
            self.assertIn("Niente da fare", self.chiama()[1])
            self.assertEqual(self.battito()["falliti"], 0)
            self.github.guasti = {"pulls?"}
            for quanti in (1, 2):
                self.assertEqual(self.chiama()[0], 1)
                self.assertEqual(self.battito()["falliti"], quanti)
            self.github.guasti = set()
            self.assertEqual(self.chiama()[0], 0)
            self.assertEqual(self.battito()["falliti"], 0)

    def test_avvio_come_programma(self):
        with mock.patch.object(sys, "argv", ["unisci_pronte", "sbagliato"]), contextlib.redirect_stderr(io.StringIO()), \
                warnings.catch_warnings(), self.assertRaises(SystemExit) as uscita:
            warnings.simplefilter("ignore")
            runpy.run_module("tools.unisci_pronte", run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)


class NienteForzature(unittest.TestCase):
    def test_nel_codice_non_c_e_modo_di_forzare_ne_di_toccare_main(self):
        testo = Path(unisci_pronte.__file__).read_text(encoding="utf-8")
        self.assertEqual(testo.count('"push"'), 1)
        self.assertNotRegex(testo, r"--force|\"-f\"|no-verify|refs/heads/main|:main")
        self.assertEqual(unisci_pronte.BASE, "sviluppo")


if __name__ == "__main__":
    unittest.main()
