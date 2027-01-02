"""O42: una versione di `main` senza il sì si rimette a posto una volta; la seconda si spegne tutto. Mai nel dubbio.

Il progetto è un git vero in una cartella provvisoria; GitHub, Telegram e i programmi da spegnere sono finti. Il sì è firmato davvero."""
from __future__ import annotations

import base64
import contextlib
import io
import json
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from tests.senza_pulizie_di_git import FOGLIO, nei_depositi_del_programma
from tools import ferma_tutto, portiere_progetto, portiere_si
from tools import registro_catena as rc
from tools import ripristino_main as rm
from tools.giri_da_oracle import NonPronto
from tools.verde_per_unire import BASE, PRIVATO

CHIAVE = Ed25519PrivateKey.generate()
ORA = 1_800_000_000
MESE = 30 * 86400


class Scena(unittest.TestCase):
    def setUp(self):
        dove = tempfile.TemporaryDirectory()
        self.addCleanup(dove.cleanup)
        nei_depositi_del_programma(self)
        self.radice = Path(dove.name).resolve()
        self.progetto, self.lavoro, self.cartella = (self.radice / nome for nome in ("progetto.git", "lavoro", "guardia"))
        self.portiere, self.runs = self.radice / "portiere", self.radice / "runs"
        for cartella in (self.cartella, self.portiere / "posta", self.runs):
            cartella.mkdir(parents=True)
        self.git(self.radice, "init", "-q", "--bare", str(self.progetto))
        self.git(self.radice, "init", "-q", "-b", "main", str(self.lavoro))
        self.catena = rc.Catena(self.radice / "uno" / "catena.txt", self.radice / "due" / "catena.txt")
        self.catena.crea()
        self.adesso, self.avvisi, self.telegram = ORA, [], True
        (self.cartella / rm.PUBBLICA).write_bytes(CHIAVE.public_key().public_bytes_raw())
        (self.cartella / rm.MODO).write_text(rm.VERO)
        rm.scrivi_json(self.cartella / rm.CONTO, {"usato": False})
        (self.portiere / portiere_progetto.ACCESO).touch()
        self.main = self.salva({"vecchio.txt": "x"}, "nascita")
        self.manda(self.main, "main")
        self.manda(self.main, BASE)
        self.entra({"tools/a.py": "uno = 1\n"})
        self.entra({"tools/a.py": "uno = 2\n", "tools/b.py": "due = 2\n"})

    # --- attrezzi
    def git(self, dove, *argomenti):
        ambiente = {"PATH": os.environ["PATH"], "HOME": str(self.radice), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", **FOGLIO}
        fatto = subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@example.invalid", "-c", "core.hooksPath=/dev/null", *argomenti],
                               cwd=dove, env=ambiente, capture_output=True, text=True, check=True)
        return fatto.stdout.strip()

    def salva(self, file, messaggio, sopra=None):
        """Un salvataggio con proprio quei file, senza muovere nessun ramo."""
        self.git(self.lavoro, "rm", "-r", "-q", "-f", "--cached", "--ignore-unmatch", ".")
        for nome, testo in file.items():
            (self.lavoro / nome).parent.mkdir(parents=True, exist_ok=True)
            (self.lavoro / nome).write_text(testo)
            self.git(self.lavoro, "add", "-f", nome)
        albero = self.git(self.lavoro, "write-tree")
        return self.git(self.lavoro, "commit-tree", albero, *(["-p", sopra] if sopra else []), "-m", messaggio)

    def manda(self, commit, ramo, forza=False):
        self.git(self.lavoro, "push", "-q", *(["-f"] if forza else []), str(self.progetto), f"{commit}:refs/heads/{ramo}")
        setattr(self, "main" if ramo == "main" else "sviluppo", commit)

    def albero(self, commit):
        return self.git(self.lavoro, "rev-parse", f"{commit}^{{tree}}")

    def si(self, punta, base, fatto=None, chiave=CHIAVE):
        fatto = self.adesso if fatto is None else fatto
        testo = json.dumps({"progetto": portiere_si.PROGETTO, "base": base, "punta": punta, "gruppo": "g", "fatto": fatto,
                            "scade": fatto + portiere_si.VALE})
        return {"testo": testo, "firma": base64.b64encode(chiave.sign(portiere_si.SEGNO + testo.encode())).decode()}

    def riga(self, cosa, commit, punta, si=None, dove="main"):
        return self.catena.scrivi(cosa, dove=dove, punta=punta, base=self.main, contenuto=self.albero(commit), si=si, adesso=self.adesso)

    def prepara(self, file):
        """(punta di sviluppo, salvataggio per main), come fa la promozione."""
        self.adesso += 1
        tutti = {"tools/produzione_manifesto.txt": "tools/\n", "appunti.txt": f"fuori da main {self.adesso}", **file}
        punta = self.salva(tutti, "lavoro", self.sviluppo)
        pronto = self.salva({nome: testo for nome, testo in tutti.items() if nome.startswith("tools/")}, "Promozione", self.main)
        return punta, pronto

    def entra(self, file, entrata=True):
        """Un'entrata buona, con il sì."""
        self.adesso += 100
        punta, pronto = self.prepara(file)
        self.manda(punta, BASE)
        self.riga(rc.ARRIVO, pronto, punta, self.si(punta, self.main))
        self.manda(pronto, "main")
        if entrata:
            self.riga(rc.ENTRATA, pronto, punta)
        return pronto

    def strana(self, file=None, messaggio="Promozione da sviluppo abc"):
        """Una versione entrata di nascosto."""
        commit = self.salva(file or {"tools/a.py": "ladro = 1\n"}, messaggio, self.main)
        self.manda(commit, "main")
        return commit

    def guardia(self, _cartella=None):
        rm.scrivi_json(self.portiere / "posta" / portiere_progetto.BATTITO, {"finito": self.adesso})
        return rm.Guardia(self.cartella, self.adesso, avvisa=lambda *voce: self.telegram and (self.avvisi.append(voce) or True),
                          indirizzi={PRIVATO: str(self.progetto)}, catena=self.catena, runs=self.runs, portiere=self.portiere,
                          chi_e_stato=lambda punta: "aiutante-rubato[bot]", processi=dict)

    def giro(self, dopo=0):
        self.adesso += dopo
        return rm.un_giro(self.guardia())

    def giudica(self):
        """Il primo giro aspetta, quello dopo la pazienza giudica."""
        self.assertIn("aspetto qualche minuto", self.giro())
        return self.giro(rm.PAZIENZA)

    def su_github(self, ramo="main"):
        return self.git(self.progetto, "rev-parse", ramo)

    def titoli(self):
        return [titolo for titolo, _ in self.avvisi]

    def comando(self, *argv, claude=False):
        fuori, errori = io.StringIO(), io.StringIO()
        ambiente = {nome: valore for nome, valore in os.environ.items() if not nome.startswith("CLAUDE")} | ({"CLAUDECODE": "1"} if claude else {})
        with contextlib.redirect_stdout(fuori), contextlib.redirect_stderr(errori), mock.patch.dict(os.environ, ambiente, clear=True):
            esito = rm.main(list(argv), self.cartella, self.guardia)
        return esito, fuori.getvalue() + errori.getvalue()


class TuttoBene(Scena):
    def test_niente_da_dire(self):
        for _ in range(2):
            self.assertEqual("main e sviluppo sono quelli del registro.", self.giro(rm.PAZIENZA))
        self.assertEqual(([], "", self.main), (self.avvisi, self.catena.ferme(), self.su_github()))

    def test_promozione_in_corso_nessun_falso_allarme(self):
        punta, pronto = self.prepara({"tools/a.py": "uno = 3\n"})
        self.manda(punta, BASE)
        self.riga(rc.ARRIVO, pronto, punta, self.si(punta, self.main))
        self.assertIn("quelli del registro", self.giro(rm.PAZIENZA))  # scritta, non ancora mandata
        self.manda(pronto, "main")
        self.assertIn("quelli del registro", self.giro(rm.PAZIENZA))  # mandata, e la corrente va via prima di «entrata»
        self.riga(rc.ENTRATA, pronto, punta)
        self.assertIn("quelli del registro", self.giro(rm.PAZIENZA))
        self.assertEqual([], self.avvisi)

    def test_la_firma_che_arriva_un_attimo_dopo(self):
        punta, pronto = self.prepara({"tools/a.py": "uno = 3\n"})
        base = self.main
        self.manda(pronto, "main")
        self.manda(punta, BASE)
        self.assertIn("aspetto", self.giro())
        self.catena.scrivi(rc.ARRIVO, dove="main", punta=punta, base=base, contenuto=self.albero(pronto), si=self.si(punta, base),
                           adesso=self.adesso)
        self.assertIn("quelli del registro", self.giro(rm.PAZIENZA))
        self.strana()
        self.assertIn("aspetto", self.giro())  # l'attesa riparte da zero

    def test_spento(self):
        (self.cartella / rm.MODO).unlink()
        self.strana()
        self.assertEqual("Il ripristino è spento.", self.giro())


class LaPrimaVolta(Scena):
    def test_rimette_i_file_approvati_con_un_salvataggio_nuovo(self):
        buona = self.main
        strana = self.strana({"tools/a.py": "ladro = 1\n", ".github/workflows/x.yml": "on: push\n"}, "Titolo\u202e finto")
        self.assertIn("aspetto", self.giro())
        self.assertEqual(strana, self.su_github())
        self.assertIn("aspetto", self.giro(rm.PAZIENZA - 1))
        self.assertEqual("main è tornato all'ultima versione approvata.", self.giro(1))
        nuova = self.su_github()
        self.assertEqual(self.git(self.progetto, "ls-tree", "-r", buona), self.git(self.progetto, "ls-tree", "-r", nuova))
        self.assertEqual(strana, self.git(self.progetto, "rev-parse", f"{nuova}^"))  # la storia resta
        self.assertEqual(strana, self.git(self.cartella / "deposito.git", "rev-parse", f"refs/messe-da-parte/{strana}"))
        self.assertIn("le entrate sono ferme", self.catena.ferme())
        (titolo, testo), = self.avvisi
        self.assertEqual("main: ho rimesso la versione approvata", titolo)
        for pezzo in (strana[:8], nuova[:8], "File diversi: 4", "Titolo\\u202e finto", "aiutante-rubato[bot]", "15/01/2027", "GitHub"):
            self.assertIn(pezzo, testo)
        self.assertIn("quelli del registro", self.giro(rm.PAZIENZA))
        self.assertEqual((nuova, 1, {}), (self.su_github(), len(self.avvisi), ferma_tutto._testo(self.runs) or {}))

    def test_continuare_a_mandare_non_allunga_l_attesa(self):
        self.strana()
        self.giro()
        self.strana({"tools/a.py": "ladro = 2\n"})
        self.assertIn("è tornato", self.giro(rm.PAZIENZA))

    def test_versione_vecchia_anche_se_firmata(self):
        vecchia = self.git(self.lavoro, "rev-parse", f"{self.main}^")
        buona = self.albero(self.main)
        for forza, commit in ((True, vecchia), (False, None)):
            with self.subTest(forza=forza):
                if not forza:  # stessi file di una volta, in un salvataggio nuovo
                    self.comando("azzera", "--conferma", "AZZERA")
                    self.main = self.git(self.lavoro, "fetch", "-q", str(self.progetto), "main") or self.su_github()
                    commit = self.git(self.lavoro, "commit-tree", f"{vecchia}^{{tree}}", "-p", self.main, "-m", "indietro")
                self.manda(commit, "main", forza)
                self.assertIn("è tornato", self.giudica())
                self.assertEqual(buona, self.git(self.progetto, "rev-parse", "main^{tree}"))

    def test_righe_scritte_da_chi_ha_la_chiave_del_portiere(self):
        """Scrive nel registro, ma non sa firmare: nessuna di queste righe rende buona la sua versione."""
        buona = self.albero(self.main)
        vecchia = self.git(self.lavoro, "rev-parse", f"{self.main}^")
        prima = self.catena.controlla()[0]
        punta, ladro = self.prepara({"tools/a.py": "ladro = 1\n"})
        ultimo = self.catena.controlla()[2]
        altri_file = self.salva({"tools/a.py": "altro\n"}, "altro", self.main)
        casi = {
            "senza sì": lambda: (ladro, punta, None),
            "firma di un altro": lambda: (ladro, punta, self.si(punta, self.main, chiave=Ed25519PrivateKey.generate())),
            "sì per un'altra punta": lambda: (ladro, punta, self.si(self.sviluppo, self.main)),
            "sì per un altro main": lambda: (ladro, punta, self.si(punta, vecchia)),
            "sì scaduto": lambda: (ladro, punta, self.si(punta, self.main, fatto=self.adesso - portiere_si.VALE)),
            "sì che non si legge": lambda: (ladro, punta, {"testo": "x", "firma": 7}),
            "sì giusto, file diversi": lambda: (altri_file, punta, self.si(punta, self.main)),
            "sì giusto, punta che non c'è": lambda: (ladro, "9" * 40, self.si("9" * 40, self.main)),
            "sì già usato, altri file": lambda: (ladro, ultimo["punta"], ultimo["si"]),
        }
        registro, copia = self.catena.registro.read_bytes(), self.catena.copia.read_bytes()
        pulito = self.main
        for nome, caso in casi.items():
            with self.subTest(nome):
                self.catena.registro.write_bytes(registro)
                self.catena.copia.write_bytes(copia)
                rm.scrivi_json(self.cartella / rm.CONTO, {"usato": False})
                rm.scrivi_json(self.cartella / portiere_progetto.REGISTRO, {})
                self.catena.riapri()
                self.manda(pulito, "main", True)
                commit, da, si = caso()  # adesso: il sì non deve essere scaduto per caso
                self.riga(rc.ARRIVO, commit, da, si)
                self.riga(rc.ENTRATA, commit, da)
                self.manda(commit, "main")
                self.assertIn("è tornato", self.giudica())
                self.assertEqual(buona, self.git(self.progetto, "rev-parse", "main^{tree}"))
        # un sì vecchio ma vero, con la sua versione vecchia, riscritto oggi come se fosse nuovo
        self.catena.registro.write_bytes(registro)
        self.catena.copia.write_bytes(copia)
        rm.scrivi_json(self.cartella / rm.CONTO, {"usato": False})
        rm.scrivi_json(self.cartella / portiere_progetto.REGISTRO, {})
        self.catena.riapri()
        for cosa in (rc.ARRIVO, rc.ENTRATA):
            self.catena.scrivi(cosa, dove="main", punta=prima["punta"], base=prima["base"], contenuto=prima["contenuto"], si=prima["si"],
                               adesso=prima["ora"])
        self.manda(vecchia, "main", True)
        self.assertIn("è tornato", self.giudica())
        self.assertEqual(buona, self.git(self.progetto, "rev-parse", "main^{tree}"))

    def test_due_prove_con_lo_stesso_si(self):
        """Il primo invio non parte, il secondo sì: lo stesso sì, gli stessi file."""
        punta, pronto = self.prepara({"tools/a.py": "uno = 3\n"})
        self.manda(punta, BASE)
        si = self.si(punta, self.main)
        for _ in range(2):
            self.riga(rc.ARRIVO, pronto, punta, si)
        self.manda(pronto, "main")
        self.assertIn("quelli del registro", self.giro())


class IlLadroHaIlPortiere(Scena):
    """Scrive da sé nel registro e nei fogli del portiere: non deve riuscire ad accecare chi guarda `main`."""

    def grezza(self, **cambi):
        """Una riga con la catena giusta, scritta senza passare da `scrivi`."""
        ultima = self.catena.controlla()[-1]
        voce = {"n": ultima["n"] + 1, "ora": self.adesso, "cosa": rc.ARRIVO, "dove": "main", "chi": "portiere", "richiesta": "",
                "punta": self.sviluppo, "base": self.main, "contenuto": self.albero(self.main), "prima": ultima["impronta"], **cambi}
        corpo = json.dumps(voce).encode()
        for foglio in (self.catena.registro, self.catena.copia):
            with open(foglio, "ab") as aperto:
                aperto.write(rc._impronta(corpo).encode() + b" " + corpo + b"\n")

    def test_un_si_scritto_male_non_ferma_il_ripristino(self):
        for si in ({"testo": 5, "firma": "eA=="}, {"testo": "x", "firma": 5}, {"testo": "\ud800", "firma": "eA=="}, [1], "a", None):
            self.grezza(si=si)
        self.strana()
        self.assertIn("è tornato", self.giudica())

    def test_battito_rovinato_vale_portiere_spento(self):
        self.strana()
        self.giro()
        battito = self.portiere / "posta" / portiere_progetto.BATTITO
        for scritto in (None, '{"finito": "x"}', '{"finito": null}', '{"finito": 1' + "0" * 400 + "}", "[" * 900, "[]", "{}", ""):
            with self.subTest(scritto=scritto and scritto[:20]):
                self.adesso += rm.PAZIENZA
                guardia = self.guardia()
                battito.unlink()
                if scritto is None:
                    os.mkfifo(battito)
                    lettore = os.open(battito, os.O_RDONLY | os.O_NONBLOCK)
                    self.addCleanup(os.close, lettore)
                else:
                    battito.write_text(scritto)
                self.catena.riapri()
                self.assertIn("il portiere non finisce un giro", rm.un_giro(guardia))
                self.assertTrue(self.catena.ferme())
        self.assertEqual(["main: serve che guardi tu"], self.titoli())

    def test_un_errore_non_previsto_avvisa_subito_e_chiude(self):
        with mock.patch.object(rm, "_guarda_main", side_effect=RecursionError):
            self.assertIn("un controllo è caduto (RecursionError)", self.giro())
        self.assertEqual((["main: serve che guardi tu"], True), (self.titoli(), bool(self.catena.ferme())))

    def test_torna_indietro_a_forza_e_entrata_non_e_mai_stata_scritta(self):
        vecchia = self.main
        nuova = self.entra({"tools/a.py": "uno = 9\n"}, entrata=False)
        self.assertIn("quelli del registro", self.giro())
        self.comando("riapri", "--conferma", "RIAPRI")  # il ricordo resta anche dopo
        self.manda(vecchia, "main", True)
        self.assertIn("è tornato", self.giudica())
        self.assertEqual(self.albero(nuova), self.git(self.progetto, "rev-parse", "main^{tree}"))

    def test_anche_sviluppo_non_torna_indietro(self):
        vecchio, nuovo = self.sviluppo, self.salva({"tools/x.py": "z"}, "portato", self.sviluppo)
        self.riga(rc.ARRIVO, vecchio, vecchio, dove=BASE)
        self.riga(rc.ARRIVO, nuovo, nuovo, dove=BASE)
        self.manda(nuovo, BASE)
        self.assertIn("quelli del registro", self.giro())
        self.manda(vecchio, BASE, True)
        self.giro()
        self.assertIn("che il portiere non ha portato", self.giro(rm.PAZIENZA))


class LaCorrenteVaVia(Scena):
    def test_in_ogni_punto_riparte_senza_doppioni(self):
        vera, passi = rm.Guardia.git, []

        def conta(guardia, *argomenti, **scelte):
            passi.append(argomenti[0])
            return vera(guardia, *argomenti, **scelte)

        prima = self.main
        registro, copia = self.catena.registro.read_bytes(), self.catena.copia.read_bytes()
        self.strana()
        ladro = self.main
        self.giro()
        ricordo = (self.cartella / portiere_progetto.REGISTRO).read_bytes()
        with mock.patch.object(rm.Guardia, "git", conta):
            self.giro(rm.PAZIENZA)
        quanti = len(passi)
        self.assertGreater(quanti, 8)
        for taglio in range(passi.index("-c") + 1, quanti + 1):  # «-c» è il salvataggio nuovo: quelli prima leggono soltanto
            with self.subTest(taglio=taglio, passo=passi[taglio - 1]):
                self.catena.registro.write_bytes(registro)
                self.catena.copia.write_bytes(copia)
                rm.scrivi_json(self.cartella / rm.CONTO, {"usato": False})
                (self.cartella / portiere_progetto.REGISTRO).write_bytes(ricordo)
                self.manda(ladro, "main", True)
                self.avvisi.clear()
                fatti = []

                def taglia(guardia, *argomenti, _taglio=taglio, _fatti=fatti, **scelte):
                    esito = vera(guardia, *argomenti, **scelte)
                    _fatti.append(argomenti[0])
                    if len(_fatti) == _taglio:
                        raise KeyboardInterrupt
                    return esito

                with mock.patch.object(rm.Guardia, "git", taglia), self.assertRaises(KeyboardInterrupt):
                    self.giro()
                self.assertEqual(passi[taglio - 1], fatti[-1])
                self.giro()
                self.giro()
                self.assertEqual(self.albero(prima), self.git(self.progetto, "rev-parse", "main^{tree}"))
                self.assertEqual(ladro, self.git(self.progetto, "rev-parse", "main^"))  # un salvataggio solo
                self.assertEqual(["main: ho rimesso la versione approvata"], self.titoli())
                self.assertFalse((self.cartella / rm.TUTTO_SPENTO).exists())

    def test_github_non_prende_il_ripristino(self):
        strana = self.strana()
        self.giro()
        gancio = self.progetto / "hooks" / "pre-receive"
        gancio.parent.mkdir(exist_ok=True)
        gancio.write_text("#!/bin/sh\nexit 1\n")
        gancio.chmod(0o755)
        for _ in range(2):
            self.assertIn("Non posso guardare: git non è riuscito a fare «push»", self.giro(rm.PAZIENZA))
        self.assertEqual((strana, ["main: non riesco a rimettere la versione approvata"]), (self.su_github(), self.titoli()))
        gancio.unlink()
        (self.portiere / portiere_progetto.ACCESO).unlink()  # il lavoro cominciato si finisce lo stesso
        self.assertIn("è tornato", self.giro())
        self.assertEqual("main: ho rimesso la versione approvata", self.titoli()[-1])

    def test_dopo_l_invio_main_non_e_quello_giusto(self):
        self.strana()
        self.giro()
        with mock.patch.object(rm.Guardia, "leggi", autospec=True, side_effect=rm.Guardia.leggi) as leggi:
            leggi.side_effect = lambda g, *a, **k: b"" if a[0] == "push" else portiere_progetto.Portiere.leggi(g, *a, **k)
            self.assertIn("non ha i file giusti", self.giro(rm.PAZIENZA))


class LaSecondaVolta(Scena):
    def setUp(self):
        super().setUp()
        self.strana()
        self.giudica()
        self.main = self.su_github()
        self.git(self.lavoro, "fetch", "-q", str(self.progetto), "main")
        self.avvisi.clear()

    def spenta(self):
        return ferma_tutto.ferma(self.runs), not (self.portiere / portiere_progetto.ACCESO).exists(), bool(self.catena.ferme())

    def test_dopo_un_mese_spegne_tutto_e_non_rimette(self):
        self.adesso += MESE
        seconda = self.strana({"tools/a.py": "ladro = 2\n"})
        self.assertIn("Tutto spento", self.giudica())
        self.assertEqual((seconda, (True, True, True)), (self.su_github(), self.spenta()))
        self.assertEqual(["main: seconda volta, spengo tutto", "Da spegnere a mano"], self.titoli())
        self.assertIn("togli gli aiutanti", self.avvisi[0][1])
        self.assertIn("Cloudflare", self.avvisi[1][1])
        self.assertIn("Oracle", self.avvisi[1][1])

    def test_la_stessa_versione_rimessa_a_forza(self):
        self.manda(self.git(self.lavoro, "rev-parse", f"{self.main}^"), "main", True)
        self.assertIn("Tutto spento", self.giudica())

    def test_un_riavvio_non_riaccende_niente(self):
        self.strana({"tools/a.py": "ladro = 2\n"})
        self.giudica()
        ferma_tutto._scrivi(self.runs, "acceso\n")
        (self.portiere / portiere_progetto.ACCESO).touch()
        self.assertIn("Tutto spento", self.giro(MESE))
        self.assertEqual(((True, True, True), 2), (self.spenta(), len(self.avvisi)))
        self.assertEqual((1, "NON FATTO: è tutto spento: prima azzera il conto\n"), self.comando("accendi", "avvisi"))
        self.assertEqual((1, "NON FATTO: è tutto spento: prima azzera il conto\n"), self.comando("riapri", "--conferma", "RIAPRI"))
        self.assertEqual((0, "Acceso davvero. Ha spento tutto: aspetta Titolare.\n"), self.comando("stato"))

    def test_telegram_muto_spegne_lo_stesso_e_l_avviso_arriva_dopo(self):
        self.telegram = False
        self.strana({"tools/a.py": "ladro = 2\n"})
        self.assertIn("Tutto spento", self.giudica())
        self.assertEqual(((True, True, True), []), (self.spenta(), self.avvisi))
        self.telegram = True
        self.giro()
        self.giro()
        self.assertEqual(["main: seconda volta, spengo tutto", "Da spegnere a mano"], self.titoli())

    def test_l_avviso_si_tenta_prima_di_spegnere(self):
        visto = []
        self.strana({"tools/a.py": "ladro = 2\n"})
        self.giro()
        self.adesso += rm.PAZIENZA
        guardia = self.guardia()
        guardia.avvisa = lambda *voce: visto.append((voce[0], self.spenta()[:2])) or True
        rm.un_giro(guardia)
        self.assertEqual(("main: seconda volta, spengo tutto", (False, False)), visto[0])

    def test_disco_pieno_o_un_pezzo_che_non_si_spegne(self):
        self.strana({"tools/a.py": "ladro = 2\n"})
        self.giro()
        self.adesso += rm.PAZIENZA
        guardia = self.guardia()
        with mock.patch.object(rm.Guardia, "una_volta", side_effect=OSError), \
                mock.patch.object(ferma_tutto, "spegni", return_value={"ok": False, "testo": "non ci riesco"}), \
                mock.patch.object(rm.portachiavi, "c_e", return_value=True), \
                mock.patch.object(rm.portachiavi, "chiedi") as portachiavi:
            self.assertIn("Tutto spento", rm.un_giro(guardia))
        portachiavi.assert_called_once_with({"cosa": "spegni"}, attesa=5)
        self.assertEqual((True, True), self.spenta()[1:])
        self.assertIn("la casa (non ci riesco)", self.avvisi[-1][1])
        self.assertNotIn("portachiavi", self.avvisi[-1][1])

    def test_conto_cancellato_o_illeggibile_vale_gia_usato(self):
        for scritto in (None, "", "{}", '{"usato": 0}', "[1]"):
            with self.subTest(scritto=scritto):
                (self.cartella / rm.CONTO).unlink()
                if scritto is not None:
                    (self.cartella / rm.CONTO).write_text(scritto)
                self.assertTrue(self.guardia().conto["usato"])
                (self.cartella / rm.CONTO).write_text("")
        self.strana({"tools/a.py": "ladro = 2\n"})
        self.assertIn("Tutto spento", self.giudica())

    def test_solo_titolare_azzera(self):
        self.strana({"tools/a.py": "ladro = 2\n"})
        self.giudica()
        self.assertIn("lo fa solo Titolare", self.comando("azzera", "--conferma", "AZZERA", claude=True)[1])
        self.assertIn("serve la conferma", self.comando("azzera")[1])
        self.assertTrue(self.guardia().conto["usato"])
        esito, testo = self.comando("azzera", "--conferma", "AZZERA")
        self.assertEqual((0, True), (esito, "lo riaccendi tu" in testo))
        self.assertEqual((False, "", (True, True, False)), (self.guardia().conto["usato"], self.catena.ferme(), self.spenta()))
        self.assertIn("è tornato", self.giudica() if not (self.portiere / portiere_progetto.ACCESO).touch() else "")

    def test_riapre_senza_azzerare(self):
        self.assertEqual(0, self.comando("riapri", "--conferma", "RIAPRI")[0])
        self.assertEqual(("", True), (self.catena.ferme(), self.guardia().conto["usato"]))


class NelDubbio(Scena):
    """Non si tocca `main`, e non si consuma il conto."""

    def resta(self, frase, punta):
        self.assertEqual(punta, self.su_github())
        self.assertFalse(self.guardia().conto["usato"])
        self.assertEqual(1, len(self.avvisi), self.avvisi)
        self.assertIn(frase, self.avvisi[0][1])
        self.assertIn("Non ho toccato main", self.avvisi[0][1])

    def test_registro_rotto(self):
        strana = self.strana()
        self.giro()
        self.catena.registro.write_bytes(self.catena.registro.read_bytes()[:-200])
        for _ in range(2):
            self.assertIn("Fermo: al registro mancano", self.giro(rm.PAZIENZA))
        self.resta("Le entrate sono chiuse", strana)
        self.assertTrue(self.catena.ferme())
        self.assertEqual(1, self.comando("riapri", "--conferma", "RIAPRI")[0])

    def test_storia_riscritta_nei_due_posti(self):
        self.giro()
        for foglio in (self.catena.registro, self.catena.copia):
            foglio.write_bytes(b"".join(foglio.read_bytes().splitlines(keepends=True)[:2]))
        self.assertIn("non è più quella di prima", self.giro())
        self.resta("La riga 4", self.main)

    def test_copia_sparita_con_la_sua_cartella(self):
        self.catena.copia.unlink()
        self.catena.copia.parent.rmdir()
        self.giro()
        self.resta("Non riesco a chiudere le entrate", self.main)

    def test_portiere_spento_o_fermo(self):
        strana = self.strana()
        self.giro()
        (self.portiere / portiere_progetto.ACCESO).unlink()
        self.assertIn("il portiere è spento", self.giro(rm.PAZIENZA))
        self.resta("il portiere è spento", strana)
        (self.portiere / portiere_progetto.ACCESO).touch()
        guardia = self.guardia()
        guardia.adesso += rm.BATTITO + 1
        self.assertIn("non finisce un giro", rm.un_giro(guardia))

    def test_manca_la_chiave_della_firma(self):
        strana = self.strana()
        (self.cartella / rm.PUBBLICA).unlink()
        self.giro()
        self.resta("Manca la chiave che riconosce la firma", strana)

    def test_nessuna_versione_approvata(self):
        (self.cartella / rm.PUBBLICA).write_bytes(b"x")
        self.giudica()
        self.resta("nessuna versione approvata", self.main)

    def test_registro_ancora_vuoto(self):
        for foglio in (self.catena.registro, self.catena.copia):
            foglio.write_bytes(b"")
        self.giudica()
        self.resta("nessuna versione approvata", self.main)

    def test_sviluppo_si_guarda_e_basta(self):
        self.riga(rc.ARRIVO, self.sviluppo, self.sviluppo, dove=BASE)
        self.assertIn("quelli del registro", self.giro())
        self.riga(rc.ENTRATA, self.sviluppo, self.sviluppo, dove=BASE)
        nuova = self.salva({"tools/x.py": "z"}, "di nascosto", self.sviluppo)
        self.manda(nuova, BASE)
        self.giro()
        self.assertEqual([], self.avvisi)
        for _ in range(2):
            self.assertIn("che il portiere non ha portato", self.giro(rm.PAZIENZA))
        self.assertEqual(nuova, self.su_github(BASE))
        self.resta(nuova[:8], self.main)

    def test_solo_avvisi(self):
        (self.cartella / rm.MODO).write_text(rm.AVVISI)
        strana = self.strana()
        for _ in range(2):
            self.assertIn("ho solo avvisato", self.giudica() if not self.avvisi else self.giro())
        self.assertEqual((strana, "", ["main: versione senza il tuo sì"]), (self.su_github(), self.catena.ferme(), self.titoli()))
        self.assertIn("aiutante-rubato", self.avvisi[0][1])
        (self.cartella / rm.PUBBLICA).write_bytes(b"x")
        self.strana({"tools/a.py": "ladro = 2\n"})
        self.giro()
        self.assertIn("Sono acceso solo per gli avvisi", self.avvisi[-1][1])
        (self.cartella / rm.PUBBLICA).unlink()
        self.giro()
        self.assertEqual("", self.catena.ferme())

    def test_github_muto_si_dice_dopo_un_ora(self):
        self.giro()
        via = self.progetto.rename(self.radice / "via")
        self.assertIn("Non posso guardare", self.giro())
        self.assertEqual([], self.avvisi)
        self.giro(rm.BATTITO)
        self.giro(rm.BATTITO)
        self.assertEqual(["main: non riesco a guardare"], self.titoli())
        via.rename(self.progetto)
        self.assertIn("quelli del registro", self.giro())
        with mock.patch.object(rm, "_guarda_main", side_effect=OSError):
            self.assertIn("un controllo non risponde (OSError)", self.giro())


class IComandi(Scena):
    def test_accendi_stato_spegni_giro(self):
        self.comando("spegni")
        self.assertEqual((0, "Il ripristino è spento.\n"), self.comando("stato"))
        self.assertEqual((0, "Acceso solo per gli avvisi: non tocca niente.\n"), self.comando("accendi", "avvisi"))
        self.assertEqual((0, "Acceso solo per gli avvisi.\n"), self.comando("stato"))
        self.assertIn("serve la conferma", self.comando("accendi", "vero")[1])
        self.assertIn("lo fa solo Titolare", self.comando("accendi", "vero", "--conferma", "RIPRISTINA", claude=True)[1])
        self.assertEqual(rm.AVVISI, self.guardia().modo)
        self.assertEqual((0, "Acceso davvero. Il conto è a zero.\n"), self.comando("accendi", "vero", "--conferma", "RIPRISTINA"))
        (self.cartella / rm.CONTO).unlink()
        self.assertIn("Il conto è già usato", self.comando("accendi", "vero", "--conferma", "RIPRISTINA")[1])
        self.assertIn("quelli del registro", self.comando("giro")[1])
        with portiere_progetto._da_solo(self.cartella):
            self.assertEqual((0, "Un altro giro sta già lavorando.\n"), self.comando("giro"))
        (self.cartella / rm.PUBBLICA).unlink()
        self.assertEqual((1, f"NON FATTO: {rm.SENZA_FIRMA}\n"), self.comando("accendi", "avvisi"))
        self.assertEqual(1, self.comando("boh")[0])

    def test_avvio(self):
        with mock.patch.object(sys, "argv", ["ripristino_main", "boh"]), contextlib.redirect_stderr(io.StringIO()), \
                warnings.catch_warnings(), self.assertRaises(SystemExit) as uscita:
            warnings.simplefilter("ignore")
            runpy.run_module("tools.ripristino_main", run_name="__main__")
        self.assertEqual(1, uscita.exception.code)


class Aiutante:
    """GitHub finto per la chiave."""

    numero = "42"

    def __init__(self):
        self.domande = []
        self.posto = {"id": 7, "permissions": {**rm.PERMESSI, "metadata": "read"}, "repository_selection": "selected"}
        self.mosse = [{"after": "a" * 40, "actor": {"login": "ladro[bot]"}}]

    def domanda(self, metodo, percorso, permesso="", dati=None):
        self.domande.append((metodo, percorso, dati))
        return {"token": "gettone"} if "access_tokens" in percorso else self.mosse if "activity" in percorso else self.posto

    def _json(self, risposta, *_buoni, altrimenti):
        return risposta


class LaChiave(Scena):
    def setUp(self):
        super().setUp()
        self.aiutante = Aiutante()
        pezzo = mock.patch.object(portiere_progetto, "_aiutante", return_value=self.aiutante)
        pezzo.start()
        self.addCleanup(pezzo.stop)

    def test_permesso_piccolo_e_buttato(self):
        guardia = rm._vero(self.cartella)
        for cosa, attesi in (("read", {"contents": "read"}), ("write", rm.PERMESSI)):
            with guardia.permesso(PRIVATO, cosa) as chiave:
                self.assertEqual("gettone", chiave)
            self.assertEqual({"repositories": [PRIVATO.split("/")[1]], "permissions": attesi}, self.aiutante.domande[-2][2])
            self.assertEqual("DELETE", self.aiutante.domande[-1][0])

    def test_chi_e_stato_lo_dice_github(self):
        guardia = rm._vero(self.cartella)
        self.assertEqual(("ladro[bot]", ""), (guardia.chi_e_stato("a" * 40), guardia.chi_e_stato("b" * 40)))
        self.aiutante.mosse = [{}]
        self.assertEqual("", guardia.chi_e_stato("a" * 40))

    def test_prova(self):
        rm._vero(self.cartella).prova_chiave()
        numero = self.portiere / "chiavi" / portiere_progetto.NUMERO
        numero.parent.mkdir()
        numero.write_text("41\n")
        rm.prova(self.aiutante, self.portiere)
        numero.write_text("42\n")
        with self.assertRaisesRegex(NonPronto, "la stessa chiave del portiere"):
            rm.prova(self.aiutante, self.portiere)
        numero.unlink()
        for cambi, frase in (({"repository_selection": "all"}, "tutti i progetti"),
                             ({"permissions": {**rm.PERMESSI, "issues": "write"}}, "i permessi"), ({"permissions": {"contents": "write"}}, "i permessi")):
            buono = dict(self.aiutante.posto)
            self.aiutante.posto |= cambi
            with self.assertRaisesRegex(NonPronto, frase):
                rm.prova(self.aiutante, self.portiere)
            self.aiutante.posto = buono


if __name__ == "__main__":
    unittest.main()
