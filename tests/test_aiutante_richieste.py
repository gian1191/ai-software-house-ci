"""O24: il secondo aiutante vede solo il progetto privato, può solo le richieste, e il suo permesso non esce mai."""
import contextlib
import io
import os
import runpy
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from tools import aiutante_richieste as ar
from tools import cerca_chiavi
from tools import giri_da_oracle as gdo

_VERA = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = _VERA.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
PERMESSO = "permesso-finto"


class GitHubFinto:
    def __init__(self):
        self.permessi, self.scelti, self.progetti, self.montato = {"pull_requests": "write", "metadata": "read"}, "selected", [ar.REPO], True
        self.fatte: list[tuple] = []

    def __call__(self, metodo, indirizzo, json=None, timeout=0, headers=None):
        passo = f"{metodo} {indirizzo.removeprefix(gdo.API + '/')}"
        self.fatte.append((passo, json))
        chi = headers["Authorization"].removeprefix("Bearer ")
        if passo.split()[1].startswith("app") or passo.endswith("/installation"):
            assert jwt.decode(chi, _VERA.public_key(), algorithms=["RS256"])["iss"] == "77"
        else:
            assert chi == PERMESSO
        codice, corpo = {
            "GET app": (200, {"slug": "richieste"}),
            f"GET repos/{ar.REPO}/installation": (200, {"id": 7, "permissions": self.permessi, "repository_selection": self.scelti}) if self.montato else (404, {}),
            "POST app/installations/7/access_tokens": (201, {"token": PERMESSO}),
            "GET installation/repositories": (200, {"repositories": [{"full_name": nome} for nome in self.progetti]}),
            "DELETE installation/token": (204, None)}[passo]
        return SimpleNamespace(status_code=codice, json=lambda: corpo)


class Base(unittest.TestCase):
    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        self.cartella = Path(temporanea.name).resolve() / "portiere"
        self.github = GitHubFinto()
        for toppa in (mock.patch.object(ar.sistema, "nome", return_value="linux"),
                      mock.patch.object(ar, "CHIAVE", "richieste.finta"),  # nel recinto del Mac un .pem non si legge, nemmeno se è finto
                      mock.patch.object(gdo.Aiutante.__init__, "__defaults__", (lambda *a, **k: self.github(*a, **k),))):
            toppa.start()
            self.addCleanup(toppa.stop)

    def lancia(self, *argv, ingresso=PEM):
        with contextlib.redirect_stdout(io.StringIO()) as uscita, contextlib.redirect_stderr(io.StringIO()), \
                mock.patch("sys.stdin", io.StringIO(ingresso)):
            return ar.main(list(argv), self.cartella), uscita.getvalue()


class Comandi(Base):
    def test_si_salva_chiuso_si_controlla_e_si_toglie(self):
        codice, detto = self.lancia("ricevi", "77")
        self.assertEqual(codice, 0, detto)
        self.assertNotIn("PRIVATE", detto)
        self.assertEqual({f.name: f.stat().st_mode & 0o777 for f in self.cartella.iterdir()}, {ar.CHIAVE: 0o600, ar.NUMERO: 0o600})
        self.assertEqual(self.lancia("stato")[0], 0)
        self.assertIn(ar.CHIAVE, self.lancia("togli")[1])
        self.assertEqual(list(self.cartella.iterdir()), [])
        self.assertIn("non c'era niente", self.lancia("togli")[1])
        self.assertEqual(self.lancia("stato"), (1, "NON FATTO: su questa macchina non c'è la chiave dell'aiutante delle richieste.\n"))
        self.assertEqual(self.lancia()[0], 2)

    def test_un_aiutante_sbagliato_non_si_salva(self):
        for campo, valore, frase in (("permessi", {"pull_requests": "write", "contents": "write"}, "guarda contents"),
                                     ("permessi", {"pull_requests": "read"}, "guarda pull_requests"), ("scelti", "all", "tutti i tuoi progetti"),
                                     ("progetti", [ar.REPO, "x/altro"], "altri progetti"), ("montato", False, "Install")):
            with self.subTest(frase):
                self.github = GitHubFinto()
                setattr(self.github, campo, valore)
                codice, detto = self.lancia("ricevi", "77")
                self.assertEqual((codice, frase in detto), (1, True), detto)
                self.assertFalse(self.cartella.exists())

    def test_righe_lanciate_male(self):
        self.assertIn("App ID", self.lancia("ricevi", "x")[1])
        self.assertIn("la chiave non è arrivata", self.lancia("ricevi", "77", ingresso="")[1])
        with mock.patch.object(ar.sistema, "nome", return_value="mac"):
            self.assertIn("sulla macchina Oracle", self.lancia("ricevi", "77")[1])

    def test_un_foglio_aperto_agli_altri_non_si_usa(self):
        self.lancia("ricevi", "77")
        (self.cartella / ar.CHIAVE).chmod(0o644)
        self.assertIn("altri utenti", self.lancia("stato")[1])

    def test_un_foglio_che_e_un_collegamento_non_si_usa(self):
        self.lancia("ricevi", "77")
        altrove = (self.cartella / ar.CHIAVE).rename(self.cartella / "altrove")
        (self.cartella / ar.CHIAVE).symlink_to(altrove)
        self.assertIn("altri utenti", self.lancia("stato")[1])


class Permesso(Base):
    def test_va_solo_alle_richieste_e_mai_nella_riga(self):
        self.lancia("ricevi", "77")
        visti = []
        with mock.patch.dict(os.environ, {"GH_TOKEN": "vecchio"}), \
                ar.collegato(self.cartella, lambda comando, **scelte: visti.append((comando, scelte.get("env")))) as esegui:
            for percorso in (f"repos/{ar.REPO}/pulls?state=open", f"repos/{ar.REPO}/issues/1/comments", f"repos/{ar.REPO}/commits/main",
                             "repos/gian1191/ai-software-house-ci/pulls"):
                esegui(["gh", "api", percorso])
            esegui(["git", "ls-remote", f"repos/{ar.REPO}/pulls"])
        con = [bool(env) and env["GH_TOKEN"] == PERMESSO for _, env in visti]
        self.assertEqual(con, [True, True, False, False, False])
        self.assertNotIn(PERMESSO, str([comando for comando, _ in visti]))
        chiesto = [dati for passo, dati in self.github.fatte if passo.startswith("POST") and dati]
        self.assertEqual(chiesto, [{"repositories": ["ai-software-house"], "permissions": {"pull_requests": "write"}}])
        self.assertEqual(self.github.fatte[-1][0], "DELETE installation/token")


class NomeVero(unittest.TestCase):
    def test_il_nome_vero_e_da_chiave_e_i_guardiani_lo_riconoscono(self):
        self.assertTrue(cerca_chiavi.nome_da_chiave(ar.CHIAVE))


class DalTerminale(unittest.TestCase):
    def test_senza_le_parole_giuste_esce_2(self):
        with mock.patch.object(sys, "argv", ["aiutante_richieste", "boh"]), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as uscita, warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            runpy.run_module("tools.aiutante_richieste", run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)
