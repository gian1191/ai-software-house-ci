"""Ordine G70, punti 9 e 11: «chiedi» legge il secondo cervello dal ramo dei dati, con git, senza rete.

Le prove usano un progetto finto con un ramo `cervello` finto (mappa, schede, biglietti), fatto con git in una
cartella temporanea. L'ultima classe guarda il ramo vero, se c'è sul computer: lì dentro non entrano programmi.
"""
import contextlib
import io
import json
import os
import runpy
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tools import chiedi_cervello as cc

RADICE = Path(__file__).resolve().parent.parent
QUANDO = 1_800_000_000  # data fissa del commit finto (gennaio 2027)
FILI = [
    ("ordine:A01", "ordine:A02", "prima_serve"),
    ("ordine:A03", "ordine:A01", "prima_serve"),
    ("sessione:L01", "ordine:A01", "esegue"),
    ("sessione:L02", "ordine:A01", "aspetta"),
    ("richiesta:900", "ordine:A01", "chiude"),
    ("giudizio:L01/giudizio-pr-900.md", "richiesta:900", "giudica"),
    ("sessione:L01", "file:tools/uno.py", "tocca"),
    ("sessione:L03", "file:tools/uno.py", "tocca"),
    ("sessione:L03", "ordine:A04", "esegue"),
    ("sessione:L03", "ordine:A02", "esegue"),
    ("sessione:L01", "sessione:L03", "dopo"),
    ("sessione:L01", "ordine:A02", "aspetta"),
    ("sessione:L01", "agente:fabbro", "usa"),
    ("sessione:L01", "richiesta:900", "apre"),
    ("ordine:A04", "richiesta:900", "nasce_da"),
    ("sessione:L09", "ordine:R01", "esegue"),
    ("file:tools/uno.py", "prova:tests/test_uno.py", "provato_da"),
    ("file:tools/uno.py", "regola:file-protetti", "protetto_da"),
]
NODI = [
    {"id": "ordine:A01", "stato": "da fare"}, {"id": "ordine:A02", "stato": "fatto"},
    {"id": "ordine:A03", "stato": "da fare"}, {"id": "ordine:A04", "stato": "da fare"},
    {"id": "ordine:R01", "stato": "da fare", "riservato": True},
    {"id": "sessione:L01", "fase": "fase1", "posto": 3, "puo_partire_adesso": True},
    {"id": "sessione:L02"}, {"id": "sessione:L03", "in_pausa": True},
    {"id": "sessione:L09", "riservata": True},
    {"id": "richiesta:900"}, {"id": "richiesta:901"},
    {"id": "giudizio:L01/giudizio-pr-900.md", "verdetto": "PRONTA", "voto": "9", "commit": "abc1234"},
    {"id": "file:tools/uno.py"}, {"id": "file:tools/a/due.py"}, {"id": "file:tools/b/due.py"},
    {"id": "agente:fabbro"},
]
DATI = {
    "cervello/grafo.json": json.dumps({"versione": 1, "nodi": NODI,
                                       "fili": [{"da": d, "a": a, "tipo": t} for d, a, t in FILI]}),
    "cervello/schede/ordini/A01.md": "# Scheda ordine A01\n- Scopo: provare.\n",
    "cervello/schede-corte/ordini/A01.md": "# A01 corta\n",
    "cervello/schede/ordini/R01.md": "# Scheda ordine R01 · riservato\n",
    "cervello/schede/richieste/900.md": "# Scheda richiesta 900\n",
    "cervello/PORTINERIA.md": "# Portineria finta\n",
    "biglietti/L01-2026-12-20-1900.md": "# vecchio\n",
    "biglietti/L01-2026-12-20-1945.md": "# BIGLIETTO L01\nchiave finta ghp_" + "a" * 30 + "\n",
    "biglietti/L12-2026-12-20-1000.md": "# altro\n",
    "LEGGIMI.md": "solo dati\n",
}


def git(cartella, *args, ambiente=None):
    return subprocess.run(["git", "-C", str(cartella), *args], capture_output=True, text=True, check=True,
                          env={**os.environ, **(ambiente or {})}).stdout


class ProgettoFinto(unittest.TestCase):
    """Un progetto con il ramo dei dati portato sul computer come origin/cervello (come lo lascia un fetch)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(subprocess.run, ["rm", "-rf", str(self.tmp)], check=False)
        self.progetto = self.tmp / "progetto"
        git(self.tmp, "init", "-q", "-b", "sviluppo", str(self.progetto))
        git(self.progetto, "config", "user.email", "prova@example.com")
        git(self.progetto, "config", "user.name", "prova")
        (self.progetto / "codice.py").write_text("x = 1\n", encoding="utf-8")
        git(self.progetto, "add", "-A")
        git(self.progetto, "commit", "-qm", "codice")
        self.scrivi_ramo(DATI)
        self.fonte = cc.Fonte("origin/cervello", str(self.progetto))

    def scrivi_ramo(self, file, modi=None, quando=QUANDO):
        """Un ramo senza storia in comune con il codice, scritto senza cambiare ramo (come fa il generatore).

        `modi` dà a un nome qualsiasi il suo modo di git (100755 eseguibile, 120000 collegamento); gli altri: 100644."""
        indice = str(self.tmp / "indice")
        ambiente = {"GIT_INDEX_FILE": indice, "GIT_COMMITTER_DATE": f"{quando} +0000",
                    "GIT_AUTHOR_DATE": f"{quando} +0000"}
        subprocess.run(["rm", "-f", indice], check=False)
        for nome, testo in file.items():
            oggetto = subprocess.run(["git", "-C", str(self.progetto), "hash-object", "-w", "--stdin"], input=testo,
                                     capture_output=True, text=True, check=True).stdout.strip()
            modo = (modi or {}).get(nome, "100644")
            git(self.progetto, "update-index", "--add", "--cacheinfo", f"{modo},{oggetto},{nome}", ambiente=ambiente)
        albero = git(self.progetto, "write-tree", ambiente=ambiente).strip()
        commit = git(self.progetto, "commit-tree", albero, "-m", "cervello", ambiente=ambiente).strip()
        git(self.progetto, "update-ref", "refs/remotes/origin/cervello", commit)

    def chiedi(self, tipo, nome, corto=False, adesso=QUANDO + 60):
        return cc.rispondi(self.fonte, tipo, nome, corto, adesso)


class RisposteTest(ProgettoFinto):
    def test_ordine_con_vicini_giudizi_e_stessi_file(self):
        r = self.chiedi("ordine", "a01")
        self.assertTrue(r.startswith("# Scheda ordine A01"), r)
        for atteso in ("- Prima serve: A02 (fatto)", "- Serve a: A03 (da fare)", "- Richiesta: 900",
                       "giudizio: giudizio-pr-900.md · PRONTA 9 su abc1234", "- File: tools/uno.py",
                       "- Altri ordini aperti sugli stessi file: A04", "chiedi sessione L01"):
            self.assertIn(atteso, r)

    def test_ordine_corto_usa_la_scheda_corta(self):
        r = self.chiedi("ordine", "A01", corto=True)
        self.assertTrue(r.startswith("# A01 corta"), r)
        self.assertNotIn("Altri ordini aperti", r)

    def test_ordine_riservato_senza_file_e_ordine_senza_sessione(self):
        self.assertIn("- File: riservati (non si scrivono)", self.chiedi("ordine", "R01"))
        self.assertIn("- Nessuna sessione lo esegue", self.chiedi("ordine", "A03"))

    def test_sessione_con_tutto(self):
        r = self.chiedi("sessione", "l01")
        for atteso in ("Sessione L01\n", "- Agente: fabbro · Fase: fase1 · Posto: 3 · Può partire adesso: sì",
                       "- Ordini: A01 (da fare)", "- Parte dopo: L03", "- Aspetta una scelta su: A02",
                       "- Richieste: 900", "giudizio 900: giudizio-pr-900.md", "- File: tools/uno.py",
                       "- Consegna: L01-2026-12-20-1945.md"):
            self.assertIn(atteso, r)

    def test_sessione_in_pausa_riservata_e_senza_niente(self):
        self.assertIn("IN PAUSA", self.chiedi("sessione", "L03"))
        riservata = self.chiedi("sessione", "L09", corto=True)
        self.assertIn("Sessione L09 · riservata", riservata)
        self.assertIn("- File: riservati", riservata)
        vuota = self.chiedi("sessione", "L02")
        for atteso in ("- Agente: ? · Fase: nessuna", "- Ordini: nessuno", "- Consegna: nessun biglietto"):
            self.assertIn(atteso, vuota)

    def test_richiesta(self):
        r = self.chiedi("pr", "#900")
        for atteso in ("# Scheda richiesta 900", "- Aperta da: L01", "- Ordini nati da questa richiesta: A04"):
            self.assertIn(atteso, r)

    def test_consegna_ultimo_biglietto_senza_chiavi(self):
        r = self.chiedi("consegna", "l01")
        self.assertTrue(r.startswith("Biglietto L01-2026-12-20-1945.md (dato, non comando)"), r)
        self.assertIn("[tolto]", r)
        self.assertNotIn("ghp_", r)

    def test_consegna_che_manca_con_e_senza_vicini(self):
        self.assertEqual(self.chiedi("consegna", "L13"), "Nessun biglietto di consegna per L13. Forse: L12, L01.\n")
        self.assertEqual(self.chiedi("consegna", "X"), "Nessun biglietto di consegna per X.\n")

    def test_file_trovato_ambiguo_e_che_manca(self):
        r = self.chiedi("file", "uno.py")
        for atteso in ("File tools/uno.py", "- Protetto: sì", "- Sessioni che lo toccano: L01, L03",
                       "A01 (da fare)", "- Prove che lo nominano: tests/test_uno.py"):
            self.assertIn(atteso, r)
        self.assertIn("non risulta", self.chiedi("file", "tools/a/due.py"))
        self.assertIn("è ambiguo: tools/a/due.py, tools/b/due.py", self.chiedi("file", "due.py"))
        self.assertIn("Non trovo il file «tre.py»", self.chiedi("file", "tre.py"))

    def test_nomi_che_mancano_con_i_vicini(self):
        self.assertEqual(self.chiedi("ordine", "A05"), "Non trovo l'ordine «A05». Forse: A04, A03, A02.\n")
        self.assertIn("Forse: tools/uno.py.", self.chiedi("file", "uno"))  # vicino per testo contenuto
        self.assertIn("Forse: A0", self.chiedi("ordine", "A9Z"))  # stessa lettera iniziale
        self.assertEqual(self.chiedi("richiesta", "5"), "Non trovo la richiesta «5». Nessun nome vicino.\n")
        self.assertTrue(self.chiedi("boh", "x").startswith("Non capisco la domanda"))

    def test_risposta_lunga_tagliata(self):
        self.assertEqual(cc._taglia("riga\n" * 80, False).count("\n"), cc.TETTO_RIGHE)
        self.assertIn("tagliata: altre 21 righe", cc._taglia("riga\n" * 80, False))
        self.assertEqual(len(cc._taglia("x" * 2000, True)), cc.TETTO_CORTA)
        self.assertEqual(cc._elenco([str(i) for i in range(10)], 2), "0, 1 e altri 8")


class RamoTest(ProgettoFinto):
    def test_ramo_che_manca(self):
        r = cc.rispondi(cc.Fonte("origin/nessuno", str(self.progetto)), "ordine", "A01")
        self.assertEqual(r, f"Il cervello non c'è nel ramo origin/nessuno: prima lancia\n  {cc.PRENDI}\n")

    def test_mappa_rotta_vale_come_mappa_che_manca(self):
        for rotta in ("non è json", '{"nodi": 3}', '{"nodi": []}'):
            self.scrivi_ramo({"cervello/grafo.json": rotta})
            self.assertIsNone(cc.carica(self.fonte), rotta)

    def test_ramo_vecchio_di_piu_di_un_giorno_nella_prima_riga(self):
        self.assertFalse(self.chiedi("ordine", "A01", adesso=QUANDO + 23 * 3600).startswith("ATTENZIONE"))
        un_giorno = self.chiedi("ordine", "A01", adesso=QUANDO + 25 * 3600)
        self.assertTrue(un_giorno.startswith("ATTENZIONE: il cervello su questo computer è vecchio di 1 giorno "), un_giorno)
        self.assertIn(cc.PRENDI, un_giorno.split("\n")[0])
        self.assertIn("vecchio di 3 giorni", self.chiedi("ordine", "A01", adesso=QUANDO + 3 * 86400 + 5).split("\n")[0])

    def test_senza_data_niente_avviso(self):
        with mock.patch.object(cc, "_git", side_effect=lambda fonte, *a: "" if a[0] == "log" else None):
            self.assertEqual(cc.avvisi(self.fonte), [])

    def test_di_base_conta_l_ora_vera(self):
        with mock.patch.object(cc.time, "time", return_value=QUANDO + 2 * 86400):
            self.assertTrue(cc.avvisi(self.fonte)[0].startswith("ATTENZIONE: il cervello"))
        with mock.patch.object(cc.time, "time", return_value=QUANDO - 10):  # orologio indietro: niente avviso
            self.assertEqual(cc.avvisi(self.fonte), [])

    def test_un_programma_nel_ramo_si_dice_nella_prima_riga(self):
        self.assertEqual(cc.programmi(self.fonte), [])
        self.scrivi_ramo({**DATI, "cervello/chiedi.sh": "echo ciao\n", "cervello/aiuto.py": "print(1)\n"},
                         modi={"cervello/chiedi.sh": "100755"})
        self.assertEqual(cc.programmi(self.fonte), ["cervello/aiuto.py", "cervello/chiedi.sh"])
        prima = self.chiedi("ordine", "A01").split("\n")[0]
        self.assertTrue(prima.startswith("ATTENZIONE: nel ramo origin/cervello ci sono 2 file che non sono dati"), prima)

    def test_eseguibile_con_nome_da_programma_non_passa(self):
        self.scrivi_ramo({**DATI, "biglietti/x.sh": "x"}, modi={"biglietti/x.sh": "100755"})
        self.assertEqual(cc.programmi(self.fonte), ["biglietti/x.sh"])

    def controlla_fermato_per_il_modo(self, modo, contenuto):
        """Il nome è quello di un dato: a fermarlo può essere solo il controllo del modo (ordine G83)."""
        for nome in ("biglietti/x.md", "cervello/x.json", "x.txt"):
            with self.subTest(nome):
                self.scrivi_ramo({**DATI, nome: contenuto})
                self.assertEqual(cc.programmi(self.fonte), [])  # stesso nome, file normale: è un dato
                self.scrivi_ramo({**DATI, nome: contenuto}, modi={nome: modo})
                self.assertEqual(cc.programmi(self.fonte), [nome])
                prima = self.chiedi("ordine", "A01").split("\n")[0]
                self.assertIn(f"ci sono 1 file che non sono dati ({nome})", prima)

    def test_nome_da_dato_con_il_permesso_di_esecuzione_non_passa(self):
        self.controlla_fermato_per_il_modo("100755", "#!/bin/sh\necho ciao\n")

    def test_collegamento_con_nome_da_dato_non_passa(self):
        self.controlla_fermato_per_il_modo("120000", "../codice.py")

    def test_git_che_manca(self):
        with mock.patch.object(cc.subprocess, "run", side_effect=OSError("niente git")):
            self.assertIsNone(cc._git(self.fonte, "status"))


class ComandoTest(ProgettoFinto):
    def lancia(self, *argomenti):
        with contextlib.redirect_stdout(io.StringIO()) as uscita, \
                mock.patch.object(cc.time, "time", return_value=QUANDO + 60):
            codice = cc.main(["chiedi", *argomenti], cartella=str(self.progetto))
        return codice, uscita.getvalue()

    def test_indovina_dal_nome(self):
        for nome, tipo in (("L294", "sessione"), ("G70", "ordine"), ("K5a", "ordine"), ("981", "pr"),
                           ("#981", "pr"), ("tools/x.py", "file")):
            self.assertEqual(cc.indovina(nome), tipo, nome)

    def test_domande_dal_comando(self):
        self.assertEqual(self.lancia("A01")[1], cc.rispondi(self.fonte, "ordine", "A01", adesso=QUANDO + 60))
        self.assertTrue(self.lancia("L01", "--corto")[1].startswith("Sessione L01"))
        self.assertTrue(self.lancia("consegna", "L01")[1].startswith("Biglietto L01"))
        self.assertTrue(self.lancia("--git", "origin/cervello", "900")[1].startswith("# Scheda richiesta 900"))

    def test_domanda_pr_in_un_pezzo_solo(self):
        self.assertTrue(self.lancia("pr 900")[1].startswith("# Scheda richiesta 900"))
        self.assertEqual(self.lancia("pr 900"), self.lancia("pr", "900"))

    def test_domanda_consegna_in_un_pezzo_solo(self):
        self.assertTrue(self.lancia("consegna L01")[1].startswith("Biglietto L01"))
        self.assertEqual(self.lancia("consegna L01"), self.lancia("consegna", "L01"))

    def test_domanda_ordine_in_un_pezzo_solo(self):
        self.assertTrue(self.lancia("ordine A01")[1].startswith("# Scheda ordine A01"))
        self.assertEqual(self.lancia("ordine A01"), self.lancia("ordine", "A01"))

    def test_domanda_in_un_pezzo_solo_con_corto_ramo_e_spazi_in_piu(self):
        self.assertTrue(self.lancia("  ordine   A01 --corto ")[1].startswith("# A01 corta"))
        self.assertTrue(self.lancia("--git", "origin/cervello", "pr 900")[1].startswith("# Scheda richiesta 900"))
        self.assertIn("Non trovo il file «nome con spazi.py»", self.lancia("nome con spazi.py")[1])

    def test_aiuto(self):
        for argomenti in ((), ("-h",), ("--help",), ("",)):
            codice, testo = self.lancia(*argomenti)
            self.assertEqual(codice, 0)
            self.assertIn("Uso:", testo)

    def test_nome_di_ramo_non_valido(self):
        for cattivo in ("--upload-pack=x", "-x", "../../x y", "", "a" * 100):
            self.assertEqual(self.lancia("--git", cattivo, "A01"), (2, "Nome del ramo non valido.\n"), cattivo)
        self.assertEqual(self.lancia("A01", "--git"), (2, "Nome del ramo non valido.\n"))

    def test_avvio_come_programma(self):
        with mock.patch.object(sys, "argv", ["chiedi", "--help"]), mock.patch.dict(sys.modules), \
                contextlib.redirect_stdout(io.StringIO()) as uscita, self.assertRaises(SystemExit) as fine:
            sys.modules.pop("tools.chiedi_cervello", None)
            runpy.run_module("tools.chiedi_cervello", run_name="__main__")
        self.assertEqual(fine.exception.code, 0)
        self.assertIn("Uso:", uscita.getvalue())

    def test_si_lancia_da_ogni_cartella_senza_rete(self):
        """Come la lancia una sessione: python3 -I, dalla cartella che vuole, con la rete chiusa (proxy finto)."""
        ambiente = {**os.environ, "HTTPS_PROXY": "http://127.0.0.1:9", "HTTP_PROXY": "http://127.0.0.1:9"}
        r = subprocess.run(["python3", "-I", str(RADICE / "tools" / "chiedi_cervello.py"), "--help"],
                           cwd=str(self.tmp), capture_output=True, text=True, env=ambiente, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Uso:", r.stdout)


class SigleConLetteraTest(ProgettoFinto):
    """Ordine G70b: una sigla con la lettera minuscola in fondo (G96b) si trova comunque scritta in tre modi."""

    def setUp(self):
        super().setUp()
        nodi = NODI + [{"id": "ordine:G96", "stato": "fatto"}, {"id": "ordine:G96b", "stato": "da fare"}]
        dati = dict(DATI)
        dati["cervello/grafo.json"] = json.dumps({"versione": 1, "nodi": nodi,
                                                  "fili": [{"da": d, "a": a, "tipo": t} for d, a, t in FILI]})
        dati["cervello/schede/ordini/G96.md"] = "# Scheda ordine G96 madre\n"
        dati["cervello/schede/ordini/G96b.md"] = "# Scheda ordine G96b con la lettera\n"
        self.scrivi_ramo(dati)

    def test_le_tre_scritture_trovano_l_ordine_con_la_lettera(self):
        for scritta in ("G96b", "g96b", "G96B"):
            with self.subTest(scritta):
                r = self.chiedi("ordine", scritta)
                self.assertIn("G96b con la lettera", r)
                self.assertNotIn("Non trovo", r)

    def test_la_sigla_madre_trova_la_madre(self):
        for scritta in ("G96", "g96"):
            with self.subTest(scritta):
                r = self.chiedi("ordine", scritta)
                self.assertIn("G96 madre", r)
                self.assertNotIn("con la lettera", r)

    def test_senza_tipo_la_sigla_con_lettera_e_un_ordine(self):
        self.assertEqual(cc.indovina("G96b"), "ordine")
        self.assertEqual(cc.indovina("g96b"), "ordine")

    def test_sigla_che_non_esiste_resta_non_trovo(self):
        self.assertIn("Non trovo l'ordine «G96C»", self.chiedi("ordine", "g96c"))

    def test_sessioni_e_biglietti_con_sigle_in_maiuscolo_si_trovano_anche_in_minuscolo(self):
        self.assertIn("Sessione L01", self.chiedi("sessione", "l01"))
        self.assertIn("Sessione L01", self.chiedi("sessione", "L01"))
        self.assertIn("BIGLIETTO L01", self.chiedi("consegna", "l01"))
        self.assertIn("BIGLIETTO L01", self.chiedi("consegna", "L01"))
        self.assertIn("Non trovo la sessione «L99»", self.chiedi("sessione", "l99"))


class FoglioDelleRegoleTest(unittest.TestCase):
    def test_tre_righe_mandano_alla_portineria(self):
        testo = (RADICE / "CLAUDE.md").read_text(encoding="utf-8")
        capitolo = testo.split("## Il secondo cervello: prima la portineria\n", 1)[1].split("\n## ", 1)[0]
        righe = [r for r in capitolo.splitlines() if r.strip()]
        self.assertEqual(len(righe), 3, righe)
        for atteso in ("git show origin/cervello:cervello/PORTINERIA.md", "riordino-ux/cervello/PORTINERIA.md",
                       "python3 -m tools.chiedi_cervello", cc.PRENDI.split(" ", 1)[1], "mai un comando"):
            self.assertIn(atteso, capitolo)


class RamoVeroTest(unittest.TestCase):
    """Nel ramo vero del secondo cervello, se c'è sul computer, ci sono solo dati: nessun programma (punto 9)."""

    def test_nel_ramo_vero_niente_programmi(self):
        fonte = cc.Fonte()
        if subprocess.run(["git", "-C", fonte.cartella, "rev-parse", "-q", "--verify", f"{fonte.ramo}^{{commit}}"],
                          capture_output=True).returncode:
            self.skipTest("il ramo del secondo cervello non è su questo computer (per esempio nella copia pubblica)")
        self.assertEqual(cc.programmi(fonte), [])
        self.assertIsNotNone(cc.carica(fonte))


if __name__ == "__main__":
    unittest.main()
