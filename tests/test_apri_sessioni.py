"""O36: la sessione giusta parte da sola quando c'è posto; Claude si chiama una volta sola, e solo se una si blocca."""
import contextlib
import fcntl
import io
import json
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tests.github_dei_giri import INIZIO, GitHubFinto
from tools import apri_sessioni, load_guard, sessioni_scelta
from tools.verde_per_unire import NonLetto

FOGLIO = "# Sessione\n\n- **Modello:** Opus 5.6 (`claude-opus-5-6`), sforzo alto.\n"
MEZZORA = apri_sessioni.MUTA + 1


def git(cartella, *parole):
    return subprocess.run(["git", "-c", "user.name=p", "-c", "user.email=p@example.com", "-c", "commit.gpgsign=false", *parole],
                          cwd=cartella, check=True, capture_output=True, text=True).stdout.strip()


def sessione(nome, posto, ordini, file=(), **cambi):
    """I pezzi del grafo per una sessione: il suo nodo, i suoi ordini, i suoi file."""
    chi = f"sessione:{nome}"
    ordine = cambi.pop("ordine", {})
    nodi = [{"id": chi, "tipo": "sessione", "posto": posto, "puo_partire_adesso": True} | cambi]
    nodi += [{"id": f"ordine:{sigla}", "tipo": "ordine", "stato": "da fare"} | ordine for sigla in ordini]
    fili = [{"da": chi, "tipo": "esegue", "a": f"ordine:{sigla}"} for sigla in ordini]
    fili += [{"da": chi, "tipo": "tocca", "a": f"file:{nome_file}"} for nome_file in file]
    return nodi, fili


def risultato(testo="", **cambi):
    return json.dumps({"type": "result", "result": testo, "is_error": False, "permission_denials": []} | cambi)


class Banco(unittest.TestCase):
    """Un progetto finto con il ramo dei dati, un GitHub finto e un Claude finto."""

    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.casa, self.registri = self.base / "casa", self.base / "registri"
        self.origine = self.base / "origine.git"
        git(self.base, "init", "-q", "--bare", str(self.origine))
        git(self.base, "init", "-q", "-b", "cervello", str(self.casa))
        git(self.casa, "remote", "add", "origin", str(self.origine))
        self.github = GitHubFinto()
        self.adesso = INIZIO
        self.partite, self.richiami, self.avvisi = [], [], []
        self.telegram = True
        self.sistema = "mac"
        self.vive = []
        self.addCleanup(lambda: [chiave.close() for chiave in self.vive])
        self.enterContext(mock.patch.dict(os.environ, {"LOAD_GUARD_DIR": str(self.base / "coda")}))
        # le prove possono girare dentro una sessione di Claude, o dentro la coda: lì i posti (qui finti) non si prenderebbero
        for nome in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "LOAD_GUARD_OFF"):
            os.environ.pop(nome, None)
        self.occupato = self.enterContext(mock.patch.object(load_guard, "busy_reason", return_value=None))
        self.piano(sessione("L20", 2, ["O2"], ["tools/b.py"]), sessione("L10", 1, ["O1"], ["tools/a.py"]))

    def piano(self, *sessioni, fogli=None, grafo=None, si=True):
        dati = {"nodi": [n for nodi, _ in sessioni for n in nodi], "fili": [f for _, fili in sessioni for f in fili]}
        (self.casa / "cervello").mkdir(exist_ok=True)
        (self.casa / "sessioni").mkdir(exist_ok=True)
        (self.casa / "cervello" / "grafo.json").write_text(json.dumps(dati) if grafo is None else grafo, encoding="utf-8")
        for nome, testo in (fogli or {"L10": FOGLIO, "L20": FOGLIO.replace("opus", "sonnet").replace("alto", "medio")}).items():
            (self.casa / "sessioni" / f"{nome}.md").write_text(testo, encoding="utf-8")
        git(self.casa, "add", "cervello", "sessioni")
        git(self.casa, "commit", "-q", "--allow-empty", "-m", "dati")
        git(self.casa, "push", "-q", "origin", "HEAD:cervello")
        if si:
            self.approva()

    def approva(self):
        """Titolare ha detto sì a tutti i fogli di adesso."""
        giro = self.nuovo()
        giro.approvati = {foglio.stem: sessioni_scelta.impronta(foglio.read_text(encoding="utf-8")) for foglio in (self.casa / "sessioni").iterdir()}
        giro.salva()

    def esegui(self, comando, **scelte):
        if comando[0] != "bash":
            return self.github(comando, **scelte)
        self.assertEqual(comando[1:3], [str(self.casa / "tools" / "session_sync.sh"), "start"])
        cartella = self.casa / "work" / comando[3]
        cartella.mkdir(parents=True)
        (cartella / ".git").write_text("gitdir: x", encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout=f"{cartella}\n", stderr="")

    def manda(self, testo):
        if self.telegram:
            self.avvisi.append(testo)
        return self.telegram

    def perche(self, motivo, righe):
        self.richiami.append((motivo, righe))
        return "Perché sì."

    def nuovo(self, *_):
        return apri_sessioni.Giro(self.casa, self.registri, self.adesso, self.sistema, self.esegui, self.partite.append,
                                  self.perche, self.manda)

    def gira(self, dopo=0.0, **scelte):
        self.adesso += dopo
        giro = self.nuovo()
        apri_sessioni.un_giro(giro, **scelte)
        giro.spedisci()
        return "\n".join(giro.dette)

    def scrive(self, nome, *righe, fa=0.0):
        """La sessione ha scritto queste righe, l'ultima `fa` secondi fa."""
        registro = self.registri / apri_sessioni.CARTELLA / f"{nome}.jsonl"
        registro.write_text("\n".join(["parte", *righe]) + "\n", encoding="utf-8")
        os.utime(registro, (self.adesso - fa,) * 2)

    def tiene(self, nome):
        """La sessione è viva: qualcuno tiene la sua chiave."""
        chiave = open(self.registri / apri_sessioni.CARTELLA / f"{nome}.viva", "a", encoding="utf-8")
        fcntl.flock(chiave, fcntl.LOCK_EX)
        self.vive.append(chiave)
        return chiave

    def ricordo(self):
        return json.loads((self.registri / apri_sessioni.REGISTRO).read_text(encoding="utf-8"))

    def stato(self, nome="L10"):
        return self.ricordo()["sessioni"][nome]["stato"]


class Scelta(Banco):
    def test_parte_quella_giusta_con_il_modello_del_foglio(self):
        self.gira()
        self.assertEqual(self.partite, ["L10"])
        voce = self.ricordo()["sessioni"]["L10"]
        self.assertEqual((voce["modello"], voce["sforzo"], voce["ordini"]), ("claude-opus-5-6", "high", ["O1"]))
        self.assertTrue(voce["cartella"].endswith("work/l10-o1"))
        self.assertIn("O1, sessione L10: partita (claude-opus-5-6, sforzo high)", self.avvisi[0])

    def test_solo_una_e_mostra(self):
        self.assertIn("Aprirei L20 (O2) con claude-sonnet-5-6, sforzo medium", self.gira(solo="L20", mostra=True))
        self.assertEqual((self.partite, self.avvisi), ([], []))
        self.assertIn("Nessuna sessione può partire", self.gira(solo="L99"))
        self.piano(sessione("L10", 1, ["O1"], ["tools/a.py"], puo_partire_adesso=False), sessione("L20", 2, ["O2"], ["tools/b.py"]))
        self.assertIn("L10: non parte, nel piano non può partire adesso", self.gira(solo="L10"))
        self.gira(solo="L20")
        self.assertEqual(self.partite, ["L20"])

    def test_chi_non_parte_lascia_il_posto_alla_seconda(self):
        casi = {
            "in pausa": sessione("L10", 1, ["O1"], ["tools/a.py"], in_pausa=True),
            "non è il suo momento": sessione("L10", 1, ["O1"], ["tools/a.py"], puo_partire_adesso=False),
            "ordine in pausa": sessione("L10", 1, ["O1"], ["tools/a.py"], ordine={"in_pausa": True}),
            "ordine fatto": sessione("L10", 1, ["O1"], ["tools/a.py"], ordine={"stato": "fatto"}),
            "riservata": sessione("L10", 1, ["O1"], ["tools/a.py"], riservata=True),
            "ordine riservato": sessione("L10", 1, ["O1"], ["tools/a.py"], ordine={"riservato": True}),
            "sigla strana": sessione("L10", 1, ["O1; rm"], ["tools/a.py"]),
            "nome strano": sessione("L10;x", 1, ["O1"], ["tools/a.py"]),
        }
        for nome, prima in casi.items():
            with self.subTest(nome):
                self.piano(prima, sessione("L20", 2, ["O2"], ["tools/b.py"]))
                self.assertIn("Aprirei L20", self.gira(mostra=True))

    def test_il_foglio_deve_esserci_e_dire_un_modello_scelto(self):
        for testo in ("niente", FOGLIO.replace("5-6", "5-5"), FOGLIO.replace("alto", "enorme"), FOGLIO + FOGLIO):
            with self.subTest(testo):
                self.piano(sessione("L10", 1, ["O1"], ["tools/a.py"]), fogli={"L10": testo})
                self.assertIn("manca il suo foglio", self.gira(mostra=True))

    def test_gia_aperta_altrove(self):
        def ramo():
            git(self.casa, "push", "-q", "origin", "HEAD:refs/heads/ai/l10-altro")

        def copia():
            git(self.casa, "push", "-q", "origin", ":refs/heads/ai/l10-altro")
            (self.casa / "work" / "l10-vecchia").mkdir(parents=True)

        def richiesta():
            (self.casa / "work" / "l10-vecchia").rmdir()
            self.github.richiesta(5, "ai/l10-tema")
            self.github.file[5] = [{"filename": "docs/x.md"}]

        for prepara in (ramo, copia, richiesta):
            with self.subTest(prepara.__name__):
                prepara()
                detto = self.gira(mostra=True)
                self.assertIn("L10: non parte, è già aperta", detto)
                self.assertIn("Aprirei L20", detto)

    def test_due_lavori_sullo_stesso_file_mai_insieme(self):
        self.github.richiesta(5, "ai/l5-tema")
        for toccato, chiesto in (({"filename": "tools/a.py"}, "tools/a.py"), ({"filename": "x", "previous_filename": "tools/a.py"}, "tools/a.py"),
                                 ({"filename": "docs/guida/x.md"}, "docs/")):
            with self.subTest(chiesto):
                self.github.file[5] = [toccato]
                self.piano(sessione("L10", 1, ["O1"], [chiesto]))
                self.assertIn(f"tocca {chiesto}", self.gira(mostra=True))

    def test_i_file_di_una_sessione_iniziata_restano_suoi(self):
        insieme = (sessione("L10", 1, ["O1"], ["tools/a.py"]), sessione("L20", 2, ["O2"], ["tools/a.py"]))

        def domanda():
            self.scrive("L10", risultato("DOMANDA PER TITOLARE: rosso o blu?"))

        def bloccata():
            self.scrive("L10")

        for ferma, stato in ((domanda, "domanda"), (bloccata, "bloccata")):
            with self.subTest(stato):
                self.piano(*insieme)
                ricordo = self.ricordo()
                ricordo["sessioni"] = {}
                (self.registri / apri_sessioni.REGISTRO).write_text(json.dumps(ricordo), encoding="utf-8")
                for resto in (self.casa / "work").glob("*/.git"):
                    resto.unlink()
                    resto.parent.rmdir()
                self.partite.clear()
                self.gira()
                ferma()
                self.assertIn("L20: non parte, tocca tools/a.py", self.gira(600))
                self.assertEqual((self.partite, self.stato()), (["L10"], stato))
        self.piano(sessione("L10", 0, ["O1"], ["tools/a.py"], ordine={"stato": "fatto"}), insieme[1])
        self.gira(600)  # quando l'ordine è fatto il file torna libero
        self.assertEqual(self.partite, ["L10", "L20"])

    def test_i_file_di_un_thread_con_il_solo_ramo(self):
        self.piano(sessione("L10", 1, ["O1"], ["tools/a.py"]), sessione("L20", 2, ["O2"], ["tools/a.py"]), sessione("L30", 3, ["O3"]),
                   fogli={nome: FOGLIO for nome in ("L10", "L20", "L30")})
        git(self.casa, "push", "-q", "origin", "HEAD:refs/heads/ai/l10-o1")
        detto = self.gira()
        self.assertIn("L20: non parte, tocca tools/a.py", detto)
        self.assertIn("L30: non parte, il piano non dice", detto)
        self.assertEqual(self.partite, [])

    def test_senza_elenco_dei_file_parte_solo_se_non_c_e_altro(self):
        self.piano(sessione("L10", 1, ["O1"]))
        self.assertIn("Aprirei L10", self.gira(mostra=True))
        self.github.richiesta(5, "ai/l5-tema")
        self.assertIn("non dice quali file", self.gira(mostra=True))

    def test_se_non_si_legge_non_si_apre(self):
        def troppi():
            self.github.guasti.clear()
            self.github.richiesta(5, "ai/l5-tema")
            self.github.file[5] = [{"filename": "x"}] * 100 * sessioni_scelta.PAGINE

        for prepara in (lambda: self.github.guasti.add("pulls?"), troppi, lambda: self.github.richieste.append({"number": 1}),
                        lambda: self.piano(grafo="{}"), lambda: self.piano(grafo="non json"),
                        lambda: (git(self.casa, "rm", "-q", "cervello/grafo.json"), git(self.casa, "commit", "-q", "-m", "x"),
                                 git(self.casa, "push", "-q", "origin", "HEAD:cervello"))):
            prepara()
            with self.assertRaises(NonLetto):
                self.gira()
            if len(self.github.richieste) == 2:
                self.github.richieste.clear()
        self.assertEqual(self.partite, [])

    def test_senza_il_si_non_parte_e_lo_chiede_una_volta(self):
        giro = self.nuovo()
        giro.approvati = {}
        giro.salva()
        self.gira()
        self.gira(600)
        self.assertEqual((self.partite, len(self.avvisi)), ([], 1))
        self.assertIn("2 sessioni pronte aspettano il tuo sì: L10, L20", self.avvisi[0])
        self.piano(sessione("L10", 1, ["O1"], ["tools/a.py"]), fogli={"L10": FOGLIO + "\n"}, si=False)
        self.gira(600)  # il foglio è cambiato: si richiede
        self.assertEqual((self.partite, len(self.avvisi)), ([], 2))

    def test_foglio_cambiato_dopo_il_si(self):
        self.piano(sessione("L10", 1, ["O1"], ["tools/a.py"]), fogli={"L10": FOGLIO + "\nAltro."}, si=False)
        self.assertIn("aspetta il sì", self.gira())
        self.assertEqual(self.partite, [])

    def test_approva(self):
        giro = self.nuovo()
        giro.approvati = {}
        self.piano(sessione("L10", 1, ["O1"], ["tools/a.py"]), fogli={"L10": FOGLIO + "### O1 · Titolo\nSCOPO: serve.\n"}, si=False)
        uscita = io.StringIO()
        with contextlib.redirect_stdout(uscita):
            apri_sessioni.approva(giro, lambda _: "no")
            self.assertEqual(giro.approvati, {})
            apri_sessioni.approva(giro, lambda _: " Sì ")
            apri_sessioni.approva(giro, self.fail)
            giro.approvati.clear()
            apri_sessioni.approva(giro, lambda _: "L10 L99")
            giro.approvati["L10"] = "un'altra impronta"
            apri_sessioni.approva(giro, lambda _: "sì")
        self.assertIn("O1 · Titolo\n  SCOPO: serve.", uscita.getvalue())
        self.assertIn("L10 (nuovo)", uscita.getvalue())
        self.assertIn("L10 (CAMBIATO dopo il tuo sì)", uscita.getvalue())
        self.assertIn("Nessun foglio nuovo", giro.dette[-3])
        self.assertEqual(list(giro.approvati), ["L10"])
        self.gira()
        self.assertEqual(self.partite, ["L10"])

    def test_nomi_delle_sessioni(self):
        for nome, atteso in {"ai/l10-x": "L10", "L10": "L10", "l010-x": "L10", "ai/l100": "L100", "ai/altro": None, "ai/l10x": None}.items():
            self.assertEqual(sessioni_scelta.sessione_di(nome), atteso, nome)


class Posti(Banco):
    def test_sul_mac_una_sola(self):
        self.gira()
        self.tiene("L10")
        self.scrive("L10")
        self.assertIn("i posti sono tutti presi (1 su 1)", self.gira(600))
        self.assertEqual(self.partite, ["L10"])

    def test_su_linux_tre_cose_contando_giri_e_prove(self):
        self.sistema = "linux"
        self.registri.mkdir(exist_ok=True)
        giri = self.registri / "ai-software-house-giri.json"
        giri.write_text(json.dumps({"1": {"lanciato": 1}, "2": {"lanciato": 1, "esito": "verde"}}), encoding="utf-8")
        with load_guard.slot("suite"):
            self.gira()
            self.assertEqual(self.partite, ["L10"])  # un giro e una suite: c'è il terzo posto
            self.tiene("L10")
            with load_guard.slot("sviluppo"):
                self.assertIn("(3 su 3)", self.gira(600))
        giri.write_text("{}", encoding="utf-8")
        self.gira(600)
        self.assertEqual(self.partite, ["L10", "L20"])

    def test_conta_i_posti_presi_da_altri(self):
        self.assertEqual(apri_sessioni._posti_presi(), 0)
        with open(load_guard._dir() / "pesante.0.lock", "a", encoding="utf-8") as posto:
            fcntl.flock(posto, fcntl.LOCK_EX)
            self.assertEqual(apri_sessioni._posti_presi(), 1)
        self.assertEqual(apri_sessioni._posti_presi(), 0)  # contare non li tiene occupati

    def test_al_massimo_cinque_richieste(self):
        for numero in range(1, 6):
            self.github.richiesta(numero, f"ai/l{numero}-x")
        self.assertIn("ci sono già 5 richieste", self.gira())
        self.github.richieste[0] |= {"head": {"ref": "sviluppo"}, "base": {"ref": "main"}}  # la promozione non occupa posti
        self.gira()
        self.assertEqual(self.partite, ["L10"])

    def test_una_viva_senza_richiesta_conta_nel_tetto(self):
        self.sistema = "linux"
        self.gira()
        self.tiene("L10")
        for numero in range(1, 5):
            self.github.richiesta(numero, f"ai/l{numero}-x")
        self.assertIn("ci sono già 5 richieste", self.gira(600))

    def test_computer_occupato(self):
        self.occupato.return_value = "carico alto"
        self.assertIn("Non apro niente: carico alto", self.gira())


class Seguire(Banco):
    def setUp(self):
        super().setUp()
        self.gira()
        self.avvisi.clear()
        self.piano(sessione("L10", 1, ["O1"], ["tools/a.py"]))  # così non ne parte un'altra

    def test_bloccata_un_richiamo_e_un_avviso(self):
        casi = {"morta": ([], "si è fermato a metà"),
                "permesso": ([risultato("fermo", permission_denials=[{"tool_name": "Bash"}, {"tool_name": "Bash"}])], "un permesso negato l'ha fermata (`Bash`)"),
                "errore": ([risultato("limite raggiunto", is_error=True)], "limite raggiunto"),
                "senza consegna": ([risultato("Fatto!"), "coda non json", "[1]"], "senza richiesta e senza biglietto")}
        for nome, (righe, atteso) in casi.items():
            with self.subTest(nome):
                self.richiami.clear()
                self.avvisi.clear()
                ricordo = self.ricordo()
                ricordo["esiti"] = []
                ricordo["sessioni"]["L10"] |= {"stato": "aperta", "richiamo": False}
                (self.registri / apri_sessioni.REGISTRO).write_text(json.dumps(ricordo), encoding="utf-8")
                self.scrive("L10", *righe)
                self.gira(600)
                self.gira(600)
                self.assertEqual(len(self.richiami), 1)
                self.assertEqual(self.richiami[0][1], ["parte", *righe])
                self.assertEqual(len(self.avvisi), 1)
                self.assertIn(atteso, self.avvisi[0])
                self.assertIn("Perché sì.", self.avvisi[0])
                self.assertEqual(self.stato(), "bloccata")

    def test_muta_un_avviso_e_poi_silenzio(self):
        chiave = self.tiene("L10")
        self.scrive("L10")
        self.gira(600)
        self.assertEqual(self.richiami, [])
        self.scrive("L10", fa=MEZZORA)
        self.gira()
        self.gira(600)
        self.assertEqual((len(self.richiami), len(self.avvisi), self.stato()), (1, 1, "muta"))
        self.assertIn("non scrive niente da 30 minuti", self.avvisi[0])
        chiave.close()
        self.gira(600)  # adesso è anche morta: è già stato detto
        self.assertEqual((len(self.richiami), len(self.avvisi), self.stato()), (1, 1, "bloccata"))

    def test_muta_senza_registro(self):
        self.tiene("L10")
        self.gira(MEZZORA)
        self.assertEqual(self.stato(), "muta")

    def test_muta_che_poi_consegna(self):
        chiave = self.tiene("L10")
        self.gira(MEZZORA)
        chiave.close()
        self.scrive("L10", risultato(f"{apri_sessioni.BIGLIETTO}\nfatto"))
        self.gira(600)
        self.assertEqual(self.stato(), "finita")
        self.assertIn("✅ O1, sessione L10: finita, senza richiesta", self.avvisi[-1])
        foglio = self.registri / apri_sessioni.CARTELLA / "L10-biglietto.md"
        self.assertIn("fatto", foglio.read_text(encoding="utf-8"))

    def test_finita_con_la_richiesta(self):
        self.github.richiesta(7, "ai/l10-o1")
        self.scrive("L10", risultato("ecco", permission_denials=[{"tool_name": "Bash"}]))
        self.gira(600)
        self.assertIn("finita, richiesta 7, da controllare con un'altra sessione", self.avvisi[0])
        self.assertEqual(self.richiami, [])

    def test_domanda_avviso_senza_richiamo(self):
        self.scrive("L10", risultato("Ho fatto metà.\n**DOMANDA PER TITOLARE:** rosso o blu?\n\nCiao"))
        self.scrive("L10", risultato("Ho fatto metà.\nDOMANDA PER TITOLARE: rosso o blu?\n\nCiao"))
        self.gira(600)
        self.assertEqual((self.richiami, self.stato()), ([], "domanda"))
        self.assertIn("rosso o blu?", self.avvisi[0])
        self.assertIn("claude --resume", self.avvisi[0])
        self.assertNotIn("Ciao", self.avvisi[0])

    def test_appena_aperta_sta_partendo(self):
        self.gira(60)
        self.assertEqual((self.stato(), self.avvisi), ("aperta", []))

    def test_dopo_un_riavvio_niente_doppioni(self):
        self.gira(600)  # il computer si è spento: nessuno tiene la chiave
        self.assertEqual((self.partite, self.stato()), (["L10"], "bloccata"))
        (self.casa / "work" / "l10-o1" / ".git").unlink()
        (self.casa / "work" / "l10-o1").rmdir()
        self.assertIn("L10: non parte, è già aperta", self.gira(600))
        self.assertEqual(self.partite, ["L10"])

    def test_spento_durante_la_copia_non_riparte_da_capo(self):
        self.piano(sessione("L20", 2, ["O2"], ["tools/b.py"]))
        (self.casa / "work" / "l10-o1" / ".git").unlink()
        ricordo = self.ricordo()
        ricordo["sessioni"] = {}
        (self.registri / apri_sessioni.REGISTRO).write_text(json.dumps(ricordo), encoding="utf-8")
        with mock.patch.object(apri_sessioni, "_copia", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.gira()
        self.assertEqual(self.stato("L20"), "aperta")
        self.gira(600)
        self.assertEqual((self.partite, self.stato("L20")), (["L10"], "bloccata"))

    def test_spento_durante_il_richiamo_non_richiama_due_volte(self):
        giro = self.nuovo()
        giro.adesso += 600
        giro.perche = mock.Mock(side_effect=KeyboardInterrupt)
        with self.assertRaises(KeyboardInterrupt):
            apri_sessioni.un_giro(giro)
        ricordo = self.ricordo()
        self.assertTrue(ricordo["sessioni"]["L10"]["richiamo"])

    def test_telegram_muto_si_riprova(self):
        self.telegram = False
        self.assertIn("riprovo al prossimo giro", self.gira(600))
        self.telegram = True
        self.gira(600)
        self.assertEqual(len(self.avvisi), 1)


class Freni(Banco):
    def test_il_foglio_spegne_subito(self):
        self.gira()
        for nome in apri_sessioni.FERME:
            with self.subTest(nome):
                foglio = self.casa / "runs" / nome
                foglio.parent.mkdir(exist_ok=True)
                foglio.touch()
                self.assertIn("sessioni-ferme", self.gira(600))
                foglio.unlink()
                self.assertEqual((self.richiami, self.partite[:1]), ([], ["L10"]))
                self.assertIn("non ha saputo dire il perché", self.avvisi[1])

    def test_tre_bloccate_di_fila(self):
        self.piano(*(sessione(f"L{n}", n, [f"O{n}"], [f"tools/{n}.py"]) for n in range(1, 6)), fogli={f"L{n}": FOGLIO for n in range(1, 6)})
        for _ in range(5):
            detto = self.gira(600)
        self.assertEqual(self.partite, ["L1", "L2", "L3"])
        self.assertIn("aspetto il via di Titolare", detto)
        self.assertEqual(sum("non ne apro altre" in avviso for avviso in self.avvisi), 1)
        with mock.patch.object(apri_sessioni, "casa_vera", return_value=self.casa), \
             mock.patch.object(apri_sessioni.sistema, "nome", return_value="mac"), \
             mock.patch.object(sys, "stdin", SimpleNamespace(isatty=lambda: True)), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(apri_sessioni.main(["riparti"], self.registri, self.nuovo), 0)
        self.gira(600)
        self.assertEqual(self.partite[-1], "L4")

    def test_copia_non_fatta(self):
        with mock.patch.object(self, "esegui", lambda comando, **scelte: SimpleNamespace(returncode=1, stdout="", stderr="rete giù")
                               if comando[0] == "bash" else self.github(comando, **scelte)):
            self.gira()
        self.assertEqual((self.partite, self.richiami, self.stato()), ([], [], "bloccata"))
        self.assertIn("rete giù", self.avvisi[0])


class ConClaude(Banco):
    """Un programma finto al posto di Claude."""

    def setUp(self):
        super().setUp()
        finto = self.base / "claude"
        finto.write_text(f"#!{sys.executable}\nimport json, os, sys\n"
                         "print(json.dumps({'type': 'result', 'result': json.dumps([sys.argv[1:], sys.stdin.read(), os.getcwd(), sorted(os.environ)])}))\n",
                         encoding="utf-8")
        finto.chmod(0o755)
        self.enterContext(mock.patch.object(apri_sessioni.spezzatore, "trova_claude", return_value=str(finto)))
        self.finto = finto
        self.enterContext(mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "x", "TELEGRAM_BOT_TOKEN": "x"}))


class Claude(ConClaude):
    """Il guscio e la chiamata."""

    def test_il_guscio_lancia_claude_con_le_protezioni_accese(self):
        self.gira()
        self.assertEqual(apri_sessioni.guscio("L10", self.registri), 0)
        parole, istruzioni, dove, ambiente = json.loads(apri_sessioni.leggi_fine(self.nuovo().righe("L10")).testo)
        self.assertEqual(parole[parole.index("--model") + 1], "claude-opus-5-6")
        self.assertEqual(parole[parole.index("--permission-mode") + 1], "auto")
        self.assertEqual(parole[parole.index("--permission-prompts") + 1], "none")
        for vietata in ("dangerously", "bypass", "disableAllHooks", "--settings", "--setting-sources", "--bare", "--restricted"):
            self.assertFalse([parola for parola in parole if vietata in parola], vietata)
        self.assertTrue(dove.endswith("work/l10-o1"))
        self.assertIn("ramo `ai/l10-o1`", istruzioni)
        self.assertIn("sempre un'altra sessione", istruzioni)
        self.assertIn("non scrivere mai un verde che non hai letto", istruzioni)
        self.assertIn("Non lanciare\n   giri pubblici", istruzioni)
        self.assertIn(FOGLIO, istruzioni)
        self.assertFalse({"ANTHROPIC_API_KEY", "TELEGRAM_BOT_TOKEN"} & set(ambiente))

    def test_il_guscio_non_parte_due_volte_e_non_inventa(self):
        self.gira()
        self.assertEqual(apri_sessioni.guscio("L99", self.registri), 2)
        foglio = self.registri / apri_sessioni.CARTELLA / "L10-foglio.md"
        foglio.write_text("un altro ordine", encoding="utf-8")
        self.assertEqual(apri_sessioni.guscio("L10", self.registri), 2)
        foglio.unlink()
        self.assertEqual(apri_sessioni.guscio("L10", self.registri), 2)
        foglio.write_text(FOGLIO, encoding="utf-8")
        self.tiene("L10")
        self.assertEqual(apri_sessioni.guscio("L10", self.registri), 1)

    def test_claude_non_c_e(self):
        self.gira()
        self.finto.unlink()
        self.assertEqual(apri_sessioni.guscio("L10", self.registri), 1)
        self.assertIn("Claude non parte", "\n".join(self.nuovo().righe("L10")))

    def test_la_chiamata_non_ha_attrezzi_e_legge_solo_la_coda(self):
        chiave = "ghp_" + "a1B2" * 9
        parole, testo, dove, ambiente = json.loads(json.loads(apri_sessioni.chiedi_perche("è morta", [f"riga {n}" for n in range(100)] + [chiave]))["result"])
        self.assertEqual(parole[parole.index("--tools") + 1], "")
        self.assertIn("è morta", testo)
        self.assertIn("riga 41\n", testo)
        self.assertNotIn("riga 40\n", testo)
        self.assertNotIn(chiave, testo)
        self.assertNotIn(str(self.casa), dove)
        self.assertNotIn("ANTHROPIC_API_KEY", ambiente)

    def test_la_chiamata_che_non_risponde(self):
        self.finto.unlink()
        self.assertEqual(apri_sessioni.chiedi_perche("x", []), "")
        self.assertEqual(apri_sessioni.chiedi_perche("x", [], lambda *_, **__: SimpleNamespace(returncode=1, stdout="no")), "")

    def test_avvio_staccato_dal_servizio(self):
        lanciati = []
        for gestore in ("launchd", "systemd"):
            apri_sessioni._avvia("L10", gestore, lambda comando, **scelte: lanciati.append((comando, scelte)))
        self.assertEqual(lanciati[0][0], [sys.executable, "-m", "tools.apri_sessioni", "guscio", "L10"])
        self.assertTrue(lanciati[0][1]["start_new_session"])
        self.assertEqual(lanciati[1][0][:2], ["systemd-run", "--user"])
        self.assertEqual(lanciati[1][0][-4:], lanciati[0][0][-4:])


class CasaFerma(ConClaude):
    """O45: con «Ferma tutto» non si apre e non si chiama nessuno; tutto riparte quando Titolare riaccende."""

    def interruttore(self, testo):
        (self.casa / "runs").mkdir(exist_ok=True)
        (self.casa / "runs" / "ferma-tutto.txt").write_text(testo, encoding="utf-8")

    def test_non_apre_niente_e_lo_dice_poi_riparte(self):
        for testo in ("spento\n2026-12-31 02:10:00\n", "", "boh"):  # un foglio che non si capisce vale «ferma»
            self.interruttore(testo)
            self.assertIn("casa ferma", self.gira(), testo)
        self.assertEqual(self.partite, [])
        self.assertNotIn("L10", self.ricordo()["sessioni"])
        self.interruttore("acceso\n")
        self.gira()
        self.assertEqual(self.partite, ["L10"])

    def test_una_bloccata_non_chiama_claude(self):
        self.gira()
        self.interruttore("spento\n")
        self.scrive("L10")
        self.gira(dopo=MEZZORA)
        self.assertEqual((self.stato(), self.richiami), ("bloccata", []))

    def test_quella_gia_aperta_aspetta_e_poi_lavora(self):
        self.gira()
        self.interruttore("spento\n")
        pause = []

        def dorme(secondi):
            pause.append(secondi)
            if len(pause) == apri_sessioni.LO_DICE_OGNI + 1:
                self.interruttore("acceso\n")

        with mock.patch.object(apri_sessioni.time, "sleep", dorme):
            self.assertEqual(apri_sessioni.guscio("L10", self.registri), 0)
        self.assertEqual(pause, [apri_sessioni.ATTESA_CASA] * (apri_sessioni.LO_DICE_OGNI + 1))
        righe = self.nuovo().righe("L10")
        self.assertEqual(sum("casa ferma" in riga for riga in righe), 2)
        self.assertLess(righe.index("parte L10"), len(righe) - 1)
        # le righe «aspetto» arrivano molto prima che la sessione sembri bloccata
        self.assertLess(apri_sessioni.ATTESA_CASA * apri_sessioni.LO_DICE_OGNI * 2, apri_sessioni.MUTA)

    def test_fermata_mentre_aspettava_il_posto(self):
        self.gira()
        posti = []

        @contextlib.contextmanager
        def posto(*_, **__):
            posti.append(1)
            if len(posti) == 1:
                self.interruttore("spento\n")
            yield

        with mock.patch.object(load_guard, "slot", posto), \
                mock.patch.object(apri_sessioni.time, "sleep", lambda _: self.interruttore("acceso\n")):
            self.assertEqual(apri_sessioni.guscio("L10", self.registri), 0)
        self.assertEqual(len(posti), 2)
        self.assertEqual(self.nuovo().righe("L10").count("parte L10"), 1)


class RigaDiComando(Banco):
    def lancia(self, *argomenti, nome="mac", terminale=False):
        uscita = io.StringIO()
        with mock.patch.object(apri_sessioni, "casa_vera", return_value=self.casa), mock.patch.object(apri_sessioni.sistema, "nome", return_value=nome), \
             mock.patch.object(sys, "stdin", SimpleNamespace(isatty=lambda: terminale)), contextlib.redirect_stdout(uscita), contextlib.redirect_stderr(uscita):
            esito = apri_sessioni.main(list(argomenti), self.registri, self.nuovo)
        return esito, uscita.getvalue()

    def test_giro_mostra_e_guscio(self):
        self.assertIn("Aprirei L10", self.lancia("--mostra")[1])
        self.assertEqual(self.lancia()[0], 0)
        self.assertEqual((self.partite, len(self.avvisi)), (["L10"], 1))
        self.assertEqual(self.lancia("guscio", "L99")[0], 2)

    def test_approva_e_riparti_solo_dal_terminale(self):
        for cosa in ("approva", "riparti"):
            self.assertEqual(self.lancia(cosa)[0], 1)
            self.assertIn("a mano, dal Terminale", self.lancia(cosa)[1])
        self.assertIn("Nessun foglio nuovo", self.lancia("approva", terminale=True)[1])
        for segno in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"):  # anche con un Terminale finto, Claude non dà il sì
            for cosa in ("approva", "riparti"):
                with mock.patch.dict(os.environ, {segno: "1"}):
                    esito, testo = self.lancia(cosa, terminale=True)
                self.assertEqual(esito, 1, segno)
                self.assertIn("lo lancia Titolare", testo)

    def test_quando_non_si_fa(self):
        self.assertEqual(self.lancia("--solo", "../x")[0], 2)
        self.assertEqual(self.lancia("altro")[0], 2)
        esito, testo = self.lancia(nome="linux")
        self.assertEqual(esito, 1)
        self.assertIn("solo sul Mac", testo)
        self.github.guasti.add("pulls?")
        esito, testo = self.lancia()
        self.assertEqual(esito, 1)
        self.assertIn("Non apro niente", testo)
        with open(self.registri / "ai-software-house-sessioni.blocco", "a", encoding="utf-8") as blocco:
            fcntl.flock(blocco, fcntl.LOCK_EX)
            self.assertIn("già in corso", self.lancia()[1])
        self.assertEqual(self.partite, [])

    def test_la_casa_e_il_modulo(self):
        with mock.patch.object(apri_sessioni, "RADICE", self.casa):
            self.assertEqual(apri_sessioni.casa_vera(), self.casa)
        with mock.patch.object(sys, "argv", ["x", "--aiuto"]), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as fine, \
             mock.patch.dict(sys.modules):
            sys.modules.pop("tools.apri_sessioni")
            runpy.run_module("tools.apri_sessioni", run_name="__main__")
        self.assertEqual(fine.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
