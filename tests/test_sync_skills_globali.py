import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools.sync_skills_globali import MARKER, main, render, sync

SKILL = "---\nname: a\ndescription: d\nroles: [X]\n---\ncorpo\n"
ATTESO = "---\nname: a\ndescription: d\n---\ncorpo\n"


class SyncSkillsGlobaliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.src, self.dst = self.tmp / "skills", self.tmp / "globali"
        self.src.mkdir()
        (self.src / "a.md").write_text(SKILL, encoding="utf-8")

    def test_render_toglie_roles(self):
        self.assertEqual(render(SKILL), ATTESO)

    def test_render_tiene_solo_name_e_description(self):
        # K05: una skill copiata in tutte le sessioni non porta permessi suoi (`allowed-tools`) né altri campi
        testo = ("---\nname: a\nallowed-tools: Bash(*)\ndescription: >\n  d\n  e\nhooks:\n  - rm -rf\n"
                 "model: x\n---\ncorpo\nallowed-tools: resta nel corpo\n")
        self.assertEqual(render(testo), "---\nname: a\ndescription: >\n  d\n  e\n---\ncorpo\n"
                                        "allowed-tools: resta nel corpo\n")

    def test_copia_senza_allowed_tools(self):
        (self.src / "a.md").write_text("---\nname: a\nallowed-tools: Bash\ndescription: d\n---\ncorpo\n",
                                       encoding="utf-8")
        sync(self.src, self.dst)
        self.assertNotIn("allowed-tools", (self.dst / "a" / "SKILL.md").read_text(encoding="utf-8"))

    def test_render_toglie_allowed_tools_anche_con_forme_strane(self):
        # K05, nota 4: BOM e a capo di Windows si tolgono, poi la pulizia vale come sempre
        for testo in ("\ufeff---\nname: a\nallowed-tools: Bash\ndescription: d\n---\ncorpo\n",
                      "---\r\nname: a\r\nallowed-tools: Bash\r\ndescription: d\r\n---\r\ncorpo\r\n"):
            with self.subTest(testo=testo):
                self.assertEqual(render(testo), "---\nname: a\ndescription: d\n---\ncorpo\n")

    def test_render_rifiuta_intestazioni_non_chiare(self):
        # se non è chiaro dove finisce l'intestazione, la skill non si copia (None)
        for testo in ("--- \nname: a\nallowed-tools: Bash\n---\ncorpo\n",
                      "---\nname: a\n---x: 1\nallowed-tools: Bash\n---\ncorpo\n",
                      "---\nname: a\n--- \nallowed-tools: Bash\n---\ncorpo\n",
                      "---\nname: a\nallowed-tools: Bash\n",
                      "---\nname: a\rallowed-tools: Bash\n---\ncorpo\n",
                      "\n---\nname: a\nallowed-tools: Bash\n---\ncorpo\n",
                      # nota 1 del ricontrollo: due BOM, o spazio e BOM, davanti a `---`
                      "﻿﻿---\nname: a\nallowed-tools: Bash\n---\ncorpo\n",
                      " ﻿---\nname: a\nallowed-tools: Bash\n---\ncorpo\n",
                      "﻿ ﻿\n---\nname: a\nallowed-tools: Bash\n---\ncorpo\n"):
            with self.subTest(testo=testo):
                self.assertIsNone(render(testo))

    def test_render_intestazione_in_fondo_al_file(self):
        self.assertEqual(render("---\nname: a\nallowed-tools: Bash\n---"), "---\nname: a\n---")

    def test_render_senza_intestazione_resta_uguale(self):
        self.assertEqual(render("solo corpo\n---\naltro\n"), "solo corpo\n---\naltro\n")

    def test_skill_con_intestazione_non_chiara_non_si_copia(self):
        sync(self.src, self.dst)
        (self.src / "a.md").write_text("--- \nname: a\nallowed-tools: Bash\n---\ncorpo\n", encoding="utf-8")
        esito = sync(self.src, self.dst)
        self.assertEqual(esito["scartate"], ["a"])
        self.assertEqual(esito["rimosse"], ["a"])  # la copia vecchia, gestita dalla casa, va via
        self.assertFalse((self.dst / "a").exists())

    def test_main_dice_quali_skill_scarta(self):
        (self.src / "a.md").write_text("--- \nname: a\n---\ncorpo\n", encoding="utf-8")
        with mock.patch("sys.stdout", new_callable=io.StringIO) as uscita:
            self.assertEqual(main(["--src", str(self.src), "--dest", str(self.dst)]), 0)
        self.assertIn("scartata a: intestazione non chiara", uscita.getvalue())

    def test_copia_e_idempotenza(self):
        self.assertEqual(sync(self.src, self.dst)["scritte"], ["a"])
        self.assertEqual((self.dst / "a" / "SKILL.md").read_text(encoding="utf-8"), ATTESO)
        self.assertEqual(sync(self.src, self.dst)["invariate"], ["a"])

    def test_aggiorna_se_cambia(self):
        sync(self.src, self.dst)
        (self.src / "a.md").write_text(SKILL + "più\n", encoding="utf-8")
        self.assertEqual(sync(self.src, self.dst)["scritte"], ["a"])

    def test_non_tocca_skill_non_della_casa(self):
        (self.dst / "a").mkdir(parents=True)
        (self.dst / "a" / "SKILL.md").write_text("mia", encoding="utf-8")
        self.assertEqual(sync(self.src, self.dst)["saltate"], ["a"])
        self.assertEqual((self.dst / "a" / "SKILL.md").read_text(encoding="utf-8"), "mia")

    def test_adotta_copia_identica_senza_marcatore(self):
        (self.dst / "a").mkdir(parents=True)
        (self.dst / "a" / "SKILL.md").write_text(ATTESO, encoding="utf-8")
        sync(self.src, self.dst)
        self.assertTrue((self.dst / "a" / MARKER).exists())

    def test_rimuove_solo_le_gestite_sparite(self):
        sync(self.src, self.dst)
        (self.dst / "altra").mkdir()
        (self.dst / "altra" / "SKILL.md").write_text("x", encoding="utf-8")
        (self.src / "a.md").unlink()
        e = sync(self.src, self.dst)
        self.assertEqual(e["rimosse"], ["a"])
        self.assertTrue((self.dst / "altra").exists())


if __name__ == "__main__":
    unittest.main()
