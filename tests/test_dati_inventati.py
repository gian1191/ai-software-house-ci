import tempfile
import unittest
from pathlib import Path
from unittest import mock

import orchestrator
from tools.imagegen import align_with_task


class InventedDataTest(unittest.TestCase):
    def gaps(self, html, task="landing"):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "index.html").write_text(html)
            with mock.patch("tools.render_check.render_problems", return_value=[]), \
                    mock.patch("tools.sanitize.sanitize_invented", return_value=0):  # qui si prova il rilevamento
                return orchestrator.frontend_gaps(task, Path(tmp))

    def test_telefono_inventato(self):
        self.assertTrue(any("inventati" in g for g in self.gaps("<p>Tel +39 0185 412 345</p>")))

    def test_numero_dato_dal_task_va_bene(self):
        self.assertEqual(self.gaps("<p>Tel 0185 412345</p>", "landing, telefono 0185 412345"), [])

    def test_numeri_css_non_sono_telefoni(self):
        self.assertEqual(self.gaps("<style>a{color:rgb(255 255 255);margin:0 12 100}</style><p>Ciao</p>"), [])


class AlignTest(unittest.TestCase):
    def test_aggiunge_alba_se_manca(self):
        self.assertIn("dawn", align_with_task("A harbor with boats", "porto ligure all'alba", "assets/hero.jpg"))

    def test_non_duplica_se_presente(self):
        self.assertEqual(align_with_task("A harbor at dawn", "porto all'alba", "assets/hero.jpg"), "A harbor at dawn")

    def test_senza_parola_nel_task_non_cambia(self):
        self.assertEqual(align_with_task("A harbor", "porto", "assets/hero.jpg"), "A harbor")


if __name__ == "__main__":
    unittest.main()


class PageOutlineTest(unittest.TestCase):
    def test_elenca_sezioni_e_titoli_anche_oltre_il_diff(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "index.html").write_text(
                "<style>h2{color:red}</style><h1>Titolo</h1><section id='info'><h2>Orari e indirizzo</h2></section>"
                "<img src='assets/a.jpg'><footer>© 2026</footer>")
            outline = orchestrator.page_outline(Path(tmp))
            self.assertIn("h2: Orari e indirizzo", outline)
            self.assertIn('sezione id="info"', outline)
            self.assertIn("assets/a.jpg", outline)
            self.assertNotIn("color:red", outline)

    def test_senza_pagina_nessuna_struttura(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(orchestrator.page_outline(Path(tmp)), "")


class ExternalImageTest(unittest.TestCase):
    def gaps(self, html):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "index.html").write_text(html)
            with mock.patch("tools.render_check.render_problems", return_value=[]), \
                    mock.patch("tools.sanitize.sanitize_invented", return_value=0):  # qui si prova il rilevamento
                return orchestrator.frontend_gaps("landing", Path(tmp))

    def test_immagine_da_sito_esterno_e_segnalata(self):
        self.assertTrue(any("sito esterno" in g for g in self.gaps(
            '<img src="https://images.unsplash.com/photo-1507525428034?w=1920" alt="x">')))

    def test_immagine_locale_va_bene(self):
        self.assertFalse(any("sito esterno" in g for g in self.gaps('<img src="assets/hero.jpg" alt="x">')))


class DesignReadOnlyTest(unittest.TestCase):
    def nodes(self):
        config = orchestrator.load_config(Path(tempfile.gettempdir()))
        config["memory"]["enabled"] = False
        return orchestrator.HouseNodes(config)

    def test_design_md_in_sola_lettura_per_un_frontend(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "DESIGN.md").write_text("colors:\n  primary: '#533afd'\n")
            state = {"task": "Crea una landing page per un ristorante", "dev_task": ""}
            self.assertIn("DESIGN.md", self.nodes().protected_for(state, Path(tmp)))

    def test_task_che_nomina_design_md_lo_puo_modificare(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "DESIGN.md").write_text("x")
            state = {"task": "Aggiorna il DESIGN.md della landing page", "dev_task": ""}
            self.assertNotIn("DESIGN.md", self.nodes().protected_for(state, Path(tmp)))


class InventedFactsTest(unittest.TestCase):
    def gaps(self, html, task="landing"):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "index.html").write_text(html)
            with mock.patch("tools.render_check.render_problems", return_value=[]), \
                    mock.patch("tools.sanitize.sanitize_invented", return_value=0):  # qui si prova il rilevamento
                return [g for g in orchestrator.frontend_gaps(task, Path(tmp)) if "Fatti inventati" in g]

    def test_anno_di_fondazione_e_premi(self):
        self.assertTrue(self.gaps("<p>Dal 1968 serviamo il mare sulla tua tavola</p>"))
        self.assertTrue(self.gaps("<p>Ristorante premiato dalla Guida Michelin</p>"))
        self.assertTrue(self.gaps("<p>Da oltre 30 anni in porto</p>"))

    def test_copyright_e_testo_normale_non_sono_fatti(self):
        self.assertEqual(self.gaps("<footer>© 2026 Porto Lento. Tutti i diritti riservati.</footer><p>Pesce fresco ogni mattina</p>"), [])

    def test_anno_dato_dal_task_va_bene(self):
        self.assertEqual(self.gaps("<p>Dal 1968 a Camogli</p>", "ristorante aperto dal 1968"), [])

    def test_css_non_conta(self):
        self.assertEqual(self.gaps("<style>/* fondato */ .a{}</style><p>Ciao</p>"), [])


class DesignEditsIgnoredTest(unittest.TestCase):
    DESIGN_ONLY = "FILE: DESIGN.md\n<<<<<<< SEARCH\n=======\nnuovo\n>>>>>>> REPLACE\n"
    PAGE = "FILE: index.html\n<<<<<<< SEARCH\n=======\n<h1>Ciao</h1>\n>>>>>>> REPLACE\n"

    def run_dev(self, replies):
        from tools import workspace
        replies, calls = iter(replies), []

        def fake(messages, project_context=None, **kwargs):
            calls.append(messages)
            return next(replies)

        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "DESIGN.md").write_text("colors:\n  primary: '#533afd'\n")
            config = orchestrator.load_config(Path(tmp))
            config["memory"]["enabled"] = False
            nodes = orchestrator.HouseNodes(config)
            state = {**orchestrator.initial_state("Crea una landing page per un ristorante", "s"), "worktree": tmp,
                     "dev_task": "Crea la landing page", "selection": {"files": [], "keywords": []}, "cycle": 1}
            with mock.patch.object(orchestrator, "call_free_model", fake), \
                    mock.patch.object(workspace, "commit_all", return_value="abc"):
                update = nodes.developer(state)
            page = Path(tmp, "index.html").read_text() if Path(tmp, "index.html").exists() else None
            design = Path(tmp, "DESIGN.md").read_text()
        return update, calls, page, design

    def test_solo_design_md_poi_riprova_e_scrive_la_pagina(self):
        update, calls, page, design = self.run_dev([self.DESIGN_ONLY, self.PAGE])
        self.assertEqual(page, "<h1>Ciao</h1>\n")
        self.assertIn("533afd", design)  # il DESIGN.md non è stato toccato
        self.assertEqual(update["edit_error"], "")
        self.assertEqual(len(calls), 2)

    def test_design_md_e_pagina_insieme_applica_la_pagina(self):
        update, calls, page, design = self.run_dev([self.DESIGN_ONLY + self.PAGE])
        self.assertEqual(page, "<h1>Ciao</h1>\n")
        self.assertIn("533afd", design)
        self.assertEqual(len(calls), 1)


class SubjectAnchorTest(unittest.TestCase):
    def test_hero_riceve_il_soggetto_del_task(self):
        out = align_with_task("Golden light over hills", "un ristorante vicino al porto di Camogli", "assets/hero.jpg")
        self.assertIn("harbor", out)

    def test_foto_di_un_piatto_non_riceve_il_porto(self):
        out = align_with_task("A plate of spaghetti", "un ristorante vicino al porto di Camogli", "assets/spaghetti.jpg")
        self.assertEqual(out, "A plate of spaghetti")

    def test_se_la_descrizione_ha_gia_il_soggetto_non_cambia(self):
        out = align_with_task("A harbor at dawn", "il porto all'alba", "assets/hero.jpg")
        self.assertEqual(out, "A harbor at dawn")



class SceneGenericTest(unittest.TestCase):
    def test_la_scena_dal_modello_vale_per_qualsiasi_lingua_e_soggetto(self):
        out = align_with_task("Golden light over hills", "A cozy bakery in Lyon, opening at sunrise",
                              "assets/hero.jpg", "a Lyon bakery street at sunrise")
        self.assertIn("Lyon bakery street", out)

    def test_altre_foto_non_ricevono_la_scena(self):
        out = align_with_task("A plate of pasta", "porto all'alba", "assets/piatto-1.jpg", "a harbor at dawn")
        self.assertEqual(out, "A plate of pasta")
        self.assertEqual(align_with_task("A plate of pasta", "ristorante all'alba", "assets/piatto.jpg"), "A plate of pasta")

    def test_scena_gia_nella_descrizione_non_si_ripete(self):
        out = align_with_task("A harbor at dawn with boats", "x", "assets/hero.jpg", "a harbor at dawn")
        self.assertEqual(out, "A harbor at dawn with boats")

    def test_scene_for_usa_il_modello_e_ricade_su_vuoto(self):
        from unittest import mock
        import orchestrator
        with tempfile.TemporaryDirectory() as tmp:
            config = orchestrator.load_config(Path(tmp))
            config["memory"]["enabled"] = False
            nodes = orchestrator.HouseNodes(config)
            with mock.patch.object(orchestrator, "call_free_model", return_value='"a Lyon bakery street at sunrise."'):
                self.assertEqual(nodes.scene_for("brief uno"), "a Lyon bakery street at sunrise")
            with mock.patch.object(orchestrator, "call_free_model", return_value="NESSUNA"):
                self.assertEqual(nodes.scene_for("brief due"), "")
            with mock.patch.object(orchestrator, "call_free_model", side_effect=RuntimeError("giù")):
                self.assertEqual(nodes.scene_for("brief tre"), "")


class MultilinguaTest(unittest.TestCase):
    OK = ('<html lang="it"><body><h1 data-i18n="a">Ciao</h1><p data-i18n="b">x</p><p data-i18n="c">y</p>'
          '<button data-lang="en">EN</button><script>const I18N = { it: {a:"Ciao"}, en: {a:"Hello"} }; function setLang(l){}</script></body></html>')

    def test_pagina_predisposta_non_ha_problemi(self):
        self.assertEqual(orchestrator.i18n_problem(self.OK), "")

    def test_pagina_senza_predisposizione_e_segnalata_con_cosa_manca(self):
        problem = orchestrator.i18n_problem("<html lang='it'><body><h1>Ciao</h1></body></html>")
        self.assertIn("data-i18n", problem)
        self.assertIn("dizionario", problem)
        self.assertIn("selettore", problem)

    def test_json_per_lingua_conta_come_dizionario(self):
        html = self.OK.replace("const I18N = { it: {a:\"Ciao\"}, en: {a:\"Hello\"} };", "fetch('lang/en.json');")
        self.assertEqual(orchestrator.i18n_problem(html), "")

    def test_task_monolingua_salta_il_controllo(self):
        self.assertTrue(orchestrator.MONOLINGUAL_RE.search("sito solo italiano, senza fronzoli"))
        self.assertFalse(orchestrator.MONOLINGUAL_RE.search("landing per una panetteria"))

    def test_lingua_della_pagina_si_aggiunge_da_sola(self):
        from tools.sanitize import ensure_html_lang
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "index.html").write_text("<!doctype html><html><head></head><body>x</body></html>")
            self.assertTrue(ensure_html_lang(tmp))
            self.assertIn('<html lang="it">', Path(tmp, "index.html").read_text())
            self.assertFalse(ensure_html_lang(tmp))  # già dichiarata

    def test_la_casa_aggiunge_il_multilingua_da_sola(self):
        import json
        translate = lambda payload: json.dumps({k: "EN " + v for k, v in json.loads(payload).items()})
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "index.html").write_text("<!doctype html><html lang='it'><body><h1>Ciao a tutti</h1>"
                                               "<p>Pane fresco ogni giorno</p><p>Orari di apertura</p></body></html>")
            with mock.patch("tools.render_check.render_problems", return_value=[]):
                gaps = orchestrator.frontend_gaps("landing", Path(tmp), translate)
            html = Path(tmp, "index.html").read_text()
        self.assertFalse(any("multilingua" in g for g in gaps))
        self.assertIn("const I18N", html)
        self.assertIn("EN Ciao a tutti", html)

    def test_task_monolingua_non_riceve_il_multilingua(self):
        with tempfile.TemporaryDirectory() as tmp:
            html = "<!doctype html><html lang='it'><body><h1>Ciao a tutti</h1></body></html>"
            Path(tmp, "index.html").write_text(html)
            with mock.patch("tools.render_check.render_problems", return_value=[]):
                orchestrator.frontend_gaps("landing solo italiano", Path(tmp))
            self.assertEqual(Path(tmp, "index.html").read_text(), html)
