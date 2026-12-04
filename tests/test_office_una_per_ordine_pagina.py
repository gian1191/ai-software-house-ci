import unittest
from pathlib import Path

TESTO = (Path(__file__).resolve().parent.parent / "templates" / "office" / "office.js").read_text(encoding="utf-8")


class TestPaginaTogliMancanti(unittest.TestCase):
    def test_load_toglie_dalla_memoria_le_sessioni_che_il_server_non_ha_piu(self):
        inizio = TESTO.index("async function load(session)")
        corpo = TESTO[inizio:inizio + 700]
        togli = corpo.index("delete sessions[name]")
        self.assertLess(togli, corpo.index("noteSessions(state.sessions)"))


if __name__ == "__main__":
    unittest.main()
