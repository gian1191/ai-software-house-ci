"""Rami rimasti scoperti: skills, safe_shell, static_lookup, squad_pm, test_mirati, youtube, to_markdown, stato_db."""
import json
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from typing import Any, Callable, Optional
from unittest import mock

from tools import (fila_pubblicazione, rilancio_non_approvata, safe_shell, skills, squad_pm, stato_db, static_lookup,
                   test_mirati as mirati, to_markdown, unioni_stato)
from youtube_tool import navigate, transcript


def esegui_righe(modulo, prima: int, ultima: int, spazio: dict) -> dict:
    """Esegue solo le righe prima..ultima (1-based) del file del modulo, tenendo i numeri di riga veri."""
    righe = Path(modulo.__file__).read_text().splitlines(keepends=True)
    exec(compile("\n" * (prima - 1) + "".join(righe[prima - 1:ultima]), modulo.__file__, "exec"), spazio)
    return spazio


def cerca_riga(modulo, inizio: str) -> int:
    righe = Path(modulo.__file__).read_text().splitlines()
    return next(i for i, r in enumerate(righe, 1) if r.startswith(inizio))


class RamiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_skills_con_spazio_gia_finito(self):
        testo = skills.render([{"name": "a", "body": "x" * 50}, {"name": "b", "body": "y"}], max_chars=10)
        self.assertTrue(testo.startswith("Skill da seguire:"))

    def test_grep_senza_argomenti(self):
        self.assertIn("ok", safe_shell.run_allowed(self.dir, "grep"))

    def test_file_che_non_sta_nella_cartella(self):
        (self.dir / "a.txt").write_text("x")
        with mock.patch.object(Path, "relative_to", side_effect=ValueError):
            self.assertIsNone(static_lookup.trova_statico(self.dir, "a.txt"))

    def test_squadra_con_risposta_che_non_e_un_dizionario(self):
        emessi = []
        esito = squad_pm.scrivi_con_squadra("task", "contesto", mock.MagicMock(), lambda *a: "non un dizionario",
                                            emessi.append)
        self.assertIsNone(esito)
        self.assertEqual(len(emessi), 1)

    def test_ultima_unione_senza_git(self):
        with mock.patch.object(unioni_stato.subprocess, "run", side_effect=OSError):
            self.assertEqual(unioni_stato._ultima_pr_unita(self.dir), "")

    def test_test_mirati_solo_documentazione(self):
        (self.dir / "tests").mkdir()
        self.assertIsNone(mirati.moduli_di_test(self.dir, "tests", ["README.md"]))

    def test_pr_da_eventi_con_righe_strane(self):
        cartella = self.dir / "s1"
        cartella.mkdir()
        (cartella / "events.jsonl").write_text('[1]\n{"text": "PR 12"}\n')
        self.assertIsInstance(fila_pubblicazione.pr_da_eventi(self.dir, "s1"), str)

    def test_video_senza_informazioni(self):
        ydl = mock.MagicMock()
        ydl.__enter__.return_value.extract_info.return_value = None
        with mock.patch.object(navigate.yt_dlp, "YoutubeDL", return_value=ydl), self.assertRaises(ValueError):
            navigate.video_info("https://youtu.be/x")

    def test_database_con_psycopg_finto(self):
        finto = types.SimpleNamespace(connect=mock.MagicMock(return_value="connessione"))
        with mock.patch.dict(sys.modules, {"psycopg": finto}), mock.patch.dict(stato_db.os.environ, {"DATABASE_URL": "x"}):
            self.assertEqual(stato_db._connessione(), "connessione")

    def test_pdf_con_docling_finto(self):
        convertitore = mock.MagicMock()
        convertitore.return_value.convert.return_value.document.export_to_markdown.return_value = "# testo"
        modulo = types.SimpleNamespace(DocumentConverter=convertitore)
        with mock.patch.dict(sys.modules, {"docling": types.ModuleType("docling"), "docling.document_converter": modulo}):
            self.assertEqual(to_markdown.pdf_to_markdown("a.pdf"), "# testo")

    def test_moduli_youtube_opzionali_mancanti(self):
        from youtube_tool import visual
        with mock.patch.dict(sys.modules, {"youtube_tool.transcript": None, "youtube_tool.navigate": None}):
            # I nomi di typing servono con Python 3.13: lì le annotazioni si calcolano subito (dalla 3.14 no).
            esegui_righe(visual, cerca_riga(visual, "get_transcript:"), cerca_riga(visual, "    from youtube_tool.navigate") + 2,
                         {"Any": Any, "Callable": Callable, "Optional": Optional})
        with mock.patch.dict(sys.modules, {"mlx_whisper": None}):
            spazio = esegui_righe(transcript, cerca_riga(transcript, "# 2. mlx-whisper") + 1,
                                  cerca_riga(transcript, "    mlx_whisper = None"), {})
        self.assertIsNone(spazio["mlx_whisper"])

    def test_trascrizione_con_errore_dichiarato_dalla_libreria(self):
        class NonDisponibile(Exception):
            pass
        api = mock.MagicMock()
        api.return_value.fetch.side_effect = NonDisponibile
        with mock.patch.object(transcript, "YouTubeTranscriptApi", api), \
                mock.patch.object(transcript, "TranscriptsDisabled", NonDisponibile), \
                mock.patch.object(transcript, "_get_transcript_yt_dlp", return_value="testo"):
            self.assertEqual(transcript.get_transcript("https://youtu.be/abcdefghijk"), "testo")


class RilancioNonApprovataTest(unittest.TestCase):
    def test_ordine_nuovo_dal_lavoro_originale(self):
        with tempfile.TemporaryDirectory() as t:
            runs = Path(t)
            (runs / "s1").mkdir()
            (runs / "s1" / "events.jsonl").write_text('non json\n[1]\n{"task": "  fai la cosa  "}\n')
            self.assertEqual(rilancio_non_approvata.task_originale(runs, "s1"), "fai la cosa")
            self.assertIsNone(rilancio_non_approvata.task_originale(runs, "manca"))
            (runs / "s2").mkdir()
            (runs / "s2" / "events.jsonl").write_text('{"altro": 1}\n')
            self.assertIsNone(rilancio_non_approvata.task_originale(runs, "s2"))
            self.assertIsNone(rilancio_non_approvata.prepara(runs, "s2", "py", Path("sh.py"), Path("p")))
            with mock.patch.object(rilancio_non_approvata.consegne_sessione, "consegna", return_value=runs / "h.md"):
                comando = rilancio_non_approvata.prepara(runs, "s1", "py", Path("sh.py"), Path("p"))
        self.assertIn("--sfondo", comando)
        self.assertIn("fai la cosa", comando[comando.index("--task") + 1])


if __name__ == "__main__":
    unittest.main()
