import unittest
from unittest import mock

from tools import ci_verde, promozione_ci, promuovi


class MotivoCi(unittest.TestCase):
    def test_rosso_blocca(self):
        self.assertIn("rossi", promozione_ci.motivo("a" * 40, aspetta=lambda c: ci_verde.ROSSO))

    def test_verde_passa(self):
        self.assertIsNone(promozione_ci.motivo("a" * 40, aspetta=lambda c: ci_verde.VERDE))

    def test_in_corso_blocca(self):
        self.assertIn("non sono ancora finiti", promozione_ci.motivo("a" * 40, aspetta=lambda c: ci_verde.IN_CORSO))

    def test_sconosciuto_blocca(self):
        self.assertIn("non so se", promozione_ci.motivo("a" * 40, aspetta=lambda c: ci_verde.SCONOSCIUTO))


class PromuoviConCi(unittest.TestCase):
    def _git(self, args, **k):
        if args[0] == "rev-parse" and args[1].endswith("^{tree}"):
            return "vecchio\n"
        if args[0] == "rev-parse":
            return "b" * 40 + "\n"
        if args[0] == "diff":
            return "1 file changed\n"
        raise AssertionError(args)

    def test_ci_rossa_ferma_prima_delle_prove(self):
        prove = mock.Mock(return_value=None)
        with mock.patch.object(promuovi, "albero_filtrato", return_value="nuovo"), \
                mock.patch.object(promuovi, "_git", side_effect=self._git):
            esito = promuovi.promuovi(pubblica=True, verifica=prove, ci=lambda c: "rosso di prova")
        self.assertIn("NON fatta", esito)
        self.assertIn("rosso di prova", esito)
        prove.assert_not_called()

    def test_senza_ci_resta_come_prima(self):
        prove = mock.Mock(return_value="prove rosse")
        with mock.patch.object(promuovi, "albero_filtrato", return_value="nuovo"), \
                mock.patch.object(promuovi, "_git", side_effect=self._git):
            esito = promuovi.promuovi(pubblica=True, verifica=prove)
        self.assertIn("prove rosse", esito)
        prove.assert_called_once()


class CiYmlSviluppo(unittest.TestCase):
    def _ci(self):
        from pathlib import Path
        return (Path(__file__).resolve().parent.parent / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")

    def test_sonar_di_sviluppo_usa_la_pr_vera_verso_main(self):
        testo = self._ci()
        cerca = testo.split("Cerca la richiesta di unione sviluppo verso main")[1].split("- name:")[0]
        self.assertIn("github.ref == 'refs/heads/sviluppo'", cerca)
        passo = testo.split("Analisi SonarCloud di sviluppo")[1].split("- name:")[0]
        self.assertIn("steps.pr_sviluppo.outputs.numero != ''", passo)
        self.assertNotIn("pullrequest.key=sviluppo", passo)
        for riga in ("sonar.pullrequest.key=${{ steps.pr_sviluppo.outputs.numero }}", "sonar.pullrequest.branch=sviluppo", "sonar.pullrequest.base=main"):
            self.assertIn(riga, passo)

    def test_giri_su_main_e_sviluppo_non_si_annullano(self):
        self.assertIn("cancel-in-progress: ${{ github.event_name == 'pull_request' }}", self._ci())


if __name__ == "__main__":
    unittest.main()
