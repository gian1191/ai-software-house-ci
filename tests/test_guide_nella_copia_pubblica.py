"""S24: una richiesta che cambia il codice senza le due guide è rossa sulla copia pubblica; con le due guide è verde.

Il giro è quello vero, con git vero e GitHub finto: un lavoro nel progetto privato, l'elenco dei file pubblici che
lascia fuori docs/architettura, il portiere che manda l'albero alla copia, l'unione di prova che fa GitHub e il
comando del passo di ci.yml lanciato lì dentro."""
import contextlib
import io
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from tests.test_pubblico_giro import Banco, git, giro
from tools import controlli_pubblici as cp, doc_obbligatoria

RADICE = Path(__file__).resolve().parents[1]
RAMO = "ai/prova"
ASPETTA = cp.aspetta
GUIDE = {"docs/architettura/a.md": "tecnica\n", "docs/guida/a.md": "semplice\n"}


class GuideNellaCopiaTest(Banco):
    def setUp(self):
        super().setUp()
        self.scrivi_e_invia({"tools/produzione_manifesto.txt": "tools/\ndocs/guida/\na.py\n"})
        git(self.privato, "push", "-q", "origin", "HEAD:sviluppo")
        for nome, valore in (("CASA", self.privato), ("_PROVATI", {})):
            toppa = mock.patch.object(cp, nome, valore)
            toppa.start()
            self.addCleanup(toppa.stop)

    def manda(self, file):
        """Il lavoro nel progetto privato e poi nella copia. Ritorna (guide mancanti, commit arrivato nella copia)."""
        self.scrivi_e_invia(file, RAMO)
        albero = cp.albero("sviluppo", RAMO)
        mancanti = cp.guide_mancanti(RAMO, "sviluppo")
        codice, testo = self.zitto(giro.main, ["--candidata", albero, "--ramo", "casa/claude-prova", "--titolo", "Verde per: x",
                                               "--guide", doc_obbligatoria.segno(mancanti)])
        self.assertEqual(codice, 3, testo)
        return mancanti, self.copia("casa/claude-prova")

    def passo_di_ci(self, commit):
        """Il passo dei controlli, nell'unione di prova che GitHub fa fra il main della copia e il lavoro."""
        copia = self.tmp / f"giro-{commit[:8]}"
        git(self.tmp, "clone", "-q", str(self.tmp / "copia.git"), str(copia))
        git(copia, "merge", "-q", "--no-ff", "-m", "Merge", commit)
        fatto = subprocess.run([sys.executable, "-m", "tools.doc_obbligatoria", "--richiesta", git(copia, "rev-parse", "HEAD^1")],
                               cwd=copia, env={**os.environ, "PYTHONPATH": str(RADICE), "PYTHONSAFEPATH": "1", "BASE_REF": "main"},
                               capture_output=True, text=True, check=False)
        return fatto.returncode, fatto.stdout

    def test_senza_guide_rosso_con_le_guide_verde(self):
        mancanti, primo = self.manda({"tools/x.py": "x = 1\n"})
        self.assertEqual(mancanti, ["tecnica", "semplice"])
        codice, testo = self.passo_di_ci(primo)
        self.assertEqual(codice, 1)
        self.assertIn("aggiorna la documentazione tecnica", testo)
        self.assertIn("la guida in parole semplici", testo)
        mancanti, secondo = self.manda(GUIDE)
        self.assertEqual(mancanti, [])
        self.assertEqual(self.passo_di_ci(secondo), (0, "Guide: a posto.\n"))

    def test_se_arriva_solo_la_guida_tecnica_parte_un_giro_nuovo(self):
        """Le pagine tecniche non viaggiano: l'albero della copia non cambia, ma il giro rosso di prima non vale più."""
        mancanti, primo = self.manda({"tools/x.py": "x = 1\n", "docs/guida/a.md": "semplice\n"})
        self.assertEqual(mancanti, ["tecnica"])
        self.assertEqual(self.passo_di_ci(primo)[0], 1)
        _, secondo = self.manda({"docs/architettura/a.md": "tecnica\n"})
        self.assertNotEqual(primo, secondo)
        copia = self.tmp / "copia.git"
        self.assertEqual(git(copia, "rev-parse", f"{primo}^{{tree}}"), git(copia, "rev-parse", f"{secondo}^{{tree}}"))
        self.assertEqual(self.passo_di_ci(secondo)[0], 0)
        self.assertEqual(self.manda({"docs/architettura/a.md": "tecnica, meglio\n"})[1], secondo)  # niente di nuovo da provare

    def test_solo_prove_o_solo_documenti_sono_verdi(self):
        for file in ({"tests/test_x.py": "x = 1\n"}, {"docs/nota.md": "x\n"}):
            self.assertEqual(self.manda(file)[0], [])

    def test_un_segno_sbagliato_non_parte(self):
        for segno in ("", "boh"):
            codice, testo = self.zitto(giro.candidata, "a" * 40, "casa/x", "", segno)
            self.assertEqual(codice, 1)
            self.assertIn("segno delle guide", testo)

    def test_la_promozione_non_ha_il_segno_e_passa(self):
        self.scrivi_e_invia({"tools/x.py": "x = 1\n"}, "sviluppo")
        self.zitto(giro.main, ["--candidata", cp.albero("sviluppo"), "--promozione"])
        codice, testo = self.passo_di_ci(self.copia("sviluppo"))
        self.assertEqual(codice, 0)
        self.assertIn("promozione", testo)

    def test_il_comando_del_mac_risponde_rosso_subito_e_dice_che_cosa_manca(self):
        self.scrivi_e_invia({"tools/x.py": "x = 1\n"}, RAMO)
        mandati = []

        def esame(albero, ramo, titolo="", guide=""):
            mandati.append((ramo, guide))
            return cp.Esito(cp.ATTESA, "in corso", 7)

        with mock.patch.object(cp, "aspetta", lambda *a, **k: ASPETTA(*a, controlla=esame, dormi=self.fail, **k)), \
                mock.patch.object(cp, "oggetto_di", return_value="Per: x"), \
                mock.patch.object(cp, "_scrivi_prova") as prova, \
                contextlib.redirect_stdout(io.StringIO()) as uscita, contextlib.redirect_stderr(io.StringIO()) as errori:
            cp.main(["x", "pr", RAMO, "sviluppo"])
        self.assertEqual(uscita.getvalue(), "False\n")
        self.assertIn("PR 7: rosso - Il codice è cambiato ma manca la documentazione", errori.getvalue())
        self.assertEqual(mandati, [("casa/claude-prova", "tecnica,semplice")])
        prova.assert_not_called()

    def test_il_segno_arriva_allo_script_della_copia(self):
        chiamate = []

        def finto(comando, **_):
            chiamate.append(comando)
            return subprocess.CompletedProcess(comando, 3, "in corso", "")

        script = self.tmp / "sync.sh"
        script.write_text("")
        with mock.patch.object(cp.copia, "SCRIPT", script):
            cp.esame("a" * 40, "casa/x", finto, titolo="T", guide="tecnica")
            cp.esame("a" * 40, "sviluppo", finto)
        self.assertEqual(chiamate[0][-4:], ["--titolo", "T", "--guide", "tecnica"])
        self.assertNotIn("--guide", chiamate[1])


if __name__ == "__main__":
    unittest.main()
