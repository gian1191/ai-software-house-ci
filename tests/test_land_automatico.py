"""Land automatico: nome del ramo, rebase, invio, attese e avvisi, con un esecutore finto."""
import io
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from contextlib import redirect_stderr
from unittest import mock

from tools import land_automatico as la

WT = Path("/finto/work/tema")


def finto(risposte):
    """Esecutore finto: la prima voce il cui testo è nel comando decide (rc, stdout, stderr)."""
    chiamate = []

    def esegui(cmd, **kw):
        testo = " ".join(str(c) for c in cmd)
        chiamate.append(testo)
        for chiave, (rc, out, err) in risposte:
            if chiave in testo:
                return subprocess.CompletedProcess(cmd, rc, out, err)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    esegui.chiamate = chiamate
    return esegui


OK = (0, "", "")
VERDE = [("tools.controlli_pubblici", (0, "True\n", "")), ("rev-parse HEAD", (0, "abc123\n", ""))]


def pubblicazioni(e):
    return [c for c in e.chiamate if c.startswith("tools/session_sync.sh")]


def giro(risposte, avvisi=None):
    e = finto(risposte)
    avvisa = (lambda *a: avvisi.append(a)) if avvisi is not None else None
    return la.lavora("t", "sviluppo", WT, e, lambda s: None, avvisa), e


class ControlliApprovati(unittest.TestCase):
    """Ordine K25: i controlli partono dalla copia approvata (RADICE) e il lavoro va col suo nome vero ai/<tema>."""

    def registra(self, risposte):
        visti = []
        e = finto(risposte)

        def esegui(cmd, **kw):
            visti.append((" ".join(str(c) for c in cmd), kw.get("cwd")))
            return e(cmd, **kw)

        esegui.visti = visti
        return esegui

    def test_controlli_pubblici_partono_dalla_copia_approvata(self):
        e = self.registra(VERDE)
        self.assertEqual(la.controlla("ai/t", "sviluppo", WT, e, lambda s: None), "True")
        cartelle = [cwd for c, cwd in e.visti if "tools.controlli_pubblici" in c]
        self.assertEqual(cartelle, [str(la.RADICE)])

    def test_prova_del_verde_letta_dalla_copia_approvata(self):
        e = self.registra(VERDE)
        self.assertTrue(la.verde_scritto("ai/t", WT, e))
        prova = [(c, cwd) for c, cwd in e.visti if "tools.verde_pubblico_prova" in c]
        self.assertEqual(prova, [(f"{la.PY} -m tools.verde_pubblico_prova controlla t abc123 {la.RADICE}",
                                  str(la.RADICE))])

    def test_un_giro_intero_senza_rami_gemelli(self):
        e = self.registra(VERDE)
        self.assertEqual(la.lavora("t", "sviluppo", WT, e, lambda s: None), "fatto")
        comandi = [c for c, _ in e.visti]
        self.assertFalse([c for c in comandi if "ai-house" in c])
        self.assertIn(f"git -C {WT} push --quiet origin HEAD:refs/heads/ai/t", comandi)
        self.assertIn(f"{la.PY} -m tools.controlli_pubblici pr ai/t sviluppo", comandi)
        self.assertFalse([c for c in comandi if "ls-remote" in c])  # niente più ricerca di nomi liberi
        self.assertFalse(hasattr(la, "ramo_libero"))


class Passi(unittest.TestCase):
    def test_rebase_in_conflitto_si_annulla(self):
        e = finto([("rebase --abort", OK), ("diff --name-only", (0, "a.py\nb.py\n", "")), ("rebase origin", (1, "", ""))])
        self.assertEqual(la.rebase(WT, "sviluppo", e), (False, "a.py b.py"))
        self.assertTrue(any("rebase --abort" in c for c in e.chiamate))

    def test_invio_col_nome_vero_e_mai_forzato(self):
        e = finto([])
        self.assertEqual(la.invia(WT, "t", e), "ai/t")
        push = next(c for c in e.chiamate if " push " in c)
        self.assertNotIn("--force", push)
        self.assertIn("HEAD:refs/heads/ai/t", push)

    def test_nome_vero_con_altra_storia_si_ferma_e_lo_dice(self):
        rifiuto = (1, "", "! [rejected] HEAD -> ai/t (non-fast-forward)")
        with self.assertRaisesRegex(RuntimeError, "invio su ai/t non riuscito.*non-fast-forward"):
            la.invia(WT, "t", finto([(" push ", rifiuto)]))

    def test_invio_fallito(self):
        with self.assertRaises(RuntimeError):
            la.invia(WT, "t", finto([(" push ", (1, "", "rifiutato"))]))

    def test_attesa_poi_verde(self):
        esiti = iter(["Attesa\n", "True\n"])
        dormito = []
        esegui = lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, next(esiti), "")
        self.assertEqual(la.controlla("r", "sviluppo", WT, esegui, dormito.append), "True")
        self.assertEqual(dormito, [la.ATTESA])

    def test_rosso_due_volte(self):
        dormito = []
        e = finto([("tools.controlli_pubblici", (0, "False\n", ""))])
        self.assertEqual(la.controlla("r", "sviluppo", WT, e, dormito.append), "False")
        self.assertEqual(dormito, [20 * 60])


class Giri(unittest.TestCase):
    def test_fatto(self):
        avvisi = []
        esito, e = giro(VERDE, avvisi)
        self.assertEqual((esito, avvisi, len(pubblicazioni(e))), ("fatto", [("fatto", "")], 1))

    def test_conflitto_si_ferma_e_dice_i_file(self):
        avvisi = []
        r = [("rebase --abort", OK), ("diff --name-only", (0, "x.py\n", "")), ("rebase origin", (1, "", ""))]
        self.assertEqual(giro(r, avvisi)[0], "conflitto")
        self.assertEqual(avvisi, [("conflitto", "x.py")])

    def test_rosso_non_pubblica(self):
        esito, e = giro([("tools.controlli_pubblici", (0, "False\n", ""))])
        self.assertEqual((esito, pubblicazioni(e)), ("rosso", []))

    def test_sempre_in_coda(self):
        esito, e = giro([("tools.controlli_pubblici", (0, "Attesa\n", ""))])
        self.assertEqual((esito, pubblicazioni(e)), ("attesa", []))
        self.assertEqual(len([c for c in e.chiamate if " push " in c]), la.GIRI)

    def test_invio_fallito_ferma_tutto(self):
        self.assertEqual(giro([(" push ", (1, "", "no"))])[0], "land-fallito")

    def test_senza_prova_scritta_non_pubblica(self):
        esito, e = giro([("tools.verde_pubblico_prova", (1, "", "manca"))] + VERDE)
        self.assertEqual((esito, pubblicazioni(e)), ("attesa", []))

    def test_base_mossa_dopo_il_verde_rifa_il_giro(self):
        esito, e = giro([("--is-ancestor origin/sviluppo", (1, "", ""))] + VERDE)
        self.assertEqual((esito, pubblicazioni(e)), ("attesa", []))

    def test_conflitto_al_land_riprova(self):
        esito, e = giro([("session_sync.sh", (1, "", "ERRORE: conflitto vero nel rebase"))] + VERDE)
        self.assertEqual((esito, len(pubblicazioni(e))), ("land-fallito", la.GIRI))

    def test_prove_rosse_al_land_non_riprova(self):
        esito, e = giro([("session_sync.sh", (1, "", "ERRORE: test falliti"))] + VERDE)
        self.assertEqual((esito, len(pubblicazioni(e))), ("land-fallito", 1))

    def test_il_land_non_eredita_ramo_base(self):
        visto = {}

        def esegui(cmd, **kw):
            visto.update(kw["env"])
            return subprocess.CompletedProcess(cmd, 0, "", "")

        with mock.patch.dict("os.environ", {"RAMO_BASE": "x"}):
            la.pubblica("t", WT, esegui)
        self.assertNotIn("RAMO_BASE", visto)

    def test_cartella_predefinita_del_tema(self):
        with mock.patch.object(la, "rebase", return_value=(False, "")) as r:
            la.lavora("tema-x", "sviluppo", None, finto([]))
        self.assertEqual(r.call_args.args[0], la.RADICE / "work" / "tema-x")


class AvvisoEAvvio(unittest.TestCase):
    def test_avviso_mac(self):
        with mock.patch.object(la.notifica_mac, "manda") as manda:
            la.avviso_mac("t", "sviluppo")("conflitto", "a.py")
        self.assertIn("conflitto vero nei file a.py", manda.call_args.args[0][-1])

    def test_avviso_che_fallisce_non_rompe(self):
        with mock.patch.object(la.notifica_mac, "manda", side_effect=OSError) as manda:
            la.avviso_mac("t", "sviluppo")("fatto", "")
        manda.assert_called_once()

    def test_senza_test_mirati_non_parte(self):
        with mock.patch.dict("os.environ", {}, clear=True), mock.patch.object(la, "lavora") as lav:
            self.assertEqual(la.main(["x", "t"]), 2)
        lav.assert_not_called()

    def test_main_esito(self):
        with mock.patch.dict("os.environ", {"TEST_CMD": "true"}):
            with mock.patch.object(la, "lavora", return_value="fatto") as lav:
                self.assertEqual(la.main(["x", "t"]), 0)
            self.assertEqual(lav.call_args.args, ("t", "sviluppo"))
            with mock.patch.object(la, "lavora", return_value="rosso"):
                self.assertEqual(la.main(["x", "t", "main"]), 1)

    def test_avvio_come_programma(self):
        with mock.patch.object(sys, "argv", ["land_automatico"]), self.assertRaises(SystemExit) as e:
            runpy.run_module("tools.land_automatico", run_name="__main__")
        self.assertEqual(e.exception.code, 2)


class SoloDallaCasa(unittest.TestCase):
    """Ordine K30: avviato dalla cartella di un lavoro il programma si ferma subito, senza eseguire niente."""

    CASA = Path("/finto/casa")

    def avvia(self, qui, cartella):
        err = io.StringIO()
        with mock.patch.object(la, "_QUI", qui), mock.patch.object(Path, "cwd", return_value=cartella), \
                mock.patch.dict("os.environ", {"TEST_CMD": "true"}), mock.patch.object(la, "lavora") as lav, \
                mock.patch("subprocess.run") as esegui, redirect_stderr(err):
            codice = la.main(["x", "tema"])
        return codice, err.getvalue(), lav, esegui

    def test_caricato_da_un_worktree_si_ferma(self):
        codice, err, lav, esegui = self.avvia(self.CASA / "work" / "tema", self.CASA / "work" / "tema")
        self.assertEqual(codice, 2)
        self.assertIn("lanciami dalla cartella della casa", err)
        self.assertIn(f"cd {self.CASA} && python -m tools.land_automatico tema", err)
        lav.assert_not_called()
        esegui.assert_not_called()

    def test_cartella_corrente_dentro_work_si_ferma(self):
        codice, err, lav, esegui = self.avvia(self.CASA, self.CASA / "work" / "tema" / "tools")
        self.assertEqual(codice, 2)
        self.assertIn("lanciami dalla cartella della casa", err)
        lav.assert_not_called()
        esegui.assert_not_called()

    def test_dalla_casa_parte_come_oggi(self):
        codice, err, lav, _ = self.avvia(self.CASA, self.CASA)
        self.assertNotIn("lanciami", err)
        lav.assert_called_once()
        self.assertEqual(lav.call_args.args, ("tema", "sviluppo"))

    def test_controllo_prima_di_tutto_anche_senza_test_mirati(self):
        with mock.patch.object(la, "_QUI", self.CASA / "work" / "t"), mock.patch.dict("os.environ", {}, clear=True), \
                redirect_stderr(io.StringIO()) as err:
            self.assertEqual(la.main(["x"]), 2)
        self.assertIn("lanciami dalla cartella della casa", err.getvalue())

    def test_la_riga_uso_dice_la_cartella_della_casa(self):
        self.assertIn("cd <casa> && ", la.__doc__)
        self.assertIn("mai dal worktree", la.__doc__)

    def test_la_guida_non_dice_piu_dal_worktree(self):
        guida = (Path(__file__).resolve().parent.parent / "docs" / "architettura" / "land-automatico.md").read_text(
            encoding="utf-8")
        self.assertNotIn("dal worktree del tema", guida)
        self.assertIn("dalla cartella della casa, mai dal worktree", guida)


def _g(cartella, *argomenti):
    return subprocess.run(["git", "-C", str(cartella), *argomenti], check=True, capture_output=True,
                          text=True).stdout.strip()


class RiprovaQuandoSviluppoSiMuove(unittest.TestCase):
    """Ordine K31: su un git vero, se sviluppo si muove il proprio ai/<tema> si toglie e si rimanda, mai forzato."""

    def setUp(self):
        self._cartella = tempfile.TemporaryDirectory()
        base = Path(self._cartella.name)
        self.origin, self.wt, self.altro = base / "origin.git", base / "wt", base / "altro"
        subprocess.run(["git", "init", "-q", "--bare", str(self.origin)], check=True)
        for cartella in (self.wt, self.altro):
            subprocess.run(["git", "init", "-q", str(cartella)], check=True)
            _g(cartella, "config", "user.email", "prova@localhost")
            _g(cartella, "config", "user.name", "Prova")
            _g(cartella, "remote", "add", "origin", str(self.origin))
        (self.altro / "a.txt").write_text("a\n", encoding="utf-8")
        _g(self.altro, "add", "-A")
        _g(self.altro, "commit", "-q", "-m", "inizio")
        _g(self.altro, "push", "-q", "origin", "HEAD:refs/heads/sviluppo")
        _g(self.wt, "fetch", "-q", "origin", "sviluppo")
        _g(self.wt, "checkout", "-q", "-b", "ai/x", "origin/sviluppo")
        (self.wt / "lavoro.txt").write_text("mio\n", encoding="utf-8")
        _g(self.wt, "add", "-A")
        _g(self.wt, "commit", "-q", "-m", "lavoro")

    def tearDown(self):
        self._cartella.cleanup()

    def entra_un_altro_lavoro(self):
        (self.altro / "b.txt").write_text("b\n", encoding="utf-8")
        _g(self.altro, "add", "-A")
        _g(self.altro, "commit", "-q", "-m", "altro lavoro")
        _g(self.altro, "push", "-q", "origin", "HEAD:refs/heads/sviluppo")

    def qualcuno_cambia_il_ramo(self):
        _g(self.altro, "fetch", "-q", "origin", "ai/x")
        _g(self.altro, "checkout", "-q", "-b", "intruso", "FETCH_HEAD")
        (self.altro / "c.txt").write_text("c\n", encoding="utf-8")
        _g(self.altro, "add", "-A")
        _g(self.altro, "commit", "-q", "-m", "di un altro")
        _g(self.altro, "push", "-q", "origin", "HEAD:refs/heads/ai/x")
        _g(self.altro, "checkout", "-q", "-")

    def giro(self, gh=(0, "[]\n", ""), mentre_si_aspetta=()):
        comandi, controlli = [], []
        azioni = list(mentre_si_aspetta)

        def esegui(cmd, **kw):
            testo = " ".join(str(c) for c in cmd)
            comandi.append(testo)
            if cmd[0] == "git":
                return subprocess.run(cmd, **kw)
            if cmd[0] == "gh":
                return subprocess.CompletedProcess(cmd, *gh)
            if "tools.controlli_pubblici" in testo:
                controlli.append(testo)
                if azioni:
                    azioni.pop(0)()
                return subprocess.CompletedProcess(cmd, 0, "True\n", "")
            return subprocess.CompletedProcess(cmd, 0, "", "")  # prova del verde e land: finti, riusciti

        esito = la.lavora("x", "sviluppo", self.wt, esegui, lambda s: None)
        return esito, comandi

    def remoto(self, ramo):
        return _g(self.origin, "rev-parse", "--verify", "-q", f"refs/heads/{ramo}")

    def test_sviluppo_si_muove_il_ramo_si_toglie_e_si_rimanda(self):
        esito, comandi = self.giro(mentre_si_aspetta=[self.entra_un_altro_lavoro])
        self.assertEqual(esito, "fatto")
        self.assertIn(f"git -C {self.wt} push --quiet origin --delete ai/x", comandi)
        self.assertEqual(self.remoto("ai/x"), _g(self.wt, "rev-parse", "HEAD"))
        self.assertFalse([c for c in comandi if "--force" in c])
        self.assertFalse([c for c in comandi if "ai-house/" in c or "-r2" in c])
        self.assertEqual(len([c for c in comandi if c.startswith("gh ")]), 1)

    def test_ramo_cambiato_da_un_altro_non_si_cancella(self):
        intruso = []

        def entrambi():
            self.entra_un_altro_lavoro()
            self.qualcuno_cambia_il_ramo()
            intruso.append(self.remoto("ai/x"))

        esito, comandi = self.giro(mentre_si_aspetta=[entrambi])
        self.assertEqual(esito, "land-fallito")
        self.assertFalse([c for c in comandi if "--delete" in c])
        self.assertEqual(self.remoto("ai/x"), intruso[0])

    def test_con_una_richiesta_aperta_non_si_cancella(self):
        esito, comandi = self.giro(gh=(0, '[{"number": 7}]\n', ""), mentre_si_aspetta=[self.entra_un_altro_lavoro])
        self.assertEqual(esito, "land-fallito")
        self.assertFalse([c for c in comandi if "--delete" in c])
        self.assertIn("gh pr list --head ai/x --state open --json number", comandi)

    def test_rifiuto_per_un_altro_motivo_non_si_cancella(self):
        """Correzione K31 (controllore PR 830): si toglie il ramo solo se il rifiuto dice che sviluppo si è mosso."""
        e = finto([(" push --quiet origin HEAD", (1, "", "remote: error: qualcosa di diverso\n")),
                   ("ls-remote", (0, "abc\trefs/heads/ai/x\n", "")), ("gh ", (0, "[]\n", ""))])
        with self.assertRaises(RuntimeError):
            la.invia(self.wt, "x", e, mio="abc")
        self.assertFalse([c for c in e.chiamate if "--delete" in c or "ls-remote" in c or c.startswith("gh ")])
        self.assertEqual(len([c for c in e.chiamate if " push " in c]), 1)

    def test_gh_che_non_risponde_non_si_cancella(self):
        esito, comandi = self.giro(gh=(1, "", "errore di rete"), mentre_si_aspetta=[self.entra_un_altro_lavoro])
        self.assertEqual(esito, "land-fallito")
        self.assertFalse([c for c in comandi if "--delete" in c])

    def test_ramo_con_altra_storia_al_primo_invio_non_si_cancella(self):
        _g(self.altro, "checkout", "-q", "-b", "estraneo")  # ai/x c'era già, con un'altra storia, e non è nostro
        (self.altro / "d.txt").write_text("d\n", encoding="utf-8")
        _g(self.altro, "add", "-A")
        _g(self.altro, "commit", "-q", "-m", "estraneo")
        _g(self.altro, "push", "-q", "origin", "HEAD:refs/heads/ai/x")
        esito, comandi = self.giro()
        self.assertEqual(esito, "land-fallito")
        self.assertFalse([c for c in comandi if "--delete" in c or c.startswith("gh ")])


# Testi veri di git quando GitHub rifiuta un invio (copiati da git 2.4x).
NON_FAST_FORWARD = """To github.com:gian1191/ai-software-house.git
 ! [rejected]        HEAD -> ai/x (non-fast-forward)
error: failed to push some refs to 'github.com:gian1191/ai-software-house.git'
hint: Updates were rejected because the tip of your current branch is behind
hint: its remote counterpart. If you want to integrate the remote changes,
hint: use 'git pull' before pushing again.
hint: See the 'Note about fast-forwards' in 'git push --help' for details.
"""
FETCH_FIRST = """To github.com:gian1191/ai-software-house.git
 ! [rejected]        HEAD -> ai/x (fetch first)
error: failed to push some refs to 'github.com:gian1191/ai-software-house.git'
hint: Updates were rejected because the remote contains work that you do not
hint: have locally. This is usually caused by another repository pushing to
hint: the same ref. If you want to integrate the remote changes, use
hint: 'git pull' before pushing again.
hint: See the 'Note about fast-forwards' in 'git push --help' for details.
"""
RAMO_PROTETTO = """remote: error: GH006: Protected branch update failed for refs/heads/main.
remote: error: Changes must be made through a pull request.
To github.com:gian1191/ai-software-house.git
 ! [remote rejected] HEAD -> main (protected branch hook declined)
error: failed to push some refs to 'github.com:gian1191/ai-software-house.git'
"""
ACCESSO = """remote: Invalid username or token. Password authentication is not supported for Git operations.
fatal: Authentication failed for 'https://github.com/gian1191/ai-software-house.git/'
"""
SENZA_NOME = "fatal: could not read Username for 'https://github.com': Device not configured\n"


class RifiutoSpiegato(unittest.TestCase):
    """Ordine K32: quando GitHub rifiuta un invio si legge il perché vero, in italiano semplice."""

    def test_sviluppo_si_e_mosso(self):
        for testo in (NON_FAST_FORWARD, FETCH_FIRST):
            with self.subTest(testo=testo.splitlines()[1]):
                self.assertEqual(la.spiega_rifiuto(testo), "sviluppo si è mosso: il lavoro va rimandato")

    def test_ramo_protetto(self):
        self.assertEqual(la.spiega_rifiuto(RAMO_PROTETTO), "GitHub protegge questo ramo: qui non si può scrivere")

    def test_chiave_non_riconosciuta(self):
        for testo in (ACCESSO, SENZA_NOME):
            with self.subTest(testo=testo[:30]):
                self.assertEqual(la.spiega_rifiuto(testo), "GitHub non riconosce la chiave: va rifatto l'accesso")

    def test_errore_sconosciuto_da_la_riga_vera_non_i_consigli(self):
        testo = "error: qualcosa di strano\nhint: use 'git pull' before pushing again.\nhint: altro consiglio\n"
        self.assertEqual(la.spiega_rifiuto(testo), "error: qualcosa di strano")

    def test_senza_righe_riconoscibili_resta_la_coda(self):
        self.assertEqual(la.spiega_rifiuto("x" * 300 + "\n"), "x" * 200)

    def test_l_errore_intero_resta_nel_registro(self):
        with self.assertRaises(RuntimeError) as errore:
            la.invia(WT, "t", finto([(" push ", (1, "", NON_FAST_FORWARD))]))
        self.assertEqual(errore.exception.frase, "sviluppo si è mosso: il lavoro va rimandato")
        self.assertIn("Note about fast-forwards", str(errore.exception))

    def test_nel_giro_l_avviso_dice_sviluppo_si_e_mosso(self):
        err = io.StringIO()
        with mock.patch.object(la.notifica_mac, "manda") as manda, redirect_stderr(err):
            esito = la.lavora("t", "sviluppo", WT, finto([(" push ", (1, "", NON_FAST_FORWARD))]), lambda s: None,
                              la.avviso_mac("t", "sviluppo"))
        self.assertEqual(esito, "land-fallito")
        avviso = manda.call_args.args[0][-1]
        self.assertIn("sviluppo si è mosso", avviso)
        self.assertNotIn("hint", avviso)
        self.assertIn("hint: use 'git pull'", err.getvalue())  # il testo intero va nel registro


if __name__ == "__main__":
    unittest.main()
