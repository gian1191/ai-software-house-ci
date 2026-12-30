"""Le righe di avvio `if __name__ == "__main__"` di molti strumenti: chiamano main() ed escono col suo codice."""
import sys
import unittest
from pathlib import Path
from unittest import mock

RADICE = Path(__file__).resolve().parent.parent
STRUMENTI = [
    "tools/copertura_classifica.py", "tools/doc_allineata.py", "tools/doc_costanti.py", "tools/doc_giro_settimanale.py",
    "tools/fila_guardie.py", "tools/fila_prossimo.py", "tools/land_senza_rifare.py", "tools/limite_claude_giro.py",
    "tools/load_guard.py", "tools/ordine_nomi_file.py", "tools/pulizia_cestino.py", "tools/pulizia_fila.py",
    "tools/pulizia_non_pronti.py", "tools/pulizia_sessioni_inutili.py", "tools/pulizia_sessioni_superate.py",
    "tools/pulizia_tutta.py", "tools/revisore_cli.py", "tools/rimetti_non_pronti.py", "tools/sblocca_attese.py",
    "tools/sonar_gate_main.py", "tools/sonar_main.py", "tools/spezzatore.py", "tools/sync_skills_globali.py",
    "tools/test_mirati_land.py", "tools/copertura_righe_nuove.py", "tools/copertura_prove.py", "scripts/check_ios_simulator.py", "start_house.py",
]


class AvvioDaRigaDiComandoTest(unittest.TestCase):
    def test_ogni_strumento_chiama_il_suo_main(self):
        for nome in STRUMENTI:
            with self.subTest(strumento=nome):
                percorso = RADICE / nome
                righe = percorso.read_text().splitlines(keepends=True)
                prima = next(i for i, r in enumerate(righe, 1) if r.startswith('if __name__ == "__main__"'))
                finto = mock.MagicMock(return_value=0)
                spazio = {"__name__": "__main__", "main": finto, "sys": sys}
                try:
                    exec(compile("\n" * (prima - 1) + "".join(righe[prima - 1:]), str(percorso), "exec"), spazio)
                except SystemExit as uscita:
                    self.assertEqual(uscita.code, 0)
                finto.assert_called_once()


if __name__ == "__main__":
    unittest.main()
