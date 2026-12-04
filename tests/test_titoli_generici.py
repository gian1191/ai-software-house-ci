import json
import tempfile
import unittest
from pathlib import Path

from tools import claude_al_lavoro


class TestTitoliGenerici(unittest.TestCase):
    def test_anche_local_session_e_un_titolo_generico(self):
        with tempfile.TemporaryDirectory() as cartella:
            percorso = Path(cartella) / "s.jsonl"
            percorso.write_text(json.dumps({"type": "user", "message": {"content": "Sistemare il filtro dei periodi"}}) + "\n", encoding="utf-8")
            for generico in ("Local session (from a project)", "Remote Control session (from a project)"):
                self.assertEqual(claude_al_lavoro._titolo_vero(generico, percorso), "Sistemare il filtro dei periodi")

    def test_un_titolo_vero_resta(self):
        self.assertEqual(claude_al_lavoro._titolo_vero("Liberare spazio su disco del Mac", Path("/non/esiste")), "Liberare spazio su disco del Mac")


if __name__ == "__main__":
    unittest.main()
