import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from types import SimpleNamespace as NS
from unittest import mock

from youtube_tool import __main__ as m

VIDEO = {"title": "T", "id": "i", "channel": "C", "duration": 0, "view_count": 0, "url": "u"}


def cattura(f, *a):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        r = f(*a)
    return r, out.getvalue(), err.getvalue()


class TestComandi(unittest.TestCase):
    def test_search_vuoto_con_risultati_e_errore(self):
        a = NS(query="q", max=3)
        with mock.patch.object(m, "search", return_value=[]):
            self.assertIn("Nessun risultato", cattura(m.cmd_search, a)[1])
        with mock.patch.object(m, "search", return_value=[VIDEO, {**VIDEO, "duration": 5, "view_count": 1000}]):
            r, out, _ = cattura(m.cmd_search, a)
        self.assertEqual(r, 0)
        self.assertIn("Durata: N/A", out)
        self.assertIn("1,000", out)
        with mock.patch.object(m, "search", side_effect=RuntimeError("no")):
            self.assertEqual(cattura(m.cmd_search, a)[0], 1)

    def test_info_completa_vuota_e_errore(self):
        a = NS(url="u")
        rel = [{"title": f"r{i}", "channel": "c"} for i in range(7)]
        info = {"title": "T", "id": "i", "channel": "C", "duration": 9, "upload_date": "2020",
                "view_count": 5, "description": "d" * 600, "related_videos": rel}
        with mock.patch.object(m, "video_info", return_value=info):
            r, out, _ = cattura(m.cmd_info, a)
        self.assertEqual(r, 0)
        self.assertIn("e altri 2", out)
        vuoto = {**info, "duration": 0, "upload_date": "", "view_count": 0, "description": "", "related_videos": []}
        with mock.patch.object(m, "video_info", return_value=vuoto):
            out = cattura(m.cmd_info, a)[1]
        self.assertIn("Data upload: N/A", out)
        self.assertIn("Descrizione: N/A", out)
        with mock.patch.object(m, "video_info", side_effect=RuntimeError("no")):
            self.assertEqual(cattura(m.cmd_info, a)[0], 1)

    def test_transcript_e_describe(self):
        with mock.patch.object(m, "get_transcript", return_value="testo"):
            self.assertEqual(cattura(m.cmd_transcript, NS(url="u", lang=["it"]))[1], "testo\n")
        with mock.patch.object(m, "get_transcript", side_effect=RuntimeError("no")):
            self.assertEqual(cattura(m.cmd_transcript, NS(url="u", lang=None))[0], 1)
        with mock.patch.object(m, "describe_video", return_value="risposta"):
            self.assertEqual(cattura(m.cmd_describe, NS(url="u", domanda="d"))[1], "risposta\n")
        with mock.patch.object(m, "describe_video", side_effect=RuntimeError("no")):
            self.assertEqual(cattura(m.cmd_describe, NS(url="u", domanda="d"))[0], 1)

    def test_main_senza_comando_stampa_aiuto_e_con_comando_lo_esegue(self):
        with mock.patch.object(sys, "argv", ["x"]):
            self.assertEqual(cattura(m.main)[0], 1)
        with mock.patch.object(sys, "argv", ["x", "search", "q"]), mock.patch.object(m, "search", return_value=[]):
            self.assertEqual(cattura(m.main)[0], 0)

    def test_esecuzione_come_script(self):
        import runpy
        with mock.patch.object(sys, "argv", ["x"]), self.assertRaises(SystemExit) as c:
            cattura(runpy.run_module, "youtube_tool.__main__", None, "__main__")
        self.assertEqual(c.exception.code, 1)


if __name__ == "__main__":
    unittest.main()
