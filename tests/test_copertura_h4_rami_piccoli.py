"""Rami rimasti scoperti in strumenti piccoli: load_guard, firme, ricette, sessioni, sanitize."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import start_house
from tools import (load_guard, pulizia_rami_pr_chiusa, ramo_base, revisione_firma, ricetta_nome_mancante, ricette_mypy,
                   rilancio_stato, sanitize, sessione_senza_cartella, sessione_unica, sessione_unica_spezza,
                   sessione_unica_togli)


class RamiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_memoria_libera_illeggibile(self):
        finto = subprocess.CompletedProcess([], 0, stdout="non un numero", stderr="")
        with mock.patch.object(load_guard.subprocess, "run", return_value=finto):
            self.assertIsNone(load_guard.free_memory_percent(piattaforma="darwin"))

    def test_attesa_con_priorita_abbassata(self):
        with mock.patch.object(load_guard, "_try_take", return_value=object()), \
                mock.patch.object(load_guard, "busy_reason", return_value=None), \
                mock.patch.object(load_guard, "lower_priority") as abbassa, \
                mock.patch.dict(load_guard.os.environ, {"LOAD_GUARD_OFF": "0"}):
            load_guard.acquire("pesante", lower=True)
        abbassa.assert_called_once_with("pesante")

    def test_ramo_protetto_non_si_cancella(self):
        with mock.patch.object(ramo_base, "PROTETTI", ("ai/protetto",)):
            self.assertFalse(pulizia_rami_pr_chiusa.decidi_pr_chiusa("ai/protetto", True, 999.0, False, False, False))

    def test_revisione_che_non_e_un_dizionario(self):
        cartella = self.dir / revisione_firma.CARTELLA
        cartella.mkdir(parents=True)
        (cartella / "tema.json").write_text("[1, 2]")
        valido, motivo = revisione_firma.verifica(str(self.dir), "tema", "abc", "impronta", b"chiave")
        self.assertFalse(valido)
        self.assertIn("rotto", motivo)

    def test_ricette_con_massimo_raggiunto(self):
        feedback = ("F821 Undefined name `uno`\n --> a.py:1\nF821 Undefined name `due`\n --> b.py:2\n")
        self.assertEqual(ricetta_nome_mancante.istruzione(feedback, massimo=1).count("- «"), 1)
        mypy = ('a.py:1: error: Name "x" already defined  [no-redef]\n'
                'b.py:2: error: Name "y" already defined  [no-redef]\n')
        self.assertEqual(ricette_mypy.istruzione(mypy, massimo=1).count("- "), 1)

    def test_rilancio_di_sessione_in_corso(self):
        self.assertTrue(rilancio_stato.puo_rilanciare(self.dir))

    def test_sessioni(self):
        self.assertFalse(sessione_senza_cartella.da_rimettere_in_fila("x", ["riga senza due punti"]))
        with self.assertRaises(ValueError):
            sessione_unica.scegli([])
        with self.assertRaises(ValueError):
            sessione_unica_spezza.spezza(self.dir, "../fuori", "causa", "oggi")

    def test_sessione_non_approvata_si_scarta_nel_cestino(self):
        (self.dir / "x").mkdir()
        (self.dir / "x" / "stato.json").write_text('{"stato": "non approvata", "storico": []}')
        with mock.patch.object(sessione_unica_togli.stati_sessione, "leggi",
                               return_value={"stato": "non approvata", "storico": []}):
            spostate = sessione_unica_togli.sposta_nel_cestino(self.dir, [{"session": "x", "motivo": "doppia"}], "oggi")
        self.assertEqual(spostate, ["x"])

    def test_percorso_povero_riceve_le_cartelle_di_homebrew(self):
        righe = Path(start_house.__file__).read_text().splitlines(keepends=True)
        prima = next(i for i, r in enumerate(righe) if r.startswith("for _cartella in"))
        blocco = "".join(righe[prima:prima + 3])
        spazio = {"os": mock.MagicMock(environ={"PATH": "/bin"}, pathsep=":")}
        exec(compile("\n" * prima + blocco, start_house.__file__, "exec"), spazio)
        self.assertIn("/opt/homebrew/bin", spazio["os"].environ["PATH"])

    def test_schede_troppo_poche_non_si_toccano(self):
        (self.dir / "assets").mkdir()
        (self.dir / "assets" / "foto.jpg").write_bytes(b"x")
        (self.dir / "index.html").write_text(
            '<body><div class="c"><h3>A</h3></div><div class="c"><h3>B</h3></div></body>')
        self.assertEqual(sanitize.attach_card_photos(self.dir), 0)


if __name__ == "__main__":
    unittest.main()
