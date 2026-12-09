"""Il cancello d'emergenza del land (B61, rilievo R2-8.x): SKIP_TESTS=1 salta le prove solo con EMERGENZA.txt."""
import os
import subprocess
import unittest

from tests import test_session_sync_senza_rifare as base


class CancelloDiEmergenza(base.LandSenzaRifareTest):
    # le due prove di LandSenzaRifareTest non si ripetono qui: serve solo la preparazione del repo finto
    test_main_si_muove_su_altro_file_la_suite_resta_una = None
    test_main_cambia_un_file_condiviso_la_suite_si_rifa = None

    def land_con(self, emergenza):
        sync = self.root / "tools" / "session_sync.sh"
        subprocess.run([str(sync), "start", "tema"], check=True, capture_output=True, text=True, cwd=self.root)
        wt = self.root / "work" / "tema"
        for cfg in (("user.email", "t@t"), ("user.name", "t")):
            base.git(wt, "config", *cfg)
        (wt / "pr.txt").write_text("pr\n")
        base.git(wt, "add", "-A")
        base.git(wt, "commit", "-q", "-m", "pr")
        if emergenza:
            (self.root / "runs" / "cotti-ordini").mkdir(parents=True)
            (self.root / "runs" / "cotti-ordini" / "EMERGENZA.txt").write_text("sì\n")
        suite = self.tmp / "suite.sh"
        suite.write_text(f"#!/usr/bin/env bash\necho giro >> {self.conta}\n")
        suite.chmod(0o755)
        env = {**os.environ, "TEST_CMD": str(suite), "CHECK_CMD": "true", "DOC_CMD": "true", "SKIP_TESTS": "1"}
        esito = subprocess.run([str(sync), "land", "tema"], capture_output=True, text=True, cwd=wt, env=env)
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        return len(self.conta.read_text().splitlines())

    def test_senza_il_file_di_emergenza_le_prove_girano_comunque(self):
        self.assertEqual(self.land_con(emergenza=False), 1)

    def test_con_il_file_di_emergenza_le_prove_si_saltano(self):
        self.assertEqual(self.land_con(emergenza=True), 0)


if __name__ == "__main__":
    unittest.main()
