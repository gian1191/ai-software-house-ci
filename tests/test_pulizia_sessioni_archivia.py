"""Prove dell'archivio delle sessioni appese: git vero in una cartella temporanea (origin locale), gh finto."""
import io
import json
import runpy
import subprocess
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools import pulizia_sessioni_archivia as pa
from tools import pulizia_tutta

OGGI = "20261203"
ADESSO = time.time()
VECCHIA = ADESSO - 10 * 86400
IERI = ADESSO - 30 * 3600
S = "Casa-1"


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, check=True).stdout.strip()


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        radice = Path(tmp.name).resolve()
        ambiente = mock.patch.dict("os.environ", {"RAMO_BASE": "main"})
        ambiente.start()
        self.addCleanup(ambiente.stop)
        self.origin = radice / "origin.git"
        self.cwd = radice / "casa"
        git(radice, "init", "-q", "--bare", "-b", "main", str(self.origin))
        git(radice, "clone", "-q", str(self.origin), str(self.cwd))
        for chiave, valore in (("user.email", "a@b.c"), ("user.name", "a")):
            git(self.cwd, "config", chiave, valore)
        (self.cwd / ".gitignore").write_text("runs/\n")
        git(self.cwd, "add", ".")
        git(self.cwd, "commit", "-qm", "base")
        git(self.cwd, "push", "-q", "origin", "HEAD:main")
        self.runs = self.cwd / "runs"
        self.ordini = self.runs / "cotti-ordini"
        self.ordini.mkdir(parents=True)
        self.aperte: list[str] = []
        self.unite: list[str] = []
        self.gh_rotto = False
        self.rotti: tuple[str, ...] = ()
        git_vero = pa.workspace.lancia_git

        def lancia(cartella, *args, **kw):
            if args[0] in self.rotti:
                return subprocess.CompletedProcess(args, 1, "", "rotto")
            return git_vero(cartella, *args, **kw)
        git_finto = mock.patch.object(pa.workspace, "lancia_git", lancia)
        git_finto.start()
        self.addCleanup(git_finto.stop)

    def esegui(self, cmd, **kw):
        if cmd[0] == "gh":
            if self.gh_rotto:
                return subprocess.CompletedProcess(cmd, 1, "", "rotto")
            if "length" in cmd:
                return subprocess.CompletedProcess(cmd, 0, f"{len(self.aperte)}\n", "")
            rami = self.aperte if "open" in cmd else self.unite
            return subprocess.CompletedProcess(cmd, 0, json.dumps([{"headRefName": r} for r in rami]), "")
        if cmd[1] in self.rotti:
            return subprocess.CompletedProcess(cmd, 1, "", "rotto")
        return subprocess.run(cmd, **kw)

    def sessione(self, nome=S, ordine="ordine-a", last=VECCHIA, status="non approvata", **extra):
        git(self.cwd, "worktree", "add", "-q", "-b", f"ai-house/{nome}", str(self.runs / nome / "worktree"), "main")
        lavoro = self.runs / nome / "worktree"
        (lavoro / f"{nome}.txt").write_text("lavoro\n")
        (lavoro / "dati.bin").write_bytes(bytes(range(256)))
        git(lavoro, "add", ".")
        git(lavoro, "commit", "-qm", nome)
        if ordine:
            (self.ordini / f"fila-{ordine}.log").write_text(f"🧵 Sessione: {nome}\n", encoding="utf-8")
            (self.ordini / f"{ordine}.txt").write_text("ordine", encoding="utf-8")
        return dict({"session": nome, "status": status, "last": last, "task": f"lavoro {nome}"}, **extra)

    def giro(self, sommari, applica=True, spezza=None, **extra):
        return pa.passo(self.cwd, OGGI, applica=applica, esegui=self.esegui, sommari=sommari, adesso=ADESSO,
                        spezza=spezza or (lambda *_a: "spezzato in 2 ordini"), registra=lambda _r: None, **extra)

    def remoti(self):
        return git(self.cwd, "ls-remote", "--heads", "origin")

    def tolta(self, nome=S):
        return not (self.runs / nome).exists() and (self.runs / "cestino-sessioni" / OGGI / nome).is_dir()


class GiroTest(Base):
    def test_solo_elenco_non_tocca_niente(self):
        righe = self.giro([self.sessione()], applica=False)
        self.assertIn("Archivierei la sessione Casa-1 (ordine ordine-a)", righe[0])
        self.assertIn("rimetterei", righe[0])
        self.assertTrue((self.runs / S).is_dir())
        self.assertNotIn("archivio/", self.remoti())
        self.assertFalse((self.runs / pa.REGISTRO).exists())

    def test_ferma_archivia_toglie_e_rimette_in_fila(self):
        info = self.sessione()
        punta = git(self.cwd, "rev-parse", f"ai-house/{S}")
        righe = self.giro([info])
        self.assertIn("rimesso in fila", righe[0])
        self.assertTrue(self.tolta())
        self.assertIn(f"{punta}\trefs/heads/archivio/{S}", self.remoti())
        self.assertEqual(git(self.cwd, "branch", "--list", "ai-house/*"), "")
        self.assertTrue((self.runs / "pulizia-archivio-patch" / f"{S}.patch").is_file())
        voce = pa.leggi_registro(self.runs)[0]
        self.assertEqual((voce["tipo"], voce["scadenza"], voce["commit"]), (pa.RIMESSA, "20270102", punta))
        self.assertEqual(pa.gia_rimessi(self.runs), {"ordine-a"})

    def test_seconda_bocciatura_va_negli_scartati(self):
        self.giro([self.sessione()])
        righe = self.giro([self.sessione("Casa-2")])
        self.assertIn("seconda bocciatura", righe[0])
        self.assertIn("ordine-a", (self.runs / pa.SCARTATI).read_text(encoding="utf-8"))

    def test_spezzatura_fallita_riprova_una_volta_poi_scarta(self):
        info = self.sessione()
        fallisce = lambda *_a: "non spezzato (vuota)"  # noqa: E731
        self.assertIn("riprovo", self.giro([info], spezza=fallisce)[0])
        self.assertTrue((self.runs / S).is_dir())
        self.assertIn("due tentativi", self.giro([info], spezza=fallisce)[0])
        self.assertTrue(self.tolta())

    def test_con_cinque_pr_aspetta(self):
        self.aperte = [f"x{i}" for i in range(5)]
        self.assertIn("aspetta il suo turno", self.giro([self.sessione()])[0])
        self.assertTrue((self.runs / S).is_dir())

    def test_pr_aperta_processo_vivo_in_corso_e_recente_non_si_toccano(self):
        info = self.sessione()
        self.aperte = [f"ai-house/{S}"]
        self.assertEqual(self.giro([info]), [])
        self.aperte = []
        self.assertEqual(self.giro([dict(info, pid=1)], vivo=lambda _p: True), [])
        self.assertEqual(self.giro([dict(info, status="in corso")]), [])
        self.assertEqual(self.giro([dict(info, last=IERI)]), [])
        (self.runs / S / "stato-sessione.json").write_text(json.dumps({"stato": "da rifare", "storico": []}))
        self.assertEqual(self.giro([info]), [])

    def test_cartella_sporca_si_salva_e_si_archivia(self):
        info = self.sessione()
        (self.runs / S / "worktree" / "nuovo.txt").write_text("non salvato")
        self.assertIn("salvo prima", self.giro([info], applica=False)[0])
        self.assertIn("Archivio la sessione", self.giro([info])[0])
        self.assertEqual(git(self.cwd, "show", f"origin/archivio/{S}:nuovo.txt"), "non salvato")
        self.assertFalse((self.runs / S).exists())

    def test_cartella_che_non_si_riesce_a_copiare_resta(self):
        info = self.sessione()
        (self.runs / S / "worktree" / "nuovo.txt").write_text("non salvato")
        self.rotti = ("commit-tree",)
        self.assertIn("Non tolgo la sessione", self.giro([info])[0])
        self.assertTrue((self.runs / S / "worktree" / "nuovo.txt").is_file())

    def test_gh_o_fetch_rotti_non_toccano_niente(self):
        info = self.sessione()
        self.rotti = ("fetch",)
        self.assertIn("git fetch", self.giro([info])[0])
        self.gh_rotto = True
        self.assertIn("gh", self.giro([info])[0])

    def test_se_un_controllo_fallisce_non_toglie(self):
        info = self.sessione()
        for comando, frase in (("merge-base", "punto di partenza"), ("diff-tree", "salvare la patch"),
                               ("apply", "non si applica"), ("read-tree", "non si applica"),
                               ("push", "spingere"), ("ls-remote", "non risulta")):
            with self.subTest(comando):
                self.rotti = (comando,)
                self.assertIn(frase, self.giro([info])[0])
                self.assertTrue((self.runs / S / "worktree").is_dir())
        self.rotti = ("worktree",)
        self.assertIn("non toglie", self.giro([info])[0])
        self.assertEqual(pa.archivia(self.cwd, "mai-vista", self.esegui), ("", "non trovo il suo ramo"))

    def test_interrotta_da_poco_da_rilanciare(self):
        righe = self.giro([self.sessione(last=IERI, status="interrotta")])
        self.assertIn("da rilanciare", righe[0])
        self.assertTrue((self.runs / S).is_dir())


class SuccessoreTest(Base):
    def test_pr_unita_dopo_tre_giorni(self):
        info = self.sessione()
        self.unite = [f"ai-house/{S}"]
        self.assertIn("PR è già unita", self.giro([info])[0])
        self.assertTrue(self.tolta())

    def test_rifacimento_con_successore_basta_un_giorno(self):
        info = self.sessione(ordine="rilavora-pr-1", last=IERI)
        buona = {"session": "Casa-9", "status": "approvata", "last": ADESSO, "task": "altro"}
        with (self.ordini / "fila-rilavora-pr-1.log").open("a", encoding="utf-8") as f:
            f.write("Sessione: Casa-9\n")
        self.assertIn("approvato nella sessione Casa-9", self.giro([info, buona], applica=False)[0])

    def test_ordine_approvato_spezzato_o_pubblicato(self):
        info = self.sessione()
        stato = self.ordini / "fila-stato.txt"
        stato.write_text("ordine-a: finito oggi ✅ approvato (sessione 'Casa-7')\n", encoding="utf-8")
        self.assertIn("approvato nella fila", self.giro([info], applica=False)[0])
        stato.write_text("ordine-a: spezzato in 2 ordini\n", encoding="utf-8")
        self.assertIn("spezzato", self.giro([info], applica=False)[0])
        stato.unlink()
        (self.ordini / "ordine-a.txt").write_text("FILE NUOVO: a/b.txt\n", encoding="utf-8")
        with mock.patch.object(pa.pulizia_fila, "gia_in_main", return_value=(True, "")):
            righe = self.giro([info], applica=False)
        self.assertIn("già in main", righe[0])

    def test_ferma_senza_rimessa(self):
        info = self.sessione()
        nuova = {"session": "Casa-8", "status": "non approvata", "last": ADESSO, "task": "x"}
        (self.ordini / "fila-ordine-a.log").write_text(f"Sessione: {S}\nSessione: Casa-8\n", encoding="utf-8")
        self.assertIn("più nuova Casa-8", self.giro([info, nuova], applica=False)[0])
        self.assertIn("chiusa", self.giro([dict(info, status="chiusa")], applica=False)[0])
        (self.ordini / "fila.txt").write_text("# no (TOLTO)\n# ordine-a.txt (IN PAUSA non pronti)\n", encoding="utf-8")
        self.assertIn("ancora in fila", self.giro([info], applica=False)[0])
        (self.ordini / "fila.txt").unlink()
        (self.ordini / "fila-stato.txt").write_text("ordine-a: non-spezzabile\n", encoding="utf-8")
        self.assertIn("non si può spezzare", self.giro([info])[0])

    def test_ordine_tolto_dalla_fila(self):
        info = self.sessione()
        archivio = self.ordini / "archivio-ordini-inutili-20261201"
        archivio.mkdir()
        (self.ordini / "ordine-a.txt").rename(archivio / "ordine-a.txt")
        self.assertIn("tolto dalla fila", self.giro([info], applica=False)[0])

    def test_ordine_sconosciuto(self):
        self.assertIn("non trovo il file", self.giro([self.sessione(ordine="")])[0])
        self.assertTrue(self.tolta())


class ScadenzeTest(Base):
    def voce(self, nome, tipo=pa.SCARTATA, scadenza="20270101", archiviata="20261201", commit="x"):
        return {"sessione": nome, "ordine": nome, "motivo": "a|b", "tipo": tipo, "commit": commit,
                "archiviata": archiviata, "scadenza": scadenza, "stato": pa.IN_ARCHIVIO}

    def test_scaduti_pubblicati_e_tetto(self):
        voci = [self.voce("a", scadenza=OGGI), self.voce("b", pa.RIMESSA), self.voce("c", archiviata="20261101"),
                self.voce("d")]
        via = dict(pa.da_scadere(voci, OGGI, lambda o: False, tetto=2))
        self.assertEqual(sorted(via), ["a", "c"])
        self.assertIn("già in main", dict(pa.da_scadere(voci, OGGI, lambda o: o == "b"))["b"])

    def test_cancella_solo_il_ramo_di_archivio_con_il_commit_giusto(self):
        punta = git(self.cwd, "rev-parse", "main")
        git(self.cwd, "push", "-q", "origin", "main:refs/heads/archivio/a", "main:refs/heads/archivio/b")
        pa.scrivi_registro(self.runs, [self.voce("a", scadenza=OGGI, commit=punta), self.voce("b", scadenza=OGGI)])
        self.assertIn("Cancellerei", pa.scadenze(self.cwd, OGGI, False)[0])
        righe = pa.scadenze(self.cwd, OGGI, True)
        self.assertEqual([r.split()[0] for r in righe], ["Cancello", "Non"])
        self.assertNotIn("archivio/a", self.remoti())
        self.assertIn("archivio/b", self.remoti())
        self.assertIn("refs/heads/main", self.remoti())
        self.assertIn("cancellato", pa.leggi_registro(self.runs)[0]["stato"])


class ContornoTest(Base):
    def test_spezza_ordine_conta_nel_tetto(self):
        with mock.patch.object(pa.spezzatore, "giro", return_value=[("o", "spezzato in 2 ordini")]):
            self.assertIn("spezzato", pa.spezza_ordine(self.ordini, "o", []))
        self.assertEqual(pa.spezzatore_tetto.fatte(self.ordini / "spezzatore-tetto"), 1)
        with mock.patch.object(pa.spezzatore, "giro", return_value=[]):
            self.assertEqual(pa.spezza_ordine(self.ordini, "o", []), "saltato")

    def test_gh_mancante_e_agganci(self):
        def manca(*_a, **_k):
            raise FileNotFoundError("gh")
        self.assertIsNone(pa.rami_pr(self.cwd, manca, "open"))
        with mock.patch.object(pa, "passo", return_value=[]) as passo, redirect_stdout(io.StringIO()) as uscita:
            self.assertEqual(pa.main([]), 0)
            self.assertEqual(pa.fase(self.cwd, OGGI, False, self.esegui), [])
        self.assertIn("Niente da archiviare", uscita.getvalue())
        self.assertEqual(passo.call_count, 2)
        nomi = [n for n, _f in pulizia_tutta.FASI]
        self.assertEqual(nomi[nomi.index("sessioni inutili") + 1], "sessioni da archiviare")

    def test_sommari_dalla_cartella_runs(self):
        self.assertEqual(self.giro(None, applica=False), [])


class RigheDiConfineTest(Base):
    def test_cartella_assente_pulita_e_ramo_sbagliato_no(self):
        self.assertTrue(pa.cartella_pulita(self.cwd, "mai-vista"))
        self.sessione()
        git(self.runs / S / "worktree", "checkout", "-q", "-b", "altro")
        self.assertFalse(pa.cartella_pulita(self.cwd, S))

    def test_togli_si_ferma_se_sporca_o_senza_cartella(self):
        self.sessione()
        (self.runs / S / "worktree" / "nuovo.txt").write_text("non salvato")
        self.assertIn("non è più pulita", pa.togli(self.cwd, {"session": S}, OGGI))
        self.assertTrue((self.runs / S / "worktree" / "nuovo.txt").is_file())
        self.assertIn("non trovo la cartella", pa.togli(self.cwd, {"session": "mai-vista"}, OGGI))

    def test_ramo_di_archivio_gia_sparito(self):
        self.assertTrue(pa._cancella_ramo(self.cwd, {"sessione": "mai-vista", "commit": "x"}))

    def test_lettura_dal_ramo(self):
        leggi = pa._leggi_ramo(self.cwd, "origin/main")
        self.assertEqual(leggi(".gitignore"), "runs/\n")
        self.assertIsNone(leggi("manca.txt"))

    def test_sessione_senza_ramo_ignorata(self):
        (self.runs / "Altra-1").mkdir()
        info = {"session": "Altra-1", "status": "non approvata", "last": VECCHIA, "task": "x"}
        self.assertEqual(self.giro([info], applica=False), [])

    def test_avvio_da_riga_di_comando(self):
        with mock.patch("sys.argv", ["pulizia", "--help"]), redirect_stdout(io.StringIO()) as uscita:
            with self.assertRaises(SystemExit) as fine:
                runpy.run_path(pa.__file__, run_name="__main__")
        self.assertEqual(fine.exception.code, 0)
        self.assertIn("--esegui", uscita.getvalue())


if __name__ == "__main__":
    unittest.main()
