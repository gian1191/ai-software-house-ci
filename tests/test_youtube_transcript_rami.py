"""youtube_tool.transcript: memoria, sottotitoli yt-dlp, whisper e controlli, tutto con finti (niente rete, niente Mac)."""
import os
import subprocess
import tempfile
import unittest
from unittest import mock

from youtube_tool import transcript as tr


class Completato:
    def __init__(self, uscita):
        self.stdout = uscita


class MemoriaTest(unittest.TestCase):
    def test_sysctl(self):
        with mock.patch.object(tr.subprocess, "run", return_value=Completato("1234\n")):
            self.assertEqual(tr._sysctl("x"), 1234)
        with mock.patch.object(tr.subprocess, "run", return_value=Completato("boh")):
            self.assertIsNone(tr._sysctl("x"))
        with mock.patch.object(tr.subprocess, "run", side_effect=OSError):
            self.assertIsNone(tr._sysctl("x"))

    def test_memoria_totale_e_libera(self):
        valori = {"hw.memsize": 1000, "kern.memorystatus_level": 40}
        with mock.patch.object(tr, "_sysctl", side_effect=valori.get):
            self.assertEqual(tr.total_memory(), 1000)
            self.assertEqual(tr.free_memory(), 400)
        with mock.patch.object(tr, "_sysctl", return_value=None):
            self.assertIsNone(tr.free_memory())

    def test_memoria_di_un_processo(self):
        with mock.patch.object(tr.subprocess, "run", return_value=Completato("2048\n")):
            self.assertEqual(tr._resident_memory(5), 2048 * 1024)
        with mock.patch.object(tr.subprocess, "run", return_value=Completato("")):
            self.assertEqual(tr._resident_memory(5), 0)
        with mock.patch.object(tr.subprocess, "run", side_effect=subprocess.SubprocessError):
            self.assertEqual(tr._resident_memory(5), 0)


class PercorsoTest(unittest.TestCase):
    def test_url_senza_id(self):
        with self.assertRaises(ValueError):
            tr.get_transcript("https://example.com/nulla")

    def test_ultimo_pattern_del_vecchio_formato(self):
        self.assertEqual(tr._extract_video_id("https://youtube.com/v/abcdefghijk"), "abcdefghijk")

    def test_whisper_che_fallisce_porta_all_errore_finale(self):
        api = mock.Mock()
        api.return_value.fetch.side_effect = Exception("giù")
        with mock.patch.object(tr, "YouTubeTranscriptApi", api), \
                mock.patch.object(tr, "_get_transcript_yt_dlp", side_effect=RuntimeError("no")), \
                mock.patch.object(tr, "mlx_whisper", mock.Mock()), \
                mock.patch.object(tr, "_transcribe_with_whisper", side_effect=MemoryError("poca")):
            with self.assertRaises(RuntimeError):
                tr.get_transcript("https://youtu.be/abcdefghijk")


class SottotitoliTest(unittest.TestCase):
    def ydl(self, info):
        istanza = mock.MagicMock()
        istanza.__enter__.return_value.extract_info.return_value = info
        return mock.Mock(return_value=istanza)

    def test_scarica_i_sottotitoli_vtt(self):
        info = {"subtitles": {}, "automatic_captions": {"it": [{"ext": "json3", "url": "u0"},
                                                               {"ext": "vtt", "url": "http://sub"}]}}
        risposta = mock.MagicMock()
        risposta.__enter__.return_value.read.return_value = b"WEBVTT\n\n00:00 --> 00:01\n<c>Ciao</c>\n"
        with mock.patch.object(tr.yt_dlp, "YoutubeDL", self.ydl(info)), \
                mock.patch("urllib.request.urlopen", return_value=risposta) as apri:
            self.assertEqual(tr._get_transcript_yt_dlp("u", ["it"]), "Ciao")
        self.assertEqual(apri.call_args.args[0], "http://sub")

    def test_senza_sottotitoli_nelle_lingue_chieste(self):
        with mock.patch.object(tr.yt_dlp, "YoutubeDL", self.ydl({"subtitles": {"fr": []}})):
            with self.assertRaises(RuntimeError):
                tr._get_transcript_yt_dlp("u", ["it"])
        with mock.patch.object(tr.yt_dlp, "YoutubeDL", self.ydl({"subtitles": {"it": [{"ext": "srt"}]}})):
            with self.assertRaises(RuntimeError):
                tr._get_transcript_yt_dlp("u", ["it"])


class WhisperTest(unittest.TestCase):
    def test_wrapper_usa_il_guardiano(self):
        with mock.patch("tools.load_guard.slot") as slot, \
                mock.patch.object(tr, "_transcribe_with_whisper_unguarded", return_value="testo"):
            self.assertEqual(tr._transcribe_with_whisper("u"), "testo")
        slot.assert_called_once()
        slot.call_args.kwargs["say"]("messaggio")

    def test_poca_memoria_libera(self):
        with mock.patch.object(tr, "free_memory", return_value=1), mock.patch.object(tr, "WHISPER_MAX_MEMORY", 10 * 2**20):
            with self.assertRaises(MemoryError):
                tr._transcribe_with_whisper_unguarded("u")

    def _scarica(self, scrive_audio):
        cartella = tempfile.mkdtemp(prefix="yt_test_")
        ydl = mock.MagicMock()

        def scarica(urls):
            if scrive_audio:
                open(os.path.join(cartella, "audio.m4a"), "w").close()

        ydl.__enter__.return_value.download.side_effect = scarica
        return cartella, ydl

    def test_download_senza_audio(self):
        cartella, ydl = self._scarica(False)
        with mock.patch.object(tr, "free_memory", return_value=None), \
                mock.patch.object(tr.tempfile, "mkdtemp", return_value=cartella), \
                mock.patch.object(tr.yt_dlp, "YoutubeDL", mock.Mock(return_value=ydl)):
            with self.assertRaises(RuntimeError):
                tr._transcribe_with_whisper_unguarded("u")
        self.assertFalse(os.path.exists(cartella))

    def test_download_e_trascrizione(self):
        cartella, ydl = self._scarica(True)
        with mock.patch.object(tr, "free_memory", return_value=None), \
                mock.patch.object(tr.tempfile, "mkdtemp", return_value=cartella), \
                mock.patch.object(tr.yt_dlp, "YoutubeDL", mock.Mock(return_value=ydl)), \
                mock.patch.object(tr, "_run_whisper", return_value="parlato") as whisper:
            self.assertEqual(tr._transcribe_with_whisper_unguarded("u"), "parlato")
        self.assertTrue(whisper.call_args.args[0].endswith("audio.m4a"))


class ProcessoFinto:
    """Un processo che risulta in corso per `giri` controlli, poi termina."""

    def __init__(self, giri, codice=0, errore=None):
        self.giri, self.returncode, self.pid = giri, codice, 99
        self.stderr = mock.Mock(read=lambda: errore) if errore is not None else None
        self.ucciso = False

    def poll(self):
        if self.ucciso or self.giri <= 0:
            return self.returncode
        self.giri -= 1
        return None

    def kill(self):
        self.ucciso = True

    def wait(self):
        pass


class RunWhisperTest(unittest.TestCase):
    def esegui(self, processo, **patches):
        with tempfile.TemporaryDirectory() as t:
            audio = os.path.join(t, "a.m4a")
            if patches.pop("scrive", False):
                with open(audio + ".txt", "w") as f:
                    f.write("  testo trascritto \n")
            valori = {"_resident_memory": 0, "free_memory": None}
            valori.update(patches)
            with mock.patch.object(tr.subprocess, "Popen", return_value=processo), \
                    mock.patch("tools.load_guard.niced_argv", side_effect=lambda a: a), \
                    mock.patch.object(tr.time, "sleep"), \
                    mock.patch.object(tr, "_resident_memory", return_value=valori["_resident_memory"]), \
                    mock.patch.object(tr, "free_memory", return_value=valori["free_memory"]):
                return tr._run_whisper(audio)

    def test_trascrive_e_pulisce_il_testo(self):
        self.assertEqual(self.esegui(ProcessoFinto(2), scrive=True), "testo trascritto")

    def test_fermato_per_tempo(self):
        with mock.patch.object(tr, "WHISPER_TIMEOUT", -1):
            with self.assertRaises(TimeoutError):
                self.esegui(ProcessoFinto(5))

    def test_fermato_per_memoria_del_processo(self):
        with mock.patch.object(tr, "WHISPER_MAX_MEMORY", 100):
            with self.assertRaises(MemoryError):
                self.esegui(ProcessoFinto(5), _resident_memory=1000)

    def test_fermato_per_memoria_del_mac(self):
        with self.assertRaises(MemoryError):
            self.esegui(ProcessoFinto(5), free_memory=0)

    def test_fallito_con_errore_e_senza(self):
        with self.assertRaises(RuntimeError) as c:
            self.esegui(ProcessoFinto(0, codice=1, errore="x" * 400))
        self.assertTrue(str(c.exception).endswith("x" * 300))
        with self.assertRaises(RuntimeError):
            self.esegui(ProcessoFinto(0, codice=0))  # niente file di uscita, niente stderr


if __name__ == "__main__":
    unittest.main()
