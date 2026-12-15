"""La misura lunga sulla copia pubblica (tools/mutazioni_pubbliche.py), con un `gh` finto: niente rete, niente GitHub."""
import io
import json
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
import warnings
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools import controlli_pubblici
from tools import mutazioni_pubbliche as mp

FILE = "tools/ramo_base.py"
TITOLO = f"{mp.TITOLO}: {FILE}"
NOTTE = f"{mp.TITOLO}: {mp.NOTTE}"


def giro(numero, titolo=TITOLO, stato="completed", esito="success"):
    return {"databaseId": numero, "status": stato, "conclusion": esito, "displayTitle": titolo,
            "url": f"https://github.com/{mp.REPO_COPIA}/actions/runs/{numero}", "createdAt": "2026-12-13T22:00:00Z"}


def registro(*righe, passo="Scrive il rapporto"):
    """Un registro come lo stampa `gh run view --log`: lavoro, passo, ora e testo, separati da tabulazioni."""
    return "".join(f"Misura delle prove\t{passo}\t﻿2026-12-13T22:{i:02d}:00.1234567Z {r}\n"
                   for i, r in enumerate(righe))


FINITO = registro("Preparo il rapporto", mp.INIZIO, f"File: {FILE}", f"# Errori finti in {FILE}", "",
                  f"{FILE}: 412 errori finti provati, 371 visti (90%): 360 da una prova rossa, 11 per tempo scaduto; "
                  "41 sfuggiti.", "", f"Voto: visti 371 su 412 (90%). Sfuggiti: 41. Errori finti nel file: 415.",
                  mp.FINE, "Fatto")
A_META = registro(mp.INIZIO, f"File: {FILE}", f"Misura a metà di {FILE}: fatti 120 su 415 errori finti; il prossimo giro riprende da qui.",
                  mp.FINE)


class GhFinto:
    """Risponde ai comandi `gh` come la copia pubblica; si ricorda ogni comando ricevuto.
    I comandi `git` vanno al git vero (sulla cartella finta) e si ricordano a parte, in `git`."""

    def __init__(self, giri=(), registri=None, rotto=None):
        self.giri, self.registri, self.rotto, self.chiamate, self.opzioni = list(giri), registri or {}, rotto, [], []
        self.git = []

    def __call__(self, argv, **kw):
        if argv[0] == "git":
            self.git.append(argv)
            return subprocess.run(argv, **kw)
        self.chiamate.append(argv)
        self.opzioni.append(kw)
        if self.rotto and self.rotto in argv:
            return subprocess.CompletedProcess(argv, 1, "", "HTTP 403: rifiutato")
        if argv[1:3] == ["run", "list"]:
            return subprocess.CompletedProcess(argv, 0, json.dumps(self.giri), "")
        if argv[1:3] == ["run", "view"]:
            numero = int(argv[3])
            if numero not in self.registri:
                return subprocess.CompletedProcess(argv, 1, "", "log not found")
            return subprocess.CompletedProcess(argv, 0, self.registri[numero], "")
        return subprocess.CompletedProcess(argv, 0, "", "")


class Base(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.d = Path(cartella.name)
        self.radice = self.d / "r"
        (self.radice / "tools").mkdir(parents=True)
        for nome in ("ramo_base.py", "gate.py", "pulizia.py", "app.js"):
            (self.radice / "tools" / nome).write_text("x = 1\n", encoding="utf-8")
        # K85: una copia finta del progetto, con git e con l'elenco dei file pubblici (solo tools/)
        (self.radice / "tools" / "produzione_manifesto.txt").write_text("# elenco finto\ntools/\n", encoding="utf-8")
        self.git("init", "-q")
        self.git("add", "tools")
        self.salva_nel_ramo()  # K87: i file sono anche nel ramo che parte (origin/sviluppo), come dopo un fetch
        self.cartella = self.d / "stato"
        self.base = self.d / "base.json"
        self.detti: list[str] = []

    def say(self, testo):
        self.detti.append(testo)

    def git(self, *argomenti):
        subprocess.run(["git", "-C", str(self.radice), *argomenti], capture_output=True, text=True, check=True)

    def salva_nel_ramo(self, ramo="sviluppo"):
        """Un commit di quello che c'è nell'indice, messo anche in origin/<ramo> come dopo un `git fetch`."""
        self.git("-c", "user.name=prova", "-c", "user.email=prova@example.invalid", "-c", "commit.gpgsign=false",
                 "-c", "core.hooksPath=/dev/null", "commit", "-q", "--no-verify", "--allow-empty", "-m", "prova")
        self.git("update-ref", f"refs/remotes/origin/{ramo}", "HEAD")

    def file_vero(self, nome, salva=True):
        """Un file vero nella copia finta; con `salva` anche salvato in git."""
        percorso = self.radice / nome
        percorso.parent.mkdir(parents=True, exist_ok=True)
        percorso.write_text("x = 1\n", encoding="utf-8")
        if salva:
            self.git("add", "--", nome)
        return nome


class LanciaTest(Base):
    def test_chiama_il_giro_giusto_con_il_nome_del_file(self):
        gh = GhFinto()
        self.assertEqual(mp.lancia(FILE, esegui=gh, radice=self.radice, say=self.say), 0)
        self.assertEqual(gh.chiamate, [["gh", "workflow", "run", "mutazioni.yml", "-R", "gian1191/ai-software-house-ci",
                                        "--ref", "sviluppo", "-f", f"file={FILE}"]])
        self.assertEqual(gh.opzioni, [{"capture_output": True, "text": True, "timeout": 120, "check": False}])
        self.assertIn("leggi tools/ramo_base.py", self.detti[-1])
        # tre domande a git, sul file e sul ramo soltanto (il resto lo provano i file veri)
        self.assertEqual([c[:4] for c in gh.git], [["git", "--literal-pathspecs", "-C", str(self.radice)]] * 3)
        self.assertEqual([" ".join(c[4:]) for c in gh.git], [f"ls-files -s --error-unmatch -- {FILE}",
                                                            "cat-file -e refs/remotes/origin/sviluppo^{commit}",
                                                            f"cat-file -e refs/remotes/origin/sviluppo:{FILE}"])

    def test_un_altro_ramo_si_puo_scegliere(self):
        self.salva_nel_ramo("casa/claude-l185-lavoro")
        gh = GhFinto()
        mp.lancia(FILE, esegui=gh, radice=self.radice, ramo="casa/claude-l185-lavoro", say=self.say)
        self.assertIn("casa/claude-l185-lavoro", gh.chiamate[0])

    def test_un_nome_strano_non_parte(self):
        for nome in ("../fuori.py", "tools/a;b.py", "tools/gate.txt", "-f.py", "tools/manca.py", "", "/etc/x.py"):
            with self.subTest(nome=nome):
                gh = GhFinto()
                self.assertEqual(mp.lancia(nome, esegui=gh, radice=self.radice, say=self.say), 2)
                self.assertEqual(gh.chiamate, [])

    def test_un_file_vero_dal_nome_strano_non_parte(self):
        """K85 nota A: i file ci sono davvero e sono salvati in git: li ferma solo la regola sul nome."""
        for nome in ("tools/a b.py", "tools/a;b.py", "tools/a$b.py", "tools/a`b`.py", "tools/a\nb.py"):
            with self.subTest(nome=nome):
                self.file_vero(nome)
                gh = GhFinto()
                self.assertEqual(mp.lancia(nome, esegui=gh, radice=self.radice, say=self.say), 2)
                self.assertEqual((gh.chiamate, gh.git), ([], []))

    def test_un_file_non_salvato_in_git_non_parte(self):
        """K85 nota C: un file sul disco ma non salvato nel progetto non finisce nel titolo di un giro pubblico."""
        nome = self.file_vero("tools/di_lavoro.py", salva=False)
        gh = GhFinto()
        self.assertEqual(mp.lancia(nome, esegui=gh, radice=self.radice, say=self.say), 3)
        self.assertEqual(gh.chiamate, [])
        self.assertIn("non fa parte della copia pubblica", self.detti[-1])
        self.assertIn("git", self.detti[-1])

    def test_un_file_fuori_dall_elenco_pubblico_non_parte(self):
        """K85 nota C: salvato in git ma fuori da tools/produzione_manifesto.txt (per esempio dentro runs/)."""
        for nome in ("runs/casa/giro.py", "privato/x.js"):
            with self.subTest(nome=nome):
                self.file_vero(nome)
                gh = GhFinto()
                self.assertEqual(mp.lancia(nome, esegui=gh, radice=self.radice, say=self.say), 3)
                self.assertEqual((gh.chiamate, gh.git), ([], []))  # git non serve: l'elenco basta
                self.assertIn("non fa parte della copia pubblica", self.detti[-1])
                self.assertIn("produzione_manifesto.txt", self.detti[-1])

    def test_un_file_tolto_dall_elenco_con_il_punto_esclamativo_non_parte(self):
        (self.radice / "tools" / "produzione_manifesto.txt").write_text("tools/\n!tools/gate.py\n", encoding="utf-8")
        gh = GhFinto()
        self.assertEqual(mp.lancia("tools/gate.py", esegui=gh, radice=self.radice, say=self.say), 3)
        self.assertEqual(gh.chiamate, [])

    def test_senza_elenco_pubblico_non_parte_niente(self):
        (self.radice / "tools" / "produzione_manifesto.txt").unlink()
        gh = GhFinto()
        self.assertEqual(mp.lancia(FILE, esegui=gh, radice=self.radice, say=self.say), 3)
        self.assertEqual(gh.chiamate, [])
        self.assertIn("non trovo l'elenco", self.detti[-1])

    def test_git_che_non_risponde_non_fa_partire_niente(self):
        chiamate = []

        def senza_git(argv, **kw):
            chiamate.append(argv)
            if argv[0] == "git":
                raise FileNotFoundError("git")
            return subprocess.CompletedProcess(argv, 0, "", "")
        self.assertEqual(mp.lancia(FILE, esegui=senza_git, radice=self.radice, say=self.say), 3)
        self.assertEqual([c[0] for c in chiamate], ["git"])

    def test_un_collegamento_salvato_non_parte(self):
        """K87 nota A: un collegamento (symlink) salvato in git e già nel ramo: la copia pubblica non lo porta."""
        (self.radice / "tools" / "collegamento.py").symlink_to("ramo_base.py")
        self.git("add", "--", "tools/collegamento.py")
        self.salva_nel_ramo()
        gh = GhFinto()
        self.assertEqual(mp.lancia("tools/collegamento.py", esegui=gh, radice=self.radice, say=self.say), 3)
        self.assertEqual(gh.chiamate, [])
        self.assertIn("non fa parte della copia pubblica", self.detti[-1])
        self.assertIn("collegamento", self.detti[-1])

    def test_un_sottoprogetto_salvato_non_parte(self):
        """K87: un sottoprogetto (submodule) salvato in git, anche se sul disco al suo posto c'è un file."""
        commit = subprocess.run(["git", "-C", str(self.radice), "rev-parse", "HEAD"], capture_output=True, text=True,
                                check=True).stdout.strip()
        self.file_vero("tools/sotto.py", salva=False)
        self.git("update-index", "--add", "--cacheinfo", f"160000,{commit},tools/sotto.py")
        self.salva_nel_ramo()
        gh = GhFinto()
        self.assertEqual(mp.lancia("tools/sotto.py", esegui=gh, radice=self.radice, say=self.say), 3)
        self.assertEqual(gh.chiamate, [])
        self.assertIn("sottoprogetto", self.detti[-1])

    def test_un_file_solo_nell_indice_o_solo_qui_non_parte(self):
        """K87 nota B: aggiunto con `git add`, o salvato solo su un ramo di qui: in origin/sviluppo non c'è."""
        nuovo = self.file_vero("tools/nuovo.py")
        locale = self.file_vero("tools/locale.py")
        self.git("-c", "user.name=prova", "-c", "user.email=prova@example.invalid", "-c", "commit.gpgsign=false",
                 "-c", "core.hooksPath=/dev/null", "commit", "-q", "--no-verify", "-m", "solo qui", "--", locale)
        for nome in (nuovo, locale):
            with self.subTest(nome=nome):
                gh = GhFinto()
                self.assertEqual(mp.lancia(nome, esegui=gh, radice=self.radice, say=self.say), 3)
                self.assertEqual(gh.chiamate, [])
                self.assertIn("non fa parte della copia pubblica", self.detti[-1])
                self.assertIn("origin/sviluppo", self.detti[-1])

    def test_un_file_nuovo_che_e_nel_ramo_parte(self):
        """K87: lo stesso file nuovo, appena arriva in origin/sviluppo, si può misurare."""
        nome = self.file_vero("tools/nuovo.py")
        self.salva_nel_ramo()
        gh = GhFinto()
        self.assertEqual(mp.lancia(nome, esegui=gh, radice=self.radice, say=self.say), 0)
        self.assertEqual(len(gh.chiamate), 1)

    def test_senza_il_ramo_non_parte(self):
        """K87: se origin/<ramo> qui non c'è, lo dice e non lancia (il file potrebbe non esserci)."""
        gh = GhFinto()
        self.assertEqual(mp.lancia(FILE, esegui=gh, radice=self.radice, ramo="ramo-che-non-c-e", say=self.say), 3)
        self.assertEqual(gh.chiamate, [])
        self.assertIn("non trovo il ramo origin/ramo-che-non-c-e", self.detti[-1])

    def test_un_ramo_dal_nome_strano_non_parte(self):
        for ramo in ("-x", "a b", "a;b", ""):
            with self.subTest(ramo=ramo):
                gh = GhFinto()
                self.assertEqual(mp.lancia(FILE, esegui=gh, radice=self.radice, ramo=ramo, say=self.say), 3)
                self.assertEqual(gh.chiamate, [])
                self.assertEqual(len(gh.git), 1)  # sul ramo git non si interroga
                self.assertIn("nome del ramo", self.detti[-1])

    def test_gh_che_rifiuta_lo_dice(self):
        gh = GhFinto(rotto="workflow")
        self.assertEqual(mp.lancia(FILE, esegui=gh, radice=self.radice, say=self.say), 1)
        self.assertIn("HTTP 403", self.detti[-1])

    def test_gh_che_rifiuta_senza_dire_perche(self):
        def muto(argv, **kw):
            if argv[0] == "git":
                return subprocess.run(argv, **kw)
            return subprocess.CompletedProcess(argv, 1, "", "")
        self.assertEqual(mp.lancia(FILE, esegui=muto, radice=self.radice, say=self.say), 1)
        self.assertIn("nessun messaggio", self.detti[-1])

    def test_l_esito_non_si_cambia(self):
        with self.assertRaises(AttributeError):
            mp.Esito("finito").stato = "altro"

    def test_gh_che_manca_lo_dice(self):
        def manca(argv, **kw):
            if argv[0] == "git":
                return subprocess.run(argv, **kw)
            raise FileNotFoundError("gh")
        self.assertEqual(mp.lancia(FILE, esegui=manca, radice=self.radice, say=self.say), 1)
        self.assertIn("gh", self.detti[-1])

    def test_il_repo_e_quello_dei_controlli_pubblici(self):
        self.assertEqual(mp.REPO_COPIA, controlli_pubblici.REPO_COPIA)


class LeggiTest(Base):
    def leggi(self, gh, **kw):
        return mp.leggi(FILE, esegui=gh, base=self.base, say=self.say, **kw)

    def test_tira_fuori_totale_visti_e_sfuggiti(self):
        esito = self.leggi(GhFinto([giro(7)], {7: FINITO}))
        self.assertEqual((esito.stato, esito.totale, esito.visti, esito.sfuggiti, esito.voto),
                         ("finito", 415, 371, 41, 90))
        testo = "\n".join(self.detti)
        self.assertIn("Voto: visti 371 su 412", testo)
        self.assertIn("# Errori finti in tools/ramo_base.py", testo)
        self.assertNotIn("Fatto", testo)  # solo il rapporto, non il resto del registro
        self.assertNotIn("2026-12-13T", testo)
        self.assertIn("runs/7", testo)

    def test_aggiorna_la_base(self):
        self.base.write_text(json.dumps({"nota": "già", "voti": {"tools/zeta.py": 80}}), encoding="utf-8")
        gh = GhFinto([giro(7)], {7: FINITO})
        self.leggi(gh)
        self.assertEqual(self.base.read_text(encoding="utf-8"),
                         '{\n "nota": "già",\n "voti": {\n  "tools/ramo_base.py": 90,\n  "tools/zeta.py": 80\n }\n}\n')
        self.assertEqual(gh.git, [])  # senza controlla_cartella git non si chiede

    def test_senza_base_aggiorna_non_tocca_niente(self):
        self.leggi(GhFinto([giro(7)], {7: FINITO}), aggiorna=False)
        self.assertFalse(self.base.exists())

    def test_giro_ancora_in_corso(self):
        gh = GhFinto([giro(9, stato="in_progress", esito=""), giro(7)], {7: FINITO})
        esito = self.leggi(gh)
        self.assertEqual(esito.stato, "in corso")
        self.assertIn("giro ancora in corso", self.detti[-1])
        self.assertIn("runs/9", self.detti[-1])
        self.assertFalse(any(c[1:3] == ["run", "view"] for c in gh.chiamate))
        self.assertFalse(self.base.exists())

    def test_nessun_giro(self):
        esito = self.leggi(GhFinto(["non un giro", giro(3, titolo=f"{mp.TITOLO}: tools/gate.py")]))
        self.assertEqual(esito.stato, "nessuno")
        self.assertIn("nessun giro", self.detti[-1])

    def test_il_giro_della_notte_si_legge_se_ha_misurato_il_file(self):
        altro = registro(mp.INIZIO, "File: tools/gate.py", "# Errori finti in tools/gate.py", "", "Voto: visti 1 su 2 (50%). Sfuggiti: 1. "
                         "Errori finti nel file: 2.", mp.FINE)
        gh = GhFinto([giro(12, titolo=NOTTE, stato="in_progress", esito=""), giro(11, titolo=NOTTE),
                      giro(10, titolo=NOTTE)], {11: altro, 10: FINITO})
        esito = self.leggi(gh)
        self.assertEqual((esito.stato, esito.visti), ("finito", 371))
        self.assertIn("runs/10", "\n".join(self.detti))

    def test_misura_a_meta(self):
        esito = self.leggi(GhFinto([giro(7)], {7: A_META}))
        self.assertEqual((esito.stato, esito.voto), ("a metà", None))
        self.assertIn("fatti 120 su 415", "\n".join(self.detti))
        self.assertFalse(self.base.exists())

    def test_giro_finito_senza_rapporto(self):
        esito = self.leggi(GhFinto([giro(7, esito="failure")], {7: registro("Errore: qualcosa")}))
        self.assertEqual(esito.stato, "senza rapporto")
        self.assertIn("failure", self.detti[-1])

    def test_registro_che_non_si_scarica(self):
        esito = self.leggi(GhFinto([giro(7, esito="cancelled")], {}))
        self.assertEqual(esito.stato, "senza rapporto")

    def test_la_lista_dei_giri_non_si_legge(self):
        esito = self.leggi(GhFinto(rotto="list"))
        self.assertEqual(esito.stato, "errore")
        self.assertIn("HTTP 403", self.detti[-1])

    def test_la_lista_dei_giri_rovinata(self):
        def rovinato(argv, **kw):
            return subprocess.CompletedProcess(argv, 0, "non json", "")
        self.assertEqual(self.leggi(rovinato).stato, "errore")

    def test_la_lista_dei_giri_non_e_una_lista(self):
        def oggetto(argv, **kw):
            return subprocess.CompletedProcess(argv, 0, json.dumps({"giri": [giro(7)]}), "")
        self.assertEqual(self.leggi(oggetto).stato, "errore")
        self.assertEqual(self.detti, ["La lista dei giri della copia pubblica non si legge."])

    def test_rapporto_senza_voto_e_senza_meta(self):
        vuoto = registro(mp.INIZIO, f"File: {FILE}", f"Nessuna misura di {FILE}: lo stato non c'è.", mp.FINE)
        esito = self.leggi(GhFinto([giro(7)], {7: vuoto}))
        self.assertEqual(esito, mp.Esito("senza rapporto", indirizzo=giro(7)["url"]))
        self.assertIn("Nessuna misura", self.detti[-1])
        self.assertFalse(self.base.exists())

    def test_oltre_dieci_giri_della_notte_non_si_legge(self):
        giri = [giro(100 - i, titolo=NOTTE) for i in range(mp.GIRI_DELLA_NOTTE + 1)]
        gh = GhFinto(giri, {giri[-1]["databaseId"]: FINITO})  # il rapporto c'è solo nell'undicesimo
        esito = self.leggi(gh)
        self.assertEqual(esito.stato, "nessuno")
        self.assertIn("nessun giro", self.detti[-1])
        letti = [c[3] for c in gh.chiamate if c[1:3] == ["run", "view"]]
        self.assertEqual(letti, [str(100 - i) for i in range(mp.GIRI_DELLA_NOTTE)])
        self.assertFalse(self.base.exists())

    def test_un_nome_strano_non_chiede_niente(self):
        gh = GhFinto()
        self.assertEqual(mp.leggi("../x.py", esegui=gh, base=self.base, say=self.say).stato, "errore")
        self.assertEqual(mp.leggi("tools/x.txt", esegui=gh, base=self.base, say=self.say).stato, "errore")
        self.assertEqual(gh.chiamate, [])


class BaseCondivisaTest(Base):
    def test_la_cartella_condivisa_non_si_scrive(self):
        def git(argv, **kw):
            return subprocess.CompletedProcess(argv, 0, "cartella-condivisa\n", "")
        self.assertFalse(mp.base_scrivibile(self.base, esegui=git))
        visti = []

        def lavoro(argv, **kw):
            visti.append(kw)
            return subprocess.CompletedProcess(argv, 0, "ai/x\n", "")
        self.assertTrue(mp.base_scrivibile(self.base, esegui=lavoro))
        self.assertEqual(visti, [{"capture_output": True, "text": True, "timeout": 30, "check": False}])

        def rotto(argv, **kw):
            raise OSError("git non c'è")
        self.assertFalse(mp.base_scrivibile(self.base, esegui=rotto))

    def test_non_scrive_e_lo_dice(self):
        def gh_e_git(argv, **kw):
            if argv[0] == "git":
                return subprocess.CompletedProcess(argv, 0, "cartella-condivisa\n", "")
            return GhFinto([giro(7)], {7: FINITO})(argv)
        mp.leggi(FILE, esegui=gh_e_git, say=self.say, base=self.base, controlla_cartella=True)
        self.assertFalse(self.base.exists())
        self.assertIn("cartella condivisa", self.detti[-1])


class ScegliTest(Base):
    def scegli(self, chiesto="", **kw):
        elenco = self.d / "importanti.txt"
        elenco.write_text("# commento\ntools/gate.py  C71\ntools/pulizia.py  C80\ntools/app.js  C80\n"
                          "tools/sparito.py  C80\n", encoding="utf-8")
        return mp.scegli(chiesto, radice=self.radice, cartella=self.cartella, elenco=elenco, **kw)

    def stato(self, modulo, finito):
        self.cartella.mkdir(exist_ok=True)
        (self.cartella / f"{modulo.replace('/', '__')}.json").write_text(
            json.dumps({"file": modulo, "fatti": [], "finito": finito}), encoding="utf-8")

    def segna(self, **date):
        self.cartella.mkdir(exist_ok=True)
        (self.cartella / mp.REGISTRO).write_text(json.dumps({k.replace("_", "/", 1) + ".py": v
                                                             for k, v in date.items()}), encoding="utf-8")

    def test_il_file_chiesto(self):
        self.assertEqual(self.scegli(FILE), FILE)

    def test_il_file_chiesto_strano_e_rifiutato(self):
        for nome in ("../r/tools/gate.py", "tools/gate.txt", "tools/manca.py", "tools/$(x).py"):
            with self.subTest(nome=nome), self.assertRaises(ValueError):
                self.scegli(nome)

    def test_il_file_chiesto_vero_dal_nome_strano_e_rifiutato(self):
        for nome in ("tools/a b.py", "tools/a;b.py", "tools/a$b.py"):
            with self.subTest(nome=nome), self.assertRaises(ValueError):
                self.scegli(self.file_vero(nome))

    def test_il_file_chiesto_fuori_dalla_copia_pubblica_e_rifiutato(self):
        for nome in (self.file_vero("tools/di_lavoro.py", salva=False), self.file_vero("runs/giro.py")):
            with self.subTest(nome=nome), self.assertRaises(ValueError) as errore:
                self.scegli(nome)
            self.assertIn("non fa parte della copia pubblica", str(errore.exception))

    def test_di_notte_salta_i_file_fuori_dalla_copia_pubblica(self):
        elenco = self.d / "importanti.txt"
        elenco.write_text(f"{self.file_vero('tools/di_lavoro.py', salva=False)}  C80\n"
                          f"{self.file_vero('runs/giro.py')}  C80\ntools/pulizia.py  C80\n", encoding="utf-8")
        self.assertEqual(mp.scegli("", radice=self.radice, cartella=self.cartella, elenco=elenco), "tools/pulizia.py")

    def test_di_notte_il_primo_mai_misurato(self):
        self.assertEqual(self.scegli(), "tools/gate.py")

    def test_di_notte_prima_quello_a_meta(self):
        self.segna(tools_gate="2026-12-10")
        self.stato("tools/app.js", finito=False)
        self.assertEqual(self.scegli(), "tools/app.js")

    def test_di_notte_poi_quello_mai_misurato(self):
        self.segna(tools_gate="2026-12-10")
        self.stato("tools/gate.py", finito=True)
        self.assertEqual(self.scegli(), "tools/pulizia.py")

    def test_di_notte_poi_il_voto_piu_vecchio(self):
        self.cartella.mkdir()
        (self.cartella / mp.REGISTRO).write_text(json.dumps({
            "tools/gate.py": "2026-12-10", "tools/pulizia.py": "2026-12-08", "tools/app.js": "2026-12-12"}),
            encoding="utf-8")
        self.assertEqual(self.scegli(), "tools/pulizia.py")

    def test_registro_rovinato_vale_come_vuoto(self):
        self.cartella.mkdir()
        (self.cartella / mp.REGISTRO).write_text("[rotto", encoding="utf-8")
        self.assertEqual(self.scegli(), "tools/gate.py")

    def test_elenco_vuoto(self):
        elenco = self.d / "vuoto.txt"
        elenco.write_text("# niente\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            mp.scegli("", radice=self.radice, cartella=self.cartella, elenco=elenco)


class RapportoTest(Base):
    def scrivi_stato(self, finito=True, totale=5):
        self.cartella.mkdir(exist_ok=True)
        fatti = [{"esito": e} for e in ("vista", "vista", "tempo scaduto", "sfuggita", "non valida")]
        stato = {"file": FILE, "fatti": fatti if finito else fatti[:2], "finito": finito, "totale": totale}
        (self.cartella / "tools__ramo_base.py.json").write_text(json.dumps(stato), encoding="utf-8")
        (self.cartella / "tools__ramo_base.py.md").write_text(f"# Errori finti in {FILE}\n\nrighe del rapporto\n",
                                                               encoding="utf-8")

    def test_misura_finita(self):
        self.scrivi_stato()
        testo = mp.rapporto(FILE, cartella=self.cartella, oggi="2026-12-13")
        righe = testo.splitlines()
        self.assertEqual((righe[0], righe[-1]), (mp.INIZIO, mp.FINE))
        self.assertIn("righe del rapporto", testo)
        self.assertIn("Voto: visti 3 su 4 (75%). Sfuggiti: 1. Errori finti nel file: 5.", testo)
        (self.cartella / mp.REGISTRO).write_text('{"tools/zeta.py": "2026-12-01"}', encoding="utf-8")
        mp.rapporto(FILE, cartella=self.cartella, oggi="2026-12-13")
        self.assertEqual((self.cartella / mp.REGISTRO).read_text(encoding="utf-8"),
                         '{\n "tools/ramo_base.py": "2026-12-13",\n "tools/zeta.py": "2026-12-01"\n}\n')

    def test_misura_finita_senza_il_suo_foglio(self):
        self.scrivi_stato()
        (self.cartella / "tools__ramo_base.py.md").unlink()
        righe = mp.rapporto(FILE, cartella=self.cartella, oggi="2026-12-13").splitlines()
        self.assertEqual(righe[:4], [mp.INIZIO, f"File: {FILE}", f"# Errori finti in {FILE}", ""])
        self.assertEqual(righe[4], "Voto: visti 3 su 4 (75%). Sfuggiti: 1. Errori finti nel file: 5.")

    def test_senza_giorno_usa_oggi(self):
        self.scrivi_stato()
        mp.rapporto(FILE, cartella=self.cartella)
        registro_ = json.loads((self.cartella / mp.REGISTRO).read_text(encoding="utf-8"))
        self.assertRegex(registro_[FILE], r"^\d{4}-\d\d-\d\d$")

    def test_misura_finita_si_rilegge(self):
        self.scrivi_stato()
        testo = registro(*mp.rapporto(FILE, cartella=self.cartella, oggi="2026-12-13").splitlines())
        esito = mp.leggi(FILE, esegui=GhFinto([giro(4)], {4: testo}), base=self.base, say=self.say)
        self.assertEqual((esito.stato, esito.totale, esito.visti, esito.sfuggiti, esito.voto),
                         ("finito", 5, 3, 1, 75))

    def test_misura_a_meta(self):
        self.scrivi_stato(finito=False)
        testo = mp.rapporto(FILE, cartella=self.cartella, oggi="2026-12-13")
        self.assertIn(f"Misura a metà di {FILE}: fatti 2 su 5 errori finti", testo)
        self.assertFalse((self.cartella / mp.REGISTRO).exists())
        esito = mp.leggi(FILE, esegui=GhFinto([giro(4)], {4: registro(*testo.splitlines())}), base=self.base,
                         say=self.say)
        self.assertEqual(esito.stato, "a metà")

    def test_niente_da_misurare_non_ha_voto(self):
        self.scrivi_stato(totale=0)
        stato = json.loads((self.cartella / "tools__ramo_base.py.json").read_text(encoding="utf-8"))
        stato["fatti"] = []
        (self.cartella / "tools__ramo_base.py.json").write_text(json.dumps(stato), encoding="utf-8")
        testo = mp.rapporto(FILE, cartella=self.cartella, oggi="2026-12-13")
        self.assertIn("Voto: nessuno", testo)
        esito = mp.leggi(FILE, esegui=GhFinto([giro(4)], {4: registro(*testo.splitlines())}), base=self.base,
                         say=self.say)
        self.assertEqual((esito.stato, esito.totale, esito.voto), ("finito", 0, None))
        self.assertFalse(self.base.exists())

    def test_nessuna_misura(self):
        testo = mp.rapporto(FILE, cartella=self.cartella, oggi="2026-12-13")
        self.assertIn(f"Nessuna misura di {FILE}", testo)

    def test_stato_rovinato(self):
        self.cartella.mkdir()
        for rovinato in ("{rotto", "[]", '{"fatti": 3}'):
            with self.subTest(rovinato=rovinato):
                (self.cartella / "tools__ramo_base.py.json").write_text(rovinato, encoding="utf-8")
                self.assertIn("Nessuna misura", mp.rapporto(FILE, cartella=self.cartella, oggi="2026-12-13"))


class MainTest(Base):
    def main(self, *argv):
        uscita = io.StringIO()
        with redirect_stdout(uscita):
            codice = mp.main(list(argv))
        return codice, uscita.getvalue()

    def test_senza_comando_spiega(self):
        codice, testo = self.main()
        self.assertEqual(codice, 2)
        self.assertIn("lancia", testo)

    def test_lancia(self):
        with mock.patch.object(mp, "lancia", return_value=0) as lancia:
            self.assertEqual(self.main("lancia", FILE, "--ramo", "casa/x")[0], 0)
        lancia.assert_called_once_with(FILE, ramo="casa/x")

    def test_leggi(self):
        with mock.patch.object(mp, "leggi", return_value=mp.Esito("finito")) as leggi:
            self.assertEqual(self.main("leggi", FILE)[0], 0)
        leggi.assert_called_once_with(FILE, controlla_cartella=True)
        with mock.patch.object(mp, "leggi", return_value=mp.Esito("nessuno")):
            self.assertEqual(self.main("leggi", FILE)[0], 1)
        with mock.patch.object(mp, "leggi", return_value=mp.Esito("in corso")):
            self.assertEqual(self.main("leggi", FILE)[0], 0)

    def test_scegli(self):
        with mock.patch.object(mp, "scegli", return_value=FILE):
            self.assertEqual(self.main("scegli", ""), (0, FILE + "\n"))
        with mock.patch.object(mp, "scegli", side_effect=ValueError("no")):
            self.assertEqual(self.main("scegli", "x"), (2, ""))

    def test_rapporto(self):
        with mock.patch.object(mp, "rapporto", return_value="testo\n"):
            self.assertEqual(self.main("rapporto", FILE), (0, "testo\n"))

    def test_si_lancia_come_modulo(self):
        uscita = subprocess.run([os.sys.executable, "-m", "tools.mutazioni_pubbliche"], capture_output=True, text=True,
                                cwd=Path(__file__).resolve().parent.parent, check=False)
        self.assertEqual(uscita.returncode, 2)

    def test_da_riga_di_comando_passa_gli_argomenti_e_il_codice(self):
        # Il git vero non serve e a volte non c'è: la verifica della promozione lancia le prove in una cartella
        # estratta, senza .git. Qui git è finto e risponde «salvato» solo alla domanda giusta, sul file chiesto.
        domande = []

        def git_finto(argv, **kw):
            domande.append(argv)
            salvato = argv[:2] == ["git", "--literal-pathspecs"] and argv[-3:] == ["--error-unmatch", "--", FILE]
            return subprocess.CompletedProcess(argv, 0 if salvato else 1, f"100644 {'0' * 40} 0\t{FILE}\n", "")

        uscita = io.StringIO()
        with mock.patch.object(sys, "argv", ["mutazioni_pubbliche", "scegli", FILE]), redirect_stdout(uscita), \
                mock.patch("subprocess.run", git_finto), warnings.catch_warnings(), \
                self.assertRaises(SystemExit) as fine:
            warnings.simplefilter("ignore", RuntimeWarning)  # runpy avvisa che il modulo è già caricato
            runpy.run_module("tools.mutazioni_pubbliche", run_name="__main__")
        self.assertEqual((fine.exception.code, uscita.getvalue()), (0, FILE + "\n"))
        self.assertEqual(len(domande), 1)


if __name__ == "__main__":
    unittest.main()
