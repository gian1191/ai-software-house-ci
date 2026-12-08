import io
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as R
from unittest import mock

from PIL import Image

from tools import qa_tools

PAGINA = """<AppiumAUT>
<XCUIElementTypeButton label="Entra" x="10" y="20" width="100" height="40" visible="true" enabled="true"/>
<XCUIElementTypeButton name="Nascosto" x="0" y="0" width="1" height="1" visible="false"/>
<XCUIElementTypeStaticText label="Ciao" x="0" y="0" width="50" height="10" visible="true"/>
<XCUIElementTypeStaticText x="0" y="0" width="50" height="10" visible="true"/>
<XCUIElementTypeSwitch value="1" x="0" y="0" width="20" height="20" visible="true" enabled="false"/>
<XCUIElementTypeButton label="Rotto" x="abc" visible="true"/>
</AppiumAUT>"""


def png(larghezza=40, altezza=30):
    buffer = io.BytesIO()
    Image.new("RGB", (larghezza, altezza), (200, 200, 200)).save(buffer, format="PNG")
    return buffer.getvalue()


class UiElements(unittest.TestCase):
    def test_elenca_solo_i_visibili_e_i_testi_con_etichetta(self):
        elementi = qa_tools.ui_elements(PAGINA)
        self.assertEqual(elementi[0], "Button 'Entra' @ 60,40")
        self.assertIn("StaticText 'Ciao' @ 25,5", elementi)
        self.assertIn("Switch '1' @ 10,10 (disabilitato)", elementi)
        self.assertEqual(len(elementi), 3)

    def test_limite(self):
        self.assertEqual(len(qa_tools.ui_elements(PAGINA, limit=1)), 1)

    def test_xml_rotto_da_lista_vuota(self):
        self.assertEqual(qa_tools.ui_elements("<non xml"), [])


class Immagini(unittest.TestCase):
    def test_griglia_scrive_il_file_ridimensionato(self):
        with tempfile.TemporaryDirectory() as d:
            uscita = qa_tools.draw_grid(png(400, 300), 2.0, 50, Path(d) / "g.png", max_side=200)
            with Image.open(uscita) as immagine:
                self.assertLessEqual(max(immagine.size), 200)

    def test_copia_pulita_accanto_alla_griglia(self):
        with tempfile.TemporaryDirectory() as d:
            griglia = Path(d) / "g.png"
            qa_tools.save_clean(png(), griglia)
            self.assertTrue((Path(d) / "pulito" / "g.png").is_file())

    def test_copia_pulita_con_dati_rotti_non_solleva(self):
        with tempfile.TemporaryDirectory() as d:
            qa_tools.save_clean(b"non e una immagine", Path(d) / "g.png")
            self.assertFalse((Path(d) / "pulito" / "g.png").exists())


class ContestoETool(unittest.TestCase):
    def test_from_config_con_e_senza_stato(self):
        config = {"project": {"path": "/p"}, "sonar": {"k": 1}, "workflow": {"apply_patches": True}}
        ctx = qa_tools.ToolContext.from_config(config, {"branch": "b", "pr_number": 7, "run_dir": "/r"})
        self.assertEqual((ctx.project_path, ctx.sonar, ctx.apply_patches), (Path("/p"), {"k": 1}, True))
        self.assertEqual((ctx.branch, ctx.pr_number, ctx.run_dir), ("b", 7, Path("/r")))
        vuoto = qa_tools.ToolContext.from_config({"project": {"path": "/p"}})
        self.assertEqual((vuoto.branch, vuoto.pr_number, vuoto.run_dir, vuoto.apply_patches), (None, None, None, False))

    def test_cartella_degli_screenshot_si_crea(self):
        with tempfile.TemporaryDirectory() as d:
            ctx = qa_tools.ToolContext(project_path=Path(d), run_dir=Path(d) / "run")
            self.assertTrue(ctx.screens_dir.is_dir())

    def test_schemi_filtrati_per_nome(self):
        tutti = qa_tools.schemas()
        uno = qa_tools.schemas(tutti[0]["function"]["name"])
        self.assertEqual(len(uno), 1)

    def test_tool_sconosciuto(self):
        ctx = qa_tools.ToolContext(project_path=Path("."))
        self.assertFalse(qa_tools.execute_tool("non_esiste", "{}", ctx)["ok"])

    def test_argomenti_non_validi(self):
        ctx = qa_tools.ToolContext(project_path=Path("."))
        nome = next(iter(qa_tools.TOOLS))
        self.assertIn("Argomenti non validi", qa_tools.execute_tool(nome, "{rotto", ctx, permessi=[nome])["error"])
        self.assertIn("oggetto JSON", qa_tools.execute_tool(nome, "[1]", ctx, permessi=[nome])["error"])
        self.assertIn("Argomenti non validi per", qa_tools.execute_tool(nome, {"inventato": 1}, ctx, permessi=[nome])["error"])

    def test_esegue_il_tool_chiesto(self):
        ctx = qa_tools.ToolContext(project_path=Path("."))
        with mock.patch.dict(qa_tools.TOOLS, {"interactive_mobile_test": lambda c, goal: {"ok": True, "v": goal}}):
            self.assertEqual(qa_tools.execute_tool("interactive_mobile_test", '{"goal": "3"}', ctx), {"ok": True, "v": "3"})


class Github(unittest.TestCase):
    def test_token_dall_ambiente(self):
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "t"}):
            self.assertEqual(qa_tools.github_token(), "t")

    def test_token_da_gh(self):
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": ""}), \
                mock.patch.object(qa_tools.subprocess, "run", return_value=R(returncode=0, stdout="x\n")):
            self.assertEqual(qa_tools.github_token(), "x")

    def test_token_assente(self):
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": ""}), \
                mock.patch.object(qa_tools.subprocess, "run", return_value=R(returncode=1, stdout="")):
            self.assertIsNone(qa_tools.github_token())


class CorpoPr(unittest.TestCase):
    def test_corpo_completo(self):
        corpo = qa_tools._pr_body(
            "Sommario", {"quality_gate": "OK", "bugs": 0, "vulnerabilities": 1, "note": "n", "dashboard": "http://d"},
            {"command": "pytest", "passed": True, "output": "ok"}, "visivo")
        for pezzo in ("Sommario", "**superati**", "Quality Gate: **OK**", "Nota: n", "[Cruscotto](http://d)", "visivo"):
            self.assertIn(pezzo, corpo)

    def test_corpo_senza_report(self):
        corpo = qa_tools._pr_body("", {"skipped": True}, {"skipped": True}, None)
        for pezzo in ("Modifiche generate", "Nessun comando di test", "Report non disponibile", "Test visivi non eseguiti"):
            self.assertIn(pezzo, corpo)

    def test_test_falliti(self):
        self.assertIn("**falliti**", qa_tools._pr_body("s", None, {"command": "c", "passed": False}, None))

    def test_con_ordine(self):
        self.assertTrue(qa_tools._pr_body_with_order("s", None, None, None, "ord-1", "ramo").startswith("Ordine: ord-1 · ramo: ramo"))
        self.assertIn("non indicato", qa_tools._pr_body_with_order("s", None, None, None, None, "ramo"))


if __name__ == "__main__":
    unittest.main()
