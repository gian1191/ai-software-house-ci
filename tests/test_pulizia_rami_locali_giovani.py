"""C93: la pulizia dei rami locali non toglie la cartella (o il ramo) di una sessione appena partita.

Un ramo appena nato non ha commit suoi: è «antenato» del ramo base come un ramo già unito.
Le prove creano da sole un progetto git finto in una cartella provvisoria (vanno anche senza .git).
"""
import json
import os
import subprocess
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from tools import pulizia_rami_locali

DUE_GIORNI = 2 * 24 * 3600


def g(cartella, *a, quando=None):
    env = dict(os.environ)
    if quando is not None:  # data finta: il registro del ramo (reflog) la usa come data di nascita
        env["GIT_COMMITTER_DATE"] = f"@{int(quando)} +0000"
    subprocess.run(["git", *a], cwd=cartella, check=True, capture_output=True, env=env)


def rami(cartella):
    return subprocess.run(["git", "branch"], cwd=cartella, capture_output=True, text=True).stdout


def quando_iso(secondi):
    return datetime.fromtimestamp(secondi, timezone.utc).isoformat()


def gh_finto(unite=None):
    """`gh pr list --state merged` risponde con le richieste unite in `unite` (ramo -> elenco); il resto è git vero."""
    def esegui(cmd, **kw):
        if cmd[0] == "gh":
            ramo = cmd[cmd.index("--head") + 1]
            risposta = (unite or {}).get(ramo, [])
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(risposta), stderr="")
        return subprocess.run(cmd, **kw)
    return esegui


class RamiGiovaniTest(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        base = Path(self.t.name)
        origine = base / "o.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origine)], check=True)
        self.c = base / "c"
        subprocess.run(["git", "clone", "-q", str(origine), str(self.c)], check=True, capture_output=True)
        g(self.c, "config", "user.email", "a@b.c")
        g(self.c, "config", "user.name", "t")
        (self.c / "a").write_text("1")
        g(self.c, "add", ".")
        g(self.c, "commit", "-qm", "uno")
        g(self.c, "push", "-q", "origin", "HEAD:main")
        g(self.c, "fetch", "-q", "origin")
        for patcher in (mock.patch.object(pulizia_rami_locali, "_sessione_viva", return_value=False),
                        mock.patch.dict(os.environ, {"RAMO_BASE": "main"})):
            patcher.start()
            self.addCleanup(patcher.stop)

    def _cartella(self, ramo, quando=None):
        percorso = Path(self.t.name) / ramo.replace("/", "-")
        g(self.c, "worktree", "add", "-q", "-b", ramo, str(percorso), "origin/main", quando=quando)
        return percorso

    def _senza_registro(self, ramo):
        g(self.c, "reflog", "expire", "--expire=all", f"refs/heads/{ramo}")

    def test_cartella_nata_adesso_resta_con_la_sua_riga(self):
        percorso = self._cartella("ai/l92-lavoro")
        righe = pulizia_rami_locali.passo(self.c, esegui=gh_finto())
        self.assertTrue(percorso.exists())
        self.assertIn("ai/l92-lavoro", rami(self.c))
        self.assertIn("Lascio ai/l92-lavoro: cartella nata da poco (0 minuti).", righe)

    def test_prova_senza_applicare_dice_la_stessa_riga(self):
        self._cartella("ai/nuovo")
        righe = pulizia_rami_locali.passo(self.c, esegui=gh_finto(), applica=False)
        self.assertEqual(righe, ["Lascio ai/nuovo: cartella nata da poco (0 minuti)."])

    def test_ramo_senza_cartella_nato_adesso_resta(self):
        g(self.c, "branch", "ai/solo-ramo", "origin/main")
        righe = pulizia_rami_locali.passo(self.c, esegui=gh_finto())
        self.assertIn("ai/solo-ramo", rami(self.c))
        self.assertIn("Lascio ai/solo-ramo: ramo nato da poco (0 minuti).", righe)

    def test_cartella_vecchia_di_due_giorni_e_gia_nel_ramo_base_va_tolta(self):
        percorso = self._cartella("ai/vecchio", quando=time.time() - DUE_GIORNI)
        righe = pulizia_rami_locali.passo(self.c, esegui=gh_finto())
        self.assertFalse(percorso.exists())
        self.assertNotIn("ai/vecchio", rami(self.c))
        self.assertIn("Cancellato il ramo locale ai/vecchio: il lavoro è già in main.", righe)

    def test_la_frase_dice_il_ramo_base_vero(self):
        subprocess.run(["git", "push", "-q", "origin", "main:sviluppo"], cwd=self.c, check=True, capture_output=True)
        g(self.c, "fetch", "-q", "origin")
        g(self.c, "branch", "ai/fatto", "origin/sviluppo", quando=time.time() - DUE_GIORNI)
        with mock.patch.dict(os.environ, {"RAMO_BASE": "sviluppo"}):
            righe = pulizia_rami_locali.passo(self.c, esegui=gh_finto())
        self.assertEqual(righe, ["Cancellato il ramo locale ai/fatto: il lavoro è già in sviluppo."])

    def test_ramo_unito_davvero_ieri_va_tolto(self):
        ieri = time.time() - 25 * 3600
        g(self.c, "checkout", "-qb", "ai/unito", quando=ieri)
        (self.c / "b").write_text("2")
        g(self.c, "add", ".")
        g(self.c, "commit", "-qm", "lavoro", quando=ieri)
        g(self.c, "checkout", "-q", "main")
        g(self.c, "merge", "-q", "--no-ff", "-m", "unione", "ai/unito")
        g(self.c, "push", "-q", "origin", "HEAD:main")
        g(self.c, "fetch", "-q", "origin")
        pulizia_rami_locali.passo(self.c, esegui=gh_finto())
        self.assertNotIn("ai/unito", rami(self.c))

    def test_ramo_giovane_con_richiesta_unita_va_tolto(self):
        percorso = self._cartella("ai/pr-unita")
        unita = {"headRefOid": "0" * 40, "mergedAt": quando_iso(time.time() + 60)}  # unita dopo la nascita
        pulizia_rami_locali.passo(self.c, esegui=gh_finto(unite={"ai/pr-unita": [unita]}))
        self.assertFalse(percorso.exists())
        self.assertNotIn("ai/pr-unita", rami(self.c))

    def test_richiesta_con_la_stessa_punta_conta_unita(self):
        percorso = self._cartella("ai/stessa-punta")
        punta = subprocess.run(["git", "rev-parse", "ai/stessa-punta"], cwd=self.c,
                               capture_output=True, text=True, check=True).stdout.strip()
        unita = {"headRefOid": punta, "mergedAt": quando_iso(time.time() - DUE_GIORNI)}
        pulizia_rami_locali.passo(self.c, esegui=gh_finto(unite={"ai/stessa-punta": [unita]}))
        self.assertFalse(percorso.exists())

    def test_richiesta_vecchia_con_lo_stesso_nome_non_conta(self):
        percorso = self._cartella("ai/nome-riusato")
        vecchia = {"headRefOid": "0" * 40, "mergedAt": quando_iso(time.time() - DUE_GIORNI)}
        righe = pulizia_rami_locali.passo(self.c, esegui=gh_finto(unite={"ai/nome-riusato": [vecchia]}))
        self.assertTrue(percorso.exists())
        self.assertIn("Lascio ai/nome-riusato: cartella nata da poco (0 minuti).", righe)

    def test_gh_che_risponde_con_errore_lascia_il_ramo(self):
        percorso = self._cartella("ai/gh-errore")

        def esegui(cmd, **kw):
            if cmd[0] == "gh":  # uscita con errore: anche se stampa qualcosa, non ci si crede
                unita = [{"headRefOid": "0" * 40, "mergedAt": quando_iso(time.time() + 60)}]
                return subprocess.CompletedProcess(cmd, 1, stdout=json.dumps(unita), stderr="niente rete")
            return subprocess.run(cmd, **kw)
        pulizia_rami_locali.passo(self.c, esegui=esegui)
        self.assertTrue(percorso.exists())

    def test_senza_registro_conta_la_data_della_cartella(self):
        giovane = self._cartella("ai/giovane")
        vecchia = self._cartella("ai/vecchia")
        for ramo in ("ai/giovane", "ai/vecchia"):
            self._senza_registro(ramo)
        dati = subprocess.run(["git", "rev-parse", "--absolute-git-dir"], cwd=vecchia,
                              capture_output=True, text=True, check=True).stdout.strip()
        prima = time.time() - DUE_GIORNI
        os.utime(Path(dati) / "commondir", (prima, prima))
        righe = pulizia_rami_locali.passo(self.c, esegui=gh_finto())
        self.assertTrue(giovane.exists())
        self.assertIn("Lascio ai/giovane: cartella nata da poco (0 minuti).", righe)
        self.assertFalse(vecchia.exists())
        self.assertNotIn("ai/vecchia", rami(self.c))

    def test_eta_non_leggibile_resta(self):
        g(self.c, "branch", "ai/muto", "origin/main", quando=time.time() - DUE_GIORNI)
        self._senza_registro("ai/muto")
        righe = pulizia_rami_locali.passo(self.c, esegui=gh_finto())
        self.assertIn("ai/muto", rami(self.c))
        self.assertIn("Lascio ai/muto: non riesco a sapere quando è nato il ramo.", righe)

    def _gh_rotto(self, risposta):
        def esegui(cmd, **kw):
            if cmd[0] == "gh":
                if isinstance(risposta, Exception):
                    raise risposta
                return subprocess.CompletedProcess(cmd, 0, stdout=risposta, stderr="")
            return subprocess.run(cmd, **kw)
        return esegui

    def test_gh_che_non_parte_lascia_il_ramo(self):
        percorso = self._cartella("ai/senza-gh")
        righe = pulizia_rami_locali.passo(self.c, esegui=self._gh_rotto(OSError("gh non c'è")))
        self.assertTrue(percorso.exists())
        self.assertIn("Lascio ai/senza-gh: cartella nata da poco (0 minuti).", righe)

    def test_gh_che_risponde_non_json_lascia_il_ramo(self):
        percorso = self._cartella("ai/gh-strano")
        righe = pulizia_rami_locali.passo(self.c, esegui=self._gh_rotto("non è json"))
        self.assertTrue(percorso.exists())
        self.assertIn("Lascio ai/gh-strano: cartella nata da poco (0 minuti).", righe)

    def test_commondir_non_leggibile_resta(self):
        percorso = self._cartella("ai/senza-data")
        self._senza_registro("ai/senza-data")
        vero_stat = Path.stat

        def stat(self_path, *a, **kw):
            if self_path.name == "commondir":
                raise PermissionError("non leggibile")
            return vero_stat(self_path, *a, **kw)
        with mock.patch.object(Path, "stat", stat):
            righe = pulizia_rami_locali.passo(self.c, esegui=gh_finto())
        self.assertTrue(percorso.exists())
        self.assertIn("Lascio ai/senza-data: non riesco a sapere quando è nata la cartella.", righe)

    def test_cartella_che_git_non_legge_resta(self):
        percorso = self._cartella("ai/rotta")
        self._senza_registro("ai/rotta")
        vero = pulizia_rami_locali._git

        def rotto(args, cartella, esegui=subprocess.run):
            if args[:2] == ["rev-parse", "--absolute-git-dir"]:
                return subprocess.CompletedProcess(args, 128, stdout="", stderr="rotto")
            return vero(args, cartella, esegui)
        with mock.patch.object(pulizia_rami_locali, "_git", side_effect=rotto):
            righe = pulizia_rami_locali.passo(self.c, esegui=gh_finto())
        self.assertTrue(percorso.exists())
        self.assertIn("Lascio ai/rotta: non riesco a sapere quando è nata la cartella.", righe)


if __name__ == "__main__":
    unittest.main()
