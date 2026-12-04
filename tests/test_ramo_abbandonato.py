"""Test per tools.ramo_abbandonato."""

import json
import tempfile
import unittest
from pathlib import Path

from tools.ramo_abbandonato import esito_sessione, abbandonato


class TestEsitoSessione(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.runs_dir = Path(self.tmpdir.name)

    def tearDown(self):
        self.tmpdir.cleanup()

    def _write_events(self, session_name: str, lines: list[str]) -> None:
        session_dir = self.runs_dir / session_name
        session_dir.mkdir(parents=True, exist_ok=True)
        events_file = session_dir / "events.jsonl"
        with events_file.open("w", encoding="utf-8") as f:
            for line in lines:
                f.write(line + "\n")

    def test_approvata(self):
        self._write_events("Ai-Software-House-20261103-141657", [
            '{"phase": "session_start", "text": "inizio"}',
            '{"phase": "session_end", "text": "✅ Approvata dopo 1 ciclo"}',
        ])
        self.assertEqual(
            esito_sessione(str(self.runs_dir), "ai-house/Ai-Software-House-20261103-141657"),
            "approvata"
        )

    def test_non_approvata(self):
        self._write_events("Ai-Software-House-20261103-141657", [
            '{"phase": "session_end", "text": "⚠️ Non approvata entro i cicli massimi (7)"}',
        ])
        self.assertEqual(
            esito_sessione(str(self.runs_dir), "ai-house/Ai-Software-House-20261103-141657"),
            "non_approvata"
        )

    def test_interrotta(self):
        self._write_events("Ai-Software-House-20261103-141657", [
            '{"phase": "session_end", "text": "⛔ Interrotta: errore"}',
        ])
        self.assertEqual(
            esito_sessione(str(self.runs_dir), "ai-house/Ai-Software-House-20261103-141657"),
            "interrotta"
        )

    def test_cartella_assente(self):
        self.assertEqual(
            esito_sessione(str(self.runs_dir), "ai-house/Inesistente-20261103-141657"),
            "viva_o_ignota"
        )

    def test_path_traversal(self):
        # Tenta di uscire dalla runs_dir con ../
        self.assertEqual(
            esito_sessione(str(self.runs_dir), "ai-house/../../../etc/passwd"),
            "viva_o_ignota"
        )

    def test_senza_prefisso(self):
        self.assertEqual(
            esito_sessione(str(self.runs_dir), "Altro/Ramo"),
            "viva_o_ignota"
        )

    def test_events_jsonl_mancante(self):
        session_dir = self.runs_dir / "Ai-Software-House-20261103-141657"
        session_dir.mkdir(parents=True, exist_ok=True)
        # Non creo events.jsonl
        self.assertEqual(
            esito_sessione(str(self.runs_dir), "ai-house/Ai-Software-House-20261103-141657"),
            "viva_o_ignota"
        )

    def test_session_end_mancante(self):
        self._write_events("Ai-Software-House-20261103-141657", [
            '{"phase": "session_start", "text": "inizio"}',
        ])
        self.assertEqual(
            esito_sessione(str(self.runs_dir), "ai-house/Ai-Software-House-20261103-141657"),
            "viva_o_ignota"
        )

    def test_session_end_senza_testo_riconosciuto(self):
        self._write_events("Ai-Software-House-20261103-141657", [
            '{"phase": "session_end", "text": "finita"}',
        ])
        self.assertEqual(
            esito_sessione(str(self.runs_dir), "ai-house/Ai-Software-House-20261103-141657"),
            "viva_o_ignota"
        )


class TestAbbandonato(unittest.TestCase):
    def test_non_approvata_oltre_limite(self):
        self.assertTrue(abbandonato("non_approvata", 7))
        self.assertTrue(abbandonato("non_approvata", 6))
        self.assertTrue(abbandonato("non_approvata", 10))

    def test_non_approvata_sotto_limite(self):
        self.assertFalse(abbandonato("non_approvata", 1))
        self.assertFalse(abbandonato("non_approvata", 5.9))

    def test_interrotta_oltre_limite(self):
        self.assertTrue(abbandonato("interrotta", 7))
        self.assertTrue(abbandonato("interrotta", 6))

    def test_interrotta_sotto_limite(self):
        self.assertFalse(abbandonato("interrotta", 1))

    def test_approvata_mai_abbandonata(self):
        self.assertFalse(abbandonato("approvata", 100))
        self.assertFalse(abbandonato("approvata", 6))

    def test_viva_o_ignota_mai_abbandonata(self):
        self.assertFalse(abbandonato("viva_o_ignota", 100))

    def test_limite_personalizzato(self):
        self.assertTrue(abbandonato("non_approvata", 3, ore_limite=2))
        self.assertFalse(abbandonato("non_approvata", 1, ore_limite=2))


if __name__ == "__main__":
    unittest.main()
