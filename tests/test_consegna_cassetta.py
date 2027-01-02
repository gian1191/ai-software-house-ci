"""O38: la macchina Oracle consegna nella cassetta. I depositi sono git veri in una cartella provvisoria; GitHub è finto."""
from __future__ import annotations

import base64
import contextlib
import io
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

from tests.test_portiere_progetto import AiutanteFinto
from tools import cerca_chiavi, consegna_cassetta as cc
from tools import portiere_progetto as pp
from tools.verde_per_unire import BASE, PRIVATO

RAMO = "ai/l1-tema"
DOVE = f"refs/heads/consegna/{BASE}/{RAMO}"


class Scena(unittest.TestCase):
    def setUp(self):
        dove = tempfile.TemporaryDirectory()
        self.addCleanup(dove.cleanup)
        self.radice = Path(dove.name).resolve()
        self.progetto, self.cassetta, self.casa = (self.radice / nome for nome in ("progetto.git", "cassetta.git", "casa"))
        for deposito in (self.progetto, self.cassetta):
            self.git(self.radice, "init", "-q", "--bare", str(deposito))
        self.git(self.radice, "init", "-q", "-b", BASE, str(self.casa))
        self.git(self.casa, "remote", "add", "origin", str(self.progetto))
        self.salva("inizio")
        self.git(self.casa, "push", "-q", "origin", BASE)
        self.git(self.casa, "checkout", "-q", "-b", RAMO)
        self.sha = self.salva("lavoro")
        self.cartella = self.radice / "chiavi"
        self.aiutante = AiutanteFinto()
        self.aiutante.chi, self.aiutante.progetti = cc.AIUTANTE, [pp.CASSETTA]
        self.aiutante.permessi = {"contents": "write", "workflows": "write", "metadata": "read"}
        for toppa in (mock.patch.object(cc.sistema, "nome", return_value="linux"), mock.patch.object(cc.ferma_tutto, "motivo", return_value=""),
                      mock.patch.object(cc, "CHIAVE", "cassetta.finta"),  # nel recinto del Mac un .pem non si legge, nemmeno se è finto
                      mock.patch.object(cc, "CASA", self.casa), mock.patch.object(cc, "Aiutante", self.presentati)):
            toppa.start()
            self.addCleanup(toppa.stop)

    def presentati(self, numero, chiave):
        self.assertEqual((numero, chiave), ("77", "finta"))
        return self.aiutante

    def git(self, dove, *argomenti):
        ambiente = {"PATH": os.environ["PATH"], "HOME": str(self.radice), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        return subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@example.invalid", "-c", "core.hooksPath=/dev/null", *argomenti],
                              cwd=dove, env=ambiente, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True).stdout.strip()

    def salva(self, messaggio):
        self.git(self.casa, "commit", "-q", "--allow-empty", "-m", messaggio)
        return self.git(self.casa, "rev-parse", "HEAD")

    def nella_cassetta(self):
        return dict(riga.split()[::-1] for riga in self.git(self.cassetta, "for-each-ref", "--format=%(objectname) %(refname)").splitlines())

    def lancia(self, *argomenti, ingresso="finta"):
        with contextlib.redirect_stdout(io.StringIO()) as uscita, mock.patch("sys.stdin", io.StringIO(ingresso)):
            codice = cc.main(list(argomenti), self.cartella, cassetta=str(self.cassetta))
        return codice, uscita.getvalue()


class Consegna(Scena):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.lancia("ricevi", "77")[0], 0)
        self.aiutante.chieste.clear()

    def test_arriva_nella_cassetta_e_il_portiere_la_vede(self):
        codice, detto = self.lancia("consegna", RAMO)
        self.assertEqual((codice, self.nella_cassetta()), (0, {DOVE: self.sha}), detto)
        self.assertIn("CONSEGNATO", detto)
        portiere = pp.Portiere(self.radice / "portiere", 1.0, indirizzi={pp.CASSETTA: str(self.cassetta)})
        (self.radice / "portiere" / "deposito.git").mkdir(parents=True)
        portiere.leggi("init", "--bare", "--quiet")
        self.assertEqual(pp._consegne(portiere, ""), [pp.Lavoro(BASE, RAMO, self.sha)])

    def test_il_permesso_e_solo_per_la_cassetta_e_si_butta(self):
        self.lancia("consegna", RAMO)
        chiesti = [dati for metodo, _, _, dati in self.aiutante.chieste if metodo == "POST"]
        self.assertEqual(chiesti, [{"repositories": [pp.CASSETTA.split("/")[1]], "permissions": cc.PERMESSI}])
        self.assertEqual(self.aiutante.chieste[-1][:3], ("DELETE", "installation/token", "gettone"))

    def test_la_chiave_solo_nell_ambiente_e_solo_verso_la_cassetta(self):
        scritta = base64.b64encode(b"x-access-token:gettone").decode()
        with mock.patch.object(cc.workspace, "lancia_git", wraps=cc.workspace.lancia_git) as git:
            self.lancia("consegna", RAMO)
        for chiamata in git.call_args_list:
            righe = [str(parola) for parola in chiamata.args]
            self.assertNotIn("gettone", " ".join(righe))
            self.assertEqual(scritta in str(chiamata.kwargs["voci"]), str(self.cassetta) in righe, righe)

    def test_due_volte_non_fa_niente_e_una_versione_nuova_prende_il_posto(self):
        self.lancia("consegna", RAMO)
        self.assertIn("C'era già", self.lancia("consegna", RAMO)[1])
        self.git(self.casa, "reset", "-q", "--hard", BASE)
        nuova = self.salva("rifatto")
        self.assertEqual(self.lancia("consegna", RAMO)[0], 0)
        self.assertEqual(self.nella_cassetta(), {DOVE: nuova})

    def test_toglie_solo_i_lavori_entrati(self):
        entrato, fermo, estraneo = "refs/heads/consegna/sviluppo/ai/l2-b", "refs/heads/consegna/sviluppo/ai/l3-c", "refs/heads/appunti"
        inizio = self.git(self.casa, "rev-parse", BASE)
        sconosciuto = self.git(self.cassetta, "commit-tree", self.git(self.cassetta, "mktree"), "-m", "mai visto qui")
        self.git(self.casa, "push", "-q", str(self.cassetta), f"{inizio}:{entrato}", f"{inizio}:{estraneo}")
        self.git(self.cassetta, "update-ref", fermo, sconosciuto)
        self.assertIn("Tolti dalla cassetta 1 ", self.lancia("consegna", RAMO)[1])
        self.assertEqual(self.nella_cassetta(), {DOVE: self.sha, fermo: sconosciuto, estraneo: inizio})

    def test_non_parte_cio_che_il_portiere_terrebbe_fermo(self):
        self.assertIn("nome del ramo", self.lancia("consegna", "main")[1])
        self.assertIn("nome del ramo", self.lancia("consegna", "--all")[1])
        self.assertIn("qui non c'è il ramo", self.lancia("consegna", "ai/l9-manca")[1])
        self.git(self.casa, "checkout", "-q", BASE)
        self.salva("un altro lavoro")
        self.git(self.casa, "push", "-q", "origin", BASE)
        self.assertIn("non ha dentro l'ultimo", self.lancia("consegna", RAMO)[1])
        self.git(self.casa, "branch", "-q", "-f", RAMO, BASE)
        self.assertIn("è già in sviluppo", self.lancia("consegna", RAMO)[1])
        self.assertEqual(self.nella_cassetta(), {})

    def test_con_ferma_tutto_non_parte(self):
        with mock.patch.object(cc.ferma_tutto, "motivo", return_value="casa ferma"):
            self.assertEqual(self.lancia("consegna", RAMO), (1, "NON FATTO: casa ferma.\n"))
        self.assertEqual(self.nella_cassetta(), {})

    def test_se_qualcosa_non_risponde_lo_dice(self):
        self.git(self.casa, "remote", "set-url", "origin", str(self.radice / "manca"))
        self.assertIn("non riesco a leggere sviluppo", self.lancia("consegna", RAMO)[1])
        with mock.patch.object(cc.workspace, "lancia_git", side_effect=subprocess.TimeoutExpired("git", 1)):
            self.assertIn("git non è riuscito", self.lancia("consegna", RAMO)[1])

    def test_stato_dice_che_cosa_c_e(self):
        self.lancia("consegna", RAMO)
        codice, detto = self.lancia("stato")
        self.assertEqual(codice, 0)
        self.assertIn(f"- {BASE}/{RAMO} ({self.sha[:8]})", detto)


class Chiave(Scena):
    def test_si_salva_chiusa_e_si_toglie(self):
        codice, detto = self.lancia("ricevi", "77")
        self.assertEqual(codice, 0, detto)
        self.assertEqual({f.name: f.stat().st_mode & 0o777 for f in self.cartella.iterdir()}, {cc.CHIAVE: 0o600, cc.NUMERO: 0o600})
        (self.cartella / cc.CHIAVE).chmod(0o644)
        self.assertIn("altri utenti", self.lancia("stato")[1])
        self.assertIn(cc.CHIAVE, self.lancia("togli")[1])
        self.assertIn("non c’era niente", self.lancia("togli")[1])
        self.assertIn("non c'è la chiave", self.lancia("consegna", RAMO)[1])

    def test_una_chiave_che_apre_altro_non_si_salva(self):
        for campo, valore, frase in (("progetti", [pp.CASSETTA, PRIVATO], "aprire solo ai-software-house-cassetta"), ("scelta", "all", "tutti i progetti"),
                                     ("permessi", {"contents": "write"}, "«Contents: read and write» e «Workflows: read and write»"),
                                     ("permessi", {**cc.PERMESSI, "administration": "write"}, "non sono quelli giusti"),
                                     ("chi", pp.AIUTANTE, "chiamarsi casa-consegne-gian1191")):
            with self.subTest(campo), mock.patch.object(self.aiutante, campo, valore):
                codice, detto = self.lancia("ricevi", "77")
                self.assertEqual((codice, frase in detto), (1, True), detto)
                self.assertFalse(self.cartella.exists())

    def test_righe_lanciate_male(self):
        self.assertIn("App ID", self.lancia("ricevi", "x")[1])
        self.assertIn("la chiave non è arrivata", self.lancia("ricevi", "77", ingresso=" ")[1])
        self.assertIn("comando sconosciuto", self.lancia("boh")[1])
        with mock.patch.object(cc.sistema, "nome", return_value="mac"):
            self.assertIn("sulla macchina Oracle", self.lancia("consegna", RAMO)[1])

    def test_il_nome_vero_e_da_chiave_e_i_guardiani_lo_riconoscono(self):
        self.assertTrue(cerca_chiavi.nome_da_chiave("cassetta.pem"))

    def test_dal_terminale(self):
        with mock.patch.object(sys, "argv", ["consegna_cassetta", "boh"]), contextlib.redirect_stdout(io.StringIO()), \
                self.assertRaises(SystemExit) as uscita, warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            runpy.run_module("tools.consegna_cassetta", run_name="__main__")
        self.assertEqual(uscita.exception.code, 1)


if __name__ == "__main__":
    unittest.main()
