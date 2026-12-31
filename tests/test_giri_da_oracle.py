"""O22: i giri pubblici lanciati da Oracle. GitHub e Sonar sono finti, la copia pubblica è un archivio git in una cartella.

La chiave dell'aiutante nasce qui, a ogni giro di prove, e non apre niente. I permessi finti sono composti a pezzi:
questo file va anche nella copia pubblica.
"""
import contextlib
import io
import json
import os
import runpy
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import jwt
import requests
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from tests import test_recinto_linux as trl
from tests.nel_recinto import serve_fuori_dal_recinto
from tests.test_pubblico_giro import Banco, git
from tests.test_recinto import PERCHE_SALTO_LINUX, SU_LINUX
from tools import allinea_copia, ambiente_pulito, cerca_chiavi, promozione_pubblica, recinto, sonar_copertura, specchio_casa
from tools import controlli_pubblici as cp
from tools import giri_da_oracle as gdo
from tools import pubblico_giro as giro

PERMESSO = "gh" + "s_" + "aB3dE5fG7h" * 4
VERA = "Zq7mW2xK9" + "pLr4TbN8vC"  # una chiave del Mac senza una forma conosciuta
SALE = b"s" * 32
CASA_MAC = "/Us" + "ers/mario"
ALBERO = "a" * 40
SALVATAGGIO = "b" * 40
RAMO = "refs/heads/casa/claude-x"
_VERA = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = _VERA.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
LANCIA_GIT = gdo.workspace.lancia_git
CHIAVE_FINTA = "aiutante.finta"  # nel recinto del Mac un file .pem non si legge, nemmeno se è finto


def fagotto(**cambi) -> str:
    pezzi = {"quando": 1_800_000_000, "casa": CASA_MAC, "aiutante": "123", "dati": ["computer-di-mario"],
             "sale": SALE.hex(), "impronte": [f"{len(VERA)}:{gdo._impronta(SALE, VERA)}"],
             "elenchi": {"parole-private.txt": "Parolafinta\tUtente\nretefinta\trete", "privati.txt": "", "ammessi.txt": ""}}
    return json.dumps(pezzi | cambi)


class GitHubFinto:
    """L'aiutante visto da GitHub: chi è, dove è montato, che cosa ha scritto."""

    def __init__(self, **cambi):
        self.permessi = {**gdo.PERMESSI, "metadata": "read"}
        self.scelti, self.progetti = "selected", [giro.REPO]
        self.regole = list(gdo.CHIUSURE)
        self.storia: list[tuple[str, str, str]] = []
        self.montato, self.smontabile, self.guasto, self.muto = True, True, 0, False
        self.domande: list[str] = []
        self.dati: list[dict | None] = []
        self.__dict__.update(cambi)

    def __call__(self, metodo, indirizzo, json=None, timeout=0, headers=None):
        if self.muto:
            raise requests.ConnectionError(headers["Authorization"])
        passo = f"{metodo} {indirizzo.removeprefix(gdo.API + '/')}"
        self.domande.append(passo)
        self.dati.append(json)
        assert PERMESSO not in indirizzo and "PRIVATE" not in indirizzo
        chi = headers["Authorization"].removeprefix("Bearer ")
        if "app" in passo.split("/")[0] or passo.endswith("/installation"):  # qui GitHub vuole la tessera firmata
            assert jwt.decode(chi, _VERA.public_key(), algorithms=["RS256"])["iss"] == "123"
        else:
            assert chi == PERMESSO
        codice, corpo = self.risposta(passo)
        return SimpleNamespace(status_code=self.guasto or codice, json=lambda: corpo)

    def risposta(self, passo):
        repo = f"repos/{giro.REPO}"
        if passo == "GET app":
            return 200, {"slug": "aiutante"}
        if passo == f"GET {repo}/installation":
            return (200, {"id": 7, "permissions": self.permessi, "repository_selection": self.scelti}) if self.montato else (404, {})
        if passo == "POST app/installations/7/access_tokens":
            return 201, {"token": PERMESSO}
        if passo == "DELETE app/installations/7":
            self.montato = not self.smontabile
            return (204, None) if self.smontabile else (403, {})
        if passo.startswith(f"GET {repo}/rules/branches/"):
            return 200, [{"type": tipo} for tipo in self.regole]
        if passo.startswith(f"GET {repo}/activity"):
            assert passo.endswith("actor=aiutante[bot]")
            return 200, [{"id": numero, "ref": ramo, "after": dopo, "activity_type": tipo} for numero, (ramo, dopo, tipo) in enumerate(self.storia, 1)]
        if passo == "GET installation/repositories":
            return 200, {"repositories": [{"full_name": nome} for nome in self.progetti]}
        return 204, None


class Cartella(unittest.TestCase):
    chiave = CHIAVE_FINTA

    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        self.cartella = Path(temporanea.name).resolve() / "portiere"
        self.github = GitHubFinto()
        for toppa in (mock.patch.object(gdo.sistema, "nome", return_value="linux"), mock.patch.object(gdo, "CHIAVE", self.chiave),
                      mock.patch.object(gdo.Aiutante.__init__, "__defaults__", (lambda *a, **k: self.github(*a, **k),))):
            toppa.start()
            self.addCleanup(toppa.stop)

    def installa(self, cartella=None):
        gdo.ricevi(fagotto(chiave=PEM), cartella or self.cartella, self.github)

    def lancia(self, *argv, ingresso=""):
        with contextlib.redirect_stdout(io.StringIO()) as uscita, contextlib.redirect_stderr(io.StringIO()) as errori, \
                mock.patch("sys.stdin", io.StringIO(ingresso)):
            codice = gdo.main(list(argv), self.cartella)
        return codice, uscita.getvalue(), errori.getvalue()


class AiutanteTest(Cartella):
    def test_un_aiutante_giusto_si_salva_chiuso(self):
        with mock.patch.object(gdo.requests, "request", self.github), mock.patch.object(gdo.ricevi, "__defaults__", (self.github,)):
            codice, detto, _ = self.lancia("ricevi", ingresso=fagotto(chiave=PEM))
        self.assertEqual(codice, 0, detto)
        self.assertIn("TUTTO BENE", detto)
        self.assertEqual({f.stat().st_mode & 0o777 for f in self.cartella.iterdir()}, {0o600})
        self.assertEqual(self.cartella.stat().st_mode & 0o777, 0o700)
        self.assertNotIn("PRIVATE", (self.cartella / gdo.FAGOTTO).read_text(encoding="utf-8"))
        # il permesso chiesto è il più stretto, e ogni permesso preso è stato buttato
        self.assertIn({"repositories": ["ai-software-house-ci"], "permissions": gdo.PERMESSI}, self.github.dati)
        self.assertEqual(self.github.domande.count("DELETE installation/token"),
                         self.github.domande.count("POST app/installations/7/access_tokens"))

    def test_un_aiutante_sbagliato_non_si_salva_e_si_dice_perche(self):
        largo = {**gdo.PERMESSI, "administration": "write"}
        stretto = {"contents": "read", "pull_requests": "write", "actions": "read"}
        casi = (({"permessi": largo}, "guarda administration"), ({"permessi": stretto}, "guarda contents"),
                ({"permessi": {**gdo.PERMESSI, "workflows": "write"}}, "guarda workflows"), ({"scelti": "all"}, "tutti i tuoi progetti"),
                ({"progetti": [giro.REPO, "x/privato"]}, "altri progetti"), ({"regole": ["deletion"]}, "non è chiuso"),
                ({"montato": False}, "non è montato"), ({"guasto": 401}, "App ID"), ({"guasto": 502}, "ha un problema"), ({"muto": True}, "non risponde"))
        for cambi, motivo in casi:
            with self.subTest(cambi=cambi), self.assertRaisesRegex(gdo.NonPronto, motivo) as visto:
                gdo.ricevi(fagotto(chiave=PEM), self.cartella, GitHubFinto(**cambi))
            self.assertNotIn("Bearer", str(visto.exception))
            self.assertFalse(self.cartella.exists())

    def test_una_chiave_rovinata_o_aperta_a_tutti_non_vale(self):
        with self.assertRaisesRegex(gdo.NonPronto, "rovinato"):
            gdo.ricevi(fagotto(chiave="boh"), self.cartella, self.github)
        self.installa()
        (self.cartella / gdo.CHIAVE).chmod(0o644)
        with self.assertRaisesRegex(gdo.NonPronto, "altri utenti"):
            gdo.Aiutante.dal_foglio(self.cartella)

    def test_stato_e_togli(self):
        detto = self.lancia("stato")[1]
        self.assertIn("non c'è la chiave", detto)
        self.assertIn("manca il fagotto", detto)
        self.installa()
        detto = self.lancia("stato")[1]
        self.assertIn("c'è e funziona", detto)
        self.assertIn("ogni scrittura è nostra", detto)
        self.assertIn("ci sono, del", detto)
        self.assertIn(gdo.CHIAVE, self.lancia("togli")[1])
        self.assertEqual(list(self.cartella.iterdir()), [])
        self.assertIn("non c'era niente", self.lancia("togli")[1])

    def test_sul_mac_le_righe_della_macchina_non_fanno_niente(self):
        with mock.patch.object(gdo.sistema, "nome", return_value="mac"):
            for azione in ("ricevi", "togli"):
                self.assertEqual(self.lancia(azione)[0], 1)
        self.assertFalse(self.cartella.exists())
        self.assertEqual(self.lancia("boh")[0], 2)

    def test_si_lancia_da_solo(self):
        with mock.patch("sys.argv", ["giri_da_oracle", "boh"]), contextlib.redirect_stderr(io.StringIO()), \
                self.assertRaises(SystemExit) as uscita:
            runpy.run_path(gdo.__file__, run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)


class AllarmeTest(Cartella):
    def setUp(self):
        super().setUp()
        self.installa()

    def segna(self, salvataggio=SALVATAGGIO, arrivato=True, fa=0.0):
        with mock.patch.object(gdo.time, "time", return_value=time.time() - fa):
            gdo._segna(self.cartella, RAMO, salvataggio, arrivato)

    def test_le_nostre_scritture_non_fanno_scattare_niente(self):
        self.assertIsNone(gdo.sorveglia(self.cartella))
        self.segna()
        self.segna("c" * 40, arrivato=False)  # partita, ma il programma si è fermato prima di sapere com'è andata
        self.github.storia = [(RAMO, SALVATAGGIO, "branch_creation"), (RAMO, "c" * 40, "push")]
        self.assertEqual(self.lancia("sorveglia")[:2], (0, "Tutto bene: ogni scrittura è nostra.\n"))
        self.assertTrue(self.github.montato)

    def test_una_scrittura_estranea_smonta_l_aiutante_e_toglie_la_chiave(self):
        casi = ((RAMO, "d" * 40, "push"), ("refs/heads/altro", SALVATAGGIO, "branch_creation"), (RAMO, SALVATAGGIO, "force_push"),
                (RAMO, "0" * 40, "branch_deletion"), ("refs/heads/main", "e" * 40, "pr_merge"))
        for voce in casi:
            with self.subTest(voce=voce):
                self.github = GitHubFinto()
                (self.cartella / gdo.GIA_DETTE).unlink(missing_ok=True)  # ogni caso è una storia nuova
                self.installa()
                self.segna()
                self.github.storia = [(RAMO, SALVATAGGIO, "push"), voce]
                codice, detto, _ = self.lancia("sorveglia")
                self.assertEqual(codice, 1)
                self.assertIn("ho spento l'aiutante", detto)
                self.assertFalse(self.github.montato)
                self.assertFalse((self.cartella / gdo.CHIAVE).exists())
                self.assertFalse(gdo.pronto(self.cartella, sotto_prova=lambda: False))
                domande = len(self.github.domande)
                self.assertIn("ho spento l'aiutante", gdo.sorveglia(self.cartella))  # si continua a dirlo, senza rete
                self.assertEqual(len(self.github.domande), domande)

    def test_rimontato_dopo_un_allarme_si_riparte_e_un_estraneo_nuovo_suona_ancora(self):
        """La storia di GitHub resta quella: la scrittura di prima è ancora lì per una settimana."""
        self.segna()
        self.github.storia = [(RAMO, SALVATAGGIO, "push"), (RAMO, "d" * 40, "push")]
        self.assertIn("(1 volte)", gdo.sorveglia(self.cartella))
        for estraneo in ((RAMO, "e" * 40, "push"), (RAMO, "d" * 40, "push")):  # anche uguale a quella di prima
            self.github.montato = True
            self.installa()
            self.assertFalse((self.cartella / gdo.SPENTO).exists())
            self.assertIsNone(gdo.sorveglia(self.cartella))
            self.assertTrue(self.github.montato)
            self.github.storia.append(estraneo)
            self.assertIn("(1 volte)", gdo.sorveglia(self.cartella))
            self.assertFalse(self.github.montato)
        self.github.montato = True
        self.installa()
        (self.cartella / gdo.GIA_DETTE).write_text("rotto", encoding="utf-8")  # foglio perso: nel dubbio si chiude
        self.assertIn("(3 volte)", gdo.sorveglia(self.cartella))

    def test_rimettere_la_chiave_non_nasconde_un_estraneo_mai_scoperto(self):
        self.github.storia = [(RAMO, "d" * 40, "push")]
        self.installa()  # la stessa riga serve anche solo per aggiornare le parole private
        self.assertIn("ho spento", gdo.sorveglia(self.cartella))

    def test_con_l_allarme_scattato_non_parte_nessun_giro(self):
        self.github.storia = [(RAMO, "d" * 40, "push")]
        allinea_copia.scrivi_json(self.cartella / gdo.MACCHINA, {"giro": time.time()})
        with mock.patch.object(gdo.sistema, "cartella_registri", return_value=self.cartella), mock.patch.object(giro, "main") as partito:
            codice, detto, _ = self.lancia("--candidata", ALBERO, "--ramo", "casa/claude-x")
        self.assertEqual(codice, 1)
        self.assertIn("estraneo", detto)
        partito.assert_not_called()

    def test_un_registro_perso_nel_dubbio_chiude(self):
        self.segna()
        (self.cartella / gdo.REGISTRO).write_text("rotto", encoding="utf-8")
        self.github.storia = [(RAMO, SALVATAGGIO, "push")]
        self.assertIn("ho spento", gdo.sorveglia(self.cartella))

    def test_se_non_si_riesce_a_spegnere_si_dice_e_si_riprova(self):
        self.github.storia, self.github.smontabile = [(RAMO, "d" * 40, "push")], False
        self.assertIn("NON riesco", gdo.sorveglia(self.cartella))
        self.assertTrue((self.cartella / gdo.CHIAVE).exists())
        self.github.smontabile = True
        self.assertIn("ho spento", gdo.sorveglia(self.cartella))

    def test_gia_smontato_a_mano(self):
        self.github.montato = False
        self.assertTrue(gdo.Aiutante.dal_foglio(self.cartella).smonta())
        with self.assertRaisesRegex(gdo.NonPronto, "non è montato"):
            gdo.sorveglia(self.cartella)

    def test_un_allarme_cieco_ferma_i_giri_ma_non_spegne(self):
        self.segna(fa=60)
        self.assertIsNone(gdo.sorveglia(self.cartella))  # GitHub può metterci qualche minuto
        self.segna(fa=3600)
        self.assertIn("non vede le nostre", gdo.sorveglia(self.cartella))
        self.assertTrue(self.github.montato)

    def test_github_muto_non_e_ne_bene_ne_male(self):
        self.github.muto = True
        with self.assertRaises(gdo.ReteMuta):
            gdo.sorveglia(self.cartella)

    def test_il_registro_dimentica_dopo_un_mese_e_resta_dopo_togli(self):
        self.segna("c" * 40, fa=40 * 86400)
        self.segna()
        self.lancia("togli")
        self.assertEqual(list(gdo._registro(self.cartella)), [f"{RAMO} {SALVATAGGIO}"])
        self.assertIsNone(gdo.sorveglia(self.cartella))  # senza chiave non c'è niente da sorvegliare


class CasaConChiaveFinta(type(Path())):
    """La cartella personale: chi cerca la chiave scaricata col nome vero (.pem) trova il foglio finto, che nel recinto si legge."""

    def glob(self, modello):
        assert modello == "*.private-key.pem"
        return super().glob("*.private-key.finta")


class FagottoTest(Cartella):
    def test_dal_mac_alla_macchina(self):
        elenchi = {"parole-private.txt": "Parolafinta\tUtente\nretefinta\trete", "privati.txt": "Segretissimo", "ammessi.txt": "abc"}
        valori = {VERA: "valore-del-env", "corta-123": "valore-del-env", "computer-di-mario": "dato-del-mac"}
        casa = CasaConChiaveFinta(self.cartella / "utente")
        (casa / "Downloads").mkdir(parents=True)
        terminale = mock.Mock(isatty=lambda: False)
        detti: list[str] = []
        terminale.write = detti.append
        with mock.patch.object(giro, "leggi", side_effect=elenchi.get), mock.patch.object(giro, "CASA_UTENTE", CASA_MAC), \
                mock.patch.object(gdo.scanner, "valori_del_mac", return_value=valori), mock.patch.object(gdo.Path, "home", return_value=casa), \
                mock.patch.object(gdo, "chiudi_i_rami") as regola:
            codice, detto, errori = self.lancia("prepara", ingresso="123\n")
            self.assertEqual((codice, detto), (1, ""))
            self.assertIn("Generate a private key", errori)  # l'errore resta sul Mac, non va alla macchina
            regola.assert_not_called()
            (casa / "Downloads" / "aiutante.private-key.finta").write_text(PEM, encoding="utf-8")
            codice, testo, errori = self.lancia("prepara", ingresso="123\n")
            self.assertEqual(self.lancia("prepara", ingresso="boh\n")[0], 1)
        self.assertEqual(codice, 0)
        self.assertIn("App ID", errori)
        self.assertIn("1 viaggiano come impronta, 1 troppo corte", errori)
        self.assertNotIn(VERA, testo)
        self.assertNotIn("corta-123", testo)
        gdo.ricevi(testo, self.cartella, self.github)
        self.assertEqual((self.cartella / "privati.txt").read_text(encoding="utf-8"), "Segretissimo\n")
        arrivato = gdo.leggi_fagotto(self.cartella)
        self.assertEqual((arrivato["casa"], arrivato["dati"], arrivato["aiutante"]), (CASA_MAC, ["computer-di-mario"], "123"))
        self.assertEqual(gdo.con_una_chiave_vera([("a.py", f"x = '{VERA}'".encode())], arrivato), "a.py")

    def test_la_chiave_vera_si_trova_anche_in_mezzo_e_nel_nome(self):
        aperto = json.loads(fagotto())
        self.assertIsNone(gdo.con_una_chiave_vera([("a.py", b"x = 1\n" * 50), ("b", b"\xff\x00")], aperto))
        self.assertEqual(gdo.con_una_chiave_vera([("a", b"1"), ("b", f"prima{VERA}dopo".encode())], aperto), "b")
        self.assertEqual(gdo.con_una_chiave_vera([(f"{VERA}.txt", b"1")], aperto), f"{VERA}.txt")

    def test_da_sola_la_riga_non_stampa_la_chiave(self):
        with mock.patch("sys.stdout", mock.Mock(isatty=lambda: True)), self.assertRaisesRegex(gdo.NonPronto, "mai lanciata da sola"):
            gdo._prepara_dal_mac()

    def test_senza_parole_private_non_parte_niente(self):
        with mock.patch.object(giro, "leggi", return_value=""):
            codice, _, errori = self.lancia("prepara", ingresso="123\n")
        self.assertEqual(codice, 1)
        self.assertIn("sul Mac", errori)

    def test_un_fagotto_rovinato_si_rifiuta(self):
        for rotto in ("", "[]", "{}", fagotto(casa="/tmp"), fagotto(elenchi={}), fagotto(dati=[1]), fagotto(aiutante="x"), fagotto(quando="x"),
                      fagotto(impronte=["x"]), fagotto(sale="z")):
            with self.subTest(rotto=rotto[:30]), self.assertRaises(gdo.NonPronto):
                gdo.ricevi(rotto, self.cartella, self.github)
        self.assertFalse(self.cartella.exists())
        self.assertEqual(self.github.domande, [])

    def test_la_regola_sui_rami(self):
        fatte: list[dict] = []

        def gh(comando, input=None, **_):
            if input:
                nuova = json.loads(input)
                if nuova["name"] in {regola["name"] for regola in fatte}:  # GitHub vero ha risposto 422 alla seconda (29/12/2026)
                    return SimpleNamespace(returncode=1, stdout='{"errors":["Name must be unique"]}', stderr="gh: Validation Failed (HTTP 422)")
                fatte.append(nuova)
            gia = [{"name": regola["name"], "target": regola["target"]} for regola in fatte]
            return SimpleNamespace(returncode=0, stdout=json.dumps(gia), stderr="")
        gdo.chiudi_i_rami(gh)
        gdo.chiudi_i_rami(gh)  # la seconda volta c'è già
        self.assertEqual([(regola["target"], regola["conditions"]["ref_name"]["exclude"]) for regola in fatte],
                         [("branch", ["refs/heads/casa/**"]), ("tag", [])])
        self.assertEqual({regola["enforcement"] for regola in fatte}, {"active"})
        self.assertEqual(fatte[0]["bypass_actors"][0]["actor_id"], gdo.AMMINISTRATORE)
        with self.assertRaisesRegex(gdo.NonPronto, "regola sui rami.*HTTP 422.*unique"):  # il motivo di GitHub si vede
            gdo.chiudi_i_rami(lambda *_, **__: SimpleNamespace(returncode=1, stdout="must be unique", stderr="HTTP 422"))


def git_nel_recinto(dove, *parole, **scelte):
    """`lancia_git` vero. Nel recinto sopra le cartelle provvisorie c'è un `.git` finto, e `init` si fermerebbe lì: il deposito nasce prima."""
    if parole[0] == "init":
        subprocess.run(["git", "init", "-q", str(dove)], check=True, capture_output=True, timeout=120)
    return LANCIA_GIT(dove, *parole, **scelte)


class BancoOracle(Banco):
    """Il giro intero, con git vero: `Banco` è quello delle prove del portiere."""

    def setUp(self):
        super().setUp()
        self.github = GitHubFinto()
        for toppa in (mock.patch.object(gdo, "CHIAVE", CHIAVE_FINTA), mock.patch.object(gdo.workspace, "lancia_git", git_nel_recinto)):
            toppa.start()
            self.addCleanup(toppa.stop)
        gdo.ricevi(fagotto(chiave=PEM), self.casa, self.github)
        self.ambienti = []
        finto = giro.esegui

        def ricorda(comando, cwd=None, env=None):
            self.ambienti.append((comando, env))
            return finto(comando, cwd=cwd, env=env)
        registri = self.tmp / "registri"
        registri.mkdir()
        allinea_copia.scrivi_json(registri / allinea_copia.STATO, {"giro": time.time()})
        for toppa in (mock.patch.object(gdo.sistema, "cartella_registri", return_value=registri), mock.patch.object(giro, "esegui", ricorda), mock.patch.object(giro, "avvisa"),
                      mock.patch.object(gdo.Aiutante.__init__, "__defaults__", (self.github,)),
                      # ogni volta un elenco nuovo, come quello vero: uno solo per tutti ricorderebbe le parole del Mac anche qui
                      mock.patch.object(giro.scanner, "valori_del_mac", lambda privato: {})):
            toppa.start()
            self.addCleanup(toppa.stop)

    def allinea_main(self):
        """Il Mac ha già portato main nella copia."""
        with mock.patch.object(giro, "CASA_UTENTE", CASA_MAC):
            self.assertEqual(self.zitto(giro.giro)[0], 0)
        self.ambienti.clear()

    def oracle(self, albero, ramo="casa/claude-x", *altro):
        codice, detto = self.zitto(gdo.main, ["--candidata", albero, "--ramo", ramo, *altro], self.casa)
        return codice, detto


class GiroVeroTest(BancoOracle):
    def test_la_copia_esce_uguale_a_quella_del_mac(self):
        self.allinea_main()
        testo = f"casa = '{CASA_MAC}/x'\nParolafinta\n"
        albero = self.scrivi_e_invia({"b.py": testo}, ramo="lavoro")
        with mock.patch.object(giro, "CASA_UTENTE", CASA_MAC):
            self.zitto(giro.candidata, albero, "casa/mac")
        codice, detto = self.oracle(albero)
        self.assertEqual(codice, 3, detto)
        self.assertEqual(git(self.tmp / "copia.git", "rev-parse", "casa/claude-x^{tree}"),
                         git(self.tmp / "copia.git", "rev-parse", "casa/mac^{tree}"))
        self.assertNotIn("Parolafinta", self.file_copia("casa/claude-x", "b.py"))
        # la scrittura è nel registro: quando GitHub la racconta, l'allarme sa che è nostra
        prima = self.copia("casa/claude-x")
        self.github.storia = [(RAMO, prima, "branch_creation")]
        # chiamato di nuovo (o dopo il giro del Mac sullo stesso ramo): niente invio nuovo, si legge e basta
        codice, detto = self.oracle(albero)
        self.assertEqual((codice, self.copia("casa/claude-x"), self.github.montato), (3, prima, True), detto)

    def test_il_permesso_va_solo_ai_comandi_della_copia_e_non_nei_registri(self):
        self.allinea_main()
        albero = self.scrivi_e_invia({"b.py": "x = 2\n"}, ramo="lavoro")
        _, detto = self.oracle(albero)
        con_permesso = {tuple(comando[:2]) for comando, env in self.ambienti if env and env.get("GH_TOKEN") == PERMESSO}
        self.assertEqual(con_permesso, {("git", "clone"), ("git", "push"), ("gh", "run"), ("gh", "pr")})
        for comando, env in self.ambienti:
            self.assertNotIn(PERMESSO, " ".join(comando))
            if comando[:2] == ["git", "-C"]:
                self.assertIsNone(env)
        self.assertNotEqual(os.environ.get("GH_TOKEN"), PERMESSO)
        for file in self.casa.iterdir():
            if file.is_file():
                self.assertNotIn(PERMESSO, file.read_text(encoding="utf-8"), file.name)
                if file.name != gdo.CHIAVE:
                    self.assertNotIn("PRIVATE KEY", file.read_text(encoding="utf-8"), file.name)
        self.assertNotIn(PERMESSO, detto)
        self.assertEqual(self.github.domande[-1], "DELETE installation/token")  # a fine giro il permesso si butta

    def test_una_chiave_vera_del_mac_ferma_tutto_senza_mostrarla(self):
        self.allinea_main()
        codice, detto = self.oracle(self.scrivi_e_invia({"b.py": f"x = '{VERA}'\n"}, ramo="lavoro"))
        self.assertEqual(codice, 2)
        self.assertIn("b.py", detto)
        self.assertNotIn(VERA, detto)
        self.assertEqual((self.ambienti, self.copia("casa/claude-x")), ([], ""))

    def test_un_dato_del_mac_nel_lavoro_ferma_tutto(self):
        self.allinea_main()
        self.assertEqual(self.oracle(self.scrivi_e_invia({"b.py": "computer-di-mario\n"}, ramo="lavoro"))[0], 2)
        self.assertEqual(self.copia("casa/claude-x"), "")

    def test_il_main_della_copia_lo_aggiorna_solo_il_mac(self):
        prima = self.copia("main")
        codice, detto = self.oracle(self.scrivi_e_invia({"b.py": "x = 2\n"}, ramo="lavoro"))
        self.assertEqual(codice, 1)
        self.assertIn("lo aggiorna solo il Mac", detto)
        self.assertEqual((self.copia("main"), self.copia("casa/claude-x")), (prima, ""))

    def test_solo_i_lavori_partono_da_qui(self):
        for argv in ((ALBERO, "sviluppo"), (ALBERO, "main"), (ALBERO, "casa/x", giro.PROMOZIONE), ("boh", "casa/x")):
            with self.subTest(argv=argv):
                self.assertEqual(self.oracle(*argv)[0], 1)
        self.assertEqual(self.ambienti, [])

    def test_un_albero_che_non_c_e_non_parte(self):
        codice, detto = self.oracle(ALBERO)
        self.assertEqual(codice, 1)
        self.assertIn("non riesco a leggere", detto)

    def test_se_la_macchina_e_rossa_non_parte_niente(self):
        stato = gdo.sistema.cartella_registri() / allinea_copia.STATO
        adesso = time.time()
        for visto, frase in (({}, "non gira"), ({"giro": adesso - 7200}, "non gira"), ({"giro": adesso, "accesi": ["n8n"]}, "due posti"),
                             ({"giro": adesso, "chiavi": ["x"]}, "una chiave"), ({"giro": adesso, "problema": "è indietro", "tipo": "git"}, "è indietro")):
            with self.subTest(visto=visto):
                allinea_copia.scrivi_json(stato, visto)
                codice, detto = self.oracle(ALBERO)
                self.assertEqual(codice, 1)
                self.assertIn(frase, detto)
        allinea_copia.scrivi_json(stato, {"giro": adesso, "problema": "GitHub non risponde", "tipo": "rete"})
        self.assertIsNone(gdo.macchina_rossa(stato))
        self.assertEqual(gdo.macchina_rossa(stato.with_name("manca")), "il controllo di ogni 10 minuti non gira")
        self.assertEqual(gdo.MACCHINA, allinea_copia.STATO)

    def test_se_l_altro_computer_arriva_prima_si_aspetta(self):
        """Il Mac manda lo stesso ramo mentre Oracle sta per mandarlo: GitHub ne prende uno solo."""
        self.allinea_main()
        albero = self.scrivi_e_invia({"b.py": "x = 2\n"}, ramo="lavoro")
        prima = giro.esegui

        def arriva_il_mac(comando, cwd=None, env=None):
            if comando[:2] == ["git", "push"]:
                git(self.privato, "push", "-q", str(self.tmp / "copia.git"), "HEAD:refs/heads/casa/claude-x")
            return prima(comando, cwd=cwd, env=env)
        with mock.patch.object(giro, "esegui", arriva_il_mac):
            codice, detto = self.oracle(albero)
        self.assertEqual(codice, gdo.IN_ATTESA, detto)
        self.assertIn("un altro computer", detto)
        self.assertEqual(self.copia("casa/claude-x"), git(self.privato, "rev-parse", "HEAD"))


def conti(**misure) -> dict:
    """La risposta di Sonar con le misure delle righe nuove della richiesta."""
    return {"component": {"measures": [{"metric": nome, "periods": [{"index": 1, "value": str(valore)}]} for nome, valore in misure.items()]}}


class MainIndietroTest(BancoOracle):
    """O23: il Mac ha portato nella copia il main di prima; poi c'è stata una promozione e il Mac dorme."""

    PULITI = conti(new_lines=9, new_lines_to_cover=5, new_uncovered_lines=0, new_duplicated_lines=0)

    def promuovi(self, prima, promosso):
        """`prima` è il main che la copia conosce, `promosso` quello vero di adesso. Dà il main della copia, che non deve muoversi."""
        self.scrivi_e_invia(prima)
        self.allinea_main()
        self.scrivi_e_invia(promosso)
        return self.copia("main")

    def lavoro(self, file):
        return self.scrivi_e_invia(file, ramo="lavoro")

    def con_sonar(self, risposta, analizzato=True):
        """Il giro della copia è verde; Sonar (finto) ha queste misure."""
        self.gh.giri = [{"databaseId": 1, "status": "completed", "conclusion": "success", "url": "giro-1"}]

        def chiedi(token, percorso, **parametri):
            if percorso == "project_pull_requests/list":
                commit = self.copia("casa/claude-x") if analizzato else SALVATAGGIO
                return {"pullRequests": [{"key": "5", "commit": {"sha": commit}}]}
            self.assertEqual((token, parametri["component"], str(parametri["pullRequest"])), ("", cp.PROGETTO, "5"))
            if isinstance(risposta, Exception):
                raise risposta
            return risposta
        return mock.patch.multiple(sonar_copertura, _chiedi=chiedi, carica_token=lambda: "")

    def fermo_prima(self, albero, frase):
        """Non parte niente: né il main né il ramo di prova. La risposta è «non so»."""
        prima = self.copia("main")
        codice, detto = self.oracle(albero)
        self.assertEqual(codice, 1, detto)
        self.assertIn("non so", detto)
        self.assertIn(frase, detto)
        self.assertNotIn("candidata:", detto)
        self.assertEqual((self.copia("main"), self.copia("casa/claude-x")), (prima, ""))

    def test_il_giro_parte_e_non_scrive_main(self):
        main = self.promuovi({"a.py": "a = 1\n"}, {"a.py": "a = 2\n"})
        albero = self.lavoro({"b.py": "b = 1\n"})
        codice, detto = self.oracle(albero)
        self.assertEqual(codice, gdo.IN_ATTESA, detto)
        self.assertEqual(self.copia("main"), main)
        self.assertEqual((self.file_copia("casa/claude-x", "a.py"), self.file_copia("casa/claude-x", "b.py")), ("a = 2", "b = 1"))
        inviati = [comando[-1] for comando, _ in self.ambienti if comando[:2] == ["git", "push"]]
        self.assertEqual([invio.split(":")[1] for invio in inviati], ["refs/heads/casa/claude-x"])
        self.assertEqual(list(json.loads((self.casa / gdo.REGISTRO).read_text(encoding="utf-8"))), [f"{RAMO} {self.copia('casa/claude-x')}"])
        # il main non è stato mandato: il foglio che dice «già fatto» non lo deve credere
        self.assertNotEqual(self.leggi("ultimo_sha.txt").strip(), git(self.privato, "rev-parse", "origin/main"))
        # finito il giro il portiere torna quello di prima
        self.assertNotIn("lambda", f"{giro.giro.__name__}{giro.rispondi.__name__}")

    def test_i_file_mandati_sono_quelli_che_manderebbe_il_mac(self):
        self.promuovi({"a.py": "a = 1\n"}, {"a.py": "a = 2\n"})
        albero = self.lavoro({"b.py": f"casa = '{CASA_MAC}/x'\nParolafinta\n"})
        self.assertEqual(self.oracle(albero)[0], gdo.IN_ATTESA)
        da_oracle = self.copia("casa/claude-x")
        with mock.patch.object(giro, "CASA_UTENTE", CASA_MAC):
            self.zitto(giro.candidata, albero, "casa/claude-x")
        self.assertEqual(self.copia("casa/claude-x^{tree}"), git(self.tmp / "copia.git", "rev-parse", f"{da_oracle}^{{tree}}"))
        # il Mac ha aggiornato main: il giro di Oracle non vale più e ne parte uno nuovo, sul main giusto
        self.assertNotEqual(self.copia("casa/claude-x"), da_oracle)
        git(self.tmp / "copia.git", "merge-base", "--is-ancestor", "main", "casa/claude-x")

    def test_verde_solo_se_vale_anche_per_il_main_vero(self):
        self.promuovi({"a.py": "a = 1\n"}, {"a.py": "a = 2\n"})
        albero = self.lavoro({"b.py": "b = 1\n"})
        casi = ((self.PULITI, 0, "VERDE"), (conti(new_lines=4, new_lines_to_cover=0, new_duplicated_lines=0), 0, "VERDE"),
                (conti(), 2, "quante righe nuove"), (conti(new_lines=9, new_duplicated_lines=0), 2, "quante righe nuove"),
                (conti(new_lines_to_cover=5, new_uncovered_lines=0), 2, "quante righe nuove"),
                (conti(new_lines=9, new_lines_to_cover=5, new_uncovered_lines=1, new_duplicated_lines=0), 2, "senza una prova"),
                (conti(new_lines=9, new_lines_to_cover=5, new_duplicated_lines=0), 2, "senza una prova"),
                (conti(new_lines=9, new_lines_to_cover=0, new_uncovered_conditions=1, new_duplicated_lines=0), 2, "scelte nuove"),
                (conti(new_lines=900, new_lines_to_cover=0, new_duplicated_lines=10), 2, "ripetute"),
                (conti(new_lines=9, new_lines_to_cover=0), 2, "ripetute"),
                ({"component": {"measures": [{"metric": "new_lines"}]}}, 2, "come mi aspetto"), ({}, 2, "come mi aspetto"),
                (sonar_copertura.CoperturaNonLetta("muto"), 2, "come mi aspetto"))
        for risposta, atteso, frase in casi:
            with self.subTest(frase=frase, risposta=risposta), self.con_sonar(risposta):
                codice, detto = self.oracle(albero)
                self.assertEqual(codice, atteso, detto)
                self.assertIn(frase, detto)
                self.assertEqual("non so" in detto, atteso == 2)
        with self.con_sonar(self.PULITI, analizzato=False):
            codice, detto = self.oracle(albero)
        self.assertEqual(codice, gdo.IN_ATTESA, detto)

    def test_non_so_arriva_fermo_e_mai_verde_a_chi_lancia_i_giri(self):
        self.promuovi({"a.py": "a = 1\n"}, {"a.py": "a = 2\n"})
        albero = self.lavoro({"b.py": "b = 1\n"})
        with self.con_sonar(conti(new_lines=9, new_lines_to_cover=0, new_duplicated_lines=3)):
            codice, detto = self.oracle(albero)
        lancia = mock.Mock(return_value=subprocess.CompletedProcess([], codice, stdout=detto, stderr=""))
        buono = mock.Mock(return_value="OK")
        with mock.patch.object(promozione_pubblica, "SCRIPT", self.tmp / "manca"), mock.patch.object(gdo, "pronto", return_value=True):
            esito = cp.esame(albero, "casa/claude-x", lancia, gate=buono)
        self.assertEqual(esito.stato, cp.FERMO)
        self.assertIn("non so", esito.motivo)
        buono.assert_not_called()

    def test_un_rosso_resta_rosso(self):
        self.promuovi({"a.py": "a = 1\n"}, {"a.py": "a = 2\n"})
        albero = self.lavoro({"b.py": "b = 1\n"})
        self.gh.giri = [{"databaseId": 1, "status": "completed", "conclusion": "failure", "url": "giro-1"}]
        codice, detto = self.oracle(albero)
        self.assertEqual(codice, 1)
        self.assertIn("ROSSO", detto)

    def test_con_il_main_a_posto_sonar_non_si_riguarda(self):
        self.allinea_main()
        albero = self.lavoro({"b.py": "b = 1\n"})
        with self.con_sonar(AssertionError("non va chiesto")):
            self.assertEqual(self.oracle(albero)[0], 0)

    def test_una_riga_che_torna_com_era_prima_della_promozione(self):
        """Il main vecchio ce l'ha già: GitHub e Sonar non la guarderebbero, ma per il main vero è nuova."""
        self.promuovi({"a.py": "a = 1\nb = 1\n"}, {"a.py": "a = 2\nb = 1\n"})
        self.fermo_prima(self.lavoro({"a.py": "a = 1\nb = 1\n"}), "sembrano vecchie e nessuno le guarderebbe (a.py)")

    def test_un_file_della_promozione_cambiato_ancora_va_bene(self):
        self.promuovi({"a.py": "a = 1\nb = 1\n"}, {"a.py": "a = 2\nb = 1\n"})
        codice, detto = self.oracle(self.lavoro({"a.py": "a = 2\nb = 3\n"}))
        self.assertEqual(codice, gdo.IN_ATTESA, detto)

    def test_il_tetto_dei_tipi_e_quello_del_main_vero(self):
        self.promuovi({gdo.TETTO_DEI_TIPI: "9\n"}, {gdo.TETTO_DEI_TIPI: "3\n"})
        self.fermo_prima(self.lavoro({gdo.TETTO_DEI_TIPI: "5\n"}), "più errori di tipo")
        codice, detto = self.oracle(self.lavoro({gdo.TETTO_DEI_TIPI: "3\n"}))
        self.assertEqual(codice, gdo.IN_ATTESA, detto)

    def test_i_controlli_di_github_cambiati_li_manda_solo_il_mac(self):
        self.promuovi({"a.py": "a = 1\n"}, {".github/workflows/ci.yml": "name: CI\n"})
        self.fermo_prima(self.lavoro({"b.py": "b = 1\n"}), "i controlli di GitHub")

    def test_una_chiave_vera_arrivata_con_la_promozione(self):
        self.promuovi({"a.py": "a = 1\n"}, {"a.py": f"a = '{VERA}'\n"})
        self.fermo_prima(self.lavoro({"b.py": "b = 1\n"}), "in «a.py» c'è una chiave vera del Mac")

    def test_una_parola_privata_che_questa_macchina_non_conosce_ancora(self):
        """Aggiunta sul Mac e non portata qui: da qui i file uscirebbero con la parola in chiaro. Vale con il main della copia vecchio o aggiornato."""
        foglio = self.casa / giro.FILE_PAROLE
        elenco = foglio.read_text(encoding="utf-8")
        for indietro in (False, True):
            with self.subTest(indietro=indietro):
                self.scrivi_e_invia({"a.py": f"# Rosmarino {indietro}\n"})
                foglio.write_text(elenco.rstrip("\n") + "\nRosmarino\tdato\n", encoding="utf-8")
                self.allinea_main()
                foglio.write_text(elenco, encoding="utf-8")
                self.assertEqual(self.file_copia("main", "a.py"), f"# dato {indietro}")
                (self.casa / "ultimo_sha.txt").unlink()  # quello è il foglio del Mac: questa macchina il main non l'ha ancora guardato
                if indietro:
                    self.scrivi_e_invia({"c.py": "c = 1\n"})
                self.fermo_prima(self.lavoro({"b.py": f"# Rosmarino {indietro}\n"}), "elenco delle parole private")

    def test_se_non_si_riesce_a_rifare_il_main_non_parte_niente(self):
        self.promuovi({"a.py": "a = 1\n"}, {"a.py": "a = 2\n"})
        vero = gdo.workspace.lancia_git

        def guasto(cartella, *parole, **altro):
            return subprocess.CompletedProcess([], 1, b"", b"") if parole[0] == "write-tree" else vero(cartella, *parole, **altro)
        with mock.patch.object(gdo.workspace, "lancia_git", guasto):
            codice, detto = self.oracle(self.lavoro({"b.py": "b = 1\n"}))
        self.assertEqual((codice, self.copia("casa/claude-x")), (1, ""))
        self.assertIn("non riesco a rifare", detto)

    def test_un_main_della_copia_mai_visto(self):
        for firma in ("inizio", "Stato di main (copia anonimizzata) 01234567"):
            with self.subTest(firma=firma):
                self.assertIn("non riconosco", gdo.perche_non_so(f"{ALBERO} {firma}", ALBERO, {}) or "")
        fuori = git(self.privato, "commit-tree", "-m", "mai entrato in main", "HEAD^{tree}")
        self.assertIn("non riconosco", gdo.perche_non_so(f"{ALBERO} Stato di main (copia anonimizzata) {fuori[:8]}", ALBERO, {}) or "")


class PortiereTest(unittest.TestCase):
    def test_un_errore_non_porta_mai_il_permesso(self):
        invio = ["git", "push", "origin", f"{ALBERO}:refs/heads/casa/x"]
        for errore, frase, superato in ((f"boh {PERMESSO}", "boh …", False), ("refusing to allow … workflow", "solo il Mac", False),
                                        ("! [rejected] fetch first", "rejected", True)):
            portiere = gdo.Portiere(PERMESSO, mock.Mock(side_effect=RuntimeError(errore)), mock.Mock())
            with self.subTest(errore=frase), self.assertRaisesRegex(RuntimeError, frase) as visto:
                portiere(invio)
            self.assertNotIn(PERMESSO, str(visto.exception))
            self.assertEqual(portiere.superato, superato)

    def test_fuori_dai_rami_di_prova_non_parte_niente(self):
        portiere = gdo.Portiere(PERMESSO, mock.Mock(), mock.Mock())
        for dove in ("HEAD:main", f"{ALBERO}:refs/heads/main", f"{ALBERO}:refs/heads/sviluppo", "HEAD:refs/heads/casa/x"):
            with self.subTest(dove=dove), tempfile.TemporaryDirectory() as d, self.assertRaises(RuntimeError):
                portiere(["git", "push", "--quiet", "origin", dove], cwd=d)
        portiere.lancia.assert_not_called()
        portiere.segna.assert_not_called()

    def test_github_usa_questo_permesso_e_non_quella_gia_salvata(self):
        with tempfile.TemporaryDirectory() as d:
            foglio = Path(d) / "gitconfig"
            foglio.write_text('[credential "https://github.com"]\n\thelper = "!echo password=vecchia #"\n', encoding="utf-8")
            (Path(d) / "gh").write_text('#!/bin/sh\necho "password=$GH_TOKEN"\n', encoding="utf-8")
            (Path(d) / "gh").chmod(0o755)
            base = {"PATH": f"{d}{os.pathsep}{os.environ['PATH']}", "HOME": d, "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "a.b", "GIT_CONFIG_VALUE_0": "c", "GIT_CONFIG_GLOBAL": str(foglio), "GIT_TERMINAL_PROMPT": "0",
                    "GIT_CEILING_DIRECTORIES": str(Path(d).resolve().parent)}  # nel recinto sopra c'è un `.git` finto
            visto = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\nusername=x\n\n", text=True,
                                   capture_output=True, env=gdo.Portiere(PERMESSO, None, None)._con_il_permesso(base), cwd=d, check=False)
        self.assertIn(f"password={PERMESSO}", visto.stdout, visto.stderr)
        self.assertNotIn("vecchia", visto.stdout)


class ControlliPubbliciTest(Cartella):
    """`tools.controlli_pubblici` sceglie da solo: lo script sul Mac, questo programma su Oracle."""

    def setUp(self):
        super().setUp()
        senza = mock.patch.object(promozione_pubblica, "SCRIPT", self.cartella / "non-c-e")
        senza.start()
        self.addCleanup(senza.stop)

    def pronta(self, valore=True):
        return mock.patch.object(gdo, "pronto", return_value=valore)

    def test_pronta_solo_su_linux_con_tutto_al_suo_posto(self):
        self.assertFalse(gdo.pronto(self.cartella, sotto_prova=lambda: False))
        self.installa()
        self.assertTrue(gdo.pronto(self.cartella, sotto_prova=lambda: False))
        self.assertFalse(gdo.pronto(self.cartella))  # dentro le prove non parte mai un giro vero
        with mock.patch.object(gdo.sistema, "nome", return_value="mac"):
            self.assertFalse(gdo.pronto(self.cartella, sotto_prova=lambda: False))

    def test_lancia_questo_programma_solo_se_manca_lo_script_del_mac(self):
        lancia = mock.Mock(return_value=subprocess.CompletedProcess([], 3, stdout="CI della copia IN CORSO\n", stderr=""))
        with self.pronta():
            self.assertEqual(cp.esame(ALBERO, "casa/x", lancia).stato, cp.ATTESA)
        self.assertEqual(lancia.call_args.args[0], [*gdo.comando(), "--candidata", ALBERO, "--ramo", "casa/x"])
        with self.pronta(False):
            self.assertEqual(cp.esame(ALBERO, "casa/x", lancia).stato, cp.FERMO)
        self.cartella.mkdir()
        (self.cartella / "non-c-e").write_text("")
        with self.pronta():
            cp.esame(ALBERO, "casa/x", lancia)
        self.assertEqual(lancia.call_args.args[0][0], str(self.cartella / "non-c-e"))

    def test_sonar_si_legge_senza_chiave_solo_qui(self):
        manca = mock.Mock(side_effect=sonar_copertura.CoperturaNonLetta("manca"))
        with mock.patch.object(sonar_copertura, "carica_token", manca):
            with self.pronta():
                self.assertEqual(cp._token_sonar(), "")
            with self.pronta(False), self.assertRaises(sonar_copertura.CoperturaNonLetta):
                cp._token_sonar()

    def test_senza_chiave_sonar_si_chiede_senza_presentarsi(self):
        buona = mock.Mock(json=lambda: {"pullRequests": []})
        for chiave, atteso in (("", None), ("una-chiave", ("una-chiave", ""))):
            with self.subTest(chiave=chiave), mock.patch.object(sonar_copertura.requests, "get", return_value=buona) as chiesto:
                self.assertEqual(sonar_copertura._chiedi(chiave, "project_pull_requests/list"), {"pullRequests": []})
                self.assertEqual(chiesto.call_args.kwargs["auth"], atteso)

    def test_se_sonar_non_lascia_leggere_non_e_mai_verde(self):
        verde = mock.Mock(return_value=subprocess.CompletedProcess([], 0, stdout=f"candidata: {SALVATAGGIO}\npr: 7\nCI VERDE\n", stderr=""))
        chiuso = mock.Mock(**{"raise_for_status.side_effect": requests.HTTPError("401")})
        manca = mock.Mock(side_effect=sonar_copertura.CoperturaNonLetta("manca"))
        for guasto in ({"return_value": chiuso}, {"side_effect": requests.ConnectionError("muto")}):
            with self.subTest(guasto=guasto), self.pronta(), mock.patch.object(sonar_copertura, "carica_token", manca), \
                    mock.patch.object(sonar_copertura.requests, "get", **guasto):
                esito = cp.esame(ALBERO, "casa/x", verde)
            self.assertEqual(esito.stato, cp.FERMO)
            self.assertIn("Sonar non risponde", esito.motivo)

    def test_un_titolo_che_non_si_legge_resta_generico(self):
        muto = mock.Mock(return_value=subprocess.CompletedProcess([], 1, stdout="", stderr=""))
        with self.pronta():
            self.assertEqual(cp.oggetto_di("ai/x", "sviluppo", muto), "")
        self.assertEqual(muto.call_count, 1)  # nemmeno guarda il titolo dell'ultimo salvataggio

    def test_da_qui_non_si_mettono_ordini_in_fila(self):
        from tools import copertura_pubblico_auto
        with self.pronta(), mock.patch.object(copertura_pubblico_auto, "dopo_esame_lavoro") as fila:
            cp._correggi_copertura(cp.Esito(cp.ROSSO, "righe senza prova", 7, True), "ai/x", "sviluppo")
        fila.assert_not_called()


class ChiaviLontaneTest(Cartella):
    """Lo specchio non le manda e non le tocca; se finiscono altrove qualcuno le vede."""
    chiave = gdo.CHIAVE  # qui conta il nome vero

    def test_lo_specchio_non_le_manda_e_non_le_riceve(self):
        utente = self.cartella / "utente"
        self.installa(utente / ".house-notify" / "pubblico-giro")
        casa = utente / "casa"
        (casa / "runs").mkdir(parents=True)
        (casa / "runs" / gdo.CHIAVE).write_text("x", encoding="utf-8")
        (casa / "runs" / "buono.txt").write_text("x", encoding="utf-8")
        self.assertEqual(set(specchio_casa.da_mandare(casa, utente, utente / "registri")), {"runs/buono.txt"})
        posti = specchio_casa._destinazioni(casa, utente)
        for nome in (f"runs/{gdo.CHIAVE}", f"runs/../../.house-notify/pubblico-giro/{gdo.FAGOTTO}"):
            with self.subTest(nome=nome), self.assertRaises(specchio_casa.Rifiuto):
                specchio_casa._posto(nome, posti)
        self.assertTrue(all(".house-notify" not in str(posto) for posto in posti.values()))

    def test_al_suo_posto_non_e_in_casa_altrove_si_vede(self):
        utente = self.cartella / "utente"
        self.installa(utente / ".house-notify" / "pubblico-giro")
        casa = utente / "casa"
        (casa / "runs").mkdir(parents=True)
        self.assertEqual(allinea_copia.chiavi_in_casa(casa)[0], [])
        (casa / "runs" / "appunti.txt").write_text(f"ecco {PERMESSO}\n", encoding="utf-8")
        self.assertEqual(allinea_copia.chiavi_in_casa(casa)[0], ["runs/appunti.txt"])
        for segreto in (PERMESSO, PEM):
            casi, _ = cerca_chiavi.nei_dati("runs/appunti.txt", segreto.encode())
            self.assertTrue(any(caso.forte for caso in casi))
        self.assertTrue(cerca_chiavi.nome_da_chiave(gdo.CHIAVE))


class FuoriDalRecintoTest(unittest.TestCase):
    """Le mosse del recinto di Linux: la cartella del portiere nella stanza non c'è."""

    def test_la_chiave_e_il_fagotto_non_si_leggono(self):
        banco = trl.StanzaTest()  # la stanza finta delle prove del recinto
        banco.setUp()
        self.addCleanup(banco.doCleanups)
        portiere = banco.utente / ".house-notify" / "pubblico-giro"
        portiere.mkdir(parents=True)
        for percorso in ("/usr/bin:/bin", f"{portiere}:/usr/bin:/bin"):
            mosse = banco.stanza(percorso=percorso)
            for nome in (gdo.CHIAVE, gdo.FAGOTTO, "parole-private.txt"):
                self.assertFalse(trl.si_legge(mosse, portiere / nome), nome)


@unittest.skipUnless(SU_LINUX, PERCHE_SALTO_LINUX)
@serve_fuori_dal_recinto("recinto")
class RecintoVeroTest(unittest.TestCase):
    def test_un_comando_nel_recinto_non_legge_la_chiave_e_non_ce_l_ha_nell_ambiente(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory(dir=Path.home()) as casa:
            lavoro = Path(d) / "lavoro"
            lavoro.mkdir()
            gdo.ricevi(fagotto(chiave=PEM), Path(casa), GitHubFinto())
            with recinto.chiuso(f"cat {casa}/* {casa}/.*; env; ls {giro.CASA}", lavoro, percorso="/usr/bin:/bin") as dentro:
                # L'ambiente pulito, come fa sempre la casa: chi lancia la prova può avere una sua GH_TOKEN (nel cloud c'è).
                visto = subprocess.run(dentro.argv, cwd=lavoro, env=ambiente_pulito.ambiente(dentro.casa_finta), capture_output=True,
                                       text=True, timeout=120, check=False)
        for segreto in ("PRIVATE KEY", "Parolafinta", "GH_TOKEN"):
            self.assertNotIn(segreto, visto.stdout + visto.stderr)
        self.assertIn("PATH=", visto.stdout)  # il comando è girato davvero


if __name__ == "__main__":
    unittest.main()
