"""tools/research.py: rami rari (classificazione, piano, fonti, cache, risposte tagliate), senza YouTube né modelli."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as R
from unittest import mock

from tools import research as rs


def risponde(testo):
    return lambda messages, **kw: testo


def rompe(*a, **kw):
    raise RuntimeError("giù")


class ClassificaTest(unittest.TestCase):
    def test_modello_che_non_risponde_decidono_i_verbi(self):
        self.assertTrue(rs.is_research("guarda questo video su youtube", rompe))
        self.assertFalse(rs.is_research("crea un modulo che guarda youtube", rompe))

    def test_ultima_parola_chiave_della_risposta(self):
        self.assertTrue(rs.is_research("guarda il video youtube", risponde("sviluppo o ricerca? RICERCA")))
        self.assertFalse(rs.is_research("guarda il video youtube", risponde("ricerca ... SVILUPPO")))

    def test_risposta_senza_parole_chiave(self):
        self.assertTrue(rs.is_research("guarda il video youtube", risponde("boh")))


class PianoTest(unittest.TestCase):
    def test_json_rotto_o_non_dizionario(self):
        self.assertEqual(rs._json("niente"), {})
        self.assertEqual(rs._json("{rotto"), {})
        self.assertEqual(rs._json("[1]"), {})
        self.assertEqual(rs._json('{"a": 1} x {"b": 2}'), {})  # due oggetti: json non valido

    def test_modello_che_fallisce_ripiega_su_una_ricerca(self):
        piano = rs.make_plan("trova cose strane", rompe)
        self.assertEqual(piano["ricerche"], ["trova cose strane"])
        self.assertEqual(piano["domanda"], "trova cose strane")

    def test_link_nel_task_valgono_piu_del_modello(self):
        risposta = json.dumps({"canali": ["Nome Storpiato"], "ricerche": ["altro"], "video": [], "playlist": []})
        task = "guarda https://www.youtube.com/watch?v=abcdefghijk e https://youtube.com/playlist?list=PL1 e https://youtube.com/@canale"
        piano = rs.make_plan(task, risponde(risposta))
        self.assertEqual(piano["video"], ["https://www.youtube.com/watch?v=abcdefghijk"])
        self.assertEqual(piano["playlist"], ["https://youtube.com/playlist?list=PL1"])
        self.assertEqual(piano["canali"], ["https://youtube.com/@canale"])
        self.assertEqual(piano["ricerche"], [])

    def test_numero_di_video_dal_testo_e_dal_modello(self):
        self.assertEqual(rs.make_plan("cerca fino a 7 video su gatti", risponde("{}"))["max_video"], 7)
        self.assertEqual(rs.make_plan("cerca gatti", risponde('{"max_video": "tanti"}'))["max_video"], rs.DEFAULT_MAX_VIDEOS)

    def test_url_dei_canali(self):
        self.assertEqual(rs._channel_url("https://youtube.com/@x/"), "https://youtube.com/@x/videos")
        self.assertEqual(rs._channel_url("https://youtube.com/@x/videos"), "https://youtube.com/@x/videos")
        self.assertEqual(rs._channel_url("@Mio Canale"), "https://www.youtube.com/@MioCanale/videos")


class RaccoltaTest(unittest.TestCase):
    def test_fonti_senza_doppioni_con_una_che_fallisce(self):
        navigate = mock.Mock()
        navigate.playlist_videos.side_effect = RuntimeError("giù")
        navigate.channel_videos.return_value = [{"id": "a", "url": "ua"}, {"id": "a", "url": "ua"}, {"title": "senza chiave"}]
        navigate.search.return_value = [{"id": "b", "url": "ub"}]
        piano = {"max_video": 5, "video": ["https://v"], "playlist": ["p"], "canali": ["@c"], "ricerche": ["q"]}
        video = rs.collect_videos(piano, navigate)
        self.assertEqual([v.get("id") for v in video], ["https://v", "a", "b"])

    def test_trascrizione_in_cache(self):
        with tempfile.TemporaryDirectory() as t:
            cartella = Path(t) / "tr"
            trascrizione = mock.Mock()
            trascrizione.get_transcript.return_value = "testo parlato"
            self.assertEqual(rs._cached_transcript("u", trascrizione, cartella, "k"), "testo parlato")
            self.assertEqual((cartella / "k.txt").read_text(), "testo parlato")
            self.assertEqual(rs._cached_transcript("u", None, cartella, "k"), "testo parlato")  # dal file
            trascrizione.get_transcript.return_value = None
            self.assertEqual(rs._cached_transcript("u", trascrizione, None, "k"), "")


class RiassuntoTest(unittest.TestCase):
    def strumenti(self, info=None, trascrizione="testo", visiva="dalle immagini"):
        navigate = mock.Mock()
        navigate.video_info.side_effect = info if isinstance(info, Exception) else None
        if not isinstance(info, Exception):
            navigate.video_info.return_value = info or {"title": "Titolo", "channel": "Canale", "description": "d"}
        tr = mock.Mock()
        if isinstance(trascrizione, Exception):
            tr.get_transcript.side_effect = trascrizione
        else:
            tr.get_transcript.return_value = trascrizione
        vis = mock.Mock()
        if isinstance(visiva, Exception):
            vis.describe_video.side_effect = visiva
        else:
            vis.describe_video.return_value = visiva
        return navigate, tr, vis

    def riassumi(self, cartella, strumenti, ask=None, video=None, **kw):
        return rs.summarize_video(video or {"id": "v1", "url": "https://yt/v1"}, "domanda", ask or risponde("riassunto"),
                                  Path(cartella), strumenti, **kw)

    def test_cache_rotta_e_info_non_lette_e_trascrizione_assente_con_immagini(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "v1.json").write_text("{rotto")
            r = self.riassumi(t, self.strumenti(info=RuntimeError("no"), trascrizione=RuntimeError("no")))
        self.assertEqual((r["source"], r["title"], r["summary"]), ("immagini", "https://yt/v1", "riassunto"))

    def test_parte_visiva_che_fallisce_solo_metadati(self):
        with tempfile.TemporaryDirectory() as t:
            r = self.riassumi(t, self.strumenti(trascrizione="", visiva=RuntimeError("no")))
        self.assertEqual(r["source"], "solo metadati")

    def test_riassunto_che_fallisce_non_si_salva(self):
        with tempfile.TemporaryDirectory() as t:
            r = self.riassumi(t, self.strumenti(), ask=rompe)
            self.assertEqual(r["summary"], "")
            self.assertFalse(list(Path(t).glob("*.json")))

    def test_cache_con_trascrizione_vale_e_senza_trascrizione_si_riprova(self):
        with tempfile.TemporaryDirectory() as t:
            primo = self.riassumi(t, self.strumenti(trascrizione=""))
            self.assertEqual(primo["source"], "immagini")
            ancora = self.riassumi(t, self.strumenti(trascrizione=""))  # ancora niente: resta la cache
            self.assertEqual(ancora, primo)
            self.assertEqual(self.riassumi(t, self.strumenti(), retry_transcript=False), primo)
            con = self.riassumi(t, self.strumenti(trascrizione="finalmente"))
            self.assertEqual(con["source"], "trascrizione")


class OutlineERisposteTest(unittest.TestCase):
    def test_sezioni_non_decise(self):
        self.assertEqual(rs._outline("domanda", rompe), ["Punti principali"])  # sezione di ripiego

    def test_risposta_che_ripete_il_ragionamento_si_riprova(self):
        chiamate = []

        def ask(messages, **kw):
            chiamate.append(kw)
            return "ragionamento" if len(chiamate) < 3 else "risposta vera."

        with mock.patch.object(rs, "_leaked", side_effect=lambda t: t == "ragionamento"):
            testo = rs._answer(ask, [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}], 100)
        self.assertEqual(testo, "risposta vera.")
        self.assertTrue(chiamate[2]["other_model"])
        with mock.patch.object(rs, "_leaked", return_value=True):
            self.assertEqual(rs._answer(risponde("sempre"), [{"role": "system", "content": "s"},
                                                            {"role": "user", "content": "u"}], 100), "")

    def test_risposta_tagliata_continua_e_si_ferma_se_il_seguito_e_vuoto(self):
        risposte = iter(["prima parte senza fine", "seguito finito."])
        self.assertEqual(rs._whole(lambda m, **kw: next(risposte), [{"role": "system", "content": "s"},
                                                                   {"role": "user", "content": "u"}], 100),
                         "prima parte senza fine seguito finito.")
        risposte = iter(["tagliata", "  "])
        self.assertEqual(rs._whole(lambda m, **kw: next(risposte), [{"role": "system", "content": "s"},
                                                                   {"role": "user", "content": "u"}], 100), "tagliata")
        self.assertFalse(rs._looks_cut(""))
        self.assertTrue(rs._looks_cut("finisce a metà"))

    def test_titolo_tolto(self):
        self.assertEqual(rs._senza_titolo("  "), "")
        self.assertEqual(rs._senza_titolo("# Titolo\ncorpo"), "corpo")
        self.assertEqual(rs._senza_titolo("# Solo titolo"), "")
        self.assertEqual(rs._senza_titolo(" testo "), "testo")

    def test_stato_di_un_indirizzo_github(self):
        risposta = mock.MagicMock()
        risposta.__enter__.return_value.status = 200
        with mock.patch("urllib.request.urlopen", return_value=risposta):
            self.assertEqual(rs.github_status("https://github.com/x/y"), 200)


if __name__ == "__main__":
    unittest.main()
