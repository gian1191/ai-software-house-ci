"""Test per youtube_tool usando unittest e mock (senza rete)."""
import unittest
from unittest.mock import patch, MagicMock, mock_open, call
import sys
import os
import tempfile
import shutil
import argparse

# Aggiungi la root del progetto al path per importare youtube_tool
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from youtube_tool.navigate import search, channel_videos, playlist_videos, video_info, related
from youtube_tool import transcript
from youtube_tool.transcript import get_transcript, _extract_video_id, _vtt_to_text
from youtube_tool import visual


def esegui_ricerca_finta(mock_outline, mock_whole, mock_answer):
    """Fa girare run_research con risposte finte e restituisce i messaggi detti."""
    from pathlib import Path
    from tools.research import run_research
    import tempfile

    mock_outline.return_value = ["Sezione 1"]
    mock_whole.return_value = "Contenuto sezione"
    mock_answer.return_value = "Sintesi finale"
    say_calls = []

    def fake_say(msg: str):
        say_calls.append(msg)

    with tempfile.TemporaryDirectory() as tmpdir:
        run_dir = Path(tmpdir) / "run"
        run_dir.mkdir(parents=True)

        def fake_ask(messages, max_tokens=None, **kwargs):
            return "risposta"
        run_research("Task di test", run_dir, fake_ask, say=fake_say)
    return say_calls
from youtube_tool.visual import describe_video
from youtube_tool.__main__ import main, cmd_search, cmd_info, cmd_transcript, cmd_describe, create_parser
# Import per i test dei nuovi moduli
from model_gateway import VISION_CHAIN


class TestNavigate(unittest.TestCase):
    """Test per le funzioni di navigazione YouTube."""

    @patch('youtube_tool.navigate.yt_dlp.YoutubeDL')
    def test_search(self, mock_ydl_class):
        """Test search restituisce lista video con campi attesi."""
        mock_ydl = MagicMock()
        mock_ydl_class.return_value.__enter__.return_value = mock_ydl
        mock_ydl.extract_info.return_value = {
            'entries': [
                {'id': 'abc123', 'title': 'Video 1', 'channel': 'Canale A', 'duration': 120, 'view_count': 1000},
                {'id': 'def456', 'title': 'Video 2', 'channel': 'Canale B', 'duration': 240, 'view_count': 2000},
            ]
        }

        results = search('query test', n=2)

        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]['id'], 'abc123')
        self.assertEqual(results[0]['title'], 'Video 1')
        self.assertEqual(results[0]['channel'], 'Canale A')
        self.assertEqual(results[0]['duration'], 120)
        self.assertEqual(results[0]['view_count'], 1000)
        self.assertIn('url', results[0])
        mock_ydl.extract_info.assert_called_once_with('ytsearch2:query test', download=False)

    @patch('youtube_tool.navigate.yt_dlp.YoutubeDL')
    def test_search_empty(self, mock_ydl_class):
        """Test search con risultati vuoti."""
        mock_ydl = MagicMock()
        mock_ydl_class.return_value.__enter__.return_value = mock_ydl
        mock_ydl.extract_info.return_value = {'entries': []}

        results = search('query vuota', n=5)
        self.assertEqual(results, [])

    @patch('youtube_tool.navigate.yt_dlp.YoutubeDL')
    def test_channel_videos(self, mock_ydl_class):
        """Test channel_videos estrae video dal canale."""
        mock_ydl = MagicMock()
        mock_ydl_class.return_value.__enter__.return_value = mock_ydl
        mock_ydl.extract_info.return_value = {
            'entries': [
                {'id': 'vid1', 'title': 'Video Canale 1', 'channel': 'Canale Test', 'duration': 60, 'view_count': 500},
                {'id': 'vid2', 'title': 'Video Canale 2', 'channel': 'Canale Test', 'duration': 90, 'view_count': 800},
            ]
        }

        results = channel_videos('https://www.youtube.com/@canaletest', n=2)

        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]['id'], 'vid1')
        mock_ydl.extract_info.assert_called_once_with('https://www.youtube.com/@canaletest', download=False)

    @patch('youtube_tool.navigate.yt_dlp.YoutubeDL')
    def test_playlist_videos(self, mock_ydl_class):
        """Test playlist_videos estrae video dalla playlist."""
        mock_ydl = MagicMock()
        mock_ydl_class.return_value.__enter__.return_value = mock_ydl
        mock_ydl.extract_info.return_value = {
            'entries': [
                {'id': 'pl1', 'title': 'Playlist Video 1', 'channel': 'Canale P', 'duration': 300, 'view_count': 10000},
                {'id': 'pl2', 'title': 'Playlist Video 2', 'channel': 'Canale P', 'duration': 180, 'view_count': 5000},
            ]
        }

        results = playlist_videos('https://www.youtube.com/playlist?list=PLxxx', n=2)

        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]['title'], 'Playlist Video 1')
        mock_ydl.extract_info.assert_called_once_with('https://www.youtube.com/playlist?list=PLxxx', download=False)

    @patch('youtube_tool.navigate.yt_dlp.YoutubeDL')
    def test_video_info(self, mock_ydl_class):
        """Test video_info restituisce dizionario completo con related_videos."""
        mock_ydl = MagicMock()
        mock_ydl_class.return_value.__enter__.return_value = mock_ydl
        mock_ydl.extract_info.return_value = {
            'id': 'video123',
            'title': 'Titolo Video Completo',
            'channel': 'Canale Ufficiale',
            'uploader': 'Canale Ufficiale',
            'duration': 600,
            'upload_date': '20240115',
            'description': 'Descrizione del video',
            'view_count': 15000,
            'related_videos': [
                {'id': 'rel1', 'title': 'Relato 1', 'channel': 'Canale R', 'duration': 200},
                {'id': 'rel2', 'title': 'Relato 2', 'channel': 'Canale R', 'duration': 300},
            ]
        }

        info = video_info('https://www.youtube.com/watch?v=video123')

        self.assertEqual(info['id'], 'video123')
        self.assertEqual(info['title'], 'Titolo Video Completo')
        self.assertEqual(info['channel'], 'Canale Ufficiale')
        self.assertEqual(info['duration'], 600)
        self.assertEqual(info['upload_date'], '20240115')
        self.assertEqual(info['description'], 'Descrizione del video')
        self.assertEqual(info['view_count'], 15000)
        self.assertEqual(len(info['related_videos']), 2)
        self.assertEqual(info['related_videos'][0]['id'], 'rel1')
        self.assertEqual(info['related_videos'][1]['title'], 'Relato 2')
        mock_ydl.extract_info.assert_called_once_with('https://www.youtube.com/watch?v=video123', download=False)

    @patch('youtube_tool.navigate.yt_dlp.YoutubeDL')
    def test_video_info_no_related(self, mock_ydl_class):
        """Test video_info senza video correlati."""
        mock_ydl = MagicMock()
        mock_ydl_class.return_value.__enter__.return_value = mock_ydl
        mock_ydl.extract_info.return_value = {
            'id': 'video456',
            'title': 'Video Senza Related',
            'channel': 'Canale X',
            'duration': 100,
            'upload_date': '20240201',
            'description': '',
            'view_count': 100,
            'related_videos': None,
        }

        info = video_info('https://www.youtube.com/watch?v=video456')

        self.assertEqual(info['id'], 'video456')
        self.assertEqual(info['related_videos'], [])

    @patch('youtube_tool.navigate.video_info')
    def test_related(self, mock_video_info):
        """Test related chiama video_info e restituisce related_videos."""
        mock_video_info.return_value = {
            'related_videos': [
                {'id': 'rel1', 'title': 'Related 1', 'channel': 'Ch R', 'duration': 100},
                {'id': 'rel2', 'title': 'Related 2', 'channel': 'Ch R', 'duration': 200},
            ]
        }

        results = related('https://www.youtube.com/watch?v=video123')

        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]['id'], 'rel1')
        self.assertEqual(results[1]['title'], 'Related 2')
        mock_video_info.assert_called_once_with('https://www.youtube.com/watch?v=video123')

    @patch('youtube_tool.navigate.video_info')
    def test_related_empty(self, mock_video_info):
        """Test related con lista vuota."""
        mock_video_info.return_value = {'related_videos': []}

        results = related('https://www.youtube.com/watch?v=video123')
        self.assertEqual(results, [])



URL = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"  # gli ID veri hanno 11 caratteri


class TestTranscript(unittest.TestCase):
    def test_extract_video_id(self):
        self.assertEqual(_extract_video_id(URL), "dQw4w9WgXcQ")
        self.assertEqual(_extract_video_id("https://youtu.be/dQw4w9WgXcQ?t=3"), "dQw4w9WgXcQ")
        self.assertIsNone(_extract_video_id("https://example.com/video"))

    def test_api_success_uses_fetch_and_snippets(self):
        api = MagicMock()
        api.return_value.fetch.return_value = MagicMock(snippets=[MagicMock(text="ciao"), MagicMock(text="mondo")])
        with patch.object(transcript, "YouTubeTranscriptApi", api):
            self.assertEqual(get_transcript(URL, ["it"]), "ciao mondo")
        api.return_value.fetch.assert_called_once_with("dQw4w9WgXcQ", languages=["it"])

    def test_falls_back_to_yt_dlp_subtitles(self):
        api = MagicMock()
        api.return_value.fetch.side_effect = RuntimeError("niente")
        with patch.object(transcript, "YouTubeTranscriptApi", api), \
                patch.object(transcript, "_get_transcript_yt_dlp", return_value="dai sottotitoli") as subs:
            self.assertEqual(get_transcript(URL), "dai sottotitoli")
        subs.assert_called_once_with(URL, ["it", "en"])

    def test_falls_back_to_whisper_when_there_are_no_subtitles(self):
        api = MagicMock()
        api.return_value.fetch.side_effect = RuntimeError("niente")
        with patch.object(transcript, "YouTubeTranscriptApi", api), \
                patch.object(transcript, "_get_transcript_yt_dlp", side_effect=RuntimeError("niente")), \
                patch.object(transcript, "mlx_whisper", MagicMock()), \
                patch.object(transcript, "_transcribe_with_whisper", return_value="da whisper"):
            self.assertEqual(get_transcript(URL), "da whisper")

    def test_everything_fails_raises(self):
        api = MagicMock()
        api.return_value.fetch.side_effect = RuntimeError("niente")
        with patch.object(transcript, "YouTubeTranscriptApi", api), \
                patch.object(transcript, "_get_transcript_yt_dlp", side_effect=RuntimeError("niente")), \
                patch.object(transcript, "mlx_whisper", None):
            with self.assertRaises(RuntimeError):
                get_transcript(URL)

    def test_whisper_removes_the_temporary_folder(self):
        folder = tempfile.mkdtemp(prefix="yt_transcript_test_")

        def fake_download(urls):
            open(os.path.join(folder, "audio.m4a"), "w").close()

        ydl = MagicMock()
        ydl.return_value.__enter__.return_value.download.side_effect = fake_download
        with patch.object(transcript.tempfile, "mkdtemp", return_value=folder), \
                patch.object(transcript.yt_dlp, "YoutubeDL", ydl), \
                patch.object(transcript, "free_memory", return_value=None), \
                patch.object(transcript, "_run_whisper", return_value="testo trascritto"):
            self.assertIn("testo trascritto", transcript._transcribe_with_whisper(URL))
        self.assertFalse(os.path.exists(folder))

    def test_whisper_does_not_start_without_enough_free_memory(self):
        ydl = MagicMock()
        with patch.object(transcript.yt_dlp, "YoutubeDL", ydl), \
                patch.object(transcript, "free_memory", return_value=transcript.WHISPER_MAX_MEMORY - 1):
            with self.assertRaises(MemoryError):
                transcript._transcribe_with_whisper(URL)
        ydl.assert_not_called()  # niente download se poi non si può trascrivere

    def _stuck_whisper(self, **patches):
        """Un whisper che non finisce mai: deve fermarlo uno dei controlli."""
        proc = MagicMock(pid=1, returncode=None)
        proc.poll.return_value = None
        defaults = {"free_memory": None, "_resident_memory": 0}
        defaults.update(patches)
        with patch.object(transcript.subprocess, "Popen", return_value=proc), \
                patch.object(transcript.time, "sleep"), \
                patch.multiple(transcript, **{k: MagicMock(return_value=v) for k, v in defaults.items()}):
            try:
                transcript._run_whisper("/tmp/audio.m4a")
            finally:
                proc.kill.assert_called_once()

    def test_whisper_over_its_memory_cap_is_stopped(self):
        with self.assertRaises(MemoryError):
            self._stuck_whisper(_resident_memory=transcript.WHISPER_MAX_MEMORY + 1)

    def test_whisper_is_stopped_when_the_mac_runs_out_of_memory(self):
        with self.assertRaises(MemoryError):
            self._stuck_whisper(free_memory=1)

    def test_whisper_that_takes_too_long_is_abandoned(self):
        with patch.object(transcript, "WHISPER_TIMEOUT", -1), self.assertRaises(TimeoutError):
            self._stuck_whisper()

    def test_whisper_gets_its_memory_cap(self):
        proc = MagicMock(returncode=0)
        proc.poll.return_value = 0
        with tempfile.TemporaryDirectory() as folder:
            audio = os.path.join(folder, "audio.m4a")
            with open(audio + ".txt", "w") as f:
                f.write(" testo ")
            with patch.object(transcript.subprocess, "Popen", return_value=proc) as popen:
                self.assertEqual(transcript._run_whisper(audio), "testo")
        self.assertIn(str(transcript.WHISPER_MAX_MEMORY), popen.call_args.args[0])

    def test_vtt_to_text(self):
        vtt = "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n<c>Ciao</c> a tutti\n\n1\n00:00:03.000 --> 00:00:04.000\nfine"
        self.assertEqual(_vtt_to_text(vtt), "Ciao a tutti fine")


class TestVisual(unittest.TestCase):
    def setUp(self):
        patches = [patch.object(visual, "video_info", return_value={"title": "Titolo", "description": "Descr"}),
                   patch.object(visual, "get_transcript", return_value="la trascrizione")]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def test_main_path_sends_frames_and_text_to_the_vision_chain(self):
        with patch.object(visual, "_fetch_image_as_base64", return_value="data:image/jpeg;base64,AAA"), \
                patch.object(visual, "call_free_model", return_value="Si vede un cantante") as model:
            self.assertEqual(describe_video(URL, "Cosa si vede?"), "Si vede un cantante")
        messages = model.call_args.args[0]
        content = messages[0]["content"]
        self.assertEqual(len([c for c in content if c["type"] == "image_url"]), len(visual.FRAMES))
        self.assertIn("la trascrizione", content[0]["text"])
        self.assertEqual(model.call_args.kwargs["chain"], visual.VISION_CHAIN)
        self.assertEqual(model.call_count, 1)  # Gemini non serve

    def test_a_refusal_is_not_an_answer_and_text_only_takes_over(self):
        answers = iter(["Mi dispiace, non posso visualizzare video.", "Risposta dal testo"])
        with patch.object(visual, "_fetch_image_as_base64", return_value="data:image/jpeg;base64,AAA"), \
                patch.object(visual, "VISION_CHAIN", ["qwen2.5-vl-72b"]), \
                patch.object(visual, "call_free_model", side_effect=lambda *a, **k: next(answers)) as model:
            self.assertEqual(describe_video(URL, "Di cosa parla?"), "Risposta dal testo")
        self.assertEqual(model.call_args.kwargs["chain"], visual.MODEL_CHAIN)

    def test_gemini_link_only_to_gemini_models_and_without_waiting(self):
        calls = []

        def fake(messages, chain, **kwargs):
            calls.append((chain, kwargs))
            if chain == ["gemini-flash"]:
                return "Risposta di Gemini"
            raise RuntimeError("visione giù")

        with patch.object(visual, "_fetch_image_as_base64", return_value="data:image/jpeg;base64,AAA"), \
                patch.object(visual, "VISION_CHAIN", ["qwen2.5-vl-72b", "gemini-flash"]), \
                patch.object(visual, "call_free_model", side_effect=fake):
            self.assertEqual(describe_video(URL, "Di cosa parla?"), "Risposta di Gemini")
        self.assertEqual(calls[1], (["gemini-flash"], {"retries": False}))

    def test_without_images_or_vision_it_still_answers_from_text(self):
        with patch.object(visual, "_fetch_image_as_base64", return_value=None), \
                patch.object(visual, "VISION_CHAIN", ["qwen2.5-vl-72b"]), \
                patch.object(visual, "call_free_model", return_value="Solo testo") as model:
            self.assertEqual(describe_video(URL, "Di cosa parla?"), "Solo testo")
        self.assertEqual(model.call_count, 1)

    def test_nobody_answers_raises_and_bad_url_is_refused(self):
        with patch.object(visual, "_fetch_image_as_base64", return_value=None), \
                patch.object(visual, "call_free_model", side_effect=RuntimeError("giù")):
            with self.assertRaises(RuntimeError):
                describe_video(URL, "Di cosa parla?")
        with self.assertRaises(ValueError):
            describe_video("https://example.com/x", "?")


class TestCli(unittest.TestCase):
    def run_cli(self, *argv):
        out = __import__("io").StringIO()
        with patch.object(sys, "argv", ["youtube_tool", *argv]), patch("sys.stdout", out):
            code = main()
        return code, out.getvalue()

    def test_search(self):
        video = {"id": "dQw4w9WgXcQ", "title": "Video", "channel": "Canale", "duration": 60,
                 "view_count": 1000, "url": URL}
        with patch("youtube_tool.__main__.search", return_value=[video]) as fake:
            code, out = self.run_cli("search", "python", "--max", "3")
        self.assertEqual(code, 0)
        fake.assert_called_once_with("python", n=3)
        self.assertIn("1. Video", out)
        self.assertIn("1,000", out)

    def test_info(self):
        info = {"id": "dQw4w9WgXcQ", "title": "Video", "channel": "Canale", "duration": 60, "upload_date": "20091025",
                "view_count": 5, "description": "breve", "related_videos": []}
        with patch("youtube_tool.__main__.video_info", return_value=info):
            code, out = self.run_cli("info", URL)
        self.assertEqual(code, 0)
        self.assertIn("Titolo: Video", out)

    def test_transcript(self):
        with patch("youtube_tool.__main__.get_transcript", return_value="testo") as fake:
            code, out = self.run_cli("transcript", URL, "--lang", "en")
        self.assertEqual(code, 0)
        fake.assert_called_once_with(URL, lingue=["en"])
        self.assertIn("testo", out)

    def test_describe_and_errors(self):
        with patch("youtube_tool.__main__.describe_video", return_value="si vede un palco"):
            code, out = self.run_cli("describe", URL, "Cosa si vede?")
        self.assertEqual((code, out.strip()), (0, "si vede un palco"))
        with patch("youtube_tool.__main__.describe_video", side_effect=RuntimeError("giù")), patch("sys.stderr"):
            code, _ = self.run_cli("describe", URL, "Cosa si vede?")
        self.assertEqual(code, 1)
        code, _ = self.run_cli()
        self.assertEqual(code, 1)  # senza comando: aiuto e codice 1


class TestResearchWriteReport(unittest.TestCase):
    """Test per write_report con callback say."""

    def test_write_report_calls_say_for_notes_and_summary(self):
        """Verifica che say venga chiamato per appunti e sintesi."""
        from tools.research import write_report
        from unittest.mock import MagicMock, patch

        # Mock ask che restituisce risposte fisse per note, sezioni, sintesi
        def fake_ask(messages, max_tokens=None):
            content = messages[-1]["content"]
            if "Appunti" in content or "Riassunti" in content:
                return "Appunti: punto 1 [V1]"
            if "Sezione da scrivere" in content:
                return "Contenuto della sezione"
            if "Sintesi" in content or "sintesi" in content:
                return "Sintesi finale della ricerca"
            return "Risposta generica"

        say_calls = []
        def fake_say(msg: str):
            say_calls.append(msg)

        summaries = [
            {"title": "Video 1", "channel": "Canale A", "url": "https://youtube.com/watch?v=1",
             "summary": "Riassunto utile", "source": "trascrizione"},
            {"title": "Video 2", "channel": "Canale B", "url": "https://youtube.com/watch?v=2",
             "summary": "Altro riassunto", "source": "trascrizione"},
        ]

        # Patch _outline per restituire sezioni fisse
        with patch("tools.research._outline", return_value=["Sezione 1", "Sezione 2"]):
            report = write_report("Domanda di test", summaries, fake_ask, "Task di test", say=fake_say)

        # Verifica che say sia stato chiamato per appunti
        notes_calls = [c for c in say_calls if c.startswith("✍️ Scrivo gli appunti")]
        self.assertTrue(notes_calls, "say non chiamato per gli appunti")
        self.assertIn("2 video", notes_calls[0])

        # Verifica che say sia stato chiamato per ogni sezione
        section_calls = [c for c in say_calls if c.startswith("✍️ Scrivo la sezione:")]
        self.assertEqual(len(section_calls), 2)
        self.assertIn("Sezione 1", section_calls[0])
        self.assertIn("Sezione 2", section_calls[1])

        # Verifica che say sia stato chiamato per la sintesi
        summary_calls = [c for c in say_calls if c.startswith("🧩 Preparo la sintesi finale")]
        self.assertTrue(summary_calls, "say non chiamato per la sintesi finale")

        # Verifica che il report sia stato generato
        self.assertIn("Ricerca", report)
        self.assertIn("Sintesi", report)
        self.assertIn("Fonti", report)


class TestRunResearchMessages(unittest.TestCase):
    """Test per i messaggi di cronaca in run_research durante il retry delle trascrizioni."""

    @patch("tools.research.time.sleep")
    @patch("tools.research.collect_videos")
    @patch("tools.research.make_plan")
    @patch("tools.research.summarize_video")
    @patch("tools.research._outline")
    @patch("tools.research._answer")
    @patch("tools.research._whole")
    def test_run_research_retry_transcript_messages(
        self,
        mock_whole,
        mock_answer,
        mock_outline,
        mock_summarize_video,
        mock_make_plan,
        mock_collect_videos,
        mock_sleep
    ):
        """Verifica i messaggi say durante pausa e retry delle trascrizioni mancanti."""
        from tools.research import run_research, PAUSE_BETWEEN_VIDEOS
        from pathlib import Path
        import tempfile

        # Setup mock plan
        mock_make_plan.return_value = {
            "domanda": "Domanda di test",
            "canali": [],
            "playlist": [],
            "video": [],
            "ricerche": ["query test"],
            "max_video": 3,
        }

        # Setup mock videos
        mock_videos = [
            {"id": "v1", "title": "Video 1", "channel": "Canale A", "url": "https://youtube.com/watch?v=v1"},
            {"id": "v2", "title": "Video 2", "channel": "Canale B", "url": "https://youtube.com/watch?v=v2"},
            {"id": "v3", "title": "Video 3", "channel": "Canale C", "url": "https://youtube.com/watch?v=v3"},
        ]
        mock_collect_videos.return_value = mock_videos

        # Setup mock summarize_video: primo giro senza trascrizione (source="descrizione"),
        # secondo giro con trascrizione recuperata per i primi 2 video
        call_count = {"n": 0}
        def fake_summarize(video, domanda, ask, cache, tools, retry_transcript=False, transcripts=None):
            call_count["n"] += 1
            idx = call_count["n"] - 1
            if idx < 3:
                # Primo giro: 3 video, nessuno ha trascrizione
                return {
                    "title": video["title"],
                    "channel": video["channel"],
                    "url": video["url"],
                    "summary": f"Riassunto {idx+1}",
                    "source": "descrizione",
                }
            else:
                # Secondo giro: primi 2 recuperano trascrizione, terzo no
                retry_idx = idx - 3
                if retry_idx < 2:
                    return {
                        "title": video["title"],
                        "channel": video["channel"],
                        "url": video["url"],
                        "summary": f"Riassunto {retry_idx+1} con trascrizione",
                        "source": "trascrizione",
                    }
                else:
                    return {
                        "title": video["title"],
                        "channel": video["channel"],
                        "url": video["url"],
                        "summary": f"Riassunto {retry_idx+1} senza trascrizione",
                        "source": "descrizione",
                    }

        mock_summarize_video.side_effect = fake_summarize

        say_calls = esegui_ricerca_finta(mock_outline, mock_whole, mock_answer)

        # Verifica che sleep sia stato chiamato per la pausa lunga (PAUSE_BETWEEN_VIDEOS * 10)
        long_pause_calls = [c for c in mock_sleep.call_args_list if c.args and c.args[0] == PAUSE_BETWEEN_VIDEOS * 10]
        self.assertEqual(len(long_pause_calls), 1, "Dovrebbe esserci una pausa lunga prima del retry")

        # Verifica i messaggi say
        # 1. Messaggio prima della pausa
        wait_msg = [c for c in say_calls if c.startswith("⏳ Aspetto") and "YouTube limita" in c]
        self.assertEqual(len(wait_msg), 1, f"Messaggio di attesa non trovato. Say calls: {say_calls}")
        self.assertIn("3 trascrizioni mancanti", wait_msg[0])
        self.assertIn(str(PAUSE_BETWEEN_VIDEOS * 10), wait_msg[0])

        # 2. Messaggio dopo il retry (recovered = 2)
        recover_msg = [c for c in say_calls if c.startswith("🔁 Recuperate")]
        self.assertEqual(len(recover_msg), 1, f"Messaggio di recupero non trovato. Say calls: {say_calls}")
        self.assertIn("Recuperate 2 trascrizioni su 3", recover_msg[0])

        # 3. Verifica che NON ci sia il messaggio "Le altre trascrizioni non sono disponibili"
        # perché ne sono state recuperate 2 su 3
        unavailable_msg = [c for c in say_calls if "non sono disponibili" in c]
        self.assertEqual(len(unavailable_msg), 0, "Non dovrebbe esserci il messaggio di non disponibilità quando alcune sono recuperate")

    @patch("tools.research.time.sleep")
    @patch("tools.research.collect_videos")
    @patch("tools.research.make_plan")
    @patch("tools.research.summarize_video")
    @patch("tools.research._outline")
    @patch("tools.research._answer")
    @patch("tools.research._whole")
    def test_run_research_no_transcript_recovered_messages(
        self,
        mock_whole,
        mock_answer,
        mock_outline,
        mock_summarize_video,
        mock_make_plan,
        mock_collect_videos,
        mock_sleep
    ):
        """Verifica il messaggio quando nessuna trascrizione viene recuperata."""
        from tools.research import run_research, PAUSE_BETWEEN_VIDEOS
        from pathlib import Path
        import tempfile

        mock_make_plan.return_value = {
            "domanda": "Domanda di test",
            "canali": [],
            "playlist": [],
            "video": [],
            "ricerche": ["query test"],
            "max_video": 2,
        }

        mock_videos = [
            {"id": "v1", "title": "Video 1", "channel": "Canale A", "url": "https://youtube.com/watch?v=v1"},
            {"id": "v2", "title": "Video 2", "channel": "Canale B", "url": "https://youtube.com/watch?v=v2"},
        ]
        mock_collect_videos.return_value = mock_videos

        # Primo giro: nessuno ha trascrizione
        # Secondo giro: nessuno recupera trascrizione
        call_count = {"n": 0}
        def fake_summarize(video, domanda, ask, cache, tools, retry_transcript=False, transcripts=None):
            call_count["n"] += 1
            idx = call_count["n"] - 1
            if idx < 2:
                return {
                    "title": video["title"],
                    "channel": video["channel"],
                    "url": video["url"],
                    "summary": f"Riassunto {idx+1}",
                    "source": "descrizione",
                }
            else:
                return {
                    "title": video["title"],
                    "channel": video["channel"],
                    "url": video["url"],
                    "summary": f"Riassunto {idx-1} ancora senza trascrizione",
                    "source": "descrizione",
                }

        mock_summarize_video.side_effect = fake_summarize

        mock_outline.return_value = ["Sezione 1"]
        mock_whole.return_value = "Contenuto sezione"
        mock_answer.return_value = "Sintesi finale"

        say_calls = []
        def fake_say(msg: str):
            say_calls.append(msg)

        with tempfile.TemporaryDirectory() as tmpdir:
            run_dir = Path(tmpdir) / "run"
            run_dir.mkdir(parents=True)
            def fake_ask(messages, max_tokens=None, **kwargs):
                return "risposta"
            run_research("Task di test", run_dir, fake_ask, say=fake_say)

        # Verifica messaggio prima della pausa
        wait_msg = [c for c in say_calls if c.startswith("⏳ Aspetto") and "YouTube limita" in c]
        self.assertEqual(len(wait_msg), 1)
        self.assertIn("2 trascrizioni mancanti", wait_msg[0])

        # Verifica messaggio dopo retry: zero recuperate
        unavailable_msg = [c for c in say_calls if "non sono disponibili" in c]
        self.assertEqual(len(unavailable_msg), 1, f"Messaggio di non disponibilità non trovato. Say calls: {say_calls}")
        self.assertIn("Le altre trascrizioni non sono disponibili", unavailable_msg[0])
        self.assertIn("per quei video uso solo titolo e descrizione", unavailable_msg[0])

        # Verifica che NON ci sia il messaggio "Recuperate X trascrizioni"
        recover_msg = [c for c in say_calls if c.startswith("🔁 Recuperate")]
        self.assertEqual(len(recover_msg), 0, "Non dovrebbe esserci messaggio di recupero quando zero recuperate")


if __name__ == "__main__":
    unittest.main()
