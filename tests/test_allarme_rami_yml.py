"""Ordine K08: il campanello di GitHub (.github/workflows/allarme_rami.yml).

Parte solo sui push a `main` e `sviluppo`, ha i permessi minimi, non usa azioni esterne non fissate a uno SHA e non
legge il codice. Il suo passo di shell si prova davvero con un `gh` finto: suona per una scrittura diretta (anche con
un titolo qualsiasi), tace per un commit di una richiesta unita e per i commit della promozione.
"""
import os
import re
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

RADICE = Path(__file__).resolve().parents[1]
FILE = RADICE / ".github" / "workflows" / "allarme_rami.yml"

GH_FINTO = """#!/bin/sh
if [ "$1" = api ]; then
  if [ -n "${FINTO_API_ROTTA:-}" ]; then echo "HTTP 403: Resource not accessible by integration" >&2; exit 1; fi
  [ "$2" = "repos/io/progetto/commits/abc123/pulls" ] || exit 9
  printf '%s' "$FINTO_BASI"
  exit 0
fi
printf '%s\\n' "$@" >> "$FINTO_AVVISI"
"""


def leggi():
    return yaml.safe_load(FILE.read_text(encoding="utf-8"))


def quando(dati):
    return dati.get("on", dati.get(True))  # per YAML 1.1 la chiave «on» è il valore vero


class AllarmeRamiFile(unittest.TestCase):
    def test_parte_solo_su_main_e_sviluppo(self):
        self.assertEqual(quando(leggi()), {"push": {"branches": ["main", "sviluppo"]}})

    def test_permessi_minimi(self):
        dati = leggi()
        # la domanda «a quale richiesta appartiene questo commit» vuole il permesso di leggere le richieste
        self.assertEqual(dati["permissions"], {"contents": "read", "issues": "write", "pull-requests": "read"})
        for lavoro in dati["jobs"].values():
            self.assertNotIn("permissions", lavoro)

    def test_niente_azioni_non_fissate_e_niente_checkout(self):
        testo = FILE.read_text(encoding="utf-8")
        for azione in re.findall(r"uses:\s*(\S+)", testo):
            self.assertRegex(azione, r"@[0-9a-f]{40}$")
        self.assertNotIn("actions/checkout", testo)

    def test_un_solo_passo_breve_fuori_dalla_copia_pubblica(self):
        (lavoro,) = leggi()["jobs"].values()
        self.assertEqual(len(lavoro["steps"]), 1)
        self.assertLessEqual(lavoro["timeout-minutes"], 1)
        self.assertIn("-ci", lavoro["if"])

    def test_nessun_valore_di_github_dentro_lo_script(self):
        # i valori arrivano solo come variabili d'ambiente: un titolo di commit non diventa un comando
        (lavoro,) = leggi()["jobs"].values()
        self.assertNotIn("${{", lavoro["steps"][0]["run"])


class AllarmeRamiSuona(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.cartella = Path(self._tmp.name)
        gh = self.cartella / "gh"
        gh.write_text(GH_FINTO, encoding="utf-8")
        gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
        self.avvisi = self.cartella / "avvisi.txt"
        (lavoro,) = leggi()["jobs"].values()
        self.script = lavoro["steps"][0]["run"]

    def suona(self, ramo, messaggio, basi="", cancellato="false", forzato="false", api_rotta=""):
        ambiente = {"PATH": f"{self.cartella}:/usr/bin:/bin", "REPO": "io/progetto", "RAMO": ramo,
                    "COMMIT": "abc123", "AUTORE": "qualcuno", "CANCELLATO": cancellato, "MESSAGGIO": messaggio,
                    "FORZATO": forzato, "FINTO_BASI": basi, "FINTO_AVVISI": str(self.avvisi),
                    "FINTO_API_ROTTA": api_rotta}
        self.avvisi.unlink(missing_ok=True)  # ogni chiamata guarda solo il suo avviso
        uscita = subprocess.run(["bash", "-c", self.script], env=ambiente, capture_output=True, text=True,
                                timeout=60, check=False)
        self.assertEqual(uscita.returncode, 0, uscita.stderr)
        return self.avvisi.read_text(encoding="utf-8") if self.avvisi.exists() else ""

    def test_scrittura_diretta_su_main_suona(self):
        avviso = self.suona("main", "un commit qualsiasi\n\ncon un corpo")
        self.assertIn("Scrittura diretta su main", avviso)
        self.assertIn("qualcuno", avviso)
        self.assertIn("abc123", avviso)

    def test_titolo_diverso_dalla_promozione_suona(self):
        self.assertIn("Scrittura diretta su main", self.suona("main", "Promozione fatta a mano"))
        self.assertIn("Scrittura diretta su sviluppo", self.suona("sviluppo", "Promozione da sviluppo 123"))

    def test_richiesta_unita_tace(self):
        self.assertEqual(self.suona("sviluppo", "Unisce la PR 1", basi="sviluppo"), "")
        self.assertEqual(self.suona("main", "Unisce la PR 2", basi="sviluppo\nmain\n"), "")

    def test_richiesta_unita_in_un_altro_ramo_suona(self):
        # un commit unito in sviluppo e spinto a mano in main salta la promozione: suona
        self.assertIn("Scrittura diretta su main", self.suona("main", "Unisce la PR 1", basi="sviluppo"))

    def test_promozione_tace(self):
        self.assertEqual(self.suona("main", "Promozione da sviluppo 50233eb5: Unisce la PR 951"), "")
        self.assertEqual(self.suona("sviluppo", "Unisce main in sviluppo (promozioni): nessun file cambia"), "")

    def test_cancellazione_suona(self):
        avviso = self.suona("sviluppo", "", cancellato="true")
        self.assertIn("Scrittura diretta su sviluppo", avviso)
        self.assertIn("è stato cancellato", avviso)

    def test_push_forzato_suona_sempre(self):
        # riportare main indietro a un vecchio commit di una richiesta unita non deve passare in silenzio
        avviso = self.suona("main", "Unisce la PR 2", basi="main", forzato="true")
        self.assertIn("Scrittura diretta su main", avviso)
        self.assertIn("Push forzato di qualcuno", avviso)
        self.assertIn("Push forzato", self.suona("sviluppo", "Unisce main in sviluppo (promozioni)", forzato="true"))

    def test_domanda_a_github_fallita_suona(self):
        # nel dubbio suona: se GitHub non risponde (permesso mancante, rete), l'avviso parte lo stesso
        avviso = self.suona("main", "Unisce la PR 2", basi="main", api_rotta="1")
        self.assertIn("Scrittura diretta su main", avviso)
        self.assertIn("non ho potuto chiedere a GitHub", avviso)

    def test_titolo_con_comandi_non_viene_eseguito(self):
        segno = self.cartella / "eseguito"
        self.suona("main", f"$(touch {segno}) `touch {segno}`")
        self.assertFalse(os.path.exists(segno))


if __name__ == "__main__":
    unittest.main()
