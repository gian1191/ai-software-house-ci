# prova-di-regola
"""S19c: anche i pezzi che la coda dei lavori pesanti carica vanno con il Python vecchio del Mac (il 3.9).

Il guardiano del carico consiglia `python3 …/tools/load_guard.py run …` e sul Mac `python3` può essere quello di
Apple. Se un file che la coda carica dopo non si legge con il 3.9, il lavoro parte lo stesso ma quel pezzo manca
senza dirlo: la stima dei minuti di attesa (`stima_coda`) e l'avviso dopo ore di attesa (`rimetti_non_pronti`).

Come `test_guardiani_python_vecchio` (G54), la prima prova legge il testo dei file, quindi è rossa su ogni
computer; le altre usano il Python 3.9 vero dove c'è.
"""
import ast
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_guardiani_python_vecchio import (PATH_CORTO, RADICE, _albero, _moduli_importati, cadono_con,
                                                 python_vecchio, righe_nuove)


def _importati_in_cima(radice, file):
    """I moduli di tools/ caricati insieme al file: solo gli import scritti a livello di modulo."""
    in_cima = [n for n in _albero(file).body if isinstance(n, (ast.Import, ast.ImportFrom))]
    return _moduli_importati(radice, ast.Module(body=in_cima, type_ignores=[])) | _figli_di_tools(radice, in_cima)


def _figli_di_tools(radice, nodi):
    """`from tools import uno, due`: i file tools/uno.py e tools/due.py."""
    nomi = [a.name for n in nodi if isinstance(n, ast.ImportFrom) and n.module == "tools" for a in n.names]
    return {f for f in (radice / "tools" / f"{nome}.py" for nome in nomi) if f.is_file()}


def file_della_coda(radice):
    """load_guard.py, tutto quello che importa (anche dentro le funzioni) e quello che si carica insieme a loro."""
    coda = radice / "tools" / "load_guard.py"
    nodi = [n for n in ast.walk(_albero(coda)) if isinstance(n, (ast.Import, ast.ImportFrom))]
    da_vedere = list(_figli_di_tools(radice, nodi) | _moduli_importati(radice, _albero(coda)))
    trovati = {coda}
    while da_vedere:
        file = da_vedere.pop()
        if file not in trovati:
            trovati.add(file)
            da_vedere.extend(_importati_in_cima(radice, file))
    return sorted(trovati)


# Il Python vecchio con un posto della coda già occupato: scrive quello che dice chi aspetta, poi si ferma.
CHI_ASPETTA = """
import json, sys
sys.path.insert(0, sys.argv[1])
from tools import load_guard

class Basta(Exception):
    pass

def dormi(secondi):
    raise Basta

occupato = load_guard._try_take("ricerca")
load_guard.time.sleep = dormi
detti = []
try:
    load_guard.acquire("ricerca", detti.append, lower=False)
except Basta:
    pass
print(json.dumps(detti))
"""


class PezziDellaCoda(unittest.TestCase):
    def test_si_leggono_con_le_regole_del_python_vecchio(self):
        trovati = [f"{f.relative_to(RADICE).as_posix()}:{riga} {forma}"
                   for f in file_della_coda(RADICE) for riga, forma in righe_nuove(f)]
        self.assertEqual(trovati, [])

    def test_si_guardano_anche_gli_import_fatti_dentro_le_funzioni(self):
        nomi = {f.relative_to(RADICE).as_posix() for f in file_della_coda(RADICE)}
        for nome in ("tools/load_guard.py", "tools/stima_coda.py", "tools/rimetti_non_pronti.py", "tools/fila_casa.py"):
            self.assertIn(nome, nomi)


@unittest.skipUnless(python_vecchio(), "su questo computer non c'è un Python 3.9: vale la prova che legge il codice")
class CodaVeraConPythonVecchio(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.posti = Path(tmp.name)
        self.ambiente = {"PATH": PATH_CORTO, "HOME": tmp.name, "LOAD_GUARD_DIR": tmp.name,
                         "LOAD_GUARD_MAX_LOAD": "100000", "LOAD_GUARD_MIN_FREE": "0"}

    def vecchio(self, *argomenti):
        return subprocess.run([python_vecchio(), *argomenti], env=self.ambiente, capture_output=True, text=True,
                              timeout=60, check=False)

    def test_ogni_pezzo_si_carica(self):
        nomi = [f.relative_to(RADICE).as_posix() for f in file_della_coda(RADICE)]
        self.assertEqual(cadono_con(python_vecchio(), RADICE, nomi), [])

    def test_chi_aspetta_sente_tra_quanti_minuti_parte(self):
        (self.posti / "durate.json").write_text(json.dumps({"ricerca": [600, 600]}), encoding="utf-8")
        esito = self.vecchio("-c", CHI_ASPETTA, str(RADICE))
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("parte tra circa 10 min", " ".join(json.loads(esito.stdout)))


if __name__ == "__main__":
    unittest.main()
