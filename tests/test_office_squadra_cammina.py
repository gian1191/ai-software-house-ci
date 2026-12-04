"""La Squadra deve camminare e consegnare il lavoro come gli altri omini (logica in office.js)."""

import sys
import unittest
from pathlib import Path

HOUSE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOUSE))

from tools import visual_office  # noqa: E402

JS = (HOUSE / "templates" / "office" / "office.js").read_text(encoding="utf-8")


class TestSquadraCammina(unittest.TestCase):
    def test_nodi_squadra_mappati_agli_omini(self):
        for node, avatar in {"Planner": "planner", "Researcher": "researcher",
                             "Skeptic": "skeptic", "Synthesizer": "synthesizer"}.items():
            self.assertIn(f'{node}: "{avatar}"', JS)

    def test_consegna_prima_dell_inizio_turno(self):
        self.assertIn("await handoff(lastSquad, ev.avatar)", JS)
        self.assertIn("lastSquad = a.id", JS)

    def test_pianta_telefono_ha_tutta_la_squadra(self):
        for avatar in ("planner", "researcher", "skeptic", "synthesizer", "ricercatore"):
            self.assertRegex(JS, rf"\n  {avatar}:\s+\{{ home: \[[\d., ]+\], door")

    def test_snapshot_include_squadra(self):
        events = [{"avatar": a, "phase": "start", "ts": 1, "id": i} for i, a in
                  enumerate(("planner", "researcher", "skeptic", "synthesizer"))]
        src = Path(visual_office.__file__).read_text(encoding="utf-8")
        for a in ("planner", "researcher", "skeptic", "synthesizer"):
            self.assertIn(f'"{a}"', src.split("def snapshot")[1].split("def latest_screenshot")[0])
        self.assertEqual(len(events), 4)


if __name__ == "__main__":
    unittest.main()


class TestSquadraAllaScrivania(unittest.TestCase):
    def test_omini_squadra_dentro_la_stanza_non_sopra(self):
        """Sulla pianta larga i piedi dell'omino devono stare nella stanza Squadra (y >= 90), davanti alla scrivania."""
        import re
        for avatar in ("planner", "researcher", "skeptic", "synthesizer", "ricercatore"):
            m = re.search(rf'\n  {avatar}:.*?home: \[([\d.]+), ([\d.]+)\].*?visit: \[([\d.]+), ([\d.]+)\]', JS, re.S)
            self.assertGreaterEqual(float(m.group(2)), 90, avatar)
            self.assertGreaterEqual(float(m.group(4)), 90, avatar)

    def test_scrivanie_squadra_visibili_sulla_pianta_larga(self):
        css = (HOUSE / "templates" / "office" / "office.css").read_text(encoding="utf-8")
        self.assertIn("#room-squadra .desk { top: 45%; height: 25%; }", css)
