# prova-di-regola
"""Regola bloccante: chi in tools/ scrive in fila passa dal freno, o ha un'eccezione scritta col motivo."""
import re
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
SCRIVE = re.compile(r"""write_text\(|open\([^)\n]*["']a["']""")
GENERATORI = ("sviluppo_rosso.py", "copertura_non_peggiora.py")
# file che toccano la fila senza passare dal freno -> motivo. Un generatore nuovo NON va aggiunto qui.
ECCEZIONI = {}
VECCHI = """archivio_destino archivio_ordini_destino archivio_ordini_spezza archivio_ordini_giro attese_ferme fila_casa
fila_prossimo fila_testa_ordini ordini_fermi pr_rilavorate pulizia_fila pulizia_sessioni_archivia rifacimento_doppio
rilavora_senza_esito rimetti_non_pronti sblocca_attese smistatore_sessioni spezzatore spezzatore_auto"""
ECCEZIONI.update({f"{n}.py": "già presente il 5/12: riordina, ritira o rifà una volta sola ordini esistenti" for n in VECCHI.split()})
ECCEZIONI["fila_ripresa.py"] = "gestisce ordini fermi esistenti: non genera nuovi ordini da segnali"


def colpevoli(file: dict[str, str]) -> list[str]:
    return sorted(n for n, t in file.items() if "fila.txt" in t and SCRIVE.search(t)
                  and "freno_generatori.scrivi_ordine(" not in t and n not in ECCEZIONI and n != "freno_generatori.py")


def sorgenti() -> dict[str, str]:
    return {p.relative_to(TOOLS).as_posix(): p.read_text(encoding="utf-8") for p in TOOLS.rglob("*.py")}


class RegolaFrenoTest(unittest.TestCase):
    def test_nessun_generatore_senza_freno(self):
        self.assertEqual(colpevoli(sorgenti()), [], "scrivi l'ordine con tools.freno_generatori.scrivi_ordine")

    def test_i_generatori_agganciati_restano_agganciati(self):
        for nome in GENERATORI:
            self.assertIn("freno_generatori.scrivi_ordine(", sorgenti()[nome], nome)

    def test_il_blocco_scatta(self):
        self.assertEqual(colpevoli({"nuovo.py": '(c / "fila.txt").write_text(x)', "lettore.py": '"fila.txt"'}), ["nuovo.py"])


if __name__ == "__main__":
    unittest.main()
