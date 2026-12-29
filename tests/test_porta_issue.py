"""O13: una issue del proprietario diventa un ordine in fila, una volta sola. Tutto il resto non fa partire niente."""
import contextlib
import fcntl
import io
import json
import re
import runpy
import subprocess
import sys
import tempfile
import unittest
import urllib.parse
from datetime import datetime
from pathlib import Path
from unittest import mock

from tools import esito_ripreso, fila_prossimo, percorsi_ordini, porta_issue as p
from tools.controlli_pubblici import REPO_COPIA, REPO_PRIVATO

PADRONE = REPO_PRIVATO.split("/")[0]
ADESSO = datetime(2026, 12, 29, 20, 0)
ORDINE = """SCOPO: salutare chi apre la pagina.
SPIEGAZIONE SEMPLICE: Oggi la pagina non saluta. Questa modifica serve per salutare chi la apre.
PARTE TECNICA (per la casa): nel file tools/saluto.py la funzione saluta_tutti() ritorna «ciao».
Criterio di accettazione: la prova tests/test_saluto.py è verde.
Non modificare altri file.
"""
FINTA = "sk-" + "finta0" * 8
SESSIONE = "Ai-Software-House-20261229-200000"
APPROVATO = f"✅ approvato dopo 2 cicli (sessione '{SESSIONE}')"


class GitHubFinto:
    """Risponde come `gh api`. `cade_alla`: quella chiamata (contata da 1) fallisce, le altre funzionano."""

    def __init__(self):
        self.issue, self.richieste, self.etichette = {}, {}, ["bug"]
        self.privato, self.cade_alla, self.chiamate, self.comandi = True, 0, 0, []

    def apri(self, numero, corpo=ORDINE, autore=PADRONE, etichettata_da=PADRONE, editor=None, etichette=(p.PER_LA_CASA,)):
        self.issue[numero] = {"corpo": corpo, "autore": autore, "da": etichettata_da, "editor": editor,
                              "etichette": list(etichette), "commenti": [], "aperta": True}

    def __call__(self, comando, input=None, **_opzioni):  # noqa: A002 - il nome è quello di subprocess.run
        self.chiamate += 1
        self.comandi.append(comando)
        if self.chiamate == self.cade_alla:
            return subprocess.CompletedProcess(comando, 1, "", "rete caduta")
        metodo = comando[comando.index("-X") + 1] if "-X" in comando else "GET"
        esito = self.rispondi(comando[2], metodo, json.loads(input) if input else {})
        return subprocess.CompletedProcess(comando, 0, "" if esito is None else json.dumps(esito), "")

    def rispondi(self, indirizzo, metodo, dati):
        if indirizzo == "graphql":
            return {"data": {"repository": self.progetto(dati["variables"])}}
        percorso, _, domanda = indirizzo.removeprefix(f"repos/{REPO_PRIVATO}/").partition("?")
        chiesto = urllib.parse.parse_qs(domanda)
        parti = percorso.split("/")
        if parti[0] == "labels":
            if metodo == "POST":
                return self.etichette.append(dati["name"])
            return [{"name": e} for e in self.etichette]
        if parti[0] == "pulls":
            return self.pulls(parti, metodo, dati, chiesto)
        issue = self.issue[int(parti[1])]
        if len(parti) == 2:
            issue["aperta"] = dati["state"] != "closed"
            return None
        if parti[2] == "comments":
            if metodo == "POST":
                return issue["commenti"].append(dati["body"])
            inizio = (int(chiesto["page"][0]) - 1) * 100
            return [{"body": c} for c in issue["commenti"][inizio:inizio + 100]]
        if metodo == "POST":
            issue["etichette"] += dati["labels"]
        elif metodo == "DELETE":
            issue["etichette"].remove(urllib.parse.unquote(parti[3]))
        return [{"name": e} for e in issue["etichette"]]

    def pulls(self, parti, metodo, dati, chiesto):
        if len(parti) == 1:
            return [r for r in self.richieste.values() if chiesto["head"] == [f"{PADRONE}:{r['ramo']}"]]
        richiesta = self.richieste[int(parti[1])]
        if metodo == "PATCH":
            richiesta["body"] = dati["body"]
        return richiesta

    def progetto(self, variabili):
        assert (variabili["owner"], variabili["name"]) == tuple(REPO_PRIVATO.split("/"))
        if self.privato is None:
            return None
        return {"isPrivate": self.privato, "issues": {"nodes": [
            {"number": n, "body": i["corpo"], "author": i["autore"] and {"login": i["autore"]},
             "lastEditedAt": i["editor"] and "2026-12-29T19:00:00Z",
             "editor": {"login": i["editor"]} if i["editor"] not in (None, "sparito") else None,
             "labels": {"nodes": [{"name": e} for e in i["etichette"]]},
             "timelineItems": {"nodes": [{"actor": {"login": PADRONE}, "label": {"name": "bug"}}]
                               + ([{"actor": {"login": i["da"]}, "label": {"name": p.PER_LA_CASA}}] if i["da"] else [])}}
            for n, i in self.issue.items() if i["aperta"] and p.PER_LA_CASA in i["etichette"]]}}

    def richiesta(self, numero, stato="open", unita=None, corpo="Cosa cambia"):
        self.richieste[numero] = {"number": numero, "state": stato, "merged_at": unita, "body": corpo,
                                  "ramo": f"ai-house/{SESSIONE}"}


class Base(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.riparti(Path(cartella.name))
        self.carico = self.enterContext(mock.patch.object(p.load_guard, "busy_reason", return_value=None))

    def riparti(self, base):
        self.runs = Path(base) / "runs"
        self.ordini = self.runs / "cotti-ordini"
        self.ordini.mkdir(parents=True)
        self.github = GitHubFinto()

    def giro(self, repo=REPO_PRIVATO):
        return p.giro(p.Porta(self.runs, repo, self.github, ADESSO))

    def fila(self):
        file = self.ordini / p.FILA
        return file.read_text(encoding="utf-8").splitlines() if file.exists() else []

    def stato_fila(self, *righe):
        with (self.ordini / p.STATO_FILA).open("a", encoding="utf-8") as registro:
            registro.writelines(f"{r}\n" for r in righe)

    def diario(self):
        file = self.runs / p.DIARIO
        return file.read_text(encoding="utf-8") if file.exists() else ""

    def stati(self, numero=7):
        return [e for e in self.github.issue[numero]["etichette"] if e in p.STATI]

    def commenti(self, numero=7):
        return self.github.issue[numero]["commenti"]


class DallaIssueAllaFila(Base):
    def test_la_issue_del_proprietario_diventa_un_ordine_solo(self):
        self.github.apri(7, corpo=ORDINE.replace("\n", "\r\n") + "\x07")
        for _ in range(3):
            self.assertEqual(self.giro(), [])
        self.assertEqual(self.fila(), ["issue-7.txt"])
        self.assertEqual((self.ordini / "issue-7.txt").read_text(encoding="utf-8"), ORDINE)
        self.assertEqual(self.stati(), [p.PRONTA])
        self.assertEqual(len(self.commenti()), 1)
        self.assertIn(p.PER_LA_CASA, self.github.issue[7]["etichette"])

    def test_la_fila_della_casa_sa_leggere_quella_riga(self):
        self.github.apri(7)
        self.giro()
        self.assertEqual(fila_prossimo.prossimo(self.fila(), []), "issue-7.txt")
        self.assertEqual(fila_prossimo.nome_ordine("issue-7.txt"), p.nome_ordine(7))
        self.assertFalse((self.ordini / "fila.txt").exists())  # la fila di sempre non si tocca

    def test_strada_intera_fino_alla_issue_chiusa(self):
        self.github.apri(7)
        self.giro()
        self.stato_fila("issue-7: avviato 2026-12-29 20:01:00")
        self.giro()
        self.assertEqual(self.stati(), [p.IN_LAVORAZIONE])
        self.stato_fila(f"issue-7: finito 2026-12-29 20:30:00 {APPROVATO}")
        self.github.richiesta(90)
        self.giro()
        self.assertEqual(self.stati(), [p.RICHIESTA_PRONTA])
        self.assertIn("#90", self.commenti()[-1])
        self.assertIn("Closes #7", self.github.richieste[90]["body"])
        self.assertIn("Cosa cambia", self.github.richieste[90]["body"])
        self.github.richiesta(90, "closed", "2026-12-29T21:00:00Z", self.github.richieste[90]["body"])
        self.giro()
        self.assertFalse(self.github.issue[7]["aperta"])
        self.assertEqual(self.github.richieste[90]["body"].count("Closes #7"), 1)
        self.assertEqual(len(self.commenti()), 4)
        self.github.issue[7]["aperta"] = True  # riaperta: non riparte
        prima = self.github.chiamate
        self.giro()
        self.assertEqual((self.github.chiamate - prima, self.fila()), (1, ["issue-7.txt"]))

    def test_caduta_in_ogni_punto_nessun_doppione(self):
        def tutto(cade_alla):
            self.github.cade_alla = cade_alla
            self.github.apri(7)
            self.github.richiesta(90)
            for riga in (None, "issue-7: avviato 2026-12-29 20:01:00", f"issue-7: finito 2026-12-29 20:30:00 {APPROVATO}"):
                if riga:
                    self.stato_fila(riga)
                for _ in range(2):  # il secondo giro ripara quello caduto
                    with contextlib.suppress(p.Fermo):
                        self.giro()
            return self.fila(), self.stati(), [c.split("\n")[0] for c in self.commenti()], self.github.richieste[90]["body"]

        atteso = tutto(0)
        self.assertEqual((atteso[0], atteso[1], len(atteso[2])), (["issue-7.txt"], [p.RICHIESTA_PRONTA], 3))
        chiamate = self.github.chiamate
        self.assertGreater(chiamate, 15)
        for n in range(1, chiamate + 1):
            with self.subTest(cade_alla=n), tempfile.TemporaryDirectory() as cartella:
                self.riparti(cartella)
                self.assertEqual(tutto(n), atteso)

    def test_cade_fra_ordine_e_riga_o_perde_il_registro(self):
        self.github.apri(7)
        vera = p._sostituisci
        with mock.patch.object(p, "_sostituisci", side_effect=lambda f, t: vera(f, t) if f.name != p.FILA else self.cade()):
            self.assertEqual(len(self.giro()), 1)
        self.assertTrue((self.ordini / "issue-7.txt").exists())
        self.assertEqual(self.fila(), [])
        self.giro()
        (self.runs / p.REGISTRO).unlink()
        self.giro()
        self.assertEqual((self.fila(), len(self.commenti())), (["issue-7.txt"], 1))
        (self.runs / p.REGISTRO).unlink()
        (self.ordini / p.FILA).unlink()
        self.stato_fila("issue-7: avviato 2026-12-29 20:01:00")
        self.giro()
        self.assertEqual((self.fila(), self.stati()), ([], [p.IN_LAVORAZIONE]))

    def cade(self):
        raise OSError("disco pieno")

    def altro_computer(self):
        """Stesso GitHub, cartella runs nuova: come passare dal Mac a Oracle."""
        cartella, github = tempfile.TemporaryDirectory(), self.github
        self.addCleanup(cartella.cleanup)
        self.riparti(Path(cartella.name))
        self.github = github

    def test_su_un_altro_computer_un_lavoro_gia_partito_non_riparte(self):
        avviata = "issue-7: avviato 2026-12-29 20:01:00"
        bocciata = "issue-7: finito 2026-12-29 20:30:00 ❌ non approvato"
        casi = {p.IN_LAVORAZIONE: [avviata], p.RICHIESTA_PRONTA: [avviata, f"issue-7: finito x {APPROVATO}"],
                p.FERMA: [avviata, bocciata, avviata, bocciata]}
        for stato, righe in casi.items():
            with self.subTest(stato):
                self.altro_computer()
                self.github = GitHubFinto()
                self.github.apri(7)
                self.github.richiesta(90)
                self.giro()
                self.stato_fila(*righe)
                self.giro()
                self.assertEqual(self.stati(), [stato])
                detti = list(self.commenti())
                self.altro_computer()
                self.assertEqual((self.giro(), self.giro()), ([], []))
                self.assertEqual((self.fila(), self.stati(), self.commenti()), ([], [stato], detti))
                self.assertFalse((self.ordini / "issue-7.txt").exists())
                self.assertEqual(self.diario().count(p.PARTITA_ALTROVE), 1)

    def test_basta_l_etichetta_messa_dall_altro_computer(self):
        self.github.apri(7, etichette=(p.PER_LA_CASA, p.IN_LAVORAZIONE))
        self.giro()
        self.assertEqual((self.fila(), self.commenti()), ([], []))

    def test_su_un_altro_computer_un_lavoro_mai_partito_parte(self):
        (self.runs / p.INTERRUTTORE).write_text("fermo", encoding="utf-8")
        self.github.apri(7)
        self.github.apri(8, corpo="Vorrei una pagina che serve per salutare")
        self.giro()
        self.github.issue[8].update(corpo=ORDINE, editor=PADRONE)
        self.altro_computer()
        self.giro()
        self.assertEqual(self.fila(), ["issue-7.txt", "issue-8.txt"])

    def test_registro_rovinato_non_parte_niente(self):
        self.github.apri(7)
        for testo in ("{", "[]", '{"issue": {"7": {"boh": 1}}, "rifiuti": {}}'):
            (self.runs / p.REGISTRO).write_text(testo, encoding="utf-8")
            with self.subTest(testo), self.assertRaises(p.Fermo):
                self.giro()
        self.assertEqual((self.fila(), self.github.chiamate), ([], 0))

    def test_tetto_e_carico(self):
        for n in range(1, p.TETTO + 2):
            self.github.apri(n)
        self.carico.return_value = "carico alto"
        self.giro()
        self.assertEqual((self.fila(), self.stati(1)), ([], [p.PRONTA]))
        self.carico.return_value = None
        self.giro()
        self.assertEqual(self.fila(), [f"issue-{n}.txt" for n in range(1, p.TETTO + 1)])
        self.stato_fila("issue-1: finito 2026-12-29 20:30:00 ✅ non serve più")
        self.giro()
        self.assertEqual(len(self.fila()), p.TETTO + 1)
        self.assertEqual(self.stati(1), [p.FERMA])

    def test_un_errore_su_una_issue_non_ferma_le_altre(self):
        self.github.apri(1)
        self.github.apri(2)
        self.github.cade_alla = 2
        self.assertEqual(len(self.giro()), 1)
        self.assertEqual(self.stati(2), [p.PRONTA])


class ChiPuoAprire(Base):
    def test_solo_il_proprietario(self):
        casi = {1: {"autore": "altro"}, 2: {"autore": None}, 3: {"etichettata_da": "altro"}, 4: {"etichettata_da": None},
                5: {"editor": "altro"}, 6: {"editor": "sparito"}}
        for numero, dati in casi.items():
            self.github.apri(numero, **dati)
        self.giro()
        self.giro()
        self.assertEqual(self.fila(), [])
        for numero in casi:
            with self.subTest(numero):
                self.assertEqual((self.stati(numero), self.commenti(numero)), ([], []))
                self.assertEqual(self.diario().count(f"issue #{numero} ignorata"), 1)

    def test_testo_corretto_dal_proprietario_e_nome_con_maiuscole(self):
        self.github.apri(7, autore=PADRONE.upper(), editor=PADRONE)
        self.giro()
        self.assertEqual(self.fila(), ["issue-7.txt"])

    def test_mai_dalla_copia_pubblica_o_da_un_progetto_non_privato(self):
        self.github.apri(7)
        with self.assertRaisesRegex(p.Fermo, "non è il progetto della casa"):
            self.giro(REPO_COPIA)
        self.assertEqual(self.github.chiamate, 0)
        for privato in (False, None):
            self.github.privato = privato
            with self.subTest(privato), self.assertRaisesRegex(p.Fermo, "non è un progetto privato"):
                self.giro()
        self.assertEqual(self.fila(), [])

    def test_senza_etichetta_o_solo_per_claude_non_parte(self):
        self.github.apri(1, etichette=())
        self.github.apri(2, etichette=(p.PER_CLAUDE,))
        self.assertEqual((self.giro(), self.fila(), self.commenti(1), self.commenti(2)), ([], [], [], []))


class TestoNonValido(Base):
    def test_dice_il_motivo_e_rilegge_dopo_la_correzione(self):
        self.github.apri(7, corpo="Vorrei una pagina che serve per salutare")
        self.giro()
        self.giro()
        self.assertEqual((self.stati(), self.fila(), len(self.commenti())), ([p.NON_VALIDA], [], 1))
        self.assertIn("PARTE TECNICA", self.commenti()[0])
        self.github.issue[7].update(corpo=ORDINE, editor=PADRONE)
        self.giro()
        self.assertEqual((self.stati(), self.fila()), ([p.PRONTA], ["issue-7.txt"]))

    def test_i_controlli_valgono_anche_con_la_cartella_degli_ordini_nuova(self):
        self.ordini = self.runs / percorsi_ordini.NOME_NUOVO
        self.ordini.mkdir()
        self.github.apri(1, corpo="Vorrei una pagina che serve per salutare")
        self.github.apri(2)
        self.giro()
        self.assertEqual((self.stati(1), self.fila()), ([p.NON_VALIDA], ["issue-2.txt"]))

    def test_corpo_vuoto_e_due_etichette(self):
        self.github.apri(1, corpo=None)
        self.github.apri(2, etichette=(p.PER_LA_CASA, p.PER_CLAUDE))
        self.giro()
        self.assertEqual((self.stati(1), self.stati(2)), ([p.NON_VALIDA], [p.NON_VALIDA]))
        self.assertIn("lasciane una sola", self.commenti(2)[0])

    def test_nessuna_chiave_e_nessun_pezzo_della_issue_nei_commenti(self):
        self.github.apri(1, corpo=ORDINE + FINTA)
        self.github.apri(2, corpo=ORDINE + "Cambia tools/il mio segreto.py e /home/u/progetto")
        self.github.apri(3)
        self.giro()
        self.stato_fila("issue-3: avviato x", f"issue-3: finito 2026-12-29 20:30:00 ❌ {FINTA} /home/u/x",
                        "issue-3: avviato x", f"issue-3: finito 2026-12-29 20:40:00 ❌ {FINTA} /home/u/x")
        self.giro()
        self.assertEqual([self.stati(n) for n in (1, 2, 3)], [[p.NON_VALIDA], [p.NON_VALIDA], [p.FERMA]])
        self.assertIn("sembra una chiave", self.commenti(1)[0])
        detto = "".join(sum((self.commenti(n) for n in (1, 2, 3)), [])) + self.diario()
        for privato in (FINTA, "segreto", "/home/", str(self.runs)):
            self.assertNotIn(privato, detto)
        self.assertEqual(self.fila(), ["issue-3.txt"])


class CasaFerma(Base):
    MALE = ("a: finito 2026-12-08 05:00:00 ❌", "b: finito 2026-12-08 05:10:00 ❌", "c: finito 2026-12-08 05:20:00 ❌")

    def test_interruttore_spento_non_parte_niente(self):
        interruttore = self.runs / p.INTERRUTTORE
        self.github.apri(7)
        for byte in (b"fermo", b"", b"\xff\xfe"):
            interruttore.write_bytes(byte)
            self.giro()
            with self.subTest(byte):
                self.assertEqual((self.fila(), self.stati(), len(self.commenti())), ([], [p.FERMA], 1))
        self.assertIn("interruttore", self.commenti()[0])
        interruttore.write_text("Acceso\n", encoding="utf-8")
        self.giro()
        self.assertEqual((self.fila(), self.stati()), (["issue-7.txt"], [p.PRONTA]))

    def test_freno_scattato_resta_ferma_e_poi_riparte(self):
        self.github.apri(1)
        self.giro()
        self.stato_fila(*self.MALE)
        self.github.apri(2)
        self.giro()
        for numero in (1, 2):
            self.assertEqual(self.stati(numero), [p.FERMA])
            self.assertIn("freno", self.commenti(numero)[-1])
        self.assertEqual(self.fila(), ["issue-1.txt"])
        (self.runs / "freno-via-libera.txt").write_text("2026-12-29 19:00\n", encoding="utf-8")
        self.giro()
        self.assertEqual((self.stati(1), self.stati(2)), ([p.PRONTA], [p.PRONTA]))
        self.assertEqual(self.fila(), ["issue-1.txt", "issue-2.txt"])
        self.assertEqual((len(self.commenti(1)), len(self.commenti(2))), (2, 2))


class ComeFinisce(Base):
    def finisce(self, esito=APPROVATO):
        self.github.apri(7)
        self.giro()
        self.stato_fila("issue-7: avviato 2026-12-29 20:01:00", f"issue-7: finito 2026-12-29 20:30:00 {esito}")
        self.giro()
        return self.commenti()[-1]

    def test_approvato_ma_senza_richiesta(self):
        self.assertIn("non trovo la sua richiesta", self.finisce())
        self.github.richiesta(90, corpo=None)
        self.giro()
        self.assertEqual(self.stati(), [p.RICHIESTA_PRONTA])

    def test_approvato_dopo_una_ripresa_fuori_dalla_fila(self):
        """La riga la scrive davvero tools/esito_ripreso.py: se cambia lì, qui si vede."""
        self.github.richiesta(90)
        self.github.apri(7)
        self.giro()
        self.stato_fila("issue-7: avviato 2026-12-29 20:01:00", "issue-7: finito 2026-12-29 20:30:00 ❌ interrotta")
        with mock.patch.object(esito_ripreso, "da_segnare", return_value=[("issue-7", SESSIONE)]):
            self.assertEqual(esito_ripreso.registra(self.ordini / p.STATO_FILA), ["issue-7"])
        self.giro()
        self.assertEqual(self.stati(), [p.RICHIESTA_PRONTA])
        self.assertIn("Closes #7", self.github.richieste[90]["body"])

    def test_richiesta_chiusa_senza_unirla(self):
        self.github.richiesta(90, "closed")
        self.assertIn("#90 è stata chiusa senza unirla", self.finisce())
        self.assertEqual(self.stati(), [p.FERMA])

    def test_un_tentativo_andato_male_torna_pronta_due_la_fermano(self):
        self.finisce("❌ non approvato")
        self.assertEqual(self.stati(), [p.PRONTA])
        self.stato_fila("issue-7: avviato 2026-12-29 21:01:00", "issue-7: finito 2026-12-29 21:30:00 ❌ non approvato")
        self.giro()
        self.assertEqual(self.stati(), [p.FERMA])
        self.assertIn("non ci è riuscita", self.commenti()[-1])

    def test_piu_di_cento_commenti(self):
        self.github.apri(7)
        self.giro()
        segno = self.commenti().pop()
        self.commenti().extend(["ciao"] * 150 + [segno])
        (self.runs / p.REGISTRO).unlink()
        self.giro()
        self.assertEqual(len(self.commenti()), 151)


class DalTerminale(Base):
    def lancia(self, *argomenti):
        fuori, errori = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(fuori), contextlib.redirect_stderr(errori):
            codice = p.main(list(argomenti), self.github, self.runs)
        return codice, fuori.getvalue(), errori.getvalue()

    def test_giro_verde_e_giro_con_errore(self):
        self.github.apri(7)
        self.assertEqual(self.lancia(), (0, "", ""))
        self.assertEqual(self.fila(), ["issue-7.txt"])
        self.github.cade_alla = self.github.chiamate + 1
        codice, _fuori, errori = self.lancia()
        self.assertEqual(codice, 1)
        self.assertIn("giro non riuscito", errori)
        self.assertIn("giro non riuscito", self.diario())

    def test_prepara_crea_solo_le_etichette_che_mancano(self):
        self.assertEqual(self.lancia("prepara")[0], 0)
        self.assertEqual(self.lancia("prepara")[0], 0)
        self.assertEqual(self.github.etichette, ["bug", *p.COLORI])

    def test_un_giro_per_volta(self):
        with (self.runs / p.LUCCHETTO).open("a", encoding="utf-8") as altro:
            fcntl.flock(altro, fcntl.LOCK_EX)
            codice, fuori, _errori = self.lancia()
        self.assertEqual((codice, self.github.chiamate), (0, 0))
        self.assertIn("già un giro", fuori)

    def test_parola_sbagliata(self):
        with mock.patch.object(sys, "argv", ["porta_issue", "boh"]), contextlib.redirect_stderr(io.StringIO()) as errori:
            with self.assertRaises(SystemExit) as uscita:
                runpy.run_path(p.__file__, run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)
        self.assertIn("Uso:", errori.getvalue())

    def test_etichette_e_domanda_a_github(self):
        self.assertEqual(set(p.COLORI), {*p.STATI, p.PER_LA_CASA, p.PER_CLAUDE})
        self.assertTrue(all(re.fullmatch("[0-9a-f]{6}", c) for c in p.COLORI.values()))
        self.assertEqual(p.DOMANDA.count("{"), p.DOMANDA.count("}"))


if __name__ == "__main__":
    unittest.main()
