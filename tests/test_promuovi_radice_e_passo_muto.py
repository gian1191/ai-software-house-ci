"""promuovi: la cartella della casa (RADICE_CASA) e il passo muto (_muto).

Nato dall'avviso della notte del 17/12/2026 (runs/mutazioni-critici.json): due cambi in tools/promuovi.py
passavano senza che nessuna prova diventasse rossa:
- riga di RADICE_CASA: «== "work"» diventato «!= "work"»;
- riga di _muto: «controllo: bool = True» diventato «= False».
"""

from __future__ import annotations

import importlib.util
import inspect
import shutil
import tempfile
import unittest
from pathlib import Path

from tools import promozione_passi, promuovi

_SORGENTE = Path(promuovi.__file__).resolve()


def _carica_copia(tools: Path, nome: str):
    """Copia tools/promuovi.py in `tools` e la carica come modulo a parte (senza toccare sys.modules)."""
    tools.mkdir(parents=True)
    copia = tools / "promuovi.py"
    shutil.copyfile(_SORGENTE, copia)
    spec = importlib.util.spec_from_file_location(nome, copia)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class RadiceCasaTest(unittest.TestCase):
    def test_dalla_casa_la_radice_e_la_casa(self):
        with tempfile.TemporaryDirectory() as tmp:
            casa = Path(tmp).resolve() / "Ai-Software-House"
            modulo = _carica_copia(casa / "tools", "promuovi_copia_casa")
            self.assertEqual(modulo._QUI, casa)
            self.assertEqual(modulo.RADICE_CASA, casa)

    def test_da_un_worktree_in_work_la_radice_e_la_casa(self):
        with tempfile.TemporaryDirectory() as tmp:
            casa = Path(tmp).resolve() / "Ai-Software-House"
            modulo = _carica_copia(casa / "work" / "un-tema" / "tools", "promuovi_copia_worktree")
            self.assertEqual(modulo._QUI, casa / "work" / "un-tema")
            self.assertEqual(modulo.RADICE_CASA, casa)

    def test_una_cartella_che_non_si_chiama_work_non_conta(self):
        with tempfile.TemporaryDirectory() as tmp:
            qui = Path(tmp).resolve() / "Ai-Software-House" / "lavori" / "un-tema"
            modulo = _carica_copia(qui / "tools", "promuovi_copia_altrove")
            self.assertEqual(modulo.RADICE_CASA, qui)


class PassoMutoTest(unittest.TestCase):
    def test_ha_la_stessa_forma_del_passo_che_parla(self):
        """promuovi() accetta passi=_muto o passi=promozione_passi.passo: stessi argomenti, stessi valori predefiniti."""
        muto = list(inspect.signature(promuovi._muto).parameters.values())
        parla = list(inspect.signature(promozione_passi.passo).parameters.values())
        self.assertEqual([(p.kind, p.default) for p in muto], [(p.kind, p.default) for p in parla])
        self.assertEqual(muto[-1].name, "controllo")
        self.assertIs(muto[-1].default, True)

    def test_esegue_o_salta_senza_parlare(self):
        self.assertIsNone(promuovi._muto("passo saltato", None))
        self.assertEqual(promuovi._muto("controllo", lambda: "motivo del blocco"), "motivo del blocco")
        self.assertEqual(promuovi._muto("scrittura", lambda: "abc123", controllo=False), "abc123")


if __name__ == "__main__":
    unittest.main()
