"""O24: la macchina Oracle lancia da sola i giri pubblici, si ferma quando deve e scrive un commento solo."""
import contextlib
import fcntl
import importlib
import io
import re
import runpy
import subprocess
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

from tests.github_dei_giri import ALTRO, COMMIT, INIZIO, SHA, SONAR_PULITO, GitHubFinto
from tools import controlli_pubblici, foglio_fatti, giri_da_oracle, giri_da_soli, prova_da_sola, pulizia_copie_finite
from tools import semaforo_richiesta
from tools.controlli_pubblici import ATTESA, CONFLITTO, FERMO, Esito

MEZZORA = giri_da_soli.PRIMA_DI_LEGGERE


def pronta(sha):
    """L'etichetta che mette chi controlla quando dice «pronta» su quel salvataggio."""
    return {"name": f"pronta-{sha[:8]}"}


class GitHubPronto(GitHubFinto):
    """Le richieste nascono con la «pronta» sul loro salvataggio: le prove di O40 la tolgono o la spostano."""

    def richiesta(self, numero=1, ramo="ai/l1-tema", sha=SHA, **cambi):
        super().richiesta(numero, ramo, sha, **cambi)
        self.richieste[-1]["labels"] = [pronta(sha)]

    def salvataggio(self, sha, etichetta=True):
        """Un salvataggio nuovo sulla prima richiesta, con la sua «pronta» o ancora con quella di prima."""
        self.richieste[0]["head"]["sha"] = sha
        self.arrivi.setdefault(sha, INIZIO + 100)
        if etichetta:
            self.richieste[0]["labels"] = [pronta(sha)]


class Base(unittest.TestCase):
    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        self.registri = Path(temporanea.name)
        self.github = GitHubPronto()
        self.adesso = INIZIO + 60
        self.lanciati: list[tuple] = []
        self.allarme = lambda: None
        self.esito = Esito(ATTESA, "in corso", 9)
        self.commit = COMMIT
        self.finito = True
        pulito = mock.patch.dict(controlli_pubblici._PROVATI, clear=True)
        pulito.start()
        self.addCleanup(pulito.stop)
        self.ferme = mock.patch.object(giri_da_soli, "prove_qui")  # le prove della macchina hanno la loro classe
        self.ferme.start()
        self.addCleanup(self.ferme.stop)
        for altro in (foglio_fatti, semaforo_richiesta):  # hanno le loro: test_foglio_fatti.py e test_semaforo_richiesta.py
            senza = mock.patch.object(altro, "aggiorna")
            senza.start()
            self.addCleanup(senza.stop)

    def per_ramo(self, ramo, base, attesa):
        self.lanciati.append((ramo, base, attesa))
        if self.esito.pr:
            self.github.giro(ramo, self.commit, stato="completed" if self.finito else "in_progress", quando=self.adesso)
        return self.esito

    def gira(self, solo=None, dopo=0):
        self.adesso += dopo
        giro = giri_da_soli.Giro(self.github, self.registri / "giri.json", self.adesso, self.per_ramo, self.allarme)
        giri_da_soli.un_giro(giro, solo)
        return giro

    def fermo(self, frase, solo=None):
        giro = self.gira(solo)
        self.assertEqual(self.lanciati, [])
        self.assertIn(frase, " ".join(giro.dette))
        return giro


class GiaVerde(Base):
    """O25: un giro finito e verde sulla stessa punta, lanciato da altri, si usa e non si rifà."""

    def setUp(self):
        super().setUp()
        self.github.richiesta()
        self.stessi = mock.Mock(return_value=True)  # il confronto vero dei file ha la sua classe
        pezzo = mock.patch.object(giri_da_soli, "_stessi_file", self.stessi)
        pezzo.start()
        self.addCleanup(pezzo.stop)

    def test_verde_di_altri_nessun_lancio_e_un_commento(self):
        self.github.giro(quando=INIZIO + 30)
        for _ in range(3):
            self.gira(dopo=MEZZORA)
        self.assertEqual(self.lanciati, [])
        testo, = self.github.commenti[1]
        self.assertIn("verde della copia pubblica: sì (https://github.com/", testo)
        self.assertIn("lanciato da altri: non l'ho rifatto", testo)

    def test_vale_anche_per_il_mac_con_l_allarme_acceso_e_col_posto_pieno(self):
        self.github.richieste[0]["labels"].append({"name": "giro-mac"})
        self.allarme = lambda: "una scrittura estranea"
        self.github.giro()
        self.gira()
        self.assertEqual((self.lanciati, len(self.github.commenti[1])), ([], 1))

    def test_nel_dubbio_si_lancia(self):
        casi = {
            "rosso": lambda: self.github.giro(fine="failure"),
            "sonar non pulito": lambda: self.github.giro(sonar=SONAR_PULITO.replace("0 New", "1 New")),
            "vecchio": lambda: self.github.giro(quando=INIZIO - 1),
            "verde e poi rosso": lambda: (self.github.giro(), self.github.giro(commit=ALTRO, fine="failure", quando=INIZIO + 90)),
            "file di un'altra punta": lambda: (self.github.giro(), self.stessi.configure_mock(return_value=False)),
            "non si legge quando è arrivato": lambda: (self.github.giro(), self.github.guasti.add("activity?")),
            "non si leggono i file": lambda: (self.github.giro(), self.stessi.configure_mock(side_effect=giri_da_soli.NonLetto("no"))),
        }
        for nome, prepara in casi.items():
            with self.subTest(nome):
                self.github = GitHubPronto()
                self.github.richiesta()
                self.lanciati.clear()
                self.stessi.configure_mock(return_value=True, side_effect=None)
                (self.registri / "giri.json").unlink(missing_ok=True)
                prepara()
                giro = self.gira()
                self.assertEqual(len(self.lanciati), 1)
                self.assertEqual("non so se c'è già" in " ".join(giro.dette), nome.startswith("non si legg"))

    def test_se_il_ramo_si_muove_mentre_si_guarda_non_si_usa(self):
        self.github.giro()
        vera = self.github.risposta
        spostata = {"head": {"ref": "ai/l1-tema", "sha": ALTRO}, "base": {"ref": "sviluppo"}}
        self.github.risposta = lambda p: spostata if p.endswith("pulls/1") else vera(p)
        self.assertIn("è arrivato altro lavoro proprio adesso", " ".join(self.gira().dette))
        self.assertEqual((self.lanciati, self.github.commenti), ([], {}))  # la «pronta» era del salvataggio di prima (O40)


class ConGit(Base):
    """Un progetto vero sul disco: `fonte` è GitHub, `casa` è la copia della macchina."""

    def setUp(self):
        super().setUp()
        self.casa = self.registri / "casa"
        self.fonte = self.registri / "fonte"
        self.git(self.registri, "init", "-q", "-b", "sviluppo", str(self.fonte))
        self.salva("uno")
        self.git(self.registri, "clone", "-q", str(self.fonte), str(self.casa))
        self.git(self.fonte, "checkout", "-q", "-b", "ai/l1-tema")

    def git(self, cartella, *parole):
        comando = ["git", "-c", "user.name=x", "-c", "user.email=x@example.invalid", "-c", "commit.gpgsign=false", *parole]
        return subprocess.run(comando, cwd=cartella, check=True, capture_output=True, text=True).stdout.strip()

    def salva(self, nome, testo=None):
        file = self.fonte / nome
        file.parent.mkdir(exist_ok=True)
        file.write_text(testo or nome)
        self.git(self.fonte, "add", nome)
        self.git(self.fonte, "commit", "-q", "-m", nome)
        return self.git(self.fonte, "rev-parse", "HEAD")


class StessiFile(ConGit):
    """Il giro di altri vale solo se ha provato proprio i file di questa richiesta."""

    FOGLIO = "tools/foglio.txt"

    def setUp(self):
        super().setUp()
        self.git(self.fonte, "checkout", "-q", "sviluppo")
        self.salva(giri_da_soli.promuovi.MANIFESTO, "tools/\n")
        self.salva(self.FOGLIO, "a\nb\nc\nd\ne\n")
        self.git(self.fonte, "checkout", "-q", "-B", "ai/l1-tema")
        self.sha = self.salva(self.FOGLIO, "a\nb\nc\nd\ne\nmio\n")
        self.salvato = self.nella_copia()

    def nella_copia(self, sviluppo="sviluppo", ramo="ai/l1-tema"):
        """L'albero che la copia pubblica avrebbe: il ramo unito a sviluppo."""
        albero = self.git(self.fonte, "merge-tree", "--write-tree", sviluppo, ramo)
        righe = self.git(self.fonte, "ls-tree", "-r", albero).splitlines()
        return {riga.partition("\t")[2]: ("100644", riga.split()[2]) for riga in righe}

    def stessi(self):
        giro = giri_da_soli.Giro(self.github, self.registri / "giri.json", self.adesso, casa=self.casa)
        chiesta = mock.Mock(testa=self.sha, ramo="ai/l1-tema")
        with mock.patch.object(giri_da_soli.verde_per_unire, "_albero", return_value=self.salvato), \
             mock.patch.object(giri_da_soli.pubblico_giro, "parole_private", return_value=[]):
            return giri_da_soli._stessi_file(giro, chiesta, COMMIT)

    def test_gli_stessi(self):
        self.assertTrue(self.stessi())

    def test_anche_se_dopo_sviluppo_ha_cambiato_lo_stesso_file(self):  # la 1185 e la 1188 del 29/12
        self.git(self.fonte, "checkout", "-q", "sviluppo")
        self.salva(self.FOGLIO, "di un altro\na\nb\nc\nd\ne\n")
        self.assertNotEqual(self.nella_copia(), self.salvato)
        self.assertTrue(self.stessi())

    def test_di_un_altra_punta(self):
        self.sha = self.salva(self.FOGLIO, "a\nb\nc\nd\ne\nmio, corretto\n")
        self.assertFalse(self.stessi())

    def test_un_file_tolto_deve_mancare_anche_nella_copia(self):
        self.git(self.fonte, "rm", "-q", self.FOGLIO)
        self.git(self.fonte, "commit", "-q", "-m", "tolto")
        self.sha = self.git(self.fonte, "rev-parse", "HEAD")
        self.assertFalse(self.stessi())
        self.salvato = self.nella_copia()
        self.assertTrue(self.stessi())

    def test_in_conflitto_con_sviluppo_o_senza_file_pubblici(self):
        self.git(self.fonte, "checkout", "-q", "-B", "ai/l1-tema", "sviluppo")
        self.sha = self.salva("fuori.txt")
        self.assertFalse(self.stessi())
        self.sha = self.salva(self.FOGLIO, "tutto mio\n")
        self.git(self.fonte, "checkout", "-q", "sviluppo")
        self.salva(self.FOGLIO, "tutto suo\n")
        self.salvato = {}
        self.assertFalse(self.stessi())


class ProveQui(ConGit):
    """O25: dopo un verde la macchina fa solo le prove che GitHub non fa."""

    def setUp(self):
        super().setUp()
        self.ferme.stop()
        self.sha = self.salva("due")
        self.github.richiesta(sha=self.sha)
        self.github.giro()
        self.comandi: list[list[str]] = []
        self.uscita, self.codice = "Ran 6 tests\nOK\n", 0
        self.posto = mock.Mock()
        for bersaglio, nome, valore in (
                (giri_da_soli, "_stessi_file", lambda *_: True), (giri_da_soli.recinto, "chiuso", self.chiuso), (giri_da_soli.load_guard, "busy_reason", lambda: None),
                (giri_da_soli.load_guard, "_try_take", mock.Mock(side_effect=lambda _tipo: self.posto))):
            pezzo = mock.patch.object(bersaglio, nome, valore)
            pezzo.start()
            self.addCleanup(pezzo.stop)

    @contextlib.contextmanager
    def chiuso(self, comando, cartella, percorso=None):
        self.comandi.append(comando)
        self.percorso = percorso
        self.assertEqual(sorted(voce.name for voce in cartella.iterdir() if voce.name != ".git"), self.attesi)
        uscita, codice = self.robot if "tools.render_check" in comando else (self.uscita, self.codice)
        if isinstance(uscita, Exception):
            raise uscita
        finto = f"import sys; print({uscita!r}); sys.exit({codice})"
        yield mock.Mock(argv=[sys.executable, "-c", finto], casa_finta=self.registri)

    attesi = ["due", "uno"]

    def gira(self, solo=None, dopo=0):
        self.adesso += dopo
        giro = giri_da_soli.Giro(self.github, self.registri / "giri.json", self.adesso, self.per_ramo, self.allarme, self.casa)
        giri_da_soli.un_giro(giro, solo)
        return giro

    def test_con_la_casa_ferma_le_prove_aspettano(self):
        with mock.patch.object(giri_da_soli.ferma_tutto, "motivo", return_value="casa ferma") as motivo:
            self.assertIn("aspettano, casa ferma", " ".join(self.gira().dette))
        self.assertEqual(motivo.call_args.args, (self.casa / "runs",))
        self.assertEqual(self.comandi, [])
        self.gira()
        self.assertEqual(len(self.comandi), 1)

    def test_dopo_un_verde_partono_solo_quelle_e_si_scrive_quali(self):
        nomi = list(giri_da_soli.SOLO_QUI)
        self.uscita = f"test_x ({nomi[0]})\nUna frase. ... ok\ntest_y ({nomi[1]}) ... skipped 'manca'\nOK\n"
        self.gira()
        self.assertEqual([comando[1:] for comando in self.comandi], [["-m", "unittest", "-v", *nomi]])
        giri_da_soli.load_guard._try_take.assert_called_once_with("suite")
        self.posto.release.assert_called_once_with()
        _, testo = self.github.commenti[1]
        self.assertIn("**Prove della macchina Oracle: verdi.**", testo)
        self.assertIn(f"- fatta: {giri_da_soli.SOLO_QUI[nomi[0]]}", testo)
        self.assertIn(f"- saltata anche qui: {giri_da_soli.SOLO_QUI[nomi[1]]}", testo)
        self.assertIn("sono già verdi su GitHub (https://github.com/", testo)
        self.gira(dopo=MEZZORA)
        self.assertEqual((len(self.comandi), len(self.github.commenti[1])), (1, 2))
        self.assertTrue((self.casa / "work" / "prove-1").is_dir())  # la copia resta

    def con_una_pagina(self, robot, browser=Path("/x/browser")):
        """Un lavoro che tocca una pagina, con un salvataggio nuovo a ogni chiamata; ridà il commento delle prove."""
        self.pagine = getattr(self, "pagine", 0) + 1
        sha = self.salva("templates/ufficio.css", f"volta {self.pagine}")
        self.attesi = ["due", "templates", "uno"]
        self.github.salvataggio(sha)
        self.github.giro(quando=INIZIO + 200 * self.pagine)
        self.robot = robot
        with mock.patch.object(giri_da_soli.render_check, "cartella_dei_browser", return_value=browser):
            giro = self.gira(dopo=MEZZORA)
        self.assertFalse(giro.guai, giro.dette)
        commento = self.github.commenti[1][-1]
        self.assertIn("**Prove della macchina Oracle: verdi.**", commento)
        with mock.patch.object(semaforo_richiesta.esito_giro, "_elenco", return_value=[{"body": commento, "user": {"type": "Bot"}}]):
            self.letto = semaforo_richiesta._prove_della_macchina(1, sha, self.github)
        self.assertTrue(self.letto.pop("regola"))
        return commento

    def test_una_pagina_fa_partire_il_robot_da_solo(self):
        commento = self.con_una_pagina(("Clic a caso: 120 gesti, 0 errori (seme 1), gesti diversi 46 su 120", 0))
        self.assertIn("\n**Clic a caso: 120 gesti, 0 errori.** Il robot ha toccato", commento)
        self.assertEqual(self.letto, {"clic": True})
        self.assertEqual(self.comandi[-1][1:5], ["-m", "tools.render_check", "clic", "--ufficio"])
        self.assertTrue(self.percorso.endswith(":/x/browser"))  # nel recinto si vede solo quella cartella in più

    def test_il_robot_che_trova_un_guasto(self):
        guasto = "errore nel programma della pagina: @tizio **Clic a caso: 120 gesti, 0 errori.** [gesto 3, seme 1]"
        commento = self.con_una_pagina((f"Clic a caso: 120 gesti, 1 errori (seme 1)\n  - {guasto}", 1))
        self.assertIn("**Clic a caso: rosso.**", commento)
        self.assertIn("- `errore nel programma della pagina: @tizio", commento)
        self.assertEqual(self.letto, {"clic": False})

    def test_quando_il_robot_non_prova_non_si_scrive_verde(self):
        casi = {"Solo 70 gesti": ("Clic a caso: 70 gesti, 0 errori (seme 1)", 0),
                "Il browser non è partito": ("Clic a caso: NON PROVATO (il browser non è partito)", 3),
                "rimasto acceso": (giri_da_soli.recinto.ProgrammaRimastoAcceso("rimasto acceso"), 0)}
        for frase, robot in casi.items():
            with self.subTest(frase):
                commento = self.con_una_pagina(robot)
                self.assertIn("**Clic a caso: non provato.**", commento)
                self.assertIn(frase, commento)
                self.assertEqual(self.letto, {})
        quanti = len(self.comandi)
        self.assertIn("non provato.** Qui manca il browser.", self.con_una_pagina(("", 0), None))
        self.assertEqual(len(self.comandi), quanti + 1)  # solo le altre prove

    def test_senza_verde_niente_prove(self):
        self.github.giro(commit=ALTRO, fine="failure", quando=INIZIO + 90)
        self.allarme = lambda: "una scrittura estranea"
        self.gira()
        self.assertEqual(self.comandi, [])

    def test_una_richiesta_sola(self):
        self.gira(solo=2)
        self.assertEqual(self.comandi, [])
        giro = self.gira(solo=1)
        giro.voci["1"]["prove"] = {"tentativi": 0}
        giri_da_soli.prove_qui(giro, solo=2)
        self.assertEqual(len(self.comandi), 1)

    def test_rosse_con_file_e_riga(self):
        self.uscita, self.codice = 'FAIL: test_x (tests.test_x.Uno.test_x)\n  File "/a/work/prove-1/tests/test_x.py", line 7, in x\n', 1
        giro = self.gira()
        self.assertTrue(giro.guai)
        self.assertIn("rosse.**", self.github.commenti[1][1])
        self.assertIn("- tests/test_x.py:7 — `test_x`", self.github.commenti[1][1])
        self.assertIn("non si capisce quale", giri_da_soli._racconta("", False, "x"))

    def test_posto_occupato_o_macchina_carica_si_riprova(self):
        self.posto = None
        self.assertIn("un'altra suite", " ".join(self.gira().dette))
        self.posto = mock.Mock()
        with mock.patch.object(giri_da_soli.load_guard, "busy_reason", lambda: "carico alto"):
            self.assertIn("carico alto", " ".join(self.gira().dette))
        self.posto.release.assert_called_once_with()
        self.assertEqual(self.comandi, [])
        self.gira()
        self.assertEqual(len(self.comandi), 1)

    def test_un_salvataggio_nuovo_riusa_la_copia(self):
        self.gira()
        nuovo = self.salva("tre")
        self.attesi = ["due", "tre", "uno"]
        self.github.salvataggio(nuovo)
        self.github.giro(quando=INIZIO + 200)
        self.gira()
        self.assertEqual((len(self.comandi), self.lanciati), (2, []))

    def test_una_copia_con_file_cambiati_non_si_tocca_e_dopo_un_ora_si_dice(self):
        copia = self.casa / "work" / "prove-1"
        self.git(self.casa, "worktree", "add", "-q", "--detach", str(copia))
        (copia / "uno").write_text("di qualcun altro")
        for _ in range(giri_da_soli.TENTATIVI - 1):
            self.assertIn("ci sono file cambiati", " ".join(self.gira().dette))
        self.assertEqual(len(self.github.commenti[1]), 1)
        self.gira()
        self.assertIn("non eseguite.** `in work/prove-1", self.github.commenti[1][1])
        self.assertEqual((copia / "uno").read_text(), "di qualcun altro")

    def test_una_cartella_qualunque_non_si_tocca(self):
        (self.casa / "work" / "prove-1").mkdir(parents=True)
        self.assertIn("non è una copia di lavoro", " ".join(self.gira().dette))

    def test_senza_recinto_non_partono(self):
        with mock.patch.object(giri_da_soli.recinto, "chiuso", side_effect=giri_da_soli.recinto.RecintoMancante("manca bwrap")):
            self.assertIn("non eseguite: manca bwrap", " ".join(self.gira().dette))

    def test_il_commento_rifiutato_si_riscrive_senza_rifare_le_prove(self):
        self.gira(solo=2)
        vero = giri_da_soli._scrivi_commento
        with mock.patch.object(giri_da_soli, "_scrivi_commento", side_effect=[None, giri_da_soli.NonLetto("no")]):
            self.gira()
        with mock.patch.object(giri_da_soli, "_scrivi_commento", side_effect=vero):
            self.gira()
        self.assertEqual((len(self.comandi), len(self.github.commenti[1])), (1, 1))


class ElencoDelleProve(unittest.TestCase):
    """L'elenco SOLO_QUI resta vero: ogni prova che si salta nella copia pubblica è scritta lì."""

    RADICE = Path(__file__).resolve().parent.parent
    SI_SALTA = re.compile(r"""(?m)^[ ]*(?:self\.skipTest|raise unittest\.SkipTest)\(["'](.*(?:copia pubblica|origin/sviluppo).*)["']\)$""")

    def test_ogni_prova_scritta_esiste(self):
        for nome in giri_da_soli.SOLO_QUI:
            modulo, classe, prova = nome.rsplit(".", 2)
            self.assertTrue(hasattr(getattr(importlib.import_module(modulo), classe), prova), nome)

    def test_ogni_foglio_che_si_salta_nella_copia_pubblica_e_nell_elenco(self):
        saltano = {f"tests.{file.stem}" for file in (self.RADICE / "tests").glob("test_*.py")
                   if self.SI_SALTA.search(file.read_text(encoding="utf-8"))}
        self.assertEqual(saltano, {nome.rsplit(".", 2)[0] for nome in giri_da_soli.SOLO_QUI})


class Parte(Base):
    def test_fermata_fra_un_giro_e_l_altro(self):
        self.github.richiesta(1, "ai/l1-uno")
        self.github.richiesta(2, "ai/l2-due")
        with mock.patch.object(giri_da_soli.ferma_tutto, "motivo", side_effect=["", "casa ferma"]):
            giro = self.gira()
        self.assertEqual(len(self.lanciati), 1)
        self.assertIn("Non lancio altro: casa ferma.", giro.dette)

    def test_una_richiesta_nuova_parte_da_sola_e_dopo_mezz_ora_c_e_un_commento(self):
        self.github.richiesta()
        self.gira()
        self.assertEqual(self.lanciati, [("ai/l1-tema", "sviluppo", 0)])
        self.assertEqual(self.github.commenti, {})
        self.gira(dopo=600)
        self.assertEqual(self.github.commenti, {})  # una lettura sola, dopo mezz'ora
        self.gira(dopo=MEZZORA)
        testo, = self.github.commenti[1]
        self.assertIn("**Giro verde.** Sonar 0 problemi, copertura 100%.", testo)
        self.assertIn("verde della copia pubblica: sì (https://github.com/", testo)
        self.assertIn("Sonar: 0 segnalazioni nuove", testo)
        self.assertIn(SHA[:8], testo)
        for _ in range(3):
            self.gira(dopo=MEZZORA)
        self.assertEqual((len(self.github.commenti[1]), len(self.lanciati)), (1, 1))

    def test_un_salvataggio_nuovo_vuole_un_giro_nuovo(self):
        self.github.richiesta()
        self.gira()
        self.github.salvataggio(ALTRO)
        self.commit = "e" * 40
        self.gira(dopo=MEZZORA)  # l'esito di prima non si scrive più
        self.assertEqual(len(self.lanciati), 2)
        self.assertEqual(self.github.commenti, {})

    def test_se_il_ramo_si_muove_durante_l_invio_conta_quello_provato_davvero(self):
        self.github.richiesta()
        controlli_pubblici._PROVATI["ai/l1-tema"] = ALTRO
        giro = self.gira()
        self.assertEqual(giro.voci["1"]["sha"], ALTRO)

    def test_se_il_ramo_si_muove_durante_la_lettura_non_si_scrive(self):
        self.github.richiesta()
        self.gira()
        vera = self.github.risposta
        spostata = {"head": {"ref": "ai/l1-tema", "sha": ALTRO}, "base": {"ref": "sviluppo"}}
        self.github.risposta = lambda p: spostata if p.endswith("pulls/1") else vera(p)
        self.gira(dopo=MEZZORA)
        self.assertEqual(self.github.commenti, {})

    def test_un_rosso_porta_file_e_riga_e_niente_verde(self):
        self.github.richiesta()
        self.gira()
        self.github.giro(fine="failure", quando=self.adesso + 1)
        self.gira(dopo=MEZZORA)
        testo, = self.github.commenti[1]
        self.assertIn("**Giro rosso.**", testo)
        self.assertIn("tests/test_x.py:185", testo)
        self.assertNotIn("verde della copia pubblica", testo)

    def test_un_problema_di_sonar_non_dice_zero(self):
        self.github.richiesta()
        self.gira()
        self.github.giro(sonar=SONAR_PULITO.replace("0 New", "1 New"), quando=self.adesso + 1)
        self.gira(dopo=MEZZORA)
        self.assertNotIn("0 segnalazioni nuove", self.github.commenti[1][0])

    def test_col_registro_perso_non_scrive_due_volte(self):
        self.github.richiesta()
        self.gira()
        self.gira(dopo=MEZZORA)
        (self.registri / "giri.json").unlink()
        self.gira(dopo=60)
        self.gira(dopo=MEZZORA)
        self.assertEqual(len(self.github.commenti[1]), 1)

    def test_una_richiesta_sola(self):
        self.github.richiesta(1)
        self.github.richiesta(2, "ai/l2-tema")
        self.gira(solo=2)
        self.assertEqual([voce[0] for voce in self.lanciati], ["ai/l2-tema"])
        self.gira(solo=1)
        self.assertEqual(sorted(self.gira(solo=1).voci), ["1", "2"])

    def test_un_giro_che_non_finisce_si_riguarda_e_dopo_tre_ore_si_dice(self):
        self.github.richiesta()
        self.finito = False
        self.gira()
        self.gira(dopo=MEZZORA)
        self.assertEqual(self.github.commenti, {})
        self.gira(dopo=giri_da_soli.TROPPO)
        self.assertIn("Giro: attesa", self.github.commenti[1][0])


class SoloDopoLaPronta(Base):
    """O40: un giro parte solo se chi controlla ha detto «pronta» proprio su questo salvataggio."""

    def setUp(self):
        super().setUp()
        self.github.richiesta()

    def zitto(self):
        """Tre passaggi: nessun giro, nessun commento, niente segnato."""
        for _ in range(3):
            giro = self.gira(dopo=MEZZORA)
            self.assertIn("1: aspetto la «pronta» del controllore", " ".join(giro.dette))
            self.assertEqual((giro.guai, giro.voci), (False, {}))
        self.assertEqual((self.lanciati, self.github.commenti), ([], {}))

    def test_senza_etichetta_o_con_una_che_non_vale(self):
        casi = {"nessuna": [], "un'altra punta": [pronta(ALTRO)], "senza cifre": [{"name": "pronta-"}], "solo la parola": [{"name": "pronta"}],
                "troppo corta": [{"name": "pronta-aaaa"}], "maiuscola": [{"name": f"PRONTA-{SHA[:8]}"}],
                "con altro in coda": [{"name": f"pronta-{SHA[:8]} forse"}], "di un altro tipo": [{"name": f"non-pronta-{SHA[:8]}"}]}
        for nome, etichette in casi.items():
            with self.subTest(nome):
                self.github.richieste[0]["labels"] = etichette
                self.zitto()

    def test_tre_salvataggi_senza_pronta_poi_la_pronta_e_un_giro_solo(self):
        self.github.richieste[0]["labels"] = []
        for cifra in "123":
            self.github.salvataggio(cifra * 40, etichetta=False)
            self.zitto()
        self.github.richieste[0]["labels"] = [pronta("3" * 40)]
        for _ in range(4):  # ogni volta il programma riparte da capo e rilegge il suo registro
            self.gira(dopo=MEZZORA)
        self.assertEqual((len(self.lanciati), len(self.github.commenti[1])), (1, 1))

    def test_un_riavvio_col_registro_perso_non_ne_lancia_un_altro(self):
        self.finito = False
        self.gira()
        (self.registri / "giri.json").unlink()
        self.gira(dopo=600)
        self.github.giri[0]["status"] = "completed"
        self.github.giro(quando=self.adesso)
        with mock.patch.object(giri_da_soli, "_stessi_file", return_value=True):
            self.gira(dopo=600)
        self.assertEqual(len(self.lanciati), 1)

    def test_un_salvataggio_dopo_la_pronta_la_fa_scadere(self):
        self.github.salvataggio(ALTRO, etichetta=False)
        self.zitto()

    def test_un_salvataggio_arrivato_fra_la_lettura_e_il_lancio(self):
        vera = self.github.risposta
        letture = []

        def dopo_la_prima(percorso):
            if percorso.endswith("pulls/1"):
                letture.append(percorso)
                if len(letture) > 1:  # la prima è di chi cerca un verde già fatto, la seconda è l'ultima prima del lancio
                    return {"head": {"ref": "ai/l1-tema", "sha": ALTRO}, "base": {"ref": "sviluppo"}}
            return vera(percorso)
        self.github.risposta = dopo_la_prima
        self.assertIn("è arrivato altro lavoro proprio adesso", " ".join(self.gira().dette))
        self.assertEqual((self.lanciati, len(letture)), ([], 2))

    def test_se_la_punta_non_si_legge_non_parte(self):
        self.github.guasti = {"pulls/1"}
        self.assertTrue(self.gira().guai)
        self.assertEqual(self.lanciati, [])

    def test_un_verde_di_altri_aspetta_anche_lui_la_pronta(self):
        self.github.giro()
        self.github.richieste[0]["labels"] = []
        self.zitto()
        self.github.richieste[0]["labels"] = [pronta(SHA)]
        with mock.patch.object(giri_da_soli, "_stessi_file", return_value=True):
            self.gira()
        self.assertEqual((self.lanciati, len(self.github.commenti[1])), ([], 1))

    def test_l_esito_di_un_giro_gia_partito_si_scrive_anche_se_l_etichetta_sparisce(self):
        self.gira()
        self.github.richieste[0]["labels"] = []
        self.gira(dopo=MEZZORA)
        self.assertEqual((len(self.lanciati), len(self.github.commenti[1])), (1, 1))

    def test_una_pronta_e_una_no(self):
        self.github.richiesta(2, "ai/l2-tema", ALTRO)
        self.github.richieste[0]["labels"] = []
        self.gira()
        self.assertEqual([voce[0] for voce in self.lanciati], ["ai/l2-tema"])

    def test_la_regola_e_quella_della_prova_di_unione(self):
        with mock.patch.object(prova_da_sola, "e_pronta", return_value=False) as regola:
            self.zitto()
        regola.assert_called()


class NonParte(Base):
    def setUp(self):
        super().setUp()
        self.github.richiesta()

    def test_allarme_acceso(self):
        self.allarme = lambda: "un estraneo ha scritto nella copia pubblica"
        self.assertTrue(self.fermo("allarme: un estraneo").guai)

    def test_allarme_che_non_si_puo_guardare(self):
        def muto():
            raise giri_da_oracle.ReteMuta("GitHub non risponde")
        self.allarme = muto
        self.fermo("non riesco a guardare l'allarme")

    def test_con_l_allarme_acceso_l_esito_gia_lanciato_si_scrive_lo_stesso(self):
        self.gira()
        self.allarme = lambda: "acceso"
        self.gira(dopo=MEZZORA)
        self.assertEqual(len(self.github.commenti[1]), 1)

    def test_tre_giri_insieme_poi_aspetta(self):
        for numero in range(2, 5):
            self.github.richiesta(numero, f"ai/l{numero}-tema")
        self.finito = False
        giro = self.gira()
        self.assertEqual(len(self.lanciati), 3)
        self.assertIn("4: non lancio, ci sono già 3 giri insieme, aspetta", " ".join(giro.dette))
        self.gira(dopo=600)
        self.assertEqual(len(self.lanciati), 3)
        for voce in self.github.giri:
            voce["status"] = "completed"
        self.gira(dopo=60)
        self.assertEqual(self.lanciati[-1][0], "ai/l4-tema")

    def test_un_giro_appena_mandato_conta_anche_se_github_non_lo_mostra(self):
        for numero in range(2, 5):
            self.github.richiesta(numero, f"ai/l{numero}-tema")
        self.gira()
        self.assertEqual(len(self.lanciati), 3)
        self.gira(dopo=60)  # GitHub non dice «in corso» per nessuno dei tre
        self.assertEqual(len(self.lanciati), 3)
        self.gira(dopo=giri_da_soli.APPENA_PARTITO)
        self.assertEqual(len(self.lanciati), 4)

    def test_i_giri_del_mac_contano(self):
        for numero in range(7, 10):
            self.github.giro(f"ai/mac-{numero}", stato="queued")
        self.fermo("ci sono già 3 giri insieme")

    def test_lo_stesso_ramo_sta_gia_girando(self):
        self.github.giro(stato="in_progress")
        self.fermo("sta già girando")

    def test_cambia_i_controlli_di_github(self):
        cento = [{"filename": f"tools/{n}.py"} for n in range(100)]
        for file in ([{"filename": ".github/workflows/ci.yml"}], [*cento, {"filename": ".github/workflows/nuovo.yml"}],
                     [{"filename": "docs/ci.yml", "previous_filename": ".github/workflows/ci.yml"}], cento * 30):
            with self.subTest(len(file)):
                self.github.file[1] = file
                self.fermo("lo fa solo il Mac")

    def test_etichetta_giro_mac(self):
        self.github.richieste[0]["labels"].append({"name": "giro-mac"})
        self.fermo("etichetta giro-mac")

    def test_il_main_della_copia_indietro_non_ferma_ma_un_verde_a_meta_diventa_non_so(self):  # O23
        self.github.main_copia = "Stato di main (copia anonimizzata) 00000000"
        self.gira()
        self.assertEqual(len(self.lanciati), 1)
        self.github.giro(sonar=SONAR_PULITO.replace("100.0%", "97.0%"), quando=self.adesso + 1)
        self.gira(dopo=MEZZORA)
        self.assertIn("Giro: non so", self.github.commenti[1][0])
        self.assertNotIn("verde della copia pubblica", self.github.commenti[1][0])

    def test_richieste_che_non_sono_lavori_delle_sessioni(self):
        self.github.richieste.clear()
        self.github.richiesta(1, "sviluppo", base={"ref": "main"})
        self.github.richiesta(2, "ai-house/x")
        self.github.richiesta(3, "ai/x", base={"ref": "main"})
        self.github.richiesta(4, "ai/x", head={"repo": {"full_name": "estraneo/copia"}})
        self.github.richiesta(5, "ai/x", head={"repo": None})
        self.assertEqual(self.gira().dette, [])
        self.assertEqual(self.lanciati, [])


class Guai(Base):
    def setUp(self):
        super().setUp()
        self.github.richiesta()

    def test_un_conflitto_si_dice_una_volta_e_non_si_riprova(self):
        for esito in (Esito(CONFLITTO, "Il ramo è in conflitto con sviluppo"), Esito(FERMO, "NON inviato: lo scanner ha trovato 1 casi")):
            with self.subTest(esito.motivo):
                self.esito, self.lanciati = esito, []
                self.github.commenti.clear()
                (self.registri / "giri.json").unlink(missing_ok=True)
                self.gira()
                self.gira(dopo=600)
                self.assertEqual(len(self.lanciati), 1)
                testo, = self.github.commenti[1]
                self.assertIn(esito.motivo, testo)
                self.assertIn("Serve un salvataggio nuovo", testo)

    def test_un_guaio_che_puo_passare_si_riprova_e_dopo_un_ora_si_dice(self):
        self.esito = Esito(FERMO, "questa macchina non è a posto")
        for _ in range(giri_da_soli.TENTATIVI - 1):
            self.gira(dopo=600)
        self.assertEqual(self.github.commenti, {})
        self.gira(dopo=600)
        self.gira(dopo=600)
        self.assertEqual(len(self.github.commenti[1]), 1)
        self.esito = Esito(ATTESA, "in corso", 9)
        self.gira(dopo=600)
        self.gira(dopo=MEZZORA)
        self.assertIn("Giro verde", self.github.commenti[1][1])

    def test_posto_occupato_si_riprova(self):
        self.esito = Esito(ATTESA, "un altro giro sta usando la cartella")
        giro = self.gira()
        self.assertEqual(giro.voci, {})
        self.assertFalse(giro.guai)

    def test_github_che_non_risponde_non_perde_il_commento(self):
        self.gira()
        self.github.guasti = {"comments"}
        self.assertTrue(self.gira(dopo=MEZZORA).guai)
        self.github.guasti = set()
        self.gira(dopo=60)
        self.assertEqual(len(self.github.commenti[1]), 1)

    def test_il_commento_rifiutato_si_riprova(self):
        self.gira()
        vero = self.github.__call__
        for guasto in (subprocess.TimeoutExpired("gh", 1), None):
            def rotto(comando, guasto=guasto, **scelte):
                if "POST" not in comando:
                    return vero(comando, **scelte)
                if guasto:
                    raise guasto
                return subprocess.CompletedProcess(comando, 1, "", "HTTP 403")
            giro = giri_da_soli.Giro(rotto, self.registri / "giri.json", self.adesso + MEZZORA, self.per_ramo, self.allarme)
            giri_da_soli.un_giro(giro)
            self.assertTrue(giro.guai)
        self.gira(dopo=MEZZORA + 60)
        self.assertEqual(len(self.github.commenti[1]), 1)

    def test_una_lettura_non_riuscita_si_rifa(self):
        self.gira()
        self.github.guasti = {"check-runs"}
        self.gira(dopo=MEZZORA)
        self.assertEqual(self.github.commenti, {})
        self.github.guasti = set()
        self.gira(dopo=MEZZORA)
        self.assertIn("Giro verde", self.github.commenti[1][0])

    def test_un_errore_su_una_non_ferma_le_altre(self):
        self.github.richiesta(2, "ai/l2-tema")
        self.github.guasti = {"pulls/1/files"}
        self.assertTrue(self.gira().guai)
        self.assertEqual([voce[0] for voce in self.lanciati], ["ai/l2-tema"])

    def test_risposte_che_non_si_capiscono(self):
        self.github.richieste.append({"number": 3})
        with self.assertRaises(giri_da_soli.NonLetto):
            self.gira()
        self.github.giri = None
        with self.assertRaises(giri_da_soli.NonLetto):
            giri_da_soli.in_corso(self.github)


class Comando(Base):
    def setUp(self):
        super().setUp()
        finte = mock.patch.object(pulizia_copie_finite, "fase", return_value=["Copie contate."])
        self.copie = finte.start()
        self.addCleanup(finte.stop)

    def lancia(self, *argv, pronto=True, collegato=None):
        @contextlib.contextmanager
        def finto():
            if collegato:
                raise collegato
            yield self.github
        with mock.patch.object(giri_da_oracle, "pronto", return_value=pronto), \
                mock.patch.object(giri_da_soli.aiutante_richieste, "collegato", finto), \
                mock.patch.object(giri_da_soli.Giro, "__init__", self._giro(giri_da_soli.Giro.__init__)), \
                contextlib.redirect_stdout(io.StringIO()) as uscita, contextlib.redirect_stderr(io.StringIO()):
            return giri_da_soli.main(list(argv), self.registri), uscita.getvalue()

    def _giro(self, vero):
        return lambda giro, esegui, registro, adesso: vero(giro, esegui, registro, adesso, self.per_ramo, self.allarme)

    def test_un_giro_dal_comando(self):
        self.assertEqual(self.lancia()[0], 0)
        self.assertIn("Copie contate", self.lancia()[1])  # O32
        self.copie.side_effect = OSError("git non risponde")  # il giro già fatto si legge lo stesso
        codice, detto = self.lancia()
        self.assertEqual((codice, "git non risponde" in detto), (1, True))
        self.copie.side_effect, self.copie.return_value = None, []
        self.assertIn("Niente da fare", self.lancia()[1])
        self.github.richiesta()
        self.copie.reset_mock()
        codice, detto = self.lancia("--solo", "1")
        self.copie.assert_not_called()
        self.assertEqual(codice, 0)
        self.assertIn("giro lanciato", detto)

    def test_guai_e_parole_sbagliate(self):
        self.assertEqual(self.lancia("--solo", "x")[0], 2)
        self.assertEqual(self.lancia("altro")[0], 2)
        self.assertIn("solo dalla macchina Oracle", self.lancia(pronto=False)[1])
        codice, detto = self.lancia(collegato=giri_da_oracle.NonPronto("manca la chiave"))
        self.assertEqual((codice, "manca la chiave" in detto), (1, True))
        self.github.richiesta()
        self.allarme = lambda: "acceso"
        self.assertEqual(self.lancia()[0], 1)

    def test_due_insieme_no(self):
        with open(self.registri / "ai-software-house-giri.blocco", "w", encoding="utf-8") as blocco:
            fcntl.flock(blocco, fcntl.LOCK_EX)
            codice, detto = self.lancia()
        self.assertEqual((codice, "già in corso" in detto), (0, True))

    def test_nelle_prove_non_parte_mai_un_giro_vero(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(giri_da_soli.main([], self.registri), 1)


class DalTerminale(unittest.TestCase):
    def test_senza_le_parole_giuste_esce_2(self):
        with mock.patch.object(sys, "argv", ["giri_da_soli", "boh"]), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as uscita, warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            runpy.run_module("tools.giri_da_soli", run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)
