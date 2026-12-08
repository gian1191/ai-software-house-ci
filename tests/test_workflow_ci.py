# prova-di-regola
import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent


class WorkflowCiTest(unittest.TestCase):
    def test_guarda_main_e_sviluppo(self):
        testo = (RADICE / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertEqual(testo.count("branches: [main, sviluppo]"), 2)

    def test_non_rimette_versioni_diverse_da_requirements(self):
        testo = (RADICE / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertNotIn("ruff==", testo)
        self.assertNotIn("mypy==", testo)

    def test_dipendenze_bloccate_con_impronte(self):
        testo = (RADICE / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn("--require-hashes -r requirements-ci.txt", testo)
        self.assertIn("--only-binary :all:", testo)
        self.assertNotIn("--upgrade pip", testo)
        self.assertIn("--hash=sha256:", (RADICE / "requirements-ci.txt").read_text(encoding="utf-8"))

    def test_yaml_valido(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML non installato")
        yaml.safe_load((RADICE / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))

    def test_nessun_valore_semplice_con_due_punti_e_spazio(self):
        # «run: pip install --only-binary :all: ...» rompe il YAML: i comandi con «: » vanno in un blocco «|»
        for riga in (RADICE / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8").splitlines():
            chiave, _, valore = riga.strip().partition(": ")
            if chiave in ("run", "name") and ": " in valore and not valore.startswith(('"', "'")):
                self.fail(f"valore YAML non valido: {riga}")

    def test_un_solo_sonar_per_ogni_invio(self):
        # Su un invio a sviluppo non gira nessuna analisi Sonar; su una PR ne gira una sola.
        testo = (RADICE / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertEqual(testo.count("SonarSource/sonarqube-scan-action"), 1)
        condizione = next(r for r in testo.splitlines() if "SONAR_TOKEN != ''" in r and "github.ref" in r)
        self.assertIn("github.ref == 'refs/heads/main'", condizione)
        self.assertIn("github.event_name == 'pull_request'", condizione)
        self.assertNotIn("refs/heads/sviluppo", condizione)

    def test_va_in_produzione(self):
        manifesto = (RADICE / "tools" / "produzione_manifesto.txt").read_text(encoding="utf-8")
        self.assertIn(".github/", manifesto.splitlines())


if __name__ == "__main__":
    unittest.main()
