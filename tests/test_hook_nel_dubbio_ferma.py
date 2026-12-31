"""Ordine K05: i guardiani importanti, se si rompono o mancano, fermano invece di lasciar passare tutto.

Cinque guardiani proteggono cose che non si rimettono a posto (main, il land, il verde pubblico, i dati privati, le
segnalazioni di Sonar): usano `comune.esegui(da_evento, nel_dubbio="blocca")` e in `.claude/settings.json` il loro
comando, se il file non c'è, esce con 2 (`[ -f "$f" ] || exit 2`). Gli altri guardiani restano come prima.
"""
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RADICE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RADICE / "tools" / "hooks"))
import comune  # noqa: E402

FERMANO = ("main_protetto", "revisione_land", "land_verde_pubblico", "dati_privati", "sonar_falsi_positivi")
# G52: anche gli altri guardiani che nel dubbio fermano, se il loro file manca, fermano (tests/test_guardiano_rotto_ferma.py)
FERMANO_SE_MANCA = (*FERMANO, "revisione_protetta", "cartella_condivisa", "comandi_distruttivi_hook", "protezioni_accese",
                   "interruttore_casa")
MANCA_FERMA = '[ -f "$f" ] || exit 2'
MANCA_PASSA = '[ -f "$f" ] || exit 0'


def comandi_di(nome):
    """I comandi di settings.json che lanciano tools/hooks/<nome>.py."""
    dati = json.loads((RADICE / ".claude" / "settings.json").read_text(encoding="utf-8"))
    return [h["command"] for gruppi in dati["hooks"].values() for gruppo in gruppi for h in gruppo["hooks"]
            if f"tools/hooks/{nome}.py" in h["command"]]


def tutti_i_nomi():
    dati = json.loads((RADICE / ".claude" / "settings.json").read_text(encoding="utf-8"))
    return {h["command"].split("tools/hooks/", 1)[1].split(".py", 1)[0]
            for gruppi in dati["hooks"].values() for gruppo in gruppi for h in gruppo["hooks"]}


def uscita_di(nel_dubbio):
    """Il codice d'uscita di `comune.esegui` con un guardiano che si rompe."""
    def rotto(_evento):
        raise RuntimeError("rotto")
    with mock.patch.object(sys, "stdin", io.StringIO('{"tool_name": "Bash"}')), \
            mock.patch.object(sys, "stderr", io.StringIO()), mock.patch.object(sys, "stdout", io.StringIO()):
        with self_esce() as esce:
            comune.esegui(rotto, nel_dubbio=nel_dubbio)
    return esce.codice


class self_esce:  # noqa: N801 - piccolo aiuto per leggere il codice di uscita
    codice = None

    def __enter__(self):
        return self

    def __exit__(self, tipo, valore, _traccia):
        if tipo is SystemExit:
            self.codice = valore.code
            return True
        return False


class NelDubbioFerma(unittest.TestCase):
    def test_guardiano_che_ferma_e_si_rompe_esce_con_2(self):
        self.assertEqual(uscita_di("blocca"), 2)

    def test_guardiano_che_passa_e_si_rompe_esce_con_0(self):
        self.assertEqual(uscita_di("passa"), 0)

    def test_i_cinque_usano_blocca(self):
        for nome in FERMANO:
            with self.subTest(nome=nome):
                testo = (RADICE / "tools" / "hooks" / f"{nome}.py").read_text(encoding="utf-8")
                self.assertIn('comune.esegui(da_evento, nel_dubbio="blocca")', testo)

    def test_i_cinque_rotti_fermano_come_processo(self):
        for nome in FERMANO:
            with self.subTest(nome=nome), tempfile.TemporaryDirectory() as cartella:
                uscita = subprocess.run([sys.executable, str(RADICE / "tools" / "hooks" / f"{nome}.py")],
                                        input="{non json", cwd=cartella, capture_output=True, text=True,
                                        timeout=60, check=False, env={"PATH": "/usr/bin:/bin", "HOME": cartella})
                self.assertEqual(uscita.returncode, 2, uscita.stderr)
                self.assertIn(f"Il guardiano {nome} non è riuscito a controllare", uscita.stderr)

    def test_settings_file_mancante_ferma_solo_chi_nel_dubbio_ferma(self):
        for nome in sorted(tutti_i_nomi()):
            atteso = MANCA_FERMA if nome in FERMANO_SE_MANCA else MANCA_PASSA
            for comando in comandi_di(nome):
                with self.subTest(nome=nome):
                    self.assertIn(atteso, comando)

    def test_settings_file_mancante_esce_con_2_davvero(self):
        for nome in FERMANO:
            for comando in comandi_di(nome):
                with self.subTest(nome=nome), tempfile.TemporaryDirectory() as vuota:
                    uscita = subprocess.run(["sh", "-c", comando], input="{}", capture_output=True, text=True,
                                            cwd=vuota, env={"PATH": "/usr/bin:/bin", "CLAUDE_PROJECT_DIR": vuota},
                                            timeout=60, check=False)
                    self.assertEqual(uscita.returncode, 2)


if __name__ == "__main__":
    unittest.main()
