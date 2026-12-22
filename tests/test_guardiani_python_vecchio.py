# prova-di-regola
"""I guardiani si caricano anche con un Python vecchio (sul Mac quello di sistema è il 3.9).

Un'annotazione scritta `str | None` senza `from __future__ import annotations` fa cadere il file al caricamento
con Python 3.9, e un guardiano che cade lascia passare tutto. `test_hook_come_processo` lo vede solo dove c'è un
Python vecchio: questa prova legge il testo dei file, quindi è rossa su ogni computer.

Controlla i file di tools/hooks/, i moduli di tools/ che quei file importano (un livello solo: gli import di quei
moduli non sono seguiti) e i file che i guardiani caricano a mano (`importlib.import_module`,
`importlib.util.spec_from_file_location`, `__import__`). Se il nome del file caricato a mano non si legge nel
codice, il file sta nell'elenco CARICATI_A_MANO, e una prova diventa rossa quando un guardiano ne carica uno che
nell'elenco non c'è.

Oltre alle annotazioni segna le scritture che il 3.9 non capisce neppure con la riga `from __future__`: `X | Y`
dentro `isinstance`/`issubclass` o in un alias di tipo scritto a livello di modulo, e `match`. Dove c'è un
Python 3.9 una prova in più carica davvero ogni file con quello.
"""
import ast
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parents[1]
PATH_CORTO = "/usr/bin:/bin:/usr/local/bin"

# Guardiani che caricano a mano un file il cui percorso è calcolato, e quale file caricano.
CARICATI_A_MANO = {
    "tools/hooks/copertura_totale.py": {"tools/ambiente_pulito.py"},
    "tools/hooks/performance.py": {"tools/load_guard.py"},
}

CARICATORI = {"import_module": 0, "__import__": 0, "spec_from_file_location": 1}
GENERICI = ("list", "dict", "tuple", "set", "frozenset", "type")
TIPI = {"int", "str", "float", "bool", "bytes", "bytearray", "complex", "object", *GENERICI}
UNIONE_ISINSTANCE = "| in isinstance"
UNIONE_ALIAS = "| in un alias di tipo"
MATCH = "match"
SEMPRE_ROTTE = {UNIONE_ISINSTANCE, UNIONE_ALIAS, MATCH}


def _albero(file):
    return ast.parse(file.read_text(encoding="utf-8"), filename=str(file))


def _moduli_importati(radice, albero):
    nomi = []
    for nodo in ast.walk(albero):
        if isinstance(nodo, ast.Import):
            nomi += [a.name for a in nodo.names]
        elif isinstance(nodo, ast.ImportFrom) and nodo.module:
            nomi += [nodo.module] + [f"{nodo.module}.{a.name}" for a in nodo.names]
    return {f for f in map(lambda nome: _file_del_modulo(radice, nome), nomi) if f is not None}


def _file_del_modulo(radice, nome):
    if not nome.startswith("tools."):
        return None
    file = radice.joinpath(*nome.split(".")).with_suffix(".py")
    return file if file.is_file() else None


def _nome_funzione(nodo):
    if isinstance(nodo, ast.Name):
        return nodo.id
    if isinstance(nodo, ast.Attribute):
        return nodo.attr
    return None


def caricamenti_a_mano(radice, albero):
    """(file trovati, quanti caricamenti a mano hanno un nome che non si legge nel codice)."""
    trovati, non_letti = set(), 0
    for nodo in ast.walk(albero):
        if not isinstance(nodo, ast.Call) or _nome_funzione(nodo.func) not in CARICATORI:
            continue
        posto = CARICATORI[_nome_funzione(nodo.func)]
        valori = nodo.args[posto:posto + 1] or [k.value for k in nodo.keywords if k.arg in ("name", "location")]
        valore = valori[0] if valori else None
        if not (isinstance(valore, ast.Constant) and isinstance(valore.value, str)):
            non_letti += 1
        elif posto == 0:
            trovati |= {f for f in [_file_del_modulo(radice, valore.value)] if f is not None}
        elif (radice / valore.value).is_file():
            trovati.add(radice / valore.value)
    return trovati, non_letti


def guardiani_con_caricamenti_non_letti(radice):
    """{guardiano: quanti caricamenti a mano senza un nome che si legge nel codice}."""
    conti = {}
    for file in (radice / "tools" / "hooks").glob("*.py"):
        _, non_letti = caricamenti_a_mano(radice, _albero(file))
        if non_letti:
            conti[file.relative_to(radice).as_posix()] = non_letti
    return conti


def file_da_controllare(radice, a_mano=None):
    a_mano = CARICATI_A_MANO if a_mano is None else a_mano
    guardiani = set((radice / "tools" / "hooks").glob("*.py"))
    altri = set()
    for file in guardiani:
        albero = _albero(file)
        altri |= _moduli_importati(radice, albero) | caricamenti_a_mano(radice, albero)[0]
        altri |= {radice / nome for nome in a_mano.get(file.relative_to(radice).as_posix(), ())}
    return sorted(guardiani | altri)


def _annotazioni(albero):
    for nodo in ast.walk(albero):
        if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef)):
            a = nodo.args
            for arg in (*a.posonlyargs, *a.args, a.vararg, *a.kwonlyargs, a.kwarg):
                if arg is not None and arg.annotation is not None:
                    yield arg.annotation
            if nodo.returns is not None:
                yield nodo.returns
        elif isinstance(nodo, ast.AnnAssign):
            yield nodo.annotation


def _forma_nuova(nodo):
    if isinstance(nodo, ast.BinOp) and isinstance(nodo.op, ast.BitOr):
        return "|"
    if isinstance(nodo, ast.Subscript) and isinstance(nodo.value, ast.Name) and nodo.value.id in GENERICI:
        return f"{nodo.value.id}[...]"
    return None


def _sembra_un_tipo(nodo):
    """None, un tipo di Python, un nome scritto come una classe (`Path`), `x[...]` o un'altra unione di tipi."""
    if isinstance(nodo, ast.Constant):
        return nodo.value is None
    if isinstance(nodo, ast.Subscript):
        return True
    if isinstance(nodo, ast.BinOp) and isinstance(nodo.op, ast.BitOr):
        return _sembra_un_tipo(nodo.left) and _sembra_un_tipo(nodo.right)
    nome = _nome_funzione(nodo)
    return nome is not None and (nome in TIPI or (nome[0].isupper() and not nome.isupper()))


def _rotte_anche_con_future(albero):
    """Righe che il 3.9 non capisce neppure con `from __future__ import annotations`."""
    for nodo in ast.walk(albero):
        if isinstance(nodo, ast.Call) and _nome_funzione(nodo.func) in ("isinstance", "issubclass"):
            for argomento in nodo.args[1:]:
                yield from ((n.lineno, UNIONE_ISINSTANCE) for n in ast.walk(argomento) if _forma_nuova(n) == "|")
        elif type(nodo).__name__ == "Match":
            yield nodo.lineno, MATCH
    for nodo in albero.body:
        valore = nodo.value if isinstance(nodo, (ast.Assign, ast.AnnAssign)) else None
        if isinstance(valore, ast.BinOp) and isinstance(valore.op, ast.BitOr) and _sembra_un_tipo(valore):
            yield nodo.lineno, UNIONE_ALIAS


def righe_nuove(file):
    """[(riga, forma)] delle scritture che il 3.9 non carica (le annotazioni solo senza la riga `__future__`)."""
    albero = _albero(file)
    trovate = set(_rotte_anche_con_future(albero))
    if not any(isinstance(n, ast.ImportFrom) and n.module == "__future__" and any(a.name == "annotations" for a in n.names)
               for n in albero.body):
        trovate |= {(nodo.lineno, forma) for annotazione in _annotazioni(albero)
                    for nodo in ast.walk(annotazione) if (forma := _forma_nuova(nodo))}
    return sorted(trovate)


def errori(radice, a_mano=None):
    trovati = []
    for file in file_da_controllare(radice, a_mano):
        nome = file.relative_to(radice).as_posix()
        for riga, forma in righe_nuove(file):
            if forma in SEMPRE_ROTTE:
                trovati.append(f"{nome}:{riga} usa {forma}: il 3.9 non lo capisce neppure con la riga __future__")
            else:
                trovati.append(f"{nome}:{riga} usa {forma} senza «from __future__ import annotations»")
    return trovati


# Il caricamento vero con il Python vecchio: un processo solo, che prova ogni file e scrive quali cadono.
CARICA = """
import importlib.util, json, sys
radice = sys.argv[1]
sys.path[:0] = [radice + "/tools/hooks", radice]
cadute = []
for numero, nome in enumerate(sys.argv[2:]):
    try:
        spec = importlib.util.spec_from_file_location("prova_python_vecchio_%d" % numero, radice + "/" + nome)
        spec.loader.exec_module(importlib.util.module_from_spec(spec))
    except BaseException as errore:
        cadute.append([nome, "%s: %s" % (type(errore).__name__, errore)])
print(json.dumps(cadute))
"""


def _versione(interprete):
    try:
        uscita = subprocess.run([interprete, "-c", "import sys; print('%d.%d' % sys.version_info[:2])"],
                                capture_output=True, text=True, timeout=30, check=False,
                                env={"PATH": PATH_CORTO})
    except OSError:
        return None
    righe = uscita.stdout.split()
    return tuple(int(n) for n in righe[-1].split(".")) if uscita.returncode == 0 and righe else None


def python_vecchio():
    """Un Python 3.9 o più vecchio, se sul computer c'è (sul Mac `/usr/bin/python3`); altrimenti None."""
    for candidato in (shutil.which("python3.9", path=PATH_CORTO), "/usr/bin/python3"):
        if candidato and os.access(candidato, os.X_OK) and (_versione(candidato) or (99,)) < (3, 10):
            return candidato
    return None


def cadono_con(interprete, radice, nomi):
    """[(file, errore)] dei file che non si caricano con `interprete`."""
    with tempfile.TemporaryDirectory() as casa:
        uscita = subprocess.run([interprete, "-c", CARICA, str(radice), *nomi], cwd=radice, capture_output=True,
                                text=True, timeout=120, check=False, env={"PATH": PATH_CORTO, "HOME": casa})
    righe = uscita.stdout.strip().splitlines()
    if not righe:
        raise AssertionError(f"il caricamento con {interprete} non ha risposto: {uscita.stderr[-500:]}")
    return [tuple(caduta) for caduta in json.loads(righe[-1])]


def _scrivi(radice, nome, testo):
    file = radice / nome
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(testo, encoding="utf-8")


class GuardianiConPythonVecchio(unittest.TestCase):
    def test_guardiani_e_moduli_importati(self):
        self.assertEqual(errori(RADICE), [])

    def test_si_controllano_guardiani_moduli_importati_e_caricati_a_mano(self):
        nomi = {f.relative_to(RADICE).as_posix() for f in file_da_controllare(RADICE)}
        self.assertIn("tools/hooks/registro_novita.py", nomi)
        self.assertIn("tools/riferimento_git.py", nomi)
        self.assertIn("tools/ambiente_pulito.py", nomi)
        self.assertIn("tools/load_guard.py", nomi)

    def test_ogni_caricamento_a_mano_non_letto_e_nell_elenco(self):
        attesi = {nome: len(file) for nome, file in CARICATI_A_MANO.items()}
        self.assertEqual(guardiani_con_caricamenti_non_letti(RADICE), attesi,
                         "un guardiano carica a mano un file che CARICATI_A_MANO non nomina: aggiungilo all'elenco")
        for file in set().union(*CARICATI_A_MANO.values()):
            self.assertTrue((RADICE / file).is_file(), file)

    def test_nomina_file_e_riga_in_un_progetto_finto(self):
        with tempfile.TemporaryDirectory() as cartella:
            radice = Path(cartella)
            _scrivi(radice, "tools/hooks/guardia.py",
                    "from tools import uno\nimport tools.due\nfrom tools.tre import x\nimport tools.quattro\n"
                    "import importlib\nimport importlib.util\nimportlib.import_module('tools.cinque')\n"
                    "importlib.util.spec_from_file_location('sei', 'tools/sei.py')\nimportlib.import_module(nome)\n"
                    "__import__('tools.nove')\nimportlib.util.spec_from_file_location('dieci', location='tools/dieci.py')\n")
            _scrivi(radice, "tools/uno.py", "def f(a: str) -> str | None:\n    pass\n")
            _scrivi(radice, "tools/due.py", "x: list[str] = []\n")
            _scrivi(radice, "tools/tre.py",
                    "from __future__ import annotations\n\ndef x(*a: int | str, **k: dict[str, int]): pass\n"
                    "Alias = int | None\nTUTTI = PRIMI | ALTRI\nnumero = 1 | 2\n"
                    "def y(v):\n    return isinstance(v, str | None)\n"
                    "def z(v):\n    return issubclass(v, int | str)\n"
                    "Altro: TypeAlias = list[int] | Path\nTre = int | str | None\n")
            _scrivi(radice, "tools/quattro.py",
                    "def y(*a: int | str,\n      **k: int | None):\n    s: set[int] = set()\n"
                    "    f: frozenset[int] = frozenset()\n    t: type[int] = int\n    u: tuple[int, ...] = ()\n")
            _scrivi(radice, "tools/cinque.py", "n: int | None = None\n")
            _scrivi(radice, "tools/sei.py", "m: dict[str, int] = {}\n")
            _scrivi(radice, "tools/sette.py", "from __future__ import annotations\n\nmatch 1:\n    case 1:\n        pass\n")
            _scrivi(radice, "tools/otto.py", "z: int | None = None\n")
            _scrivi(radice, "tools/nove.py", "w: int | None = None\n")
            _scrivi(radice, "tools/dieci.py", "v: tuple[int] = (1,)\n")
            trovati = errori(radice, {"tools/hooks/guardia.py": {"tools/sette.py"}})
            non_letti = guardiani_con_caricamenti_non_letti(radice)
        self.assertEqual([e.split(": il 3.9")[0].split(" senza ")[0] for e in trovati], [
            "tools/cinque.py:1 usa |",
            "tools/dieci.py:1 usa tuple[...]",
            "tools/due.py:1 usa list[...]",
            "tools/nove.py:1 usa |",
            "tools/quattro.py:1 usa |",
            "tools/quattro.py:2 usa |",
            "tools/quattro.py:3 usa set[...]",
            "tools/quattro.py:4 usa frozenset[...]",
            "tools/quattro.py:5 usa type[...]",
            "tools/quattro.py:6 usa tuple[...]",
            "tools/sei.py:1 usa dict[...]",
            "tools/sette.py:3 usa match",
            "tools/tre.py:4 usa | in un alias di tipo",
            "tools/tre.py:8 usa | in isinstance",
            "tools/tre.py:10 usa | in isinstance",
            "tools/tre.py:11 usa | in un alias di tipo",
            "tools/tre.py:12 usa | in un alias di tipo",
            "tools/uno.py:1 usa |",
        ])
        self.assertEqual(non_letti, {"tools/hooks/guardia.py": 1})

    def test_nessun_guardiano_resta_in_attesa_anche_il_registro_novita_e_come_gli_altri(self):
        with tempfile.TemporaryDirectory() as cartella:
            radice = Path(cartella)
            _scrivi(radice, "tools/hooks/registro_novita.py",
                    "def f(a: list[str]) -> str | None:\n    return isinstance(a, int | str)\n")
            trovati = errori(radice, {})
        self.assertEqual([e.split(": il 3.9")[0] for e in trovati], [
            "tools/hooks/registro_novita.py:1 usa list[...] senza «from __future__ import annotations»",
            "tools/hooks/registro_novita.py:1 usa | senza «from __future__ import annotations»",
            "tools/hooks/registro_novita.py:2 usa | in isinstance",
        ])

    def test_il_registro_novita_vero_ha_la_riga_future_in_cima(self):
        testo = (RADICE / "tools/hooks/registro_novita.py").read_text(encoding="utf-8")
        self.assertIn("from __future__ import annotations", testo.split("\nimport os", 1)[0])


@unittest.skipUnless(python_vecchio(), "su questo computer non c'è un Python 3.9: vale la prova che legge il codice")
class GuardianiCaricatiDavveroConPythonVecchio(unittest.TestCase):
    def test_ogni_file_controllato_si_carica(self):
        nomi = [f.relative_to(RADICE).as_posix() for f in file_da_controllare(RADICE)]
        self.assertEqual(cadono_con(python_vecchio(), RADICE, nomi), [])

    def test_vede_un_file_che_cade(self):
        with tempfile.TemporaryDirectory() as cartella:
            radice = Path(cartella)
            _scrivi(radice, "tools/hooks/guardia.py", "def f(a: str | None):\n    pass\n")
            _scrivi(radice, "tools/hooks/buona.py", "def f(a):\n    pass\n")
            cadute = cadono_con(python_vecchio(), radice, ["tools/hooks/buona.py", "tools/hooks/guardia.py"])
        self.assertEqual([nome for nome, _ in cadute], ["tools/hooks/guardia.py"])
        self.assertIn("TypeError", cadute[0][1])


if __name__ == "__main__":
    unittest.main()
