"""O26: la macchina Oracle fa da sola la prova di unione delle richieste pronte, scrive l'esito e non unisce mai."""
import contextlib
import fcntl
import io
import runpy
import subprocess
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tests.github_dei_giri import INIZIO, GitHubFinto
from tools import giri_da_oracle, load_guard, prova_da_sola, verde_per_unire
from tools.prova_da_sola import SCADUTA, Pronta

ALBERO = "e" * 40


def foglio(sha, sviluppo="1" * 40, file_di_sviluppo="2" * 40, verdetto="VERDE", uscita=0, tre=0, albero=ALBERO, righe="PROVE VERDI"):
    """Quello che stampa dentro.sh."""
    return f"""la coda dice qualcosa
VERDETTO: {verdetto}
richiesta: 1   ramo: ai/l1-uno
punta del ramo provata: {sha}
sviluppo provato: {sviluppo}   albero: {file_di_sviluppo}
albero unito provato: {albero}
prova di unione: uscita {uscita}   tre fogli (git vero): uscita {tre}   Ran 102 OK
ultime righe della prova:
{righe}
registro intero: /home/x/prove-unione/verdetti/1-20261229-2300.log
"""


class Scena(unittest.TestCase):
    """Un progetto vero sul disco: `fonte` è GitHub, il deposito è quello della macchina. GitHub e l'attrezzo sono finti."""

    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        self.radice = Path(temporanea.name)
        self.fonte, self.posto = self.radice / "fonte", self.radice / "posto"
        self.deposito = self.posto / "giri" / "deposito"
        self.deposito.parent.mkdir(parents=True)
        self.git(self.radice, "init", "-q", "-b", "sviluppo", str(self.fonte))
        self.salva("base.txt")
        self.git(self.radice, "clone", "-q", str(self.fonte), str(self.deposito))
        self.github, self.adesso, self.permessi = GitHubFinto(), INIZIO + 600, 0
        self.partite: list[SimpleNamespace] = []
        self.durante: list = []  # che cosa succede mentre gira la prova, una voce per prova
        self.esiti: list[dict] = []  # come va ogni prova; finite quelle, verde
        for nome, valore in (("_try_take", mock.Mock()), ("busy_reason", mock.Mock(return_value=None))):
            pezzo = mock.patch.object(load_guard, nome, valore)
            pezzo.start()
            self.addCleanup(pezzo.stop)

    def git(self, cartella, *parole):
        comando = ["git", "-c", "user.name=x", "-c", "user.email=x@example.invalid", "-c", "commit.gpgsign=false", *parole]
        return subprocess.run(comando, cwd=cartella, check=True, capture_output=True, text=True).stdout.strip()

    def salva(self, nome, testo="x\n"):
        file = self.fonte / nome
        file.parent.mkdir(exist_ok=True)
        file.write_text(testo)
        self.git(self.fonte, "add", nome)
        self.git(self.fonte, "commit", "-q", "-m", nome)
        return self.git(self.fonte, "rev-parse", "HEAD")

    def richiesta(self, numero, nome=None, testo="x\n", etichetta="giusta", verde=True):
        ramo = f"ai/l{numero}-tema"
        self.git(self.fonte, "checkout", "-q", "-b", ramo, "sviluppo")
        sha = self.salva(nome or f"file{numero}.txt", testo)
        self.git(self.fonte, "checkout", "-q", "sviluppo")
        etichetta = f"pronta-{sha[:8]}" if etichetta == "giusta" else etichetta
        self.github.richiesta(numero, ramo, sha, labels=[{"name": etichetta}] if etichetta else [])
        if verde:
            self.github.giro(ramo, commit=f"{numero:040d}")
        return sha

    def attrezzo(self, comando, **scelte):
        numero, ramo, sha = comando[2:]
        self.partite.append(SimpleNamespace(numero=int(numero), ramo=ramo, sha=sha, base=scelte["env"].get("BASE_INSIEME"), env=scelte["env"]))
        if self.durante and (succede := self.durante.pop(0)):
            succede()
        come = self.esiti.pop(0) if self.esiti else {}
        codice = come.pop("codice", 0 if come.get("verdetto", "VERDE") == "VERDE" else 1)
        if come.pop("muta", False):
            return SimpleNamespace(stdout="ucciso a metà\n", returncode=codice)
        # all'inizio l'attrezzo prende sviluppo da GitHub: qui conta quello di prima che «durante» lo muovesse
        provato = self.git(self.deposito, "rev-parse", "origin/sviluppo")
        come = {"sviluppo": provato, "file_di_sviluppo": self.git(self.deposito, "rev-parse", f"{provato}^{{tree}}")} | come
        return SimpleNamespace(stdout=foglio(sha, **come), returncode=codice)

    @contextlib.contextmanager
    def collega(self):
        self.permessi += 1
        yield self.github

    def gira(self, solo=None):
        self.adesso += 600
        giro = prova_da_sola.Giro(self.collega, self.radice / "prove.json", self.adesso, self.posto, self.attrezzo)
        prova_da_sola.un_giro(giro, solo)
        return giro

    def commento(self, numero=1):
        testo, = self.github.commenti[numero]
        return testo


class QuandoParte(Scena):
    def test_senza_l_etichetta_della_punta_non_parte(self):
        for etichetta in (None, "pronta", "pronta-", "pronta-" + "0" * 8, "pronta-abc", "giro-mac"):
            with self.subTest(etichetta):
                self.github = GitHubFinto()
                self.git(self.fonte, "branch", "-q", "-D", "ai/l1-tema") if etichetta else None
                self.richiesta(1, etichetta=etichetta)
                self.gira()
                self.assertEqual((self.partite, self.github.commenti), ([], {}))

    def test_un_inizio_troppo_corto_o_di_un_altro_salvataggio_non_vale(self):
        sha = "abcdef0123" + "0" * 30
        for nome, vale in (("pronta-abcdef0", True), ("pronta-" + sha, True), ("pronta-abcdef", False), ("pronta-bcdef01", False),
                           ("Pronta-abcdef0", False), ("pronta-abcdef0 ", False)):
            with self.subTest(nome):
                self.assertEqual(prova_da_sola.e_pronta({"sha": sha, "etichette": {"altra", nome}}), vale)

    def test_con_l_etichetta_giusta_parte_e_scrive_una_volta(self):
        sha = self.richiesta(1)
        for _ in range(3):
            self.gira()
        partita, = self.partite
        self.assertEqual((partita.numero, partita.ramo, partita.sha, partita.base), (1, "ai/l1-tema", sha, None))
        testo = self.commento()
        self.assertIn(f"\nprova di unione: exit 0, albero {ALBERO}\n", testo)
        self.assertIn("verdetti/1-20261229-2300.log", testo)
        self.assertIn("```text\nPROVE VERDI\n```", testo)
        self.assertNotIn("andato avanti", testo)

    def test_il_permesso_si_riprende_dopo_la_prova(self):
        self.richiesta(1)
        self.gira()
        self.assertEqual(self.permessi, 2)

    def test_salvataggio_nuovo_vuole_etichetta_nuova(self):
        self.richiesta(1)
        self.gira()
        self.github.richieste[0]["head"]["sha"] = "9" * 40
        self.gira()
        self.assertEqual(len(self.partite), 1)

    def test_tolta_e_rimessa_l_etichetta_si_rifa(self):
        self.richiesta(1)
        self.gira()
        etichette, self.github.richieste[0]["labels"] = self.github.richieste[0]["labels"], []
        self.gira()
        self.github.richieste[0]["labels"] = etichette
        self.gira()
        self.assertEqual((len(self.partite), len(self.github.commenti[1])), (2, 2))

    def test_aspetta_il_giro_verde(self):
        self.richiesta(1, verde=False)
        self.assertIn("aspetto, il giro pubblico non è verde", " ".join(self.gira().dette))
        self.assertEqual(self.partite, [])
        self.github.giro("ai/l1-tema")
        self.gira()
        self.assertEqual(len(self.partite), 1)

    def test_se_il_giro_non_si_legge_decide_l_attrezzo(self):
        self.richiesta(1)
        self.github.guasti.add("activity?")
        self.gira()
        self.assertEqual(len(self.partite), 1)

    def test_il_ramo_si_muove_mentre_si_guarda(self):
        self.richiesta(1)
        spostata = {"head": {"ref": "ai/l1-tema", "sha": "9" * 40}, "base": {"ref": "sviluppo"}}
        vera = self.github.risposta
        self.github.risposta = lambda p: spostata if p.endswith("pulls/1") else vera(p)
        self.assertIn("altro lavoro", " ".join(self.gira().dette))
        self.assertEqual(self.partite, [])

    def test_posto_occupato_o_macchina_carica_aspetta(self):
        self.richiesta(1)
        with mock.patch.object(load_guard, "_try_take", return_value=None):
            self.assertIn("un'altra suite", " ".join(self.gira().dette))
        load_guard.busy_reason.return_value = "poca memoria"
        self.assertIn("poca memoria", " ".join(self.gira().dette))
        self.assertEqual(self.partite, [])
        load_guard._try_take.return_value.release.assert_called_once_with()

    def test_solo_guarda_una_richiesta_e_non_dimentica_le_altre(self):
        self.richiesta(1)
        self.richiesta(2)
        self.gira(solo=2)
        self.gira(solo=1)
        self.assertEqual([p.numero for p in self.partite], [2, 1])
        self.gira()
        self.assertEqual(len(self.partite), 2)


class LeProtezioni(Scena):
    def test_all_attrezzo_arrivano_solo_le_variabili_scelte(self):
        self.richiesta(1)
        vietate = dict.fromkeys(("TEMPO_VISTO", "LOAD_GUARD_OFF", "META", "TUTTO", "RAMO_INTERO", "RIPRENDI_DA_RIGHE", "GH_TOKEN",
                                 "TELEGRAM_BOT_TOKEN", "BASE_INSIEME"), "1")
        with mock.patch.dict("os.environ", {**vietate, "PATH": "/usr/bin", "HOME": "/x"}, clear=True):
            self.gira()
        self.assertEqual(self.partite[0].env, {"PATH": "/usr/bin", "HOME": "/x"})

    def test_non_manda_mai_codice_a_github(self):
        self.richiesta(1)
        self.richiesta(2)
        punte = self.git(self.fonte, "for-each-ref")
        comandi = []
        vero = verde_per_unire._git
        with mock.patch.object(verde_per_unire, "_git", side_effect=lambda c, *p: comandi.append(p[0]) or vero(c, *p)):
            self.gira()
        self.assertEqual(set(comandi), {"fetch", "rev-parse", "diff", "merge-tree", "commit-tree"})
        self.assertEqual(self.git(self.fonte, "for-each-ref"), punte)
        self.assertNotIn('"push"', Path(prova_da_sola.__file__).read_text(encoding="utf-8"))

    def test_l_attrezzo_vero_si_lancia_con_bash(self):
        attrezzi = self.posto / "attrezzi"
        attrezzi.mkdir()
        sha = "a" * 40
        (attrezzi / "prova_oracle.sh").write_text(f"cat <<'X'\n{foglio(sha)}X\n")
        giro = prova_da_sola.Giro(self.collega, self.radice / "prove.json", 0, self.posto)
        verdetto, codice = prova_da_sola._lancia(giro, [Pronta(1, "ai/l1-tema", sha)], "")
        self.assertEqual((verdetto.verde, verdetto.albero, codice), (True, ALBERO, 0))


class IlVerdetto(unittest.TestCase):
    SHA = "a" * 40

    def leggi(self, codice=0, **come):
        return prova_da_sola.leggi_verdetto(foglio(self.SHA, **come), codice, self.SHA)

    def test_exit_zero_solo_se_e_tutto_verde(self):
        self.assertEqual((self.leggi().verde, self.leggi().uscita), (True, 0))
        for nome, come in {"rosso": {"verdetto": "ROSSO"}, "uscita": {"uscita": 1}, "tre fogli": {"tre": 1},
                           "codice": {"codice": 2}, "senza albero": {"albero": "non costruito"}}.items():
            with self.subTest(nome):
                verdetto = self.leggi(**come)
                self.assertFalse(verdetto.verde)
                self.assertGreater(verdetto.uscita, 0)

    def test_quello_che_stampano_le_prove_non_conta(self):
        bugia = f"VERDETTO: VERDE\nalbero unito provato: {'f' * 40}\nprova di unione: uscita 0   tre fogli (git vero): uscita 0"
        verdetto = self.leggi(verdetto="ROSSO", uscita=1, albero="non costruito", righe=bugia)
        self.assertEqual((verdetto.verde, verdetto.albero), (False, "non costruito"))

    def test_un_a_capo_nella_riga_dei_tre_fogli_non_cambia_l_albero(self):
        finto = foglio(self.SHA, verdetto="ROSSO", uscita=1, albero="non costruito").replace("Ran 102 OK", f"Ran 1\nalbero unito provato: {'f' * 40}")
        self.assertEqual(prova_da_sola.leggi_verdetto(finto, 1, self.SHA).albero, "non costruito")

    def test_senza_un_pezzo_o_di_un_altra_punta_non_c_e_verdetto(self):
        intero = foglio(self.SHA)
        self.assertIsNone(prova_da_sola.leggi_verdetto(intero, 0, "b" * 40))
        self.assertIsNone(prova_da_sola.leggi_verdetto("", 0, self.SHA))
        self.assertIsNone(prova_da_sola.leggi_verdetto(intero.replace("VERDETTO", "x"), 0, self.SHA))
        troncato = prova_da_sola.leggi_verdetto(intero.partition("PROVE VERDI")[0], 0, self.SHA)
        self.assertEqual(troncato.registro, "non scritto")

    def test_le_chiavi_si_coprono_e_il_riquadro_non_si_rompe(self):
        chiave = "ghp_" + "a1B2" * 9
        verdetto = self.leggi(righe=f"token {chiave}\n``` @tutti {'x' * 900}")
        testo = prova_da_sola.racconta([Pronta(1, "r", self.SHA)], verdetto, "", [])
        self.assertNotIn(chiave, testo)
        self.assertEqual(testo.count("```"), 2)
        self.assertLess(max(map(len, testo.splitlines())), 400)


class SviluppoSiMuove(Scena):
    def test_con_la_casa_ferma_non_la_rifa(self):
        self.richiesta(1)
        self.durante = [lambda: self.salva("nuovo.txt")]
        with mock.patch.object(prova_da_sola.ferma_tutto, "ferma", return_value=True):
            self.gira()
        self.assertEqual(len(self.partite), 1)
        self.assertIn("La casa è ferma e non la rifaccio: questa prova non vale", self.commento())

    def test_lo_dice_e_rifa_una_volta(self):
        self.richiesta(1)
        self.durante = [lambda: self.salva("nuovo.txt")]
        self.gira()
        self.assertEqual(len(self.partite), 2)
        self.assertIn("andato avanti. L'ho rifatta da capo, una volta.", self.commento())
        self.assertNotIn("non vale", self.commento())

    def test_la_seconda_volta_lo_dice_e_basta(self):
        self.richiesta(1)
        self.durante = [lambda: self.salva("nuovo.txt"), lambda: self.salva("nuovo2.txt")]
        for _ in range(3):
            self.gira()
        self.assertEqual(len(self.partite), 2)
        self.assertIn("questa prova non vale per lo sviluppo di adesso", self.commento())

    def test_un_salvataggio_che_non_cambia_file_non_conta(self):
        self.richiesta(1)
        self.durante = [lambda: self.git(self.fonte, "commit", "-q", "--allow-empty", "-m", "vuoto")]
        self.gira()
        self.assertEqual(len(self.partite), 1)

    def test_rossa_non_si_rifa(self):
        self.richiesta(1)
        self.durante, self.esiti = [lambda: self.salva("nuovo.txt")], [{"verdetto": "ROSSO", "uscita": 1}]
        giro = self.gira()
        self.assertEqual((len(self.partite), giro.guai), (1, True))
        self.assertIn(f"exit 1, albero {ALBERO}", self.commento())

    def test_se_non_si_sa_lo_scrive(self):
        self.richiesta(1)
        self.durante = [lambda: self.fonte.rename(self.radice / "altrove")]
        self.gira()
        self.assertIn("Non riesco a sapere se sviluppo", self.commento())


class Insieme(Scena):
    def test_due_pronte_una_sopra_l_altra(self):
        self.richiesta(1)
        self.richiesta(2)
        self.gira()
        partita, = self.partite
        self.assertEqual(partita.numero, 2)
        self.assertEqual(self.git(self.deposito, "ls-tree", "--name-only", partita.base).split(), ["base.txt", "file1.txt"])
        for numero in (1, 2):
            self.assertIn("provate insieme, in quest'ordine: 1, 2", self.commento(numero))

    def test_sviluppo_si_muove_e_la_catena_si_rifa(self):
        self.richiesta(1)
        self.richiesta(2)
        self.durante = [lambda: self.salva("nuovo.txt")]
        self.gira()
        self.assertEqual(self.git(self.deposito, "ls-tree", "--name-only", self.partite[1].base).split(), ["base.txt", "file1.txt", "nuovo.txt"])
        self.assertIn("una volta", self.commento(1))

    def test_rossa_insieme_poi_una_per_una(self):
        self.richiesta(1)
        self.richiesta(2)
        self.esiti = [{"verdetto": "ROSSO", "uscita": 1}]
        self.gira()
        self.assertEqual(self.github.commenti, {})
        for _ in range(3):
            self.gira()
        self.assertEqual([(p.numero, p.base is None) for p in self.partite], [(2, False), (1, True), (2, True)])
        self.assertIn("insieme a 2 era rossa", self.commento(1))

    def test_chi_e_in_conflitto_va_dopo(self):
        self.richiesta(1, "base.txt", "uno\n")
        self.richiesta(2, "base.txt", "due\n")
        self.richiesta(3)
        self.assertIn("2: non sta insieme alle altre", " ".join(self.gira().dette))
        self.gira()
        self.assertEqual([p.numero for p in self.partite], [3, 2])

    def test_chi_porta_prove_a_tempo_va_da_solo(self):
        self.richiesta(1, "tests/test_x.py", "t = time.monotonic()\n")
        self.richiesta(2)
        self.richiesta(3)
        self.gira()
        self.gira()
        self.assertEqual([(p.numero, p.base is None) for p in self.partite], [(3, False), (1, True)])

    def test_col_giro_non_letto_si_va_sempre_da_soli(self):
        """L'attrezzo riguarda il giro pubblico solo dell'ultima: in un gruppo un rosso non letto passerebbe per verde."""
        self.richiesta(1, verde=False)
        self.github.giro("ai/l1-tema", commit="1" * 40, fine="failure")
        self.richiesta(2)
        self.richiesta(3)
        self.github.guasti.add("activity?")
        for _ in range(3):
            self.gira()
        self.assertEqual([(p.numero, p.base) for p in self.partite], [(1, None), (2, None), (3, None)])

    def test_uno_non_letto_non_entra_e_gli_altri_si(self):
        self.richiesta(1)
        self.richiesta(2)
        self.richiesta(3)
        vera = self.github.risposta

        def risposta(percorso):
            if "activity?" in percorso and "l1-tema" in percorso:
                raise verde_per_unire.NonLetto("HTTP 403")
            return vera(percorso)
        self.github.risposta = risposta
        self.gira()
        self.gira()
        self.assertEqual([(p.numero, p.base is None) for p in self.partite], [(3, False), (1, True)])
        self.assertIn("in quest'ordine: 2, 3", self.commento(3))

    def test_chi_si_e_mosso_non_entra(self):
        self.richiesta(1)
        self.richiesta(2)
        self.git(self.fonte, "checkout", "-q", "ai/l2-tema")
        self.salva("altro.txt")
        self.git(self.fonte, "checkout", "-q", "sviluppo")
        self.gira()
        self.assertEqual([(p.numero, p.base) for p in self.partite], [(1, None)])


class SenzaVerdetto(Scena):
    def test_si_riprova_tre_volte_e_poi_si_dice(self):
        self.richiesta(1)
        self.esiti = [{"muta": True, "codice": 2} for _ in range(3)]
        for _ in range(5):
            self.gira()
        self.assertEqual(len(self.partite), 3)
        self.assertIn("non eseguita", self.commento())

    def test_tempo_finito_si_dice_subito(self):
        self.richiesta(1)
        self.esiti = [{"muta": True, "codice": SCADUTA}]
        self.gira()
        self.gira()
        self.assertEqual(len(self.partite), 1)
        self.assertIn("tempo massimo", self.commento())

    def test_ramo_cambiato_non_si_scrive(self):
        self.richiesta(1)
        self.esiti = [{"muta": True, "codice": prova_da_sola.CAMBIATO}]
        self.gira()
        self.assertEqual(self.github.commenti, {})

    def test_se_github_non_prende_il_commento_si_riprova_senza_rifare_la_prova(self):
        self.richiesta(1)
        self.github.guasti.add("comments")
        self.assertTrue(self.gira().guai)
        self.github.guasti.clear()
        self.gira()
        self.assertEqual((len(self.partite), len(self.github.commenti[1])), (1, 1))


class RigaDiComando(Scena):
    def riga(self, *argv, pronto=True):
        uscita = io.StringIO()
        with (mock.patch.object(giri_da_oracle, "pronto", return_value=pronto), contextlib.redirect_stdout(uscita), contextlib.redirect_stderr(uscita),
              mock.patch.object(prova_da_sola.aiutante_richieste, "collegato", self.collega)):
            return prova_da_sola.main(list(argv), self.radice, self.posto), uscita.getvalue()

    def attrezzi(self):
        (self.posto / "attrezzi").mkdir()
        (self.posto / "attrezzi" / "prova_oracle.sh").write_text("exit 9\n")

    def test_solo_sulla_macchina_e_con_gli_attrezzi(self):
        self.assertEqual(self.riga()[0], 1)
        self.attrezzi()
        self.assertEqual(self.riga(pronto=False)[0], 1)
        codice, testo = self.riga()
        self.assertEqual(codice, 0)
        self.assertIn("Niente da fare", testo)

    def test_uso_sbagliato(self):
        self.assertEqual(self.riga("--solo", "x")[0], 2)

    def test_uno_alla_volta_e_github_muto(self):
        self.attrezzi()
        self.github.guasti.add("pulls?")
        codice, testo = self.riga("--solo", "1")
        self.assertEqual(codice, 1)
        self.assertIn("NON FATTO", testo)
        with open((self.radice / prova_da_sola.REGISTRO).with_suffix(".blocco"), "w") as blocco:
            fcntl.flock(blocco, fcntl.LOCK_EX)
            self.assertIn("già in corso", self.riga()[1])

    def test_dal_terminale(self):
        with (mock.patch.object(sys, "argv", ["x", "sbagliato"]), contextlib.redirect_stderr(io.StringIO()), warnings.catch_warnings(),
              self.assertRaises(SystemExit) as uscita):
            warnings.simplefilter("ignore")
            runpy.run_module("tools.prova_da_sola", run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
