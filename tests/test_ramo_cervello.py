"""Ordine G70, punti 5 e 10: il ramo `cervello` (solo dati) non si cancella, non si unisce, non si pubblica,
e arriva sul computer da solo (giro della casa e «session_sync.sh start»); se GitHub non risponde non è un errore.

Tutto con git in cartelle temporanee: nessuna rete. Il ramo finto non ha storia in comune con il codice, come quello vero.
"""
import contextlib
import io
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import promuovi, pulizia_tutta, ramo_base, rami_protetti, ramo_cervello
from tools import pubblico_giro as giro
from tests.test_pubblico_giro import Banco

RADICE = Path(__file__).resolve().parent.parent
SESSION_SYNC = RADICE / "tools" / "session_sync.sh"
IDENTITA = {"GIT_AUTHOR_NAME": "prova", "GIT_AUTHOR_EMAIL": "prova@example.com",
            "GIT_COMMITTER_NAME": "prova", "GIT_COMMITTER_EMAIL": "prova@example.com"}


def git(cartella, *args):
    return subprocess.run(["git", "-C", str(cartella), *args], capture_output=True, text=True, check=True,
                          env={**os.environ, **IDENTITA}).stdout.strip()


def ramo_dati(cartella, nome="cervello"):
    """Un ramo orfano con i file del cervello, scritto senza cambiare ramo; ritorna il commit."""
    indice = Path(cartella) / ".git" / "indice-cervello"
    ambiente = {**os.environ, **IDENTITA, "GIT_INDEX_FILE": str(indice)}
    for file in ("cervello/grafo.json", "cervello/PORTINERIA.md"):
        oggetto = subprocess.run(["git", "-C", str(cartella), "hash-object", "-w", "--stdin"], input="{}\n",
                                 capture_output=True, text=True, check=True).stdout.strip()
        subprocess.run(["git", "-C", str(cartella), "update-index", "--add", "--cacheinfo", f"100644,{oggetto},{file}"],
                       check=True, env=ambiente)
    albero = subprocess.run(["git", "-C", str(cartella), "write-tree"], capture_output=True, text=True, check=True,
                            env=ambiente).stdout.strip()
    commit = git(cartella, "commit-tree", albero, "-m", "cervello")
    git(cartella, "update-ref", f"refs/heads/{nome}", commit)
    return commit


class Progetto(unittest.TestCase):
    """Un «GitHub» finto (cartella nuda) con sviluppo e cervello, e il progetto sul computer che lo clona."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(subprocess.run, ["rm", "-rf", str(self.tmp)], check=False)
        self.origine, self.progetto = self.tmp / "origine.git", self.tmp / "progetto"
        git(self.tmp, "init", "-q", "--bare", "-b", "sviluppo", str(self.origine))
        git(self.tmp, "clone", "-q", str(self.origine), str(self.progetto))
        (self.progetto / "codice.py").write_text("x = 1\n", encoding="utf-8")
        git(self.progetto, "add", "-A")
        git(self.progetto, "commit", "-qm", "codice")
        git(self.progetto, "push", "-q", "origin", "HEAD:sviluppo")
        self.dati = ramo_dati(self.progetto)
        git(self.progetto, "push", "-q", "origin", "cervello")
        git(self.progetto, "branch", "-q", "-D", "cervello")
        # l'invio lascia anche origin/cervello sul computer: lo togliamo, così si parte come un computer che non l'ha mai preso
        git(self.progetto, "update-ref", "-d", ramo_cervello.RIFERIMENTO)

    def preso(self):
        return subprocess.run(["git", "-C", str(self.progetto), "rev-parse", "-q", "--verify", ramo_cervello.RIFERIMENTO],
                              capture_output=True, text=True).stdout.strip()


class PrendiTest(Progetto):
    def test_porta_il_ramo_accanto_a_sviluppo(self):
        self.assertEqual(self.preso(), "")
        self.assertTrue(ramo_cervello.prendi(self.progetto))
        self.assertEqual(self.preso(), self.dati)
        self.assertEqual(git(self.progetto, "rev-parse", "--abbrev-ref", "HEAD"), "sviluppo")  # nessun cambio di ramo

    def test_github_che_non_risponde_non_e_un_errore(self):
        self.assertTrue(ramo_cervello.prendi(self.progetto))
        git(self.progetto, "remote", "set-url", "origin", str(self.tmp / "non-c-e.git"))
        self.assertFalse(ramo_cervello.prendi(self.progetto))
        self.assertEqual(self.preso(), self.dati)  # resta quello che c'era
        self.assertFalse(ramo_cervello.prendi(self.progetto, esegui=mock.Mock(side_effect=OSError("niente git"))))
        self.assertFalse(ramo_cervello.prendi(self.progetto, esegui=mock.Mock(side_effect=subprocess.TimeoutExpired("git", 1))))


class ProblemaTest(Progetto):
    def test_codice_pulito_va_bene(self):
        ramo_cervello.prendi(self.progetto)
        self.assertIsNone(ramo_cervello.problema("HEAD", self.progetto))
        self.assertIsNone(ramo_cervello.problema(git(self.progetto, "rev-parse", "HEAD^{tree}"), self.progetto))

    def test_il_nome_del_ramo(self):
        for nome in ("cervello", "origin/cervello", "refs/heads/Cervello", " cervello "):
            self.assertIn("è il ramo del secondo cervello", ramo_cervello.problema(nome, self.progetto), nome)

    def test_i_file_del_cervello_dentro_il_codice(self):
        (self.progetto / "cervello").mkdir()
        (self.progetto / "cervello" / "grafo.json").write_text("{}\n", encoding="utf-8")
        git(self.progetto, "add", "-A")
        git(self.progetto, "commit", "-qm", "copiato a mano")
        motivo = ramo_cervello.problema("HEAD", self.progetto)
        self.assertIn("ci sono file del secondo cervello (cervello/grafo.json)", motivo)
        self.assertIn("file del secondo cervello", ramo_cervello.problema(git(self.progetto, "rev-parse", "HEAD^{tree}"),
                                                                           self.progetto))

    def test_ramo_unito_nel_codice(self):
        ramo_cervello.prendi(self.progetto)
        git(self.progetto, "merge", "-q", "--allow-unrelated-histories", "-s", "ours", "-m", "unione sbagliata",
            ramo_cervello.RIFERIMENTO)
        self.assertIn("contiene il ramo del secondo cervello", ramo_cervello.problema("HEAD", self.progetto))

    def test_senza_ramo_sul_computer_si_guarda_solo_dentro(self):
        self.assertIsNone(ramo_cervello.problema("HEAD", self.progetto))

    def test_nel_dubbio_e_un_problema(self):
        self.assertIn("non riesco a guardare dentro", ramo_cervello.problema("f" * 40, self.progetto))


class RamoProtettoTest(unittest.TestCase):
    def test_nell_elenco_unico_dei_rami_che_non_si_cancellano(self):
        self.assertIn(ramo_cervello.NOME, ramo_base.PROTETTI)
        for nome in ("cervello", "origin/cervello", "refs/heads/cervello", "HEADS/Cervello"):
            self.assertTrue(rami_protetti.protetto(nome), nome)
            with self.assertRaises(ValueError):
                rami_protetti.comando_cancella(nome)

    def test_il_gancio_lo_ferma(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("main_protetto_prova", RADICE / "tools" / "hooks" / "main_protetto.py")
        gancio = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gancio)
        self.assertIn("cervello", gancio._SCORTA_NON_CANCELLABILI)
        self.assertIn("cervello", gancio.NON_CANCELLABILI)


class PromozioneTest(unittest.TestCase):
    """La promozione non porta in main uno sviluppo in cui è entrato il ramo del cervello."""

    setUp, tearDown, g = (getattr(__import__("tests.test_promuovi", fromlist=["TestPromozione"]).TestPromozione, n)
                          for n in ("setUp", "tearDown", "g"))

    def test_sviluppo_con_il_cervello_unito_non_si_promuove(self):
        self.assertIn("da promuovere", promuovi.promuovi("sviluppo", "main"))
        dati = ramo_dati(Path.cwd(), nome="dati")
        self.g("update-ref", ramo_cervello.RIFERIMENTO, dati)
        self.g("merge", "-q", "--allow-unrelated-histories", "-s", "ours", "-m", "unione sbagliata", "dati")
        esito = promuovi.promuovi("sviluppo", "main", pubblica=True)
        self.assertTrue(esito.startswith("promozione NON fatta, main resta com'è: la storia di"), esito)
        self.assertEqual(self.g("rev-list", "--count", "main").strip(), "1")


class CopiaPubblicaTest(Banco):
    """Il portiere non manda nella copia pubblica un albero o un main con dentro il cervello."""

    def test_candidata_con_i_file_del_cervello_non_parte(self):
        albero = self.scrivi_e_invia({"cervello/PORTINERIA.md": "# dati\n"}, ramo="lavoro")
        codice, _ = self.zitto(giro.candidata, albero, "sviluppo", "Per: provare")
        self.assertEqual(codice, 1)
        self.assertIn("file del secondo cervello", self.leggi("stato-candidata.txt"))
        self.assertEqual(self.copia("sviluppo"), "")

    def test_main_con_i_file_del_cervello_non_si_pubblica(self):
        self.scrivi_e_invia({"cervello/grafo.json": "{}\n"})
        with mock.patch.object(giro.notifica_mac, "manda"):
            codice, _ = self.zitto(giro.giro)
        self.assertEqual(codice, 2)
        self.assertIn("file del secondo cervello", self.leggi("stato.txt"))
        self.assertEqual(self.partiti("clone"), [])


class GiroDellaCasaTest(unittest.TestCase):
    def test_la_fase_viene_subito_dopo_la_cartella_condivisa(self):
        nomi = [nome for nome, _ in pulizia_tutta.FASI]
        self.assertEqual(nomi[nomi.index("cartella condivisa") + 1], "secondo cervello")

    def test_prende_il_ramo_solo_quando_agisce(self):
        with mock.patch.object(pulizia_tutta.ramo_cervello, "prendi", return_value=True) as prendi:
            self.assertEqual(pulizia_tutta._fase_cervello(Path("."), "oggi", False, None), [])
            prendi.assert_not_called()
            self.assertEqual(pulizia_tutta._fase_cervello(Path("."), "oggi", True, None), [])
            prendi.assert_called_once_with(Path("."))

    def test_github_che_non_risponde_lascia_una_riga_e_basta(self):
        with mock.patch.object(pulizia_tutta.ramo_cervello, "prendi", return_value=False):
            righe = pulizia_tutta._fase_cervello(Path("."), "oggi", True, None)
        self.assertEqual(len(righe), 1)
        self.assertIn("resta quello di prima", righe[0])


class StartTest(Progetto):
    """Chi apre una cartella di lavoro prende il ramo dei dati insieme a sviluppo; senza ramo non è un errore."""

    def start(self):
        (self.progetto / "tools").mkdir(exist_ok=True)
        (self.progetto / "tools" / "session_sync.sh").write_text(SESSION_SYNC.read_text(encoding="utf-8"),
                                                                 encoding="utf-8")
        ambiente = {**os.environ, **IDENTITA, "RAMO_BASE": "sviluppo"}
        return subprocess.run(["bash", "tools/session_sync.sh", "start", "prova"], cwd=self.progetto,
                              capture_output=True, text=True, env=ambiente, timeout=120)

    def test_start_porta_anche_il_cervello(self):
        r = self.start()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.preso(), self.dati)
        lavoro = self.progetto / "work" / "prova"
        self.assertEqual(git(lavoro, "rev-parse", ramo_cervello.RIFERIMENTO), self.dati)  # la vedono tutte le cartelle

    def test_start_senza_cervello_su_github_va_avanti(self):
        git(self.origine, "branch", "-q", "-D", "cervello")
        r = self.start()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.preso(), "")


if __name__ == "__main__":
    unittest.main()
