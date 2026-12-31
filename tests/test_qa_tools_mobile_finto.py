"""Prove delle funzioni mobile di qa_tools con un driver Appium finto."""
import io
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from tools import qa_tools as qa


def png():
    buf = io.BytesIO()
    Image.new("RGB", (60, 120), (255, 255, 255)).save(buf, "PNG")
    return buf.getvalue()


class Driver:
    def __init__(self):
        self.context = "NATIVE_APP"
        self.page_source = '<A><XCUIElementTypeButton label="Ok" x="0" y="0" width="10" height="10" visible="true"/></A>'
        self.scripts = []
        self.visitati = []
        self.switch_to = mock.MagicMock()
        self.quit = mock.MagicMock()

    current_context = property(lambda self: self.context)

    def get_screenshot_as_png(self):
        return png()

    def get_window_size(self):
        return {"width": 30, "height": 60}

    def execute_script(self, script, args=None):
        self.scripts.append((script, args))
        return "testo"

    def get(self, url):
        self.visitati.append(url)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ctx = qa.ToolContext(project_path=Path(self.tmp.name), run_dir=Path(self.tmp.name),
                                  mobile={"vision": False, "launch_wait_seconds": 0, "action_wait_seconds": 0})
        self.driver = Driver()
        patcher = mock.patch.object(qa, "_driver", self.driver)
        patcher.start()
        self.addCleanup(patcher.stop)
        mac = mock.patch.object(qa.sistema, "nome", return_value="mac")  # l'iPhone finto c'è solo lì
        mac.start()
        self.addCleanup(mac.stop)
        ambiente = mock.patch.dict(qa.os.environ, {"IOS_SIMULATOR_UDID": "UDID"})
        ambiente.start()
        self.addCleanup(ambiente.stop)
        sleep = mock.patch.object(qa.time, "sleep")
        sleep.start()
        self.addCleanup(sleep.stop)


class SessioneTest(Base):
    def finto_appium(self):
        remoto = mock.MagicMock(return_value=self.driver)
        webdriver = types.SimpleNamespace(Remote=remoto)
        options = types.ModuleType("appium.options.ios")
        options.XCUITestOptions = lambda: mock.MagicMock()
        moduli = {"appium": types.SimpleNamespace(webdriver=webdriver), "appium.options": types.ModuleType("appium.options"),
                  "appium.options.ios": options}
        return remoto, mock.patch.dict(sys.modules, moduli)

    def test_senza_simulatore(self):
        with mock.patch.dict(qa.os.environ, {}, clear=False):
            qa.os.environ.pop("IOS_SIMULATOR_UDID", None)
            remoto, moduli = self.finto_appium()
            with moduli, self.assertRaises(RuntimeError):
                qa._start_session(self.ctx)

    def avvia(self, **mobile):
        self.ctx.mobile.update(mobile)
        remoto, moduli = self.finto_appium()
        with moduli, mock.patch.dict(qa.os.environ, {"IOS_SIMULATOR_UDID": "UDID"}):
            return qa._start_session(self.ctx), remoto

    def test_senza_destinazione(self):
        with self.assertRaises(RuntimeError):
            self.avvia()

    def test_pagina_web_con_setup_e_deep_link(self):
        driver, remoto = self.avvia(web_url="http://w", setup_js="return 1", deep_link="app://x", bundle_id="b")
        self.assertIs(driver, self.driver)
        self.assertEqual(self.driver.visitati, ["http://w"])
        self.assertEqual(qa._setup_result["value"], "testo")
        self.assertTrue(any(s[0] == "mobile: deepLink" for s in self.driver.scripts))

    def test_app_e_bundle(self):
        self.avvia(app_path="~/app.app", bundle_id="b")
        self.avvia(bundle_id="b")

    def test_chiusura_sessione(self):
        driver = self.driver
        qa.close_mobile_session()
        driver.quit.assert_called_once()
        self.assertIsNone(qa._driver)
        qa.close_mobile_session()  # già chiusa: non fa nulla


class PaginaNativaTest(Base):
    def test_gia_nativa(self):
        self.assertIn("XCUIElementTypeButton", qa._native_page_source())

    def test_da_webview_cambia_contesto_e_torna(self):
        self.driver.context = "WEBVIEW_1"
        qa._native_page_source()
        chiamate = [c.args[0] for c in self.driver.switch_to.context.call_args_list]
        self.assertEqual(chiamate, ["NATIVE_APP", "WEBVIEW_1"])

    def test_senza_driver(self):
        with mock.patch.object(qa, "_driver", None):
            with self.assertRaises(RuntimeError):
                qa._native_page_source()
            with self.assertRaises(RuntimeError):
                qa._capture_and_analyze(self.ctx, "")


class AnalisiTest(Base):
    def test_cattura_senza_vision(self):
        out = qa._capture_and_analyze(self.ctx, "obiettivo")
        self.assertEqual(out["elements"], ["Button 'Ok' @ 5,5"])
        self.assertNotIn("analysis", out)
        self.assertTrue(Path(out["screenshot"]).is_file())

    def test_con_vision_e_albero_rotto(self):
        self.ctx.mobile["vision"] = True
        with mock.patch.object(qa, "call_vision_model", return_value="tutto ok") as vision, \
                mock.patch.object(qa, "_native_page_source", side_effect=RuntimeError("no")):
            out = qa._capture_and_analyze(self.ctx, "controlla")
        self.assertEqual((out["analysis"], out["elements"]), ("tutto ok", []))
        self.assertIn("controlla", vision.call_args.args[0])

    def test_test_interattivo(self):
        out = qa.interactive_mobile_test(self.ctx, "goal")
        self.assertTrue(out["ok"])

    def test_test_interattivo_avvia_la_sessione_e_riporta_il_setup(self):
        avvio = mock.Mock(side_effect=lambda *_a, **_k: qa._setup_result.update({"value": "v", "skipped_screen": "s"}))
        with mock.patch.object(qa, "_driver", None), mock.patch.object(qa, "_start_session", avvio), \
                mock.patch.object(qa, "_capture_and_analyze", return_value={"screenshot": "x"}):
            out = qa.interactive_mobile_test(self.ctx, restart=True, skip_setup=True)
        avvio.assert_called_once_with(self.ctx, run_setup=False)
        self.assertEqual((out["setup_result"], out["skipped_screen"]), ("v", "s"))

    def test_test_interattivo_errore(self):
        with mock.patch.object(qa, "_capture_and_analyze", side_effect=ValueError("boom")):
            self.assertIn("ValueError: boom", qa.interactive_mobile_test(self.ctx)["error"])


class AzioniTest(Base):
    def test_senza_sessione(self):
        with mock.patch.object(qa, "_driver", None):
            self.assertIn("Nessuna sessione", qa.mobile_action_execute(self.ctx, "tap")["error"])

    def test_tap(self):
        self.assertIn("richiede x e y", qa.mobile_action_execute(self.ctx, "tap", x=1)["error"])
        out = qa.mobile_action_execute(self.ctx, "tap", x=1, y=2)
        self.assertTrue(out["ok"])
        self.assertEqual(self.driver.scripts[-1], ("mobile: tap", {"x": 1, "y": 2}))

    def test_swipe_con_direzione_e_con_arrivo(self):
        qa.mobile_action_execute(self.ctx, "swipe", direction="down")
        args = self.driver.scripts[-1][1]
        self.assertEqual((args["fromX"], args["fromY"]), (15, 30))
        self.assertGreater(args["toY"], args["fromY"])
        qa.mobile_action_execute(self.ctx, "swipe", x=1, y=2, to_x=3, to_y=4, duration_ms=1000)
        self.assertEqual(self.driver.scripts[-1][1], {"fromX": 1, "fromY": 2, "toX": 3, "toY": 4, "duration": 1.0})

    def test_scrivere(self):
        qa.mobile_action_execute(self.ctx, "type", x=1, y=2, text="ciao")
        self.driver.switch_to.active_element.send_keys.assert_called_with("ciao")
        qa.mobile_action_execute(self.ctx, "type")
        self.driver.switch_to.active_element.send_keys.assert_called_with("")

    def test_azione_sconosciuta_ed_errore(self):
        self.assertIn("Azione sconosciuta", qa.mobile_action_execute(self.ctx, "salta")["error"])
        with mock.patch.object(qa, "_capture_and_analyze", side_effect=ValueError("boom")):
            self.assertIn("boom", qa.mobile_action_execute(self.ctx, "tap", x=1, y=2)["error"])


if __name__ == "__main__":
    unittest.main()
