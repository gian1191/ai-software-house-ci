"""Contratto dell'Ufficio: rotte, pagine e programmi che non devono sparire (non regressione)."""
# prova-di-regola
import re
import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
SERVER = RADICE / "tools" / "visual_office.py"
PAGINE = RADICE / "templates" / "office"

ROTTE_GET = [
    "/api/unioni", "/api/archivio", "/api/pr-aperte", "/api/git", "/git", "/api/state", "/api/revisioni",
    "/api/fila", "/api/sessions", "/api/log", "/api/claude", "/api/pubblicazione", "/api/campaigns",
    "/api/orders", "/api/files", "/api/file", "/api/session", "/api/event", "/api/prompt",
    "/api/screenshot/latest", "/api/events",
]
ROTTE_POST = ["/api/fila/in-testa", "/api/errore-pagina", "/api/rilancia", "/api/notifiche", "/api/event"]
PAGINE_ESSENZIALI = ["index.html", "git.html", "office.css", "office.js", "git.js", "fila_casa.js",
                     "rilancia_pulsante.js", "rilancia_scheda.js", "claude_sala.js"]
IDS_GIT = ["dot", "stato", "n-aperte", "aperte", "chiuse", "esecuzioni"]


class TestOfficeContratto(unittest.TestCase):
    def setUp(self):
        self.server = SERVER.read_text(encoding="utf-8")

    def test_rotte_get_presenti(self):
        for rotta in ROTTE_GET:
            self.assertIn(f'"{rotta}"', self.server, f"rotta GET sparita: {rotta}")

    def test_rotte_post_presenti(self):
        for rotta in ROTTE_POST:
            self.assertIn(f'"{rotta}"', self.server, f"rotta POST sparita: {rotta}")

    def test_pagine_e_programmi_esistono(self):
        for nome in PAGINE_ESSENZIALI:
            self.assertTrue((PAGINE / nome).is_file(), f"manca templates/office/{nome}")

    def test_ogni_programma_citato_esiste(self):
        for pagina in ("index.html", "git.html"):
            testo = (PAGINE / pagina).read_text(encoding="utf-8")
            citati = set(re.findall(r'/static/([A-Za-z0-9_.-]+)', testo)) - {"tutto.js"}  # tutto.js è il pacco (U02)
            for elenco in re.findall(r'/static/tutto\.js\?p=([^"]+)"', testo):
                citati.update(elenco.split(","))
            for nome in citati:
                self.assertTrue((PAGINE / nome).is_file(), f"{pagina} cita /static/{nome} ma il file non c'è")

    def test_pagina_git_ha_i_suoi_id(self):
        testo = (PAGINE / "git.html").read_text(encoding="utf-8")
        for id_ in IDS_GIT:
            self.assertIn(f'id="{id_}"', testo, f"git.html ha perso id={id_}")

    def test_schede_rilancia_e_claude_nella_sala(self):
        testo = (PAGINE / "index.html").read_text(encoding="utf-8")
        for pezzo in ("rilancia_pulsante.js", "rilancia_scheda.js", 'id="claude-room"', 'id="claude"'):
            self.assertIn(pezzo, testo, f"la Sala ha perso {pezzo}")


if __name__ == "__main__":
    unittest.main()
