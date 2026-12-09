"""Ordine B33: il Revisore non spende una chiamata al modello per una richiesta bocciata dalla sua sessione."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import unione_giudizio
from tools.revisore_revisiona import revisiona

APPROVATO = "x: finito 2026-11-20 11:02:10 ✅ approvato dopo 4 cicli (sessione 'S')\n"
NON_APPROVATO = "x: finito 2026-11-20 11:02:10 ⚠️ non approvato entro i cicli massimi dopo 7 cicli (sessione 'S')\n"


def _git(cartella, *argomenti):
    subprocess.run(["git", *argomenti], cwd=cartella, check=True, capture_output=True, text=True)


class RevisionaGiudizio(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.radice = self.tmp.name
        _git(self.radice, "init", "-q", "-b", "main")
        _git(self.radice, "config", "user.email", "p@p")
        _git(self.radice, "config", "user.name", "p")
        (Path(self.radice) / "a.py").write_text("x = 1\n", encoding="utf-8")
        _git(self.radice, "add", ".")
        _git(self.radice, "commit", "-q", "-m", "base")
        _git(self.radice, "update-ref", "refs/remotes/origin/main", "HEAD")
        self.cartella = Path(self.radice) / "runs" / "cotti-ordini"
        self.cartella.mkdir(parents=True)
        (Path(self.radice) / "test_revisore.key").write_bytes(b"0" * 32)
        self.ambiente = mock.patch.dict(os.environ, {"RAMO_BASE": "main",
                                                     "REVISORE_CHIAVE": str(Path(self.radice) / "test_revisore.key")})
        self.ambiente.start()
        self.chiamate = []

    def tearDown(self):
        self.ambiente.stop()
        self.tmp.cleanup()

    def ramo(self, tema, messaggio, contenuto="x = 1\ny = 2\n"):
        _git(self.radice, "checkout", "-q", "-b", f"ai/{tema}", "main")
        (Path(self.radice) / "a.py").write_text(contenuto, encoding="utf-8")
        _git(self.radice, "commit", "-q", "-am", messaggio)
        _git(self.radice, "checkout", "-q", "main")

    def chiama(self, ruolo, messaggi):
        self.chiamate.append(ruolo)
        return '{"approved": true, "feedback": "Tutto ok", "issues": []}'

    def revisiona(self, tema):
        return revisiona(self.radice, tema, "richiesta", chiama=self.chiama, raccogli=lambda *a: "Controlli superati")

    def test_bocciata_dalla_sessione_non_chiama_il_modello(self):
        (self.cartella / "fila-stato.txt").write_text(NON_APPROVATO, encoding="utf-8")
        self.ramo("pr-7", "Unione PR 7 (ai-house/S)")
        ok, motivo = self.revisiona("pr-7")
        self.assertFalse(ok)
        self.assertIn("non unito: il Revisore della sessione aveva detto no", motivo)
        self.assertEqual(self.chiamate, [])
        self.assertFalse((Path(self.radice) / "runs" / "revisioni" / "pr-7.json").exists())

    def test_registro_mancante_non_chiama_il_modello(self):
        self.ramo("pr-7", "Unione PR 7 (ai-house/S)")
        ok, motivo = self.revisiona("pr-7")
        self.assertFalse(ok)
        self.assertIn("senza esito", motivo)
        self.assertEqual(self.chiamate, [])

    def test_registro_illeggibile_non_chiama_il_modello(self):
        (self.cartella / "fila-stato.txt").mkdir()
        self.ramo("pr-7", "Unione PR 7 (ai-house/S)")
        ok, motivo = self.revisiona("pr-7")
        self.assertFalse(ok)
        self.assertIn("senza esito", motivo)
        self.assertEqual(self.chiamate, [])

    def test_con_il_si_di_titolare_si_va_avanti(self):
        (self.cartella / "fila-stato.txt").write_text(NON_APPROVATO, encoding="utf-8")
        (self.cartella / "unioni-permesse.txt").write_text("SI-TITOLARE pr-7\n", encoding="utf-8")
        self.ramo("pr-7", "Unione PR 7 (ai-house/S)")
        self.assertEqual(self.revisiona("pr-7"), (True, "Tutto ok"))
        self.assertEqual(self.chiamate, ["Revisore"])

    def test_lavoro_vuoto_non_chiama_il_modello(self):
        (self.cartella / "fila-stato.txt").write_text(APPROVATO, encoding="utf-8")
        self.ramo("pr-7", "Unione PR 7 (ai-house/S)", contenuto="x = 1\nx = 1\n")
        ok, motivo = self.revisiona("pr-7")
        self.assertFalse(ok)
        self.assertIn("lavoro vuoto", motivo)
        self.assertEqual(self.chiamate, [])

    def test_approvata_dalla_sessione_va_avanti_come_oggi(self):
        (self.cartella / "fila-stato.txt").write_text(APPROVATO, encoding="utf-8")
        self.ramo("pr-7", "Unione PR 7 (ai-house/S)")
        self.assertEqual(self.revisiona("pr-7"), (True, "Tutto ok"))
        self.assertEqual(self.chiamate, ["Revisore"])
        self.assertTrue((Path(self.radice) / "runs" / "revisioni" / "pr-7.json").exists())

    def test_commit_senza_ramo_non_va_avanti(self):
        (self.cartella / "fila-stato.txt").write_text(APPROVATO, encoding="utf-8")
        self.ramo("pr-7", "Unione PR 8 (ai-house/S)")
        ok, motivo = self.revisiona("pr-7")
        self.assertFalse(ok)
        self.assertIn("Unione PR 7", motivo)
        self.assertEqual(self.chiamate, [])

    def test_tema_che_non_e_una_richiesta_come_oggi(self):
        self.ramo("prova", "Aggiunge y")
        self.assertEqual(self.revisiona("prova"), (True, "Tutto ok"))
        self.assertEqual(self.chiamate, ["Revisore"])
        self.ramo("pr-7-bis", "Unione PR 7 (ai-house/S)")
        self.assertEqual(self.revisiona("pr-7-bis"), (True, "Tutto ok"))

    def test_giudizio_richiesta_fuori_dal_revisore(self):
        self.assertIsNone(unione_giudizio.giudizio_richiesta(self.radice, "prova", ""))
        ok, motivo = unione_giudizio.giudizio_richiesta(self.radice, "pr-9", "")
        self.assertFalse(ok)
        self.assertIn("PR 9", motivo)


if __name__ == "__main__":
    unittest.main()
