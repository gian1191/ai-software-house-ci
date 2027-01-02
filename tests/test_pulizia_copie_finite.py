"""O32: le copie finite di giri e prove. Git vero su un deposito finto nella cartella della prova; programmi e avvisi finti."""
import contextlib
import io
import os
import runpy
import subprocess
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

from tools import ferma_tutto, pulizia_copie_finite as finite, pulizia_tutta, recinto, workspace

GIORNO = 86400
ORA = 1_800_000_000
IDENTITA = {"GIT_AUTHOR_NAME": "p", "GIT_AUTHOR_EMAIL": "p@p", "GIT_COMMITTER_NAME": "p", "GIT_COMMITTER_EMAIL": "p@p"}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.casa = Path(tmp.name).resolve() / "casa"
        self.casa.mkdir()
        self.avvisi, self.vivi, self.rami, self.comandi, self.prima_di = [], [], [], [], {}
        self.vero = workspace.lancia_git
        finto = mock.patch.object(workspace, "lancia_git", self.lancia_git)
        finto.start()
        self.addCleanup(finto.stop)
        self.git("init", "-q", "-b", "main")
        (self.casa / ".gitignore").write_text("runs/\nwork/\n__pycache__/\n.env\n", encoding="utf-8")
        (self.casa / "foglio.txt").write_text("uno\n", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "base")
        self.base = self.git("rev-parse", "HEAD")
        self.copia("giro-vecchio")

    def git(self, *args, dove=None):
        return subprocess.run(["git", *args], cwd=dove or self.casa, check=True, capture_output=True, text=True,
                              env={**os.environ, **IDENTITA}).stdout.strip()

    def copia(self, nome, giorni=8):
        posto = self.casa / "work" / nome
        self.git("worktree", "add", "-q", "--detach", str(posto), "main")
        self.invecchia(posto, giorni)
        return posto

    def invecchia(self, posto, giorni=8):
        dati = Path(self.git("rev-parse", "--absolute-git-dir", dove=posto))
        quando = ORA - giorni * GIORNO
        for foglio in (*posto.iterdir(), posto, dati / "HEAD", dati / "index", dati / "logs" / "HEAD"):
            os.utime(foglio, (quando, quando), follow_symlinks=False)

    def lancia_git(self, dove, *comando, **extra):
        self.comandi.append(comando)
        for pezzo, azione in list(self.prima_di.items()):
            if pezzo in comando:
                del self.prima_di[pezzo]
                if azione() == "rifiuta":
                    return subprocess.CompletedProcess(comando, 1, "", "no")
        return self.vero(dove, *comando, **extra)

    def avvisa(self, _titolo, testo):
        self.avvisi.append(testo)
        return "mac"

    def giro(self, giorno, applica=True):
        return finite.passo(self.casa, applica=applica, adesso=ORA + giorno * GIORNO, avvisa=self.avvisa,
                            accesi=lambda: self.vivi, rami=lambda _casa: self.rami)

    def comando(self, giorno, *argomenti):
        with contextlib.redirect_stdout(io.StringIO()) as detto:
            esito = finite.main(list(argomenti), cwd=self.casa, adesso=ORA + giorno * GIORNO)
        return esito, detto.getvalue()

    def presenti(self):
        return {posto.name for posto in (self.casa / "work").iterdir()}

    def stato(self):
        return finite.leggi_stato(self.casa / "runs", ORA)

    def registro(self):
        foglio = self.casa / "runs" / finite.REGISTRO
        return foglio.read_text(encoding="utf-8") if foglio.exists() else ""

    def accendi(self):
        self.giro(0)
        self.assertEqual(self.comando(7, "guardato", finite.fermi.impronta(self.stato()))[0], 0)

    def gruppo(self, nome, giorno=0):
        voce = finite.copie(self.casa)[nome]
        return finite.giudica(self.casa, nome, voce, self.vivi, self.rami, ORA + giorno * GIORNO)


class ElencoTest(Base):
    def test_vecchia_pulita_e_senza_programmi_e_in_elenco(self):
        self.assertEqual(self.gruppo("giro-vecchio"), finite.DA_TOGLIERE)
        righe = self.giro(0, applica=False)
        self.assertRegex(righe[0], r"work/: 1, pesano \d+ MB")
        self.assertIn("Copie da togliere: 1,", righe[1])
        self.assertIn("(giro-vecchio)", righe[1])
        self.assertFalse((self.casa / "runs").exists())

    def test_guardarla_non_la_fa_sembrare_usata_oggi(self):
        os.utime(self.casa / "work/giro-vecchio/foglio.txt", (ORA - 9 * GIORNO,) * 2)  # così git vorrebbe riscrivere l'indice
        for _ in range(2):
            self.assertEqual(self.gruppo("giro-vecchio"), finite.DA_TOGLIERE)

    def test_se_git_non_sa_dire_se_e_pulita_resta(self):
        self.prima_di["status"] = lambda: "rifiuta"
        self.assertEqual(self.gruppo("giro-vecchio"), finite.NON_SALVATI)

    def test_recente_mai(self):
        self.copia("prova-nuova", giorni=6)
        self.assertEqual(self.gruppo("prova-nuova"), finite.RECENTE)

    def test_file_non_salvati_mai(self):
        for numero, (nome, dentro) in enumerate((("foglio.txt", "cambiato\n"), ("nuovo.txt", "x"), (".env", "x"), ("runs/esito.txt", "x"))):
            with self.subTest(nome):
                posto = self.copia(f"prova-{numero}")
                (posto / nome).parent.mkdir(exist_ok=True)
                (posto / nome).write_text(dentro, encoding="utf-8")
                self.invecchia(posto)
                self.assertEqual(self.gruppo(posto.name), finite.NON_SALVATI)
        self.assertIn("con file non salvati: 4", "".join(self.giro(0, applica=False)))

    def test_i_resti_delle_prove_non_contano(self):
        posto = self.casa / "work" / "giro-vecchio"
        for nome in ("tools/__pycache__/a.pyc", "runs/.load-guard/durate.json", "runs/.provvisorie/x/y"):
            (posto / nome).parent.mkdir(parents=True)
            (posto / nome).write_text("x", encoding="utf-8")
        self.invecchia(posto)
        self.assertEqual(self.gruppo("giro-vecchio"), finite.DA_TOGLIERE)

    def test_salvataggi_senza_ramo_mai(self):
        posto = self.copia("controllo-1")
        self.git("commit", "-q", "--allow-empty", "-m", "solo qui", dove=posto)
        self.invecchia(posto)
        self.assertEqual(self.gruppo("controllo-1"), finite.SENZA_RAMO)
        self.git("checkout", "-q", "--detach", "main", dove=posto)  # il salvataggio resta solo nel registro della copia
        self.invecchia(posto)
        self.assertEqual(self.gruppo("controllo-1"), finite.SENZA_RAMO)
        self.git("branch", "ai/salvato", self.git("rev-parse", "HEAD@{1}", dove=posto))
        self.assertEqual(self.gruppo("controllo-1"), finite.DA_TOGLIERE)

    def test_conta_solo_un_ramo_che_su_github_c_e_ancora(self):
        origin = self.casa.parent / "origin.git"
        self.git("init", "-q", "--bare", str(origin))
        self.git("remote", "add", "origin", str(origin))
        posto = self.copia("controllo-2")
        self.git("commit", "-q", "--allow-empty", "-m", "spinto", dove=posto)
        self.git("push", "-q", "origin", "HEAD:refs/heads/ai/x", dove=posto)
        self.git("fetch", "-q", "origin")
        self.invecchia(posto)
        self.rami = finite.rami_veri(self.casa)
        self.assertEqual(self.gruppo("controllo-2"), finite.DA_TOGLIERE)
        self.git("--git-dir", str(origin), "update-ref", "-d", "refs/heads/ai/x")  # qui origin/ai/x resta ricordato
        self.rami = finite.rami_veri(self.casa)
        self.assertEqual((self.rami, self.gruppo("controllo-2")), ([], finite.SENZA_RAMO))
        self.git("remote", "set-url", "origin", str(origin / "non-esiste"))
        self.assertIsNone(finite.rami_veri(self.casa))
        self.assertIsNone(finite.rami_veri(self.casa, mock.Mock(side_effect=subprocess.TimeoutExpired("git", 1))))

    def test_programma_acceso_mai(self):
        for testo in (f"python {self.casa}/work/giro-vecchio/x.py", "cd work/giro-vecchio", str(self.casa / "work/giro-vecchio")):
            self.vivi = [testo]
            self.assertEqual(self.gruppo("giro-vecchio"), finite.ACCESA)
        self.vivi = ["python work/giro-vecchio-2/x.py"]
        self.assertEqual(self.gruppo("giro-vecchio"), finite.DA_TOGLIERE)

    def test_lucchetto_e_unione_a_meta_mai(self):
        self.git("worktree", "lock", str(self.casa / "work/giro-vecchio"))
        self.assertEqual(self.gruppo("giro-vecchio"), finite.LUCCHETTO)
        posto = self.copia("misura-1")
        (Path(self.git("rev-parse", "--absolute-git-dir", dove=posto)) / "MERGE_HEAD").write_text(self.base, encoding="utf-8")
        self.assertEqual(self.gruppo("misura-1"), finite.NON_SALVATI)

    def test_altri_nomi_e_altre_cartelle_non_si_guardano(self):
        self.copia("l509-lavoro")
        self.copia("giro-x;echo")
        self.git("worktree", "add", "-q", "--detach", str(self.casa.parent / "giro-fuori"), "main")
        (self.casa / "work" / "giro-cartella-normale").mkdir()
        self.assertEqual(set(finite.copie(self.casa)), {"giro-vecchio"})

    def test_nel_dubbio_niente(self):
        self.vivi = None
        self.assertIn("non tolgo niente", self.giro(0)[0])
        self.vivi = []
        with mock.patch.object(finite, "copie", return_value=None):
            self.assertIn("non tolgo niente", self.giro(0)[0])
        self.rami = None
        self.assertIn("non tolgo niente", self.giro(0)[0])
        self.assertIsNone(finite.copie(self.casa.parent))
        voce = {"sha": self.base, "lucchetto": False}
        self.assertEqual(finite.giudica(self.casa, "giro-sparito", voce, [], [], ORA), finite.NON_SO)
        (self.casa / "work" / "giro-cartella-normale").mkdir()
        self.assertEqual(finite.giudica(self.casa, "giro-cartella-normale", voce, [], [], ORA), finite.NON_SO)

    def test_un_file_sparito_mentre_si_pesa(self):
        with mock.patch.object(finite.os, "lstat", side_effect=OSError):
            self.assertEqual(finite._peso(self.casa / "work"), 0)


class ProgrammiTest(unittest.TestCase):
    def test_vede_questo_programma_e_la_sua_cartella(self):
        self.assertIn(str(Path.cwd().resolve()), finite.programmi())

    def test_se_non_vede_lo_dice(self):
        with mock.patch.object(recinto, "_processi", side_effect=recinto.ProgrammaRimastoAcceso("no")):
            self.assertIsNone(finite.programmi())
        with mock.patch.object(recinto, "_cartelle_di_lavoro", return_value={}):
            self.assertIsNone(finite.programmi())


class TogliereTest(Base):
    def test_la_prima_settimana_solo_elenco_e_poi_un_avviso(self):
        self.assertIn("(giro-vecchio)", self.giro(0)[1])
        self.assertEqual(self.giro(0), [])  # una volta al giorno
        for giorno in (6, 8, 9):
            self.giro(giorno)
        self.assertEqual((self.presenti(), self.registro()), ({"giro-vecchio"}, ""))
        self.assertEqual(len(self.avvisi), 1)
        self.assertIn("chiedi a Claude", self.avvisi[0])

    def test_un_avviso_non_partito_si_ripete(self):
        self.giro(0)
        with mock.patch.object(self, "avvisa", return_value="nessuno"):
            self.giro(8)
        self.giro(9)
        self.assertEqual(len(self.avvisi), 1)

    def test_accesa_toglie_solo_quella_finita_e_mai_con_la_forza(self):
        (self.copia("prova-sporca") / "nuovo.txt").write_text("x", encoding="utf-8")
        self.accendi()
        visto = []
        self.prima_di["remove"] = lambda: visto.append((self.registro(), self.presenti()))
        self.assertIn("Tolta la copia work/giro-vecchio", self.giro(7)[-1])
        self.assertEqual(self.presenti(), {"prova-sporca"})
        self.assertIn(f"giro-vecchio | {self.base}", visto[0][0])  # il registro c'era già prima
        self.assertIn("giro-vecchio", visto[0][1])
        self.assertFalse([c for c in self.comandi if "--force" in c or "-f" in c])
        self.git(*self.registro().strip().partition("rifarla: git ")[2].split())
        self.assertIn("giro-vecchio", self.presenti())

    def test_cambiata_all_ultimo_momento_resta(self):
        self.accendi()
        nuovo = self.casa / "work/giro-vecchio/nuovo.txt"
        runs = self.casa / "runs"
        nuovo.write_text("x", encoding="utf-8")
        riga, fermata = finite.togli(self.casa, "giro-vecchio", self.base, runs, ORA, lambda: [], lambda _casa: [])
        self.assertIn("è cambiata nel frattempo", riga)
        self.assertEqual((fermata, self.registro()), ("", ""))
        self.assertTrue(nuovo.exists())

    def test_passata_a_un_altro_salvataggio_resta(self):
        riga, _ = finite.togli(self.casa, "giro-vecchio", "1" * 40, self.casa, ORA, lambda: [], lambda _casa: [])
        self.assertIn("è cambiata nel frattempo", riga)
        self.assertEqual(self.presenti(), {"giro-vecchio"})

    def test_ferma_tutto_vale_anche_a_meta_del_giro(self):
        self.copia("giro-2")
        self.accendi()
        runs = self.casa / "runs"
        self.prima_di["remove"] = lambda: ferma_tutto._scrivi(runs, "fermo\n")
        self.giro(7)
        self.assertEqual(self.presenti(), {"giro-vecchio"})
        self.assertEqual(self.giro(8), [])

    def test_senza_registro_non_toglie_e_si_ferma(self):
        self.accendi()
        (self.casa / "runs" / finite.REGISTRO).mkdir()
        self.assertIn("si ferma", self.giro(7)[-1])
        self.assertEqual(self.presenti(), {"giro-vecchio"})

    def _rifiutata(self, azione):
        self.accendi()
        self.prima_di["remove"] = azione
        self.assertIn("si ferma", self.giro(7)[-1])
        self.giro(8)
        self.assertEqual(self.presenti(), {"giro-vecchio"})
        self.assertEqual(len(self.avvisi), 1)
        self.assertIn("git ha rifiutato", self.avvisi[0])

    def test_se_git_rifiuta_si_ferma_e_avvisa(self):
        self._rifiutata(lambda: "rifiuta")

    def test_se_git_non_risponde_si_ferma_e_avvisa(self):
        self._rifiutata(mock.Mock(side_effect=subprocess.TimeoutExpired("git", 1)))

    def test_poche_al_giorno(self):
        self.copia("giro-2")
        self.copia("giro-3")
        self.accendi()
        with mock.patch.object(finite, "PER_GIRO", 2):
            self.giro(7)
        self.assertEqual(self.presenti(), {"giro-vecchio"})

    def test_sbagliato_detto_a_meta_del_giro_ferma_tutto(self):
        self.copia("giro-2")
        self.accendi()
        self.prima_di["remove"] = lambda: self.comando(7, "sbagliato", "serve ancora")
        self.giro(7)
        self.assertEqual(self.presenti(), {"giro-vecchio"})
        self.assertEqual((self.stato()["guardato"], self.stato()["fermata"]), (False, "serve ancora"))


class ComandoTest(Base):
    def test_si_accende_solo_dopo_sette_giorni_e_con_l_elenco_visto(self):
        self.giro(0)
        esito, detto = self.comando(6)
        impronta = detto.split()[-1]
        self.assertEqual((esito, "work/giro-vecchio" in detto, "solo elenco, da 6 giorni" in detto), (0, True, True))
        self.assertEqual(self.comando(6, "guardato", impronta)[0], 1)
        self.assertEqual(self.comando(7, "guardato", "altra")[0], 1)
        self.assertEqual(self.comando(7, "guardato", impronta)[0], 0)
        self.assertIn("toglie da sola", self.comando(7)[1])
        self.assertEqual(self.comando(7, "sbagliato", "serve ancora")[0], 0)
        self.assertIn("Fermata: serve ancora", self.comando(7)[1])
        self.assertEqual(self.comando(7, "boh")[0], 2)

    def test_memoria_rovinata_riparte_da_capo(self):
        self.accendi()
        for testo in ("{", "[]", '{"inizio": 0}'):
            (self.casa / "runs" / finite.STATO).write_text(testo, encoding="utf-8")
            self.giro(8)
            self.assertEqual(self.presenti(), {"giro-vecchio"})

    def test_dalla_riga_di_comando(self):
        with contextlib.chdir(self.casa), mock.patch("sys.argv", ["pulizia_copie_finite", "boh"]), \
                contextlib.redirect_stdout(io.StringIO()), warnings.catch_warnings(), self.assertRaises(SystemExit) as uscita:
            warnings.simplefilter("ignore")  # runpy avvisa che il modulo è già caricato
            runpy.run_module("tools.pulizia_copie_finite", run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)

    def test_la_fase_della_pulizia_tutta(self):
        self.git("init", "-q", "--bare", str(self.casa.parent / "origin.git"))
        self.git("remote", "add", "origin", str(self.casa.parent / "origin.git"))
        fase = dict(pulizia_tutta.FASI)["copie finite di giri e prove"]
        self.assertTrue(fase(self.casa, "oggi", False, subprocess.run))
        righe = fase(self.casa, "oggi", True, subprocess.run)
        self.assertIn(righe[0], (self.casa / "runs" / "pulizia-automatica.log").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
