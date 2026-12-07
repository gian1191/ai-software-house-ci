"""Land automatico: nome del ramo, rebase, invio, attese e avvisi, con un esecutore finto."""
import runpy
import subprocess
import sys
import unittest
from pathlib import Path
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


if __name__ == "__main__":
    unittest.main()
