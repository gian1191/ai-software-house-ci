"""Ordine B33: la casa non unisce un lavoro bocciato dal suo Revisore, né un lavoro vuoto."""

import io
import runpy
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools import unione_giudizio as ug

RAMO = "ai-house/Ai-Software-House-20261120-101500"
SESSIONE = "Ai-Software-House-20261120-101500"

# Righe nella forma del registro vero (runs/cotti-ordini/fila-stato.txt).
APPROVATO = f"sonar-100-4b: finito 2026-11-20 11:02:10 ✅ approvato dopo 4 cicli (sessione '{SESSIONE}')"
NON_APPROVATO = f"sonar-100-4b: finito 2026-11-20 11:02:10 ⚠️ non approvato entro i cicli massimi dopo 7 cicli (sessione '{SESSIONE}')"
TROPPI = f"ufficio-pr-2: finito 2026-11-21 09:00:00 ⛔ interrotta: troppi passaggi nel ciclo (sessione '{SESSIONE}')"
TROPPI_SENZA_SEGNO = f"ufficio-pr-2: finito 2026-11-21 09:00:00 troppi passaggi nel ciclo (sessione '{SESSIONE}')"
INTERROTTA = f"fila-3: finito 2026-11-22 08:00:00 ⛔ interrotta: Sonar lento (sessione '{SESSIONE}')"
SENZA_ESITO = f"fila-3: finito 2026-11-22 08:00:00 (sessione '{SESSIONE}')"
ALTRA = "altro: finito 2026-11-22 08:00:00 ✅ approvato dopo 1 cicli (sessione 'Ai-Software-House-20261120-101')"

# Diff della richiesta 393 (commit 69c96b81): la stessa import scritta due volte.
DIFF_393 = """diff --git a/tools/revisore_controlli.py b/tools/revisore_controlli.py
index 3bdbdf18..7cd81602 100644
--- a/tools/revisore_controlli.py
+++ b/tools/revisore_controlli.py
@@ -6,6 +6,10 @@
 import sys
 from pathlib import Path

+from tools.revisore_sonar_gate import sezione_gate_sonar
+
+from tools.revisore_sonar_gate import sezione_gate_sonar
+

 def file_di_prova_toccati(radice: str, tema: str, cartella_lavoro: str | None = None) -> list[str]:
     \"\"\"Ritorna i file di prova (tests/test_*.py) toccati dal branch ai/<tema>.\"\"\"
"""

# Diff della richiesta 404 (commit 577edd73): un file di zero righe.
DIFF_404 = """diff --git a/tools/cartella_ordini.py b/tools/cartella_ordini.py
new file mode 100644
index 00000000..e69de29b
"""

# Diff della richiesta 421 (commit e1355797): una import doppia, mai usata.
DIFF_421 = """diff --git a/tools/visual_office.py b/tools/visual_office.py
index d81b30ec..02b87e95 100644
--- a/tools/visual_office.py
+++ b/tools/visual_office.py
@@ -46,6 +46,8 @@
 from tools import claude_al_lavoro
 from tools import lingua
 from tools import pr_aperte_elenco
+from tools import ufficio_pr_stato
+from tools import ufficio_pr_stato
 from tools import notifiche_http
 from tools import fila_casa
"""

DIFF_VERO = """diff --git a/tools/revisore_controlli.py b/tools/revisore_controlli.py
index 3bdbdf18..7cd81602 100644
--- a/tools/revisore_controlli.py
+++ b/tools/revisore_controlli.py
@@ -6,6 +6,8 @@
 import sys
 from pathlib import Path

+from tools.revisore_sonar_gate import sezione_gate_sonar
+

 def file_di_prova_toccati(radice: str, tema: str, cartella_lavoro: str | None = None) -> list[str]:
"""

SI = ["SI-TITOLARE pr-393"]


def diff_file(nome, righe_aggiunte, contesto=(), nuovo=False):
    """Un piccolo diff unificato per un file solo."""
    testa = [f"diff --git a/{nome} b/{nome}"]
    if nuovo:
        testa += ["new file mode 100644", "index 0000000..1111111", "--- /dev/null"]
    else:
        testa += ["index 1111111..2222222 100644", f"--- a/{nome}"]
    testa += [f"+++ b/{nome}", "@@ -1,1 +1,2 @@"]
    return "\n".join(testa + [" " + r for r in contesto] + ["+" + r for r in righe_aggiunte]) + "\n"


class EsitoSessione(unittest.TestCase):
    def test_approvato(self):
        self.assertEqual(ug.esito_sessione(RAMO, [APPROVATO]), "approvato")

    def test_approvato_ripreso_fuori_dalla_fila(self):
        riga = f"a: finito 2026-12-01 ✅ approvato (ripreso fuori dalla fila, sessione '{SESSIONE}')"
        self.assertEqual(ug.esito_sessione(RAMO, [riga]), "approvato")

    def test_non_approvato_non_vale_mai_come_approvato(self):
        self.assertEqual(ug.esito_sessione(RAMO, [NON_APPROVATO]), "non approvato")
        riga = f"a: finito x ✅ non approvato (sessione '{SESSIONE}')"
        self.assertEqual(ug.esito_sessione(RAMO, [riga]), "non approvato")
        riga = f"a: finito x ❌ revisione fallita (sessione '{SESSIONE}')"
        self.assertEqual(ug.esito_sessione(RAMO, [riga]), "non approvato")

    def test_troppi_passaggi(self):
        self.assertEqual(ug.esito_sessione(RAMO, [TROPPI]), "interrotta")
        self.assertEqual(ug.esito_sessione(RAMO, [TROPPI_SENZA_SEGNO]), "non approvato")

    def test_parole_con_la_maiuscola(self):
        riga = f"a: finito x ⏹ Troppi passaggi nel ciclo (sessione '{SESSIONE}')"
        self.assertEqual(ug.esito_sessione(RAMO, [riga]), "non approvato")
        riga = f"a: finito x Non approvato (sessione '{SESSIONE}')"
        self.assertEqual(ug.esito_sessione(RAMO, [riga]), "non approvato")
        riga = f"a: finito x Interrotta a metà (sessione '{SESSIONE}')"
        self.assertEqual(ug.esito_sessione(RAMO, [riga]), "interrotta")

    def test_interrotta(self):
        self.assertEqual(ug.esito_sessione(RAMO, [INTERROTTA]), "interrotta")
        riga = f"a: finito x sessione interrotta a metà (sessione '{SESSIONE}')"
        self.assertEqual(ug.esito_sessione(RAMO, [riga]), "interrotta")

    def test_senza_esito_o_senza_riga(self):
        self.assertEqual(ug.esito_sessione(RAMO, [SENZA_ESITO]), "senza esito")
        self.assertEqual(ug.esito_sessione(RAMO, []), "senza esito")
        avviato = f"a: avviato 2026-11-20 10:15:00 (sessione '{SESSIONE}')"
        self.assertEqual(ug.esito_sessione(RAMO, [avviato]), "senza esito")

    def test_approvato_senza_segno_non_basta(self):
        riga = f"a: finito x approvato dopo 1 cicli (sessione '{SESSIONE}')"
        self.assertEqual(ug.esito_sessione(RAMO, [riga]), "senza esito")
        riga = f"a: finito x ✅ approvatone (sessione '{SESSIONE}')"
        self.assertEqual(ug.esito_sessione(RAMO, [riga]), "senza esito")

    def test_conta_solo_la_sessione_esatta(self):
        # Un nome che è solo l'inizio di un altro non deve prendere il suo esito.
        self.assertEqual(ug.esito_sessione(RAMO, [ALTRA]), "senza esito")
        lungo = APPROVATO.replace(SESSIONE, SESSIONE + "-2")
        self.assertEqual(ug.esito_sessione(RAMO, [lungo]), "senza esito")

    def test_vale_l_ultima_riga_della_sessione(self):
        self.assertEqual(ug.esito_sessione(RAMO, [APPROVATO, NON_APPROVATO]), "non approvato")
        self.assertEqual(ug.esito_sessione(RAMO, [NON_APPROVATO, APPROVATO]), "approvato")

    def test_ramo_fuori_dalla_casa_non_ha_esito(self):
        self.assertEqual(ug.esito_sessione("claude/x", [APPROVATO]), "senza esito")


class LavoroVuoto(unittest.TestCase):
    def test_richiesta_393_import_doppia(self):
        self.assertIn("righe doppie", ug.lavoro_vuoto(DIFF_393))

    def test_richiesta_404_file_di_zero_righe(self):
        self.assertIn("zero righe", ug.lavoro_vuoto(DIFF_404))

    def test_richiesta_421_import_doppia(self):
        self.assertIsNotNone(ug.lavoro_vuoto(DIFF_421))

    def test_riga_gia_presente_nel_file(self):
        diff = diff_file("tools/a.py", ["import os"], contesto=["import os"])
        self.assertIsNotNone(ug.lavoro_vuoto(diff))

    def test_solo_righe_vuote_e_commenti(self):
        diff = diff_file("tools/a.py", ["", "# solo un commento", "   "])
        self.assertIn("commenti", ug.lavoro_vuoto(diff))
        diff = diff_file("templates/a.js", ["// nota", "/* altra */", " * riga"])
        self.assertIsNotNone(ug.lavoro_vuoto(diff))

    def test_diff_vuoto(self):
        self.assertIsNotNone(ug.lavoro_vuoto(""))

    def test_riga_nuova_vera(self):
        self.assertIsNone(ug.lavoro_vuoto(DIFF_VERO))
        self.assertIsNone(ug.lavoro_vuoto(diff_file("tools/a.py", ["x = 1"], nuovo=True)))

    def test_titolo_markdown_non_e_un_commento(self):
        self.assertIsNone(ug.lavoro_vuoto(diff_file("docs/a.md", ["# Titolo vero"], nuovo=True)))

    def test_file_di_tipo_sconosciuto_non_ha_commenti(self):
        self.assertIsNone(ug.lavoro_vuoto(diff_file("dati/a.json", ["# non è un commento"], nuovo=True)))

    def test_file_vuoto_insieme_a_lavoro_vero(self):
        self.assertIsNone(ug.lavoro_vuoto(DIFF_404 + DIFF_VERO))

    def test_righe_che_sembrano_testate_dentro_un_pezzo(self):
        # Una riga aggiunta «++ x» diventa «+++ x» nel diff: dentro un pezzo è lavoro, non una testata.
        diff = "diff --git a/a.sql b/a.sql\n--- a/a.sql\n+++ b/a.sql\n@@ -1,1 +1,3 @@\n x\n+x\n+++ x\n"
        self.assertIsNone(ug.lavoro_vuoto(diff))
        diff = "diff --git a/a.md b/a.md\n--- a/a.md\n+++ b/a.md\n@@ -1,2 +1,2 @@\n x\n+x\n--- \n"
        self.assertIsNone(ug.lavoro_vuoto(diff))

    def test_righe_tolte_sono_lavoro(self):
        diff = "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1,2 +1,1 @@\n x = 1\n-y = 2\n"
        self.assertIsNone(ug.lavoro_vuoto(diff))

    def test_file_tolto_o_binario_e_lavoro(self):
        tolto = "diff --git a/a.py b/a.py\ndeleted file mode 100644\nindex 1111111..0000000\n"
        self.assertIsNone(ug.lavoro_vuoto(tolto))
        binario = "diff --git a/a.png b/a.png\nindex 1111111..2222222 100644\nBinary files a/a.png and b/a.png differ\n"
        self.assertIsNone(ug.lavoro_vuoto(binario))

    def test_file_vuoto_nuovo_con_altri_file_vuoti(self):
        altro = DIFF_404.replace("cartella_ordini", "pulizia_locale")
        self.assertIsNotNone(ug.lavoro_vuoto(DIFF_404 + altro))

    def test_righe_senza_testa_non_si_contano(self):
        self.assertIsNotNone(ug.lavoro_vuoto("testo qualunque\n+riga fuori da un file\n"))


class SiDiTitolare(unittest.TestCase):
    def test_riga_esatta(self):
        self.assertTrue(ug.si_presente(393, ["SI-TITOLARE pr-393"]))
        self.assertTrue(ug.si_presente(393, ["  SI-TITOLARE   pr-393  # 8/12 nel thread"]))

    def test_altri_numeri_o_righe_spente(self):
        self.assertFalse(ug.si_presente(39, ["SI-TITOLARE pr-393"]))
        self.assertFalse(ug.si_presente(393, ["SI-TITOLARE pr-39"]))
        self.assertFalse(ug.si_presente(393, ["# SI-TITOLARE pr-393"]))
        self.assertFalse(ug.si_presente(393, ["si-titolare pr-393"]))
        self.assertFalse(ug.si_presente(393, ["SI-TITOLARE"]))
        self.assertFalse(ug.si_presente(393, []))


class Permessa(unittest.TestCase):
    def test_approvato_con_lavoro_vero_entra(self):
        self.assertEqual(ug.permessa(393, RAMO, [APPROVATO], DIFF_VERO, []), (True, "permessa: il Revisore della sessione aveva detto sì"))

    def test_bocciati_non_entrano_con_il_motivo(self):
        for riga, parola in ((NON_APPROVATO, "non approvato"), (TROPPI, "interrotta"),
                             (TROPPI_SENZA_SEGNO, "non approvato"), (INTERROTTA, "interrotta"), (SENZA_ESITO, "senza esito")):
            with self.subTest(riga=riga):
                ok, motivo = ug.permessa(393, RAMO, [riga], DIFF_VERO, [])
                self.assertFalse(ok)
                self.assertIn("non unito", motivo)
                self.assertIn(parola, motivo)
                self.assertIn("SI-TITOLARE pr-393", motivo)

    def test_bocciato_dice_le_parole_del_registro(self):
        ok, motivo = ug.permessa(393, RAMO, [NON_APPROVATO], DIFF_VERO, [])
        self.assertIn("il Revisore della sessione aveva detto no", motivo)

    def test_nessuna_riga(self):
        ok, motivo = ug.permessa(393, RAMO, [], DIFF_VERO, [])
        self.assertFalse(ok)
        self.assertIn("senza esito", motivo)

    def test_con_il_si_di_titolare_entra(self):
        for riga in (NON_APPROVATO, TROPPI, INTERROTTA, SENZA_ESITO):
            with self.subTest(riga=riga):
                ok, motivo = ug.permessa(393, RAMO, [riga], DIFF_VERO, SI)
                self.assertTrue(ok)
                self.assertIn("sì di Titolare", motivo)
        self.assertTrue(ug.permessa(393, RAMO, [], DIFF_VERO, SI)[0])

    def test_il_si_vale_solo_per_quella_richiesta(self):
        self.assertFalse(ug.permessa(394, RAMO, [NON_APPROVATO], DIFF_VERO, SI)[0])

    def test_lavoro_vuoto_mai_anche_con_il_si(self):
        for diff in (DIFF_393, DIFF_404, DIFF_421):
            with self.subTest(diff=diff[:40]):
                ok, motivo = ug.permessa(393, RAMO, [APPROVATO], diff, SI)
                self.assertFalse(ok)
                self.assertIn("lavoro vuoto", motivo)
                self.assertNotIn("SI-TITOLARE", motivo)
                self.assertFalse(ug.permessa(393, RAMO, [NON_APPROVATO], diff, SI)[0])

    def test_ramo_fuori_dalla_casa_guarda_solo_il_vuoto(self):
        ok, motivo = ug.permessa(12, "claude/project-thread-x", [], DIFF_VERO, [])
        self.assertTrue(ok)
        self.assertIn("fuori dalla casa", motivo)
        self.assertFalse(ug.permessa(12, "claude/project-thread-x", [], DIFF_393, [])[0])


def _git(cartella, *argomenti):
    subprocess.run(["git", *argomenti], cwd=cartella, check=True, capture_output=True, text=True)


class RigaDiComando(unittest.TestCase):
    """Prova vera con un piccolo repo git: origin con la base e il ramo della sessione."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.origine = base / "origine"
        self.radice = base / "radice"
        self.origine.mkdir()
        _git(self.origine, "init", "-q", "-b", "main")
        _git(self.origine, "config", "user.email", "p@p")
        _git(self.origine, "config", "user.name", "p")
        (self.origine / "a.py").write_text("import os\n\nx = 1\n", encoding="utf-8")
        _git(self.origine, "add", ".")
        _git(self.origine, "commit", "-q", "-m", "base")
        _git(self.origine, "checkout", "-q", "-b", RAMO)
        (self.origine / "a.py").write_text("import os\n\nx = 1\ny = 2\n", encoding="utf-8")
        _git(self.origine, "commit", "-q", "-am", "lavoro vero")
        _git(self.origine, "checkout", "-q", "-b", "ai-house/vuoto", "main")
        (self.origine / "a.py").write_text("import os\nimport os\n\nx = 1\n", encoding="utf-8")
        _git(self.origine, "commit", "-q", "-am", "import doppia")
        _git(self.origine, "checkout", "-q", "main")
        subprocess.run(["git", "clone", "-q", str(self.origine), str(self.radice)], check=True, capture_output=True)
        self.cartella = self.radice / "runs" / "cotti-ordini"
        self.cartella.mkdir(parents=True)
        self.ambiente = mock.patch.dict("os.environ", {"RAMO_BASE": "main"})
        self.ambiente.start()

    def tearDown(self):
        self.ambiente.stop()
        self.tmp.cleanup()

    def lancia(self, *argomenti):
        uscita = io.StringIO()
        with redirect_stdout(uscita):
            codice = ug.main(list(argomenti), cartella=str(self.radice))
        return codice, uscita.getvalue()

    def test_approvato_esce_zero(self):
        (self.cartella / "fila-stato.txt").write_text(APPROVATO + "\n", encoding="utf-8")
        _git(self.radice, "fetch", "-q", "origin", RAMO)
        codice, testo = self.lancia("393", RAMO)
        self.assertEqual(codice, 0, testo)
        self.assertIn("permessa", testo)

    def test_bocciato_esce_uno_e_il_si_lo_sblocca(self):
        (self.cartella / "fila-stato.txt").write_text(NON_APPROVATO + "\n", encoding="utf-8")
        _git(self.radice, "fetch", "-q", "origin", RAMO)
        codice, testo = self.lancia("393", RAMO)
        self.assertEqual(codice, 1)
        self.assertIn("non unito: il Revisore della sessione aveva detto no", testo)
        self.assertIn("393", testo)
        (self.cartella / "unioni-permesse.txt").write_text("SI-TITOLARE pr-393\n", encoding="utf-8")
        self.assertEqual(self.lancia("393", RAMO)[0], 0)

    def test_cartella_nuova_degli_ordini(self):
        nuova = self.radice / "runs" / "ordini-casa"
        nuova.mkdir()
        (nuova / "fila-stato.txt").write_text(APPROVATO + "\n", encoding="utf-8")
        _git(self.radice, "fetch", "-q", "origin", RAMO)
        self.assertEqual(self.lancia("393", RAMO)[0], 0)

    def test_senza_registro_non_entra(self):
        _git(self.radice, "fetch", "-q", "origin", RAMO)
        codice, testo = self.lancia("393", RAMO)
        self.assertEqual(codice, 1)
        self.assertIn("senza esito", testo)

    def test_lavoro_vuoto_esce_uno(self):
        (self.cartella / "fila-stato.txt").write_text(
            "x: finito 1 ✅ approvato dopo 1 cicli (sessione 'vuoto')\n", encoding="utf-8")
        (self.cartella / "unioni-permesse.txt").write_text("SI-TITOLARE pr-7\n", encoding="utf-8")
        _git(self.radice, "fetch", "-q", "origin", "ai-house/vuoto")
        codice, testo = self.lancia("7", "ai-house/vuoto")
        self.assertEqual(codice, 1)
        self.assertIn("lavoro vuoto", testo)

    def test_ramo_non_scaricato_non_entra(self):
        (self.cartella / "fila-stato.txt").write_text(APPROVATO + "\n", encoding="utf-8")
        codice, testo = self.lancia("393", "ai-house/mai-esistito")
        self.assertEqual(codice, 1)
        self.assertIn("non riesco a leggere", testo)

    def test_lanciato_come_programma(self):
        with mock.patch.object(sys, "argv", ["unione_giudizio", "abc"]), redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as uscita:
                runpy.run_module("tools.unione_giudizio", run_name="__main__")
        self.assertEqual(uscita.exception.code, 1)

    def test_argomenti_sbagliati(self):
        self.assertEqual(self.lancia("abc", RAMO)[0], 1)
        self.assertEqual(self.lancia("393")[0], 1)
        self.assertEqual(self.lancia("393", "ai-house/x; rm")[0], 1)
        self.assertEqual(self.lancia("393", "--output=/tmp/x")[0], 1)
        codice, testo = self.lancia("393", "-x")
        self.assertEqual(codice, 1)
        self.assertIn("uso:", testo)


if __name__ == "__main__":
    unittest.main()
