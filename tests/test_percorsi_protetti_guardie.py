"""K01: gli aiutanti non possono riscrivere i controlli con cui vengono giudicati."""
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import workspace

# Un percorso d'esempio per ogni regola nuova o tolta dalle eccezioni.
PROTETTI = [
    ".github/workflows/ci.yml",
    "sonar-project.properties",
    "skills/test-prima/SKILL.md",
    "tools/hooks/usa_la_casa.py",
    "tools/git-hooks/pre-push",
    "tools/land_checks.py",
    "tools/session_sync.sh",
    "tools/test_mirati.py",
    "tools/test_mirati_land.py",
    "tools/non_rompere.py",
    "tools/land_automatico.py",
    "tools/controlli_pubblici.py",
    "tools/revisione_codice.py",
    "tools/revisore.py",
    "tools/revisore_controlli.py",
    "tools/sync_skills_globali.py",
    "tools/produzione_manifesto.txt",
    ".sonarcloud.properties",
    "tools/project_config.py",
]


class TestPercorsiProtettiGuardie(unittest.TestCase):
    def test_nessuna_eccezione(self):
        self.assertEqual(set(workspace.ECCEZIONI_PROTETTI), set())

    def test_i_controlli_sono_protetti(self):
        for percorso in PROTETTI:
            with self.subTest(percorso=percorso):
                self.assertIsNotNone(workspace.check_path(percorso, workspace.DEFAULT_PROTECTED))

    def test_un_file_normale_si_puo_toccare(self):
        self.assertIsNone(workspace.check_path("tools/esempio.py", workspace.DEFAULT_PROTECTED))

    def test_un_diff_su_ci_yml_viene_respinto(self):
        patch = ("--- a/.github/workflows/ci.yml\n"
                 "+++ b/.github/workflows/ci.yml\n"
                 "@@ -1 +1 @@\n"
                 "-name: CI\n"
                 "+name: CI finta\n")
        with tempfile.TemporaryDirectory() as cartella:
            radice = Path(cartella)
            subprocess.run(["git", "init", "-q"], cwd=radice, check=True)
            (radice / ".github" / "workflows").mkdir(parents=True)
            ci = radice / ".github" / "workflows" / "ci.yml"
            ci.write_text("name: CI\n", encoding="utf-8")
            with self.assertRaises(ValueError) as errore:
                workspace.apply_diff(radice, patch, workspace.DEFAULT_PROTECTED)
            self.assertIn("protetto", str(errore.exception))
            self.assertEqual(ci.read_text(encoding="utf-8"), "name: CI\n")


if __name__ == "__main__":
    unittest.main()
