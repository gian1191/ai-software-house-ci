import tempfile
import unittest
from pathlib import Path

from tools.sync_skills_globali import MARKER, render, sync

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
