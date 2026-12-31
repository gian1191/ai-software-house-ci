"""O29: i rami ai/… fermi e senza richiesta. Git vero su un origin finto nella cartella della prova; gh, ps e avvisi finti."""
import contextlib
import io
import json
import os
import runpy
import shutil
import subprocess
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

from tools import pulizia_automatica, pulizia_rami_fermi as fermi, pulizia_rami_remoti, pulizia_tutta, sessioni_del_piano

GIORNO = 86400
ORA = 1_800_000_000
IDENTITA = {"GIT_AUTHOR_NAME": "p", "GIT_AUTHOR_EMAIL": "p@p", "GIT_COMMITTER_NAME": "p", "GIT_COMMITTER_EMAIL": "p@p"}
ORDINI = {"O1": ("L1", "fatto"), "O2": ("L2", "da fare"), "O3": ("L3", "fatto"), "O4": ("L3", "lavoro")}
GRAFO = {"nodi": [{"id": f"ordine:{o}", "tipo": "ordine", "stato": s} for o, (_l, s) in ORDINI.items()],
         "fili": [{"da": f"sessione:{l}", "a": f"ordine:{o}", "tipo": "esegue"} for o, (l, _s) in ORDINI.items()]}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.origin, self.cwd = Path(tmp.name) / "origin.git", Path(tmp.name) / "copia"
        self.avvisi, self.prima_di, self.gh_rotto = [], {}, False
        self.aperte = [{"headRefName": "ai/con-richiesta", "baseRefName": "sviluppo"}]
        self.base, self.fermo = self.modello
        shutil.copytree(self.cartella, tmp.name, dirs_exist_ok=True)
        self.git("remote", "set-url", "origin", str(self.origin))

    @classmethod
    def setUpClass(cls):
        """Il deposito finto si costruisce una volta sola; ogni prova lavora su una sua copia."""
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.cartella = tmp.name
        cls.modello = cls()._costruisci(Path(tmp.name))

    def _costruisci(self, dove):
        self.origin, self.cwd = dove / "origin.git", dove / "copia"
        subprocess.run(["git", "init", "-q", "--bare", str(self.origin)], check=True)
        subprocess.run(["git", "clone", "-q", str(self.origin), str(self.cwd)], check=True, capture_output=True)
        base = self.commit("base", 30)
        for ramo in ("main", "sviluppo", "ai/l1-in-main", "ai/l2-aperta", "ai/l3-meta", "ai/l99-ignota", "ai/con-richiesta", "altro/x"):
            self.spingi(base, ramo)
        fermo = self.commit("lavoro mai unito", 20)
        self.spingi(fermo, "ai/tema-fermo")
        self.spingi(self.commit("lavoro del secondo giorno", -2), "ai/tema-nuovo")
        self.scrivi_piano(json.dumps(GRAFO))
        return base, fermo

    def git(self, *args, giorni=0, ingresso=None):
        data = f"{ORA - giorni * GIORNO} +0000"
        ambiente = {**os.environ, **IDENTITA, "GIT_AUTHOR_DATE": data, "GIT_COMMITTER_DATE": data}
        return subprocess.run(["git", *args], cwd=self.cwd, check=True, capture_output=True, text=True, env=ambiente,
                              input=ingresso).stdout.strip()

    def commit(self, testo, giorni):
        self.git("commit", "-q", "--allow-empty", "-m", testo, giorni=giorni)
        return self.git("rev-parse", "HEAD")

    def spingi(self, sha, ramo, *opzioni):
        self.git("push", "-q", *opzioni, "origin", f"{sha}:refs/heads/{ramo}")

    def scrivi_piano(self, testo):
        foglia = self.git("hash-object", "-w", "--stdin", ingresso=testo)
        cartella = self.git("mktree", ingresso=f"100644 blob {foglia}\tgrafo.json\n")
        albero = self.git("mktree", ingresso=f"040000 tree {cartella}\tcervello\n")
        self.spingi(self.git("commit-tree", albero, "-m", "dati"), "cervello", "--force")

    def esegui(self, comando, **extra):
        for pezzo, azione in list(self.prima_di.items()):
            if pezzo in comando:
                del self.prima_di[pezzo]
                azione()
        if comando[0] == "ps":
            return subprocess.CompletedProcess(comando, 0, "", "")
        if comando[0] == "gh":
            dati = self.aperte if "open" in comando else []
            return subprocess.CompletedProcess(comando, int(self.gh_rotto), json.dumps(dati), "")
        return subprocess.run(comando, **extra)

    def avvisa(self, _titolo, testo):
        self.avvisi.append(testo)
        return "mac"

    def giro(self, giorno, applica=True):
        return fermi.passo(self.cwd, self.esegui, applica=applica, adesso=ORA + giorno * GIORNO, avvisa=self.avvisa)

    def comando(self, giorno, *argomenti):
        with contextlib.redirect_stdout(io.StringIO()) as detto:
            esito = fermi.main(list(argomenti), cwd=self.cwd, adesso=ORA + giorno * GIORNO)
        return esito, detto.getvalue()

    def su_origin(self, tipo="--heads"):
        coppie = (riga.split("\t") for riga in self.git("ls-remote", "--refs", tipo, "origin").splitlines())
        return {rif.split("/", 2)[2]: sha for sha, rif in coppie}

    def registro(self):
        file = self.cwd / "runs" / fermi.REGISTRO
        return file.read_text(encoding="utf-8") if file.exists() else ""

    def accendi(self):
        """Il giro del primo giorno, poi al settimo Claude guarda l'elenco e dice che è giusto."""
        self.giro(0)
        impronta = fermi.impronta(fermi.leggi_stato(self.cwd / "runs", ORA))
        self.assertEqual(self.comando(7, "guardato", impronta)[0], 0)


class ElencoTest(Base):
    def test_chi_entra_nell_elenco(self):
        righe = "\n".join(self.giro(0, applica=False))
        self.assertIn("ai/l1-in-main su GitHub: è già in main", righe)
        self.assertIn("ai/tema-fermo su GitHub: non è in main, è fermo da 20 giorni", righe)
        self.assertEqual(len(righe.splitlines()), 2)
        self.assertFalse((self.cwd / "runs").exists())

    def test_la_prima_settimana_non_toglie_niente(self):
        prima = self.su_origin()
        self.assertEqual(len(self.giro(0)), 2)
        self.assertEqual(self.giro(6.9), [])  # già detti: non si ripetono
        self.assertEqual((self.su_origin(), self.su_origin("--tags"), self.registro()), (prima, {}, ""))
        self.assertEqual(self.avvisi, [])

    def test_senza_il_controllo_di_claude_resta_solo_elenco(self):
        prima = self.su_origin()
        self.giro(0)
        self.giro(8)
        self.giro(9)
        self.assertEqual(self.su_origin(), prima)
        self.assertEqual(len(self.avvisi), 1)
        self.assertIn("chiedi a Claude", self.avvisi[0])

    def test_un_avviso_non_partito_si_ripete(self):
        self.giro(0)
        with mock.patch.object(self, "avvisa", return_value="nessuno"):
            self.giro(8)
        self.giro(9)
        self.assertEqual(len(self.avvisi), 1)

    def test_nel_dubbio_niente(self):
        self.gh_rotto = True
        self.assertEqual(self.giro(0), [fermi.NON_RISPONDE])
        self.gh_rotto = False
        self.scrivi_piano("{rovinato")
        self.assertEqual(self.giro(0), [fermi.NON_RISPONDE])
        self.git("remote", "set-url", "origin", str(self.cwd / "non-esiste"))
        self.assertEqual(self.giro(0), [fermi.NON_RISPONDE])

    def test_un_commit_che_git_non_legge_resta(self):
        self.assertIsNone(fermi._data_del_commit(self.cwd, self.esegui, "ai/x", "1" * 40))
        self.assertIsNone(fermi._motivo(self.cwd, self.esegui, "1" * 40, 9))

    def test_un_nome_che_sembra_un_comando_resta(self):
        self.spingi(self.base, "ai/x;echo$IFS")
        self.assertNotIn("echo", "".join(self.giro(0)))


class ComandoTest(Base):
    def test_si_accende_solo_dopo_sette_giorni_e_con_l_elenco_visto(self):
        self.giro(0)
        esito, detto = self.comando(6)
        impronta = detto.split()[-1]
        self.assertEqual((esito, "ai/tema-fermo" in detto, "solo elenco, da 6 giorni" in detto), (0, True, True))
        self.assertEqual(self.comando(6, "guardato", impronta)[0], 1)
        self.assertEqual(self.comando(7, "guardato", "altra")[0], 1)
        self.assertEqual(self.comando(7, "guardato", impronta)[0], 0)
        self.assertIn("toglie da sola", self.comando(7)[1])
        self.assertEqual(self.comando(7, "boh")[0], 2)

    def test_dalla_riga_di_comando(self):
        with contextlib.chdir(self.cwd), mock.patch("sys.argv", ["pulizia_rami_fermi", "boh"]), \
                contextlib.redirect_stdout(io.StringIO()), warnings.catch_warnings(), self.assertRaises(SystemExit) as uscita:
            warnings.simplefilter("ignore")  # runpy avvisa che il modulo è già caricato
            runpy.run_module("tools.pulizia_rami_fermi", run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)

    def test_un_errore_nell_elenco_la_tiene_spenta(self):
        self.accendi()
        prima = self.su_origin()
        self.assertEqual(self.comando(7, "sbagliato", "tema-fermo serve ancora")[0], 0)
        self.giro(8)
        self.assertEqual(self.su_origin(), prima)
        self.assertIn("tema-fermo serve ancora", self.comando(8)[1])
        self.assertIn("tema-fermo serve ancora", self.avvisi[0])

    def test_memoria_rovinata_riparte_da_capo(self):
        self.accendi()
        prima = self.su_origin()
        for testo in ("{", "[]", '{"inizio": 0}'):
            (self.cwd / "runs" / fermi.STATO).write_text(testo, encoding="utf-8")
            self.giro(8)
            self.assertEqual(self.su_origin(), prima)


class ToglieTest(Base):
    def test_toglie_solo_quelli_dell_elenco_e_si_rifanno(self):
        prima = self.su_origin()
        self.accendi()
        righe = self.giro(7)
        dopo = self.su_origin()
        self.assertEqual(set(prima) - set(dopo), {"ai/l1-in-main", "ai/tema-fermo"})
        self.assertEqual(dopo, {ramo: sha for ramo, sha in prima.items() if ramo in dopo})
        self.assertEqual(self.su_origin("--tags"), {"archivio/ai/tema-fermo": self.fermo})
        self.assertEqual(len(righe), 2)
        for riga in self.registro().splitlines():
            subprocess.run(riga.partition("per rifarlo: ")[2], shell=True, cwd=self.cwd, check=True, capture_output=True)
        self.assertEqual(self.su_origin(), prima)

    def test_il_registro_si_scrive_prima(self):
        self.accendi()
        visto = []
        self.prima_di["--delete"] = lambda: visto.append((self.registro(), self.su_origin()))
        self.giro(7)
        self.assertIn(f"ai/l1-in-main | {self.base}", visto[0][0])
        self.assertIn("ai/l1-in-main", visto[0][1])

    def test_senza_registro_non_toglie(self):
        self.accendi()
        prima = self.su_origin()
        (self.cwd / "runs" / fermi.REGISTRO).mkdir()
        self.assertIn("non riesco a scrivere il registro", self.giro(7)[0])
        self.assertEqual(self.su_origin(), prima)

    def test_senza_etichetta_il_ramo_resta(self):
        self.accendi()
        with mock.patch.object(pulizia_rami_remoti, "_salva_tag", return_value=""):
            righe = self.giro(7)
        self.assertIn("non riesco a salvare la sua etichetta", righe[1])
        self.assertIn("ai/tema-fermo", self.su_origin())

    def _cambia(self):
        self.spingi(self.fermo, "ai/l1-in-main")

    def test_punta_cambiata_prima_del_ricontrollo(self):
        self.accendi()
        stato = {"sha": self.base, "motivo": fermi.GIA_IN_MAIN}
        self._cambia()
        riga, avanti = fermi.togli(self.cwd, self.esegui, "ai/l1-in-main", stato, self.cwd / "runs")
        self.assertIn("è cambiato nel frattempo", riga)
        self.assertTrue(avanti)
        self.assertEqual(self.registro(), "")

    def test_punta_cambiata_all_ultimo_istante(self):
        self.accendi()
        self.prima_di["--delete"] = self._cambia
        righe = self.giro(7)
        self.assertIn("GitHub non l'ha cancellato", righe[0])
        self.assertEqual(self.su_origin()["ai/l1-in-main"], self.fermo)
        self.assertNotIn("ai/tema-fermo", self.su_origin())  # con gli altri va avanti
        self.assertEqual(self.avvisi, [])

    def test_richiesta_aperta_all_ultimo_momento(self):
        self.accendi()
        voce = {"sha": self.base, "motivo": fermi.GIA_IN_MAIN}
        self.aperte = [{"headRefName": "ai/l1-in-main", "baseRefName": "sviluppo"}]
        self.assertIn("richiesta aperta", fermi.togli(self.cwd, self.esegui, "ai/l1-in-main", voce, self.cwd / "runs")[0])
        self.assertIn("ai/l1-in-main", self.su_origin())

    def test_se_github_rifiuta_si_ferma_e_avvisa(self):
        self.accendi()
        prima = self.su_origin()
        self.git("--git-dir", str(self.origin), "config", "receive.denyDeletes", "true")
        self.assertIn("si ferma", self.giro(7)[-1])
        self.git("--git-dir", str(self.origin), "config", "receive.denyDeletes", "false")
        self.giro(8)
        self.assertEqual(self.su_origin(), prima)
        self.assertEqual(len(self.avvisi), 1)
        self.assertIn("GitHub ha rifiutato", self.avvisi[0])

    def test_commit_vecchio_spinto_oggi_aspetta(self):
        self.accendi()
        self.spingi(self.base, "ai/appena-spinto")
        self.giro(7)
        self.assertIn("ai/appena-spinto", self.su_origin())
        self.giro(14)
        self.assertNotIn("ai/appena-spinto", self.su_origin())

    def test_pochi_per_volta(self):
        for numero in range(6):
            self.spingi(self.base, f"ai/vecchio-{numero}")
        self.accendi()
        prima = len(self.su_origin())
        self.giro(7)
        self.assertEqual(len(self.su_origin()), prima - fermi.PER_GIRO)


class SessioniEAgganciTest(Base):
    def test_quali_sessioni_sono_aperte(self):
        self.git("fetch", "-q", "origin", "+refs/heads/cervello:refs/remotes/origin/cervello")
        concluse = sessioni_del_piano.finite(self.cwd)
        self.assertEqual(concluse, {1})
        self.assertTrue(all(sessioni_del_piano.aperta(r, concluse) for r in ("ai/l2-x", "ai/L3", "ai/l99b-x")))
        self.assertFalse(sessioni_del_piano.aperta("ai/l01-x", concluse) or sessioni_del_piano.aperta("ai/tema", None))
        self.assertTrue(sessioni_del_piano.aperta("ai/l1-x", None))

    def test_le_pulizie_vecchie_lasciano_la_sessione_aperta(self):
        self.git("fetch", "-q", "origin", "+refs/heads/cervello:refs/remotes/origin/cervello")
        with mock.patch.object(pulizia_automatica, "_get_open_prs", return_value={}), \
                mock.patch.object(pulizia_automatica, "_is_session_alive", return_value=False), \
                mock.patch.dict(os.environ, {"RAMO_BASE": "sviluppo"}):
            lavori = {lavoro["ramo"]: lavoro["motivo"] for lavoro in pulizia_automatica.piano(self.cwd)}
        self.assertEqual(lavori["ai/l1-in-main"], "il lavoro è già in sviluppo")
        self.assertNotIn("ai/l2-aperta", lavori)
        chiuse = [{"number": n, "state": "CLOSED", "headRefName": ramo, "closedAt": "2020-01-01T00:00:00Z", "mergedAt": None}
                  for n, ramo in enumerate(("ai/l1-in-main", "ai/l2-aperta"))]
        with mock.patch.object(pulizia_rami_remoti.inutili, "leggi_pr", return_value=chiuse):
            righe = pulizia_rami_remoti.passo(self.cwd, self.esegui)
        self.assertEqual(["ai/l1-in-main" in riga for riga in righe], [True])

    def test_la_fase_della_pulizia_tutta(self):
        fase = dict(pulizia_tutta.FASI)["rami fermi su GitHub"]
        self.assertTrue(fase(self.cwd, "oggi", False, self.esegui))
        righe = fase(self.cwd, "oggi", True, self.esegui)
        self.assertIn(righe[0], (self.cwd / "runs" / "pulizia-automatica.log").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
