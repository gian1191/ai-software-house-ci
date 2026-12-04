import json
import shutil
import subprocess
import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"


def esegui(espressione):
    script = f"const t = require(process.argv[1]); console.log(JSON.stringify({espressione}))"
    out = subprocess.run(["node", "-e", script, str(OFFICE / "claude_sala.js")], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@unittest.skipUnless(shutil.which("node"), "serve node")
class TestSchedaInItaliano(unittest.TestCase):
    def comprensibile(self, testo):
        return esegui(f"t.comprensibile({json.dumps(testo)})")

    def test_codici_e_messaggi_di_sistema_non_si_capiscono(self):
        for testo in ("bka9ik1df Monitor event: Monitor expired after 30m with no events", "toolu_01WhqFS16X8L741dhSkxnXkV",
                      "<task-id>abc</task-id>", "The note below was written by the coordinator session"):
            self.assertFalse(self.comprensibile(testo), testo)

    def test_l_italiano_normale_si_capisce(self):
        for testo in ("Correggi il pulsante di rilancio", "Sistemare il bug del pulsante", "Aggiungere pulsante rilancio sessioni in errore"):
            self.assertTrue(self.comprensibile(testo), testo)

    def test_testo_vuoto(self):
        self.assertFalse(self.comprensibile(""))
        self.assertFalse(self.comprensibile(None))

    def test_il_titolo_e_il_nome_del_thread_se_si_capisce(self):
        self.assertEqual(esegui("t.titoloScheda({titolo: 'Aggiungere pulsante rilancio', strumento: 'Bash: ls'})"), "Aggiungere pulsante rilancio")

    def test_altrimenti_e_una_frase_italiana_sul_lavoro_in_corso(self):
        self.assertEqual(esegui("t.titoloScheda({titolo: 'Remote Control session (from a project)', strumento: 'Bash: ls'})"),
                         "Sta eseguendo un comando")
        self.assertEqual(esegui("t.titoloScheda({strumento: 'Monitor: ls'})"), "Sta aspettando che la casa finisca")
        self.assertEqual(esegui("t.titoloScheda({})"), "In attesa di una richiesta")

    def test_la_richiesta_si_mostra_solo_se_si_capisce(self):
        self.assertEqual(esegui("t.richiestaChiara('Correggi il pulsante')"), "Correggi il pulsante")
        self.assertEqual(esegui("t.richiestaChiara('The messages below are picked by the coordinator')"), "")

    def test_la_ricerca_trova_anche_per_nome_del_thread(self):
        sessioni = [{"cartella": "A", "titolo": "Aggiungere pulsante rilancio", "stato": "lavora", "secondi": 1},
                    {"cartella": "B", "stato": "ferma", "secondi": 9}]
        nomi = esegui(f"t.filtra({json.dumps(sessioni)}, {{testo: 'rilancio'}}).map((s) => s.cartella)")
        self.assertEqual(nomi, ["A"])


if __name__ == "__main__":
    unittest.main()
