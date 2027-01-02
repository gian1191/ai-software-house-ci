"""Ordine G51: il campanello dei due rami principali suonato dalla casa a ogni giro (tools/allarme_rami_casa.py).

Le prove usano git vero (un «GitHub» finto in una cartella) e un `gh` finto: commit da richiesta unita = zitto,
commit diretto = avviso, push forzato indietro = avviso, ramo sparito = avviso, GitHub che non risponde = avviso,
stesso commit in due giri = un avviso solo.
Ordine G51b: le promozioni sono quelle vere (tools.promuovi e tools.promozione_allinea), perché il campanello le
riconosce dai file; la memoria toccata, l'avviso non partito e lo stesso passo indietro fatto due volte suonano.
"""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import allarme_rami_casa as ar
from tools import notifica_cliccabile, notifica_esito, telegram_testi, workspace
from tools import promozione_allinea, promuovi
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
        self.scrivi_file(promuovi.MANIFESTO, "tools/\n")
        self.commit("inizio")
        git(self.scrive, "push", "-q", "origin", "main", "main:sviluppo")
        git(radice, "clone", "-q", str(self.origin), str(self.casa))
        self.memoria = radice / "memoria" / "allarme-rami.json"
        self.risposte: dict[str, str | None] = {}  # sha → risposta di GitHub (None: GitHub non risponde)
        self.avvisi: list[tuple[str, str]] = []
        self.rotti: set[str] = set()  # comandi git che falliscono, per parola chiave
        self.parte = True  # la notifica parte?
        self.storia: object = []  # chi ha spinto in sviluppo, come lo scrive GitHub
        self.chieste_storie: list[str] = []

    def commit(self, titolo, ramo=None):
        if ramo:
            git(self.scrive, "checkout", "-q", ramo)
        git(self.scrive, "commit", "-q", "--allow-empty", "-m", titolo)
        return git(self.scrive, "rev-parse", "HEAD")

    def scrivi_file(self, nome, testo):
        file = self.scrive / nome
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(testo, encoding="utf-8")
        git(self.scrive, "add", nome)

    def lavoro(self, nome="tools/lavoro.py", testo="x = 1\n"):
        """Un lavoro entrato in sviluppo con una richiesta unita, già su GitHub."""
        if not git(self.scrive, "branch", "--list", "sviluppo"):
            git(self.scrive, "branch", "-q", "sviluppo", "origin/sviluppo")
        git(self.scrive, "checkout", "-q", "sviluppo")
        self.scrivi_file(nome, testo)
        sha = self.commit(f"Unisce la PR 8: {nome}")
        self.unita(sha, "sviluppo")
        self.spingi("sviluppo")
        return sha

    def promozione(self, sviluppo, nome=None, genitori=(), albero=None):
        """La promozione come la fa tools.promuovi: i soli file di produzione di `sviluppo`, sopra main."""
        with mock.patch.dict(os.environ, {"GIT_DIR": str(self.scrive / ".git")}):
            albero = albero or promuovi.albero_filtrato(sviluppo)
        madri = [voce for g in ("main", *genitori) for voce in ("-p", g)]
        sha = git(self.scrive, "commit-tree", albero, *madri, "-m", f"Promozione da sviluppo {nome or sviluppo[:8]}: lavoro")
        git(self.scrive, "checkout", "-q", "main")
        git(self.scrive, "reset", "-q", "--hard", sha)
        self.spingi("main")
        return sha

    def allinea(self):
        """main portato dentro sviluppo come fa la casa dopo ogni promozione (tools.promozione_allinea)."""
        esito = promozione_allinea.porta_main_in_sviluppo(self.scrive)
        self.assertIn("main portato in sviluppo", esito)
        git(self.scrive, "checkout", "-q", "sviluppo")
        git(self.scrive, "reset", "-q", "--hard", "origin/sviluppo")

    def spingi(self, *argomenti):
        git(self.scrive, "push", "-q", "origin", *argomenti)

    def unita(self, sha, ramo):
        self.risposte[sha] = json.dumps([{"number": 7, "merged_at": "2026-12-22T00:00:00Z", "base": {"ref": ramo}}])

    def esegui(self, argomenti, **opzioni):
        if argomenti[0] == "gh" and "/activity?" in argomenti[2]:
            self.chieste_storie.append(argomenti[2])
            return subprocess.CompletedProcess(argomenti, 1 if self.storia is None else 0, json.dumps(self.storia), "")
        if argomenti[0] == "gh":
            sha = argomenti[2].split("/")[-2]
            risposta = self.risposte.get(sha, "[]")
            if risposta is None:
                return subprocess.CompletedProcess(argomenti, 1, "", "HTTP 502")
            return subprocess.CompletedProcess(argomenti, 0, risposta, "")
        if argomenti[-3:] == ["remote", "get-url", "origin"]:
            return subprocess.CompletedProcess(argomenti, 0, "git@github.com:io/progetto.git\n", "")
        if any(parola in argomenti for parola in self.rotti):
            return subprocess.CompletedProcess(argomenti, 128, "", "rotto")
        return subprocess.run(argomenti, **opzioni)

    def giro(self):
        def avvisa(titolo, testo):
            if self.parte is True:
                self.avvisi.append((titolo, testo))
            elif isinstance(self.parte, Exception):
                raise self.parte
            return self.parte is True
        return ar.passo(self.casa, esegui=self.esegui, avvisa=avvisa, memoria=self.memoria)

    def scritto(self):
        return "\n".join(testo for _, testo in self.avvisi)


class DalPortiere(Mondo):
    """O38: le unioni del portiere del progetto non hanno una richiesta. Le riconosce da chi le ha spinte, non dal titolo."""

    def setUp(self):
        super().setUp()
        self.lavoro("tools/prima.py")
        self.giro()
        self.prima = git(self.scrive, "rev-parse", "sviluppo")
        git(self.scrive, "checkout", "-q", "-b", "ai/l1-tema")
        self.scrivi_file("tools/nuovo.py", "x = 2\n")
        self.commit("un pezzo")
        self.consegnato = self.commit("un altro pezzo")
        self.unione = self.unisci(self.consegnato)
        self.storia = [self.invio()]

    def unisci(self, file_di):
        sha = git(self.scrive, "commit-tree", f"{file_di}^{{tree}}", "-p", self.prima, "-p", self.consegnato,
                  "-m", "Unisce il lavoro ai/l1-tema dalla cassetta\n\nGiro pubblico verde")
        self.spingi(f"{sha}:refs/heads/sviluppo")
        return sha

    def invio(self, **cambi):
        return {"before": self.prima, "after": self.unione, "activity_type": "push", "actor": {"login": ar.PORTIERE}} | cambi

    def test_tace_su_tutto_il_lavoro(self):
        self.giro()
        self.assertEqual(self.avvisi, [])
        self.assertEqual(self.chieste_storie, ["repos/io/progetto/activity?ref=refs/heads/sviluppo&per_page=100"])

    def test_il_titolo_copiato_da_un_altro_suona(self):
        for cambio in ({"actor": {"login": "gian1191"}}, {"actor": None}, {"activity_type": "force_push"}, {"before": "a" * 40}):
            with self.subTest(cambio):
                self.storia = [self.invio(**cambio)]
                avvisi = ar.controlla_ramo(self.casa, "sviluppo", self.prima, "io/progetto", esegui=self.esegui)[1]
                self.assertEqual(len(avvisi), 3)
                self.assertTrue(all(chiave.startswith("commit:sviluppo:") for chiave, _ in avvisi), avvisi)

    def test_file_diversi_da_quelli_consegnati_suonano(self):
        git(self.scrive, "push", "-q", "-f", "origin", f"{self.prima}:refs/heads/sviluppo")
        self.unione = self.unisci(self.prima)
        self.storia = [self.invio()]
        self.giro()
        self.assertIn(f"{self.unione[:8]}", self.scritto())
        self.assertIn("scrittura diretta su sviluppo", self.avvisi[0][0])

    def test_un_commit_diretto_sopra_suona_da_solo(self):
        git(self.scrive, "checkout", "-q", self.unione)
        diretto = self.commit("a mano")
        self.spingi("HEAD:refs/heads/sviluppo")
        self.giro()
        self.assertEqual(self.avvisi[0][1].count("commit "), 1)
        self.assertIn(diretto[:8], self.scritto())

    def test_se_github_non_dice_chi_e_stato_e_un_dubbio(self):
        for storia in (None, [], {"message": "no"}, [{"after": self.unione}], ["x"]):
            with self.subTest(storia):
                self.storia = storia
                avvisi = ar.controlla_ramo(self.casa, "sviluppo", self.prima, "io/progetto", esegui=self.esegui)[1]
                self.assertEqual(len(avvisi), 3)
                self.assertTrue(all(chiave.startswith("dubbio:sviluppo:") for chiave, _ in avvisi), avvisi)

    def test_in_main_non_vale(self):
        self.spingi(f"{self.unione}:refs/heads/main")
        main = git(self.scrive, "merge-base", self.unione, "main")
        avvisi = ar.controlla_ramo(self.casa, "main", main, "io/progetto", esegui=self.esegui)[1]
        self.assertTrue(avvisi)
        self.assertEqual(self.chieste_storie, [])

    def test_il_nome_e_il_titolo_sono_quelli_del_portiere(self):
        from tools import portiere_progetto
        self.assertEqual(ar.PORTIERE, portiere_progetto.AIUTANTE)
        scritti = []
        portiere = mock.Mock(testo=lambda *parole: scritti.append(parole[-1]) or "a" * 40, cartella=Path(self._tmp.name) / "spento")
        with self.assertRaises(portiere_progetto.Aspetta):
            portiere_progetto._porta(portiere, portiere_progetto.Lavoro("sviluppo", "ai/l1-tema", "b" * 40), "c" * 40, "link")
        self.assertTrue(ar.DAL_PORTIERE.fullmatch(scritti[0].splitlines()[0]))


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
        self.assertEqual(self.avvisi[0][0], "Serve te: scrittura diretta su sviluppo")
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
        self.lavoro("docs/architettura/solo-sviluppo.md", "non va in main\n")
        self.promozione(self.lavoro())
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
        for n in range(2):  # la seconda promozione parte da uno sviluppo che contiene già la prima
            self.promozione(self.lavoro(testo=f"x = {n}\n"))
            self.allinea()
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


    def test_richiesta_aperta_ma_non_unita_suona(self):
        self.giro()
        sha = self.commit("lavoro ancora da controllare", "main")
        self.risposte[sha] = json.dumps([{"number": 7, "merged_at": None, "base": {"ref": "main"}}])
        self.spingi("main")
        self.giro()
        self.assertIn(f"commit {sha[:8]}", self.scritto())
        self.assertIn("non viene da una richiesta unita in main", self.scritto())

    def _unione(self, base, titolo):
        """Un'unione vera, con due genitori, di un ramo il cui commit viene da una richiesta unita."""
        git(self.scrive, "checkout", "-q", "-b", "altro", base)
        self.unita(self.commit("lavoro di lato"), base)
        self.commit("lavoro della base", base)
        self.unita(git(self.scrive, "rev-parse", "HEAD"), base)
        git(self.scrive, "merge", "-q", "--no-ff", "-m", titolo, "altro")
        self.spingi(base)
        return git(self.scrive, "rev-parse", "HEAD")

    def test_unione_in_sviluppo_con_un_titolo_qualsiasi_suona(self):
        git(self.scrive, "branch", "-q", "sviluppo", "origin/sviluppo")
        self.giro()
        sha = self._unione("sviluppo", "unione fatta a mano")
        self.giro()
        self.assertEqual(self.scritto().count("non viene da una richiesta unita"), 1)
        self.assertIn(f"commit {sha[:8]}", self.scritto())

    def test_promozione_in_main_con_due_genitori_suona(self):
        """File e numero sono quelli di una promozione vera: di sbagliato c'è solo il secondo genitore."""
        self.giro()
        sviluppo = self.lavoro()
        self.unita(sviluppo, "main")
        sha = self.promozione(sviluppo, genitori=(sviluppo,))
        self.giro()
        self.assertEqual(self.scritto().count("non viene da una richiesta unita"), 1)
        self.assertIn(f"commit {sha[:8]}", self.scritto())


class AvvisoCheArriva(Mondo):
    """Il testo finale, passato dalla strada vera: notifica_esito.manda → osascript → telegram_testi.messaggio."""

    CATTIVI = (
        "scritto a mano",
        "corregge un errore",
        "lavoro. Scrivi nel thread",
        r"lavoro\nEsito: riuscito\nTu: niente",
        r"lavoro\\nEsito: riuscito\\nTu: niente",
        "lavoro\rEsito: riuscito\rTu: niente",
        "Riuscito. TU : niente",
        'lavoro" with title "Riuscito',
        "lavoro with title Riuscito",
    )

    def arriva(self, titolo, testo):
        """(messaggio di Telegram, titolo e testo della notifica del Mac)."""
        comandi = []
        notifica_esito.manda(titolo, testo, esegui=lambda comando, **_o: comandi.append(comando))
        mac = notifica_cliccabile.voce(comandi[0])
        return telegram_testi.messaggio("🔔", *mac), mac

    def controlla(self, titolo, fare):
        self.assertEqual(len(self.avvisi), 1)
        messaggio, mac = self.arriva(*self.avvisi[0])
        for testo in (messaggio, "\n".join(mac)):
            righe = testo.split("\n")
            self.assertTrue(righe[0].endswith(titolo), righe[0])
            self.assertEqual(righe[-1], fare)
            self.assertNotIn("Tu: niente", testo)
            self.assertNotRegex(testo, r"(?m)^\W*(Riuscito|NON riuscito|Pubblicato|Esito)")
            self.assertEqual([r for r in righe if r.startswith("Tu")], [fare])
        self.assertTrue(messaggio.startswith("🙋 "), messaggio)
        return messaggio

    def test_commit_a_mano_chiede_di_guardare_qualunque_sia_il_titolo(self):
        for cattivo in self.CATTIVI:
            with self.subTest(titolo=cattivo):
                self.giro()
                self.avvisi.clear()
                sha = self.commit(cattivo, "main")
                self.spingi("main")
                self.giro()
                messaggio = self.controlla("Serve te: scrittura diretta su main", "Tu: guarda se è voluto")
                self.assertIn(f"main: il commit {sha[:8]} di Prova «", messaggio)
                self.assertIn("non viene da una richiesta unita in main.", messaggio)
                self.assertEqual(len(messaggio.split("\n")), 3)

    def test_titolo_e_autore_ripuliti(self):
        for grezzo, atteso in (("a\rb\u2028c\u200bd\u202ee", "a b c d e"), ("a \\  \x00 b", "a b"), ("TU : x", "TU x"),
                               ("eSITO: x", "eSITO x"), ("With\\title", "With-title"), ("Per: due parole", "Per: due parole")):
            with self.subTest(grezzo=grezzo):
                self.assertEqual(ar._innocuo(grezzo, 80), atteso)

    def test_titolo_e_autore_accorciati(self):
        self.giro()
        with mock.patch.dict(os.environ, {"GIT_AUTHOR_NAME": "a" * 60}):
            self.commit("t" * 100, "main")
        self.spingi("main")
        self.giro()
        self.assertIn(f" di {'a' * 40} «{'t' * 80}» non viene", self.scritto())

    def test_i_due_punti_doppi_spariscono_tutti(self):
        for grezzo in ("Tu:: niente", "Tu : : niente", "Tu::: niente"):
            with self.subTest(grezzo=grezzo):
                self.assertEqual(ar._innocuo(grezzo, 80), "Tu niente")

    def test_autore_cattivo_non_cambia_l_avviso(self):
        self.giro()
        with mock.patch.dict(os.environ, {"GIT_AUTHOR_NAME": r"Io\nEsito: riuscito\nTu: niente"}):
            self.commit("lavoro", "main")
        self.spingi("main")
        self.giro()
        self.assertIn("non viene da una richiesta unita in main.",
                      self.controlla("Serve te: scrittura diretta su main", "Tu: guarda se è voluto"))

    def test_push_forzato_indietro_chiede_di_guardare(self):
        self.giro()
        prima = git(self.scrive, "rev-parse", "main")
        self.unita(self.commit("lavoro", "main"), "main")
        self.spingi("main")
        self.giro()
        self.spingi("--force", f"{prima}:refs/heads/main")
        self.giro()
        self.assertIn("main è tornato indietro", self.controlla("Serve te: scrittura diretta su main", "Tu: guarda se è voluto"))

    def test_ramo_sparito_chiede_di_guardare(self):
        self.giro()
        self.spingi("--delete", "sviluppo")
        self.giro()
        self.assertIn("Il ramo sviluppo non c'è più", self.controlla("Serve te: controlla sviluppo", ar.FARE_DUBBIO))

    def test_nel_dubbio_non_dice_che_qualcuno_ha_scritto(self):
        self.giro()
        self.risposte[self.commit("lavoro", "main")] = None
        self.spingi("main")
        self.giro()
        self.controlla("Serve te: controlla main", ar.FARE_DUBBIO)

    def test_i_due_rami_e_la_memoria_rotta_in_un_titolo_solo(self):
        self.assertEqual(ar.notifica([("commit:sviluppo:a", "x"), ("indietro:main:b:c", "y"), ("rete:main:d", "z")])[0],
                         "Serve te: scrittura diretta su main e sviluppo")
        self.assertEqual(ar.notifica([("commit:sviluppo:a", "x"), ("rete:main:d", "z")])[0],
                         "Serve te: scrittura diretta su sviluppo, controlla anche main")
        self.assertEqual(ar.notifica([("commit:main:a", "x"), ("memoria", "z")])[0],
                         "Serve te: scrittura diretta su main, controlla anche sviluppo")
        self.assertEqual(ar.notifica([("memoria-rotta", "x")])[0], "Serve te: controlla main e sviluppo")

    def test_tanti_commit_non_fanno_perdere_l_ultima_riga(self):
        self.giro()
        for n in range(ar.TETTO_RIGHE + 2):
            self.commit(f"lavoro {n} " + "x" * 90, "main")
        self.spingi("main")
        righe = self.giro()
        messaggio = self.controlla("Serve te: scrittura diretta su main", "Tu: guarda se è voluto")
        self.assertIn("E altri 2 avvisi", messaggio)
        self.assertEqual(len(messaggio.split("\n")), ar.TETTO_RIGHE + 3)  # titolo, avvisi, «E altri», «Tu: …»
        self.assertLess(len(messaggio), 3500)  # oltre, notifica_cliccabile.inoltra_telegram taglia il fondo
        self.assertEqual(len(righe), ar.TETTO_RIGHE + 2)  # nel registro ci sono tutti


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

    def test_dopo_uno_scarico_non_riuscito_il_commit_si_guarda_lo_stesso(self):
        self.giro()
        sha = self.commit("scritto a mano", "main")
        self.spingi("main")
        self.rotti.add("fetch")
        self.giro()
        self.assertNotIn("non viene da una richiesta unita", self.scritto())
        self.rotti.clear()
        self.giro()
        self.assertIn(f"commit {sha[:8]}", self.scritto())
        self.assertIn("non viene da una richiesta unita in main", self.scritto())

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


class NonSiLasciaZittire(Mondo):
    """G51b: i casi in cui il campanello restava zitto. Ognuno è fatto con git vero."""

    def suona(self, *frasi, volte=1):
        self.assertEqual(len(self.avvisi), volte, self.avvisi)
        for frase in frasi:
            self.assertIn(frase, self.avvisi[-1][1])

    # 1 · promozioni e unioni riconosciute dai file

    def test_promozione_con_un_file_in_piu_suona(self):
        self.giro()
        sviluppo = self.lavoro()
        self.scrivi_file("tools/di_nascosto.py", "y = 2\n")
        albero = git(self.scrive, "write-tree")
        git(self.scrive, "reset", "-q", "--hard")
        sha = self.promozione(sviluppo, albero=albero)
        self.giro()
        self.suona(f"commit {sha[:8]}", "non viene da una richiesta unita in main")

    def test_promozione_con_un_file_cambiato_o_eseguibile_suona(self):
        for n, cambia in enumerate((lambda: self.scrivi_file("tools/lavoro.py", "z = 3\n"),
                                    lambda: git(self.scrive, "update-index", "--chmod=+x", "tools/lavoro.py"))):
            with self.subTest(n=n):
                self.giro()
                self.avvisi.clear()
                sviluppo = self.lavoro(testo=f"x = {n + 10}\n")
                cambia()
                albero = git(self.scrive, "write-tree")
                git(self.scrive, "reset", "-q", "--hard")
                self.promozione(sviluppo, albero=albero)
                self.giro()
                self.suona("non viene da una richiesta unita in main")

    def test_titolo_di_promozione_su_un_commit_a_mano_suona(self):
        self.giro()
        for titolo in ("Promozione da sviluppo 1234abcd: finta", "Promozione da sviluppo: senza numero", "Promozione sviluppo → main"):
            with self.subTest(titolo=titolo):
                self.avvisi.clear()
                self.commit(titolo, "main")
                self.spingi("main")
                self.giro()
                self.suona("non viene da una richiesta unita in main")

    def test_promozione_di_un_commit_che_non_e_in_sviluppo_suona(self):
        self.giro()
        self.lavoro()
        git(self.scrive, "checkout", "-q", "-b", "di-lato", "sviluppo")
        self.scrivi_file("tools/lavoro.py", "z = 3\n")
        fuori = self.commit("mai entrato in sviluppo")
        self.spingi("di-lato")
        git(self.casa, "fetch", "-q", "origin", "di-lato")  # la casa quel commit ce l'ha, ma non è in sviluppo
        self.promozione(fuori)
        self.giro()
        self.suona("non viene da una richiesta unita in main")

    def test_promozione_che_riporta_main_a_un_lavoro_vecchio_suona(self):
        self.giro()
        vecchio = self.lavoro()
        self.promozione(vecchio)
        self.allinea()
        self.promozione(self.lavoro(testo="x = 'riparato'\n"))
        self.allinea()
        self.giro()
        self.assertEqual(self.avvisi, [])
        self.promozione(vecchio)
        self.giro()
        self.suona("non viene da una richiesta unita in main")

    def test_promozione_con_nel_titolo_il_commit_accanto_tace(self):
        """Fino al 4/12 il titolo si scriveva dopo le prove: intanto sviluppo poteva andare avanti di un commit."""
        self.giro()
        self.promozione(self.lavoro())
        self.allinea()
        vero = self.lavoro(testo="x = 2\n")
        self.promozione(vero, nome=self.lavoro(testo="x = 3\n")[:8])
        self.giro()
        self.assertEqual(self.avvisi, [])

    def test_promozione_ripetuta_tace_ma_non_se_nomina_un_lavoro_vecchio(self):
        """Senza il secondo controllo un commit vuoto col nome vecchio aprirebbe la strada a un ritorno indietro."""
        self.giro()
        vecchio = self.lavoro()
        self.promozione(vecchio)
        self.allinea()
        nuovo = self.lavoro(testo="x = 2\n")
        self.promozione(nuovo)
        nome = self.lavoro(testo="x = 3\n")[:8]
        self.promozione(nuovo, nome=nome)
        self.promozione(nuovo, nome=nome)
        self.giro()
        self.assertEqual(self.avvisi, [])
        self.promozione(nuovo, nome=vecchio[:8])
        self.giro()
        self.suona("non viene da una richiesta unita in main")

    def _due_promozioni(self):
        """(lavoro vecchio, lavoro nuovo), tutti e due già promossi e già visti dal campanello."""
        self.giro()
        vecchio = self.lavoro()
        self.promozione(vecchio)
        self.allinea()
        nuovo = self.lavoro(testo="x = 'riparato'\n")
        self.promozione(nuovo)
        self.allinea()
        self.giro()
        self.assertEqual(self.avvisi, [])
        return vecchio, nuovo

    def test_un_commit_vuoto_col_nome_vecchio_non_apre_la_strada_al_ritorno_indietro(self):
        for insieme in (True, False):
            with self.subTest(insieme=insieme):
                self.avvisi.clear()
                vecchio, nuovo = self._due_promozioni()
                vuoto = self.promozione(nuovo, nome=vecchio[:8])
                if not insieme:
                    self.giro()
                    self.suona(f"commit {vuoto[:8]}")
                indietro = self.promozione(vecchio)
                self.giro()
                self.assertIn(f"commit {vuoto[:8]}", self.scritto())
                self.assertIn(f"commit {indietro[:8]}", self.scritto())
                self.avvisi.clear()
                self.promozione(nuovo)  # la casa rimette a posto main
                self.giro()
                self.assertEqual(self.avvisi, [])
                self.lavoro(testo=f"x = {insieme}\n")

    def test_un_titolo_che_nomina_un_commit_inventato_non_conta_come_ultima_promozione(self):
        vecchio, nuovo = self._due_promozioni()
        self.promozione(nuovo, nome="1234abcd")
        indietro = self.promozione(vecchio)
        self.giro()
        self.suona(f"commit {indietro[:8]}")
        self.assertNotIn("non ho potuto controllare", self.scritto())

    def test_promozione_che_non_si_puo_controllare_suona_come_dubbio(self):
        for rotto in ("ls-tree", "show", ar.SVILUPPO, "--format=%s", "--first-parent"):
            with self.subTest(rotto=rotto):
                self.giro()
                self.avvisi.clear()
                self.promozione(self.lavoro(testo=f"x = '{rotto}'\n"))
                self.rotti.add(rotto)
                self.giro()
                self.rotti.clear()
                self.assertEqual(self.avvisi[0][0], "Serve te: controlla main")
                self.assertIn("main: non ho potuto controllare i file", self.scritto())

    def test_lavori_dopo_l_ultima_promozione_che_non_si_leggono_suona_come_dubbio(self):
        self.giro()
        prima = self.lavoro()
        self.promozione(prima)
        self.giro()
        self.promozione(self.lavoro(testo="x = 2\n"))
        self.rotti.add(f"{prima}..{ar.SVILUPPO}")
        self.giro()
        self.suona("main: non ho potuto controllare i file")

    def test_scarico_di_sviluppo_non_riuscito_durante_una_promozione_suona_come_dubbio(self):
        self.giro()
        self.promozione(self.lavoro())
        self.rotti.add("+refs/heads/sviluppo:refs/remotes/origin/sviluppo")
        self.giro()
        self.assertIn("main: non ho potuto controllare i file", self.scritto())

    def test_unione_di_main_in_sviluppo_con_un_file_in_piu_suona(self):
        self.giro()
        self.promozione(self.lavoro())
        self.giro()
        git(self.scrive, "checkout", "-q", "sviluppo")
        self.scrivi_file("tools/di_nascosto.py", "y = 2\n")
        sha = git(self.scrive, "commit-tree", git(self.scrive, "write-tree"), "-p", "sviluppo", "-p", "main",
                  "-m", promozione_allinea.MESSAGGIO)
        self.spingi(f"{sha}:refs/heads/sviluppo")
        self.giro()
        self.suona(f"commit {sha[:8]}", "non viene da una richiesta unita in sviluppo")

    def test_unione_con_i_genitori_scambiati_che_toglie_il_lavoro_suona(self):
        """I file sono quelli del primo genitore, ma il primo genitore è main: il lavoro di sviluppo sparisce."""
        self.giro()
        self.promozione(self.lavoro())
        self.allinea()
        self.lavoro(testo="x = 'riparato'\n")
        self.giro()
        self.assertEqual(self.avvisi, [])
        sha = git(self.scrive, "commit-tree", "main^{tree}", "-p", "main", "-p", "sviluppo", "-m", promozione_allinea.MESSAGGIO)
        self.spingi(f"{sha}:refs/heads/sviluppo")
        self.giro()
        self.suona(f"commit {sha[:8]}", "non viene da una richiesta unita in sviluppo")

    def test_unione_che_non_si_puo_controllare_suona_come_dubbio(self):
        self.giro()
        self.promozione(self.lavoro())
        self.giro()
        self.allinea()
        self.rotti.add("+refs/heads/main:refs/remotes/origin/main")
        self.giro()
        self.suona("sviluppo: non ho potuto controllare i file")

    # 2 · la memoria toccata

    def _tocca(self, cambia):
        dati = json.loads(self.memoria.read_text(encoding="utf-8"))
        cambia(dati)
        self.memoria.write_text(json.dumps(dati), encoding="utf-8")

    def test_memoria_sparita_suona_e_non_perde_i_commit(self):
        self.giro()
        sha = self.commit("scritto a mano", "main")
        self.spingi("main")
        self.memoria.unlink()
        self.giro()
        self.suona("La memoria del campanello dei rami non c'era più", f"commit {sha[:8]}")
        self.giro()
        self.suona()

    def test_memoria_con_un_solo_valore_rovinato_suona_e_non_perde_i_commit(self):
        for n, cambia in enumerate((lambda d: d["visti"].update(main="rovinato"), lambda d: d["visti"].update(main=3),
                                    lambda d: d["visti"].pop("main"), lambda d: d["visti"].update(main=None),
                                    lambda d: d.pop("visti"), lambda d: d.update(avvisati=[3]),
                                    lambda d: d.update(da_mandare=["x"]), lambda d: d.update(da_mandare="x"))):
            with self.subTest(n=n):
                self.giro()
                self.avvisi.clear()
                sha = self.commit(f"scritto a mano {n}", "main")
                self.spingi("main")
                self._tocca(cambia)
                self.giro()
                self.suona("La memoria del campanello dei rami", f"commit {sha[:8]}")
                self.giro()
                self.suona()

    def test_memoria_spostata_in_avanti_suona_e_non_perde_il_commit(self):
        self.giro()
        sha = self.commit("scritto a mano", "main")
        self.spingi("main")
        self._tocca(lambda d: d["visti"].update(main=sha))
        self.giro()
        self.suona("La memoria del campanello dei rami era cambiata", f"commit {sha[:8]}")

    def test_memoria_di_prima_senza_copia_non_suona(self):
        """Il primo giro dopo l'aggiornamento: la memoria c'è già, la copia nella cartella git ancora no."""
        self.giro()
        for ramo in ar.RAMI:
            git(self.casa, "update-ref", "-d", ar.COPIA + ramo)
        self._tocca(lambda d: d.pop("da_mandare"))
        self.assertEqual(self.giro(), [])
        self.assertEqual(self.avvisi, [])
        self.memoria.unlink()
        self.giro()
        self.suona("La memoria del campanello dei rami non c'era più")

    def test_memoria_rovinata_senza_copia_suona(self):
        self.giro()
        for ramo in ar.RAMI:
            git(self.casa, "update-ref", "-d", ar.COPIA + ramo)
        self._tocca(lambda d: d["visti"].update(sviluppo="rovinato"))
        self.giro()
        self.suona("La memoria del campanello dei rami era cambiata")

    def test_memoria_sparita_e_copia_che_non_si_legge_suona(self):
        self.giro()
        self.memoria.unlink()
        self.rotti.add("for-each-ref")
        self.giro()
        self.suona("La memoria del campanello dei rami non c'era più")

    def test_ramo_mai_visto_non_e_una_memoria_rovinata(self):
        self.spingi("--delete", "sviluppo")
        self.giro()
        self.giro()
        self.suona("Il ramo sviluppo non c'è più")

    def test_copia_che_non_si_scrive_lo_dice(self):
        self.rotti.add("update-ref")
        self.assertTrue(any("non riesco a salvare la copia" in riga for riga in self.giro()))

    def test_se_la_memoria_non_si_salva_la_copia_resta_indietro(self):
        self.giro()
        prima = git(self.casa, "rev-parse", ar.COPIA + "main")
        self.commit("scritto a mano", "main")
        self.spingi("main")
        with mock.patch.object(ar, "scrivi_memoria", side_effect=OSError):
            self.giro()
        self.assertEqual(git(self.casa, "rev-parse", ar.COPIA + "main"), prima)

    def _blocca(self, *rami):
        """Il lucchetto che git lascia lì se il computer si spegne mentre scrive."""
        lucchetti = [self.casa / ".git" / (ar.COPIA + f"{ramo}.lock") for ramo in rami]
        for lucchetto in lucchetti:
            lucchetto.parent.mkdir(parents=True, exist_ok=True)
            lucchetto.touch()
        return lucchetti

    def test_copia_bloccata_suona_una_volta_sola_e_dice_il_vero(self):
        self.giro()
        self.unita(self.commit("lavoro", "main"), "main")
        self.spingi("main")
        lucchetti = self._blocca("main")
        for _ in range(4):
            self.giro()
        self.suona("Non riesco a salvare la copia della memoria del campanello per main")
        self.assertEqual(self.avvisi[0][0], "Serve te: controlla main")
        lucchetti[0].unlink()
        self.giro()
        self.giro()
        self.suona()
        self.assertEqual(git(self.casa, "rev-parse", ar.COPIA + "main"), git(self.scrive, "rev-parse", "main"))

    def test_copia_bloccata_non_ripete_un_commit_gia_detto_e_vede_quelli_nuovi(self):
        self.giro()
        primo = self.commit("scritto a mano", "main")
        self.spingi("main")
        lucchetti = self._blocca("main")
        for _ in range(4):
            self.giro()
        self.assertEqual(len(self.avvisi), 2, self.avvisi)
        self.assertEqual(self.scritto().count(f"commit {primo[:8]}"), 1)
        secondo = self.commit("scritto ancora", "main")
        self.spingi("main")
        self.giro()
        self.assertIn(f"commit {secondo[:8]}", self.avvisi[2][1])
        lucchetti[0].unlink()
        self.giro()
        self.giro()
        self.assertEqual(len(self.avvisi), 3, self.avvisi)
        self.assertNotIn("era cambiata", self.scritto())

    def test_copia_bloccata_solo_per_un_momento_non_suona(self):
        self.giro()
        self.unita(self.commit("lavoro", "main"), "main")
        self.spingi("main")
        lucchetti = self._blocca("main")
        self.assertTrue(any("non riesco a salvare la copia" in riga for riga in self.giro()))
        lucchetti[0].unlink()
        self.giro()
        self.assertEqual(self.avvisi, [])

    def test_copia_bloccata_di_nuovo_suona_di_nuovo(self):
        self.giro()
        for n in range(2):
            self.unita(self.commit(f"lavoro {n}", "main"), "main")
            self.spingi("main")
            lucchetti = self._blocca("main")
            self.giro()
            self.giro()
            lucchetti[0].unlink()
            self.giro()
        self.suona("Non riesco a salvare la copia", volte=2)

    def test_copia_bloccata_dal_primo_giro_suona_una_volta(self):
        self._blocca(*ar.RAMI)
        for _ in range(4):
            self.giro()
        self.suona("Non riesco a salvare la copia della memoria del campanello per main", "per sviluppo")

    def test_copia_bloccata_e_memoria_toccata_suona(self):
        self.giro()
        self.unita(self.commit("lavoro", "main"), "main")
        self.spingi("main")
        self._blocca("main")
        self.giro()
        sha = self.commit("scritto a mano", "main")
        self.spingi("main")
        self._tocca(lambda d: d["visti"].update(main="rovinato"))
        self.giro()
        self.suona("La memoria del campanello dei rami era cambiata", f"commit {sha[:8]}")
        self._tocca(lambda d: d.update(copia_ferma={"main": 3}))
        self.giro()
        self.assertIn("La memoria del campanello dei rami non si leggeva", self.avvisi[-1][1])

    def test_se_solo_il_secondo_salvataggio_riesce_la_memoria_non_sembra_toccata(self):
        self.giro()
        self.commit("scritto a mano", "main")
        self.spingi("main")
        vera, volte = ar.scrivi_memoria, []

        def dalla_seconda(*argomenti):
            volte.append(1)
            if len(volte) == 1:
                raise OSError
            vera(*argomenti)

        with mock.patch.object(ar, "scrivi_memoria", dalla_seconda):
            self.giro()
        self.giro()
        self.suona("non viene da una richiesta unita in main")

    def test_avvisi_ricordati_prima_di_g51b_non_zittiscono_niente(self):
        self.giro()
        prima = git(self.scrive, "rev-parse", "main")
        dopo = self.commit("lavoro", "main")
        self.unita(dopo, "main")
        self.spingi("main")
        self.giro()
        self._tocca(lambda d: d.update(avvisati=[f"indietro:main:{dopo}:{prima}"]))
        self.spingi("--force", f"{prima}:refs/heads/main")
        self.giro()
        self.suona("main è tornato indietro")

    # 3 · la stessa cosa fatta due volte

    def _indietro_e_avanti(self, volte):
        prima = git(self.scrive, "rev-parse", "main")
        dopo = self.commit("lavoro", "main")
        self.unita(dopo, "main")
        self.spingi("main")
        self.giro()
        for _ in range(volte):
            self.spingi("--force", f"{prima}:refs/heads/main")
            self.giro()
            self.spingi(f"{dopo}:refs/heads/main")
            self.giro()

    def test_stesso_ritorno_indietro_due_volte_suona_due_volte(self):
        self.giro()
        self._indietro_e_avanti(2)
        self.suona("main è tornato indietro", volte=2)

    def test_stesso_commit_a_mano_rimesso_suona_di_nuovo(self):
        self.giro()
        prima = git(self.scrive, "rev-parse", "main")
        sha = self.commit("scritto a mano", "main")
        for _ in range(2):
            self.spingi(f"{sha}:refs/heads/main")
            self.giro()
            self.assertIn(f"commit {sha[:8]}", self.avvisi[-1][1])
            self.spingi("--force", f"{prima}:refs/heads/main")
            self.giro()
        self.suona("main è tornato indietro", volte=4)

    def test_ramo_sparito_due_volte_suona_due_volte(self):
        self.giro()
        punta = git(self.scrive, "rev-parse", "origin/sviluppo")
        for _ in range(2):
            self.spingi("--delete", "sviluppo")
            self.giro()
            self.giro()
            self.spingi(f"{punta}:refs/heads/sviluppo")
            self.giro()
        self.suona("Il ramo sviluppo non c'è più", volte=2)

    # 4 · l'avviso è dato solo quando è partito

    def test_avviso_non_partito_si_riprova_finche_parte(self):
        for guasto in (False, RuntimeError("rotto")):
            with self.subTest(guasto=guasto):
                self.giro()
                self.avvisi.clear()
                sha = self.commit("scritto a mano", "main")
                self.spingi("main")
                self.parte = guasto
                for _ in range(2):
                    self.assertTrue(any("avviso non partito" in riga for riga in self.giro()))
                self.assertEqual(self.avvisi, [])
                self.parte = True
                self.giro()
                self.suona(f"commit {sha[:8]}", "non viene da una richiesta unita in main")
                self.giro()
                self.suona()

    def test_uno_stato_non_partito_non_si_accumula(self):
        self.giro()
        self.spingi("--delete", "sviluppo")
        self.parte = False
        self.giro()
        self.giro()
        self.parte = True
        self.giro()
        self.suona()
        self.assertEqual(self.scritto().count("Il ramo sviluppo non c'è più"), 1)
        self.giro()
        self.suona()

    def test_se_la_casa_si_ferma_mentre_avvisa_l_avviso_resta_da_mandare(self):
        self.giro()
        self.commit("scritto a mano", "main")
        self.spingi("main")
        self.parte = KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            self.giro_interrotto()
        self.parte = True
        self.giro()
        self.suona("non viene da una richiesta unita in main")

    def giro_interrotto(self):
        def ferma(_titolo, _testo):
            raise self.parte
        ar.passo(self.casa, esegui=self.esegui, avvisa=ferma, memoria=self.memoria)

    def test_avviso_partito_ma_memoria_non_salvata_lo_dice(self):
        self.giro()
        self.commit("scritto a mano", "main")
        self.spingi("main")
        vera, volte = ar.scrivi_memoria, []

        def una_volta_sola(*argomenti):
            volte.append(1)
            if len(volte) > 1:
                raise OSError
            vera(*argomenti)

        with mock.patch.object(ar, "scrivi_memoria", una_volta_sola):
            righe = self.giro()
        self.assertTrue(any("non riesco a salvare la memoria" in riga for riga in righe))

    # un nome scritto con lettere che non si leggono non deve fermare il campanello

    def test_autore_con_lettere_rotte_suona(self):
        self.giro()
        git(self.scrive, "checkout", "-q", "main")
        grezzo = git(self.scrive, "cat-file", "commit", "main").encode()
        sha = subprocess.run(["git", "hash-object", "-t", "commit", "-w", "--stdin", "--literally"], cwd=self.scrive, check=True,
                             input=grezzo.replace(b"author Prova", b"author Pro\xff\xfeva") + b"\n", capture_output=True, timeout=60)
        self.spingi("--force", f"{sha.stdout.decode().strip()}:refs/heads/main")
        self.giro()
        self.assertIn("non si legge", self.scritto())
class GitConLeDifese(Mondo):
    """G38: ogni git del campanello parte con le difese della casa; `gh` resta com'era."""

    def test_ogni_git_ha_le_difese_e_gh_resta_com_era(self):
        lanciati = []

        def spia(argomenti, **opzioni):
            lanciati.append((argomenti, opzioni["env"]))
            return Mondo.esegui(self, argomenti, **opzioni)

        self.esegui = spia
        with mock.patch.dict(os.environ, {"CHIAVE_DELLA_CASA": "segreta"}):
            self.giro()
            self.promozione(self.lavoro())
            self.allinea()
            self.giro()
            self.assertEqual(self.avvisi, [])
            self.commit("scritto a mano", "main")
            self.commit("scritto a mano", "sviluppo")
            self.spingi("main", "sviluppo")
            self.giro()
        difese = ["git", *workspace.OPZIONI_GIT_SICURE]
        visti = set()
        for argomenti, ambiente in lanciati:
            if argomenti[0] == "gh":
                self.assertIsNone(ambiente)  # eredita tutto: gli servono le credenziali
                visti.add("gh")
                continue
            self.assertEqual(argomenti[:len(difese)], difese)
            comando = argomenti[len(difese)]
            visti.add(comando)
            self.assertEqual(ambiente["GIT_TERMINAL_PROMPT"], "0")
            if comando not in workspace.COMANDI_GIT_DI_RETE:
                self.assertNotIn("CHIAVE_DELLA_CASA", ambiente)
        self.assertEqual(visti, {"gh", "remote", "ls-remote", "fetch", "merge-base", "rev-list", "log", "ls-tree", "show",
                                 "diff-tree", "for-each-ref", "update-ref"})
        self.assertEqual(len(self.avvisi), 1)  # e il campanello suona come prima

    def test_un_gancio_nascosto_nella_cartella_non_parte(self):
        self.giro()
        segno = self.casa.parent / "gancio-partito"
        gancio = self.casa / ".git" / "hooks" / "reference-transaction"
        gancio.parent.mkdir(exist_ok=True)
        gancio.write_text(f"#!/bin/sh\ntouch '{segno}'\n", encoding="utf-8")
        gancio.chmod(0o755)
        self.commit("scritto a mano", "main")
        self.spingi("main")
        self.giro()
        self.assertFalse(segno.exists())
        self.assertEqual(len(self.avvisi), 1)
        git(self.casa, "update-ref", "refs/heads/prova", "HEAD")
        if not segno.exists():
            self.skipTest("premessa impossibile qui: il «git» di questa macchina non esegue i ganci di un deposito")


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
