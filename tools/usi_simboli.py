"""Chi usa ancora un nome tolto da un modulo Python (usato da tools/non_rompere.py).

Due livelli di risposta, e bloccano tutti e due:
  - CERTO: import, `modulo.nome`, `getattr`/`patch.object` col nome scritto, «tools.modulo.nome» in una stringa o in uno
    script;
  - DUBBIO: il modulo è usato in modo indiretto (getattr con nome calcolato, import dinamico, modulo passato in giro,
    `globals()`) o una configurazione nomina modulo e nome. Nel dubbio si blocca.
Una parola comune («pronta») in un file che non ha niente a che fare con il modulo non conta.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import NamedTuple

CERTO, DUBBIO = "certo", "dubbio"
# File non Python in cui un nome può essere chiamato davvero: script, hook senza estensione, configurazioni.
ESTENSIONI_TESTO = {"", ".sh", ".bash", ".zsh", ".command", ".json", ".yml", ".yaml", ".toml", ".plist", ".cfg", ".ini",
                    ".js", ".mjs", ".cjs", ".html", ".md", ".properties", ".example", ".esempio"}
ESCLUSE = ("runs/", "work/", ".venv/", "venv/", "node_modules/", "riferimenti/", "skills-sorgenti/", "docs/")
RICHIAMI = {"getattr", "hasattr", "setattr", "delattr"}
IMPORTA = {"import_module", "__import__"}


class Uso(NamedTuple):
    file: str
    livello: str
    motivo: str


def modulo_di(percorso: str) -> str:
    """`tools/hooks/x.py` -> `tools.hooks.x`; `tools/__init__.py` -> `tools`."""
    parti = percorso[:-3].split("/")
    return ".".join(parti[:-1] if parti[-1] == "__init__" and len(parti) > 1 else parti)


def _albero(testo: str) -> ast.Module | None:
    try:
        return ast.parse(testo)
    except (SyntaxError, ValueError):
        return None


def _istruzioni_di_modulo(corpo: list[ast.stmt]):
    """Istruzioni eseguite al caricamento del modulo, anche dentro if/try/with/for."""
    for nodo in corpo:
        yield nodo
        if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        for campo in ("body", "orelse", "finalbody"):
            yield from _istruzioni_di_modulo(getattr(nodo, campo, []))
        for gestore in getattr(nodo, "handlers", []):
            yield from _istruzioni_di_modulo(gestore.body)


def _nomi_di(nodo: ast.stmt) -> dict[str, str]:
    """Nomi creati da un'istruzione di modulo, con il loro tipo."""
    if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return {nodo.name: "funzione"}
    if isinstance(nodo, ast.ClassDef):
        metodi = {f"{nodo.name}.{m.name}": "metodo" for m in nodo.body
                  if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and not m.name.startswith("__")}
        return {nodo.name: "classe", **metodi}
    if isinstance(nodo, (ast.Import, ast.ImportFrom)):
        return {(a.asname or a.name.split(".")[0]): "import" for a in nodo.names if a.name != "*"}
    if isinstance(nodo, (ast.Assign, ast.AnnAssign)):
        bersagli = nodo.targets if isinstance(nodo, ast.Assign) else [nodo.target]
        return {n.id: "valore" for b in bersagli for n in ast.walk(b) if isinstance(n, ast.Name)}
    return {}


def definiti(testo: str) -> dict[str, str] | None:
    """Nomi di primo livello (e metodi delle classi) di un sorgente; None se non si riesce a leggerlo."""
    albero = _albero(testo)
    if albero is None:
        return None
    nomi: dict[str, str] = {}
    for nodo in _istruzioni_di_modulo(albero.body):
        nomi.update(_nomi_di(nodo))
    return {n: t for n, t in nomi.items() if not n.startswith("__")}


def _punti(nodo: ast.expr) -> str:
    """`a.b.c` come testo; stringa vuota se non è una catena di nomi."""
    parti: list[str] = []
    while isinstance(nodo, ast.Attribute):
        parti.append(nodo.attr)
        nodo = nodo.value
    return ".".join([nodo.id, *reversed(parti)]) if isinstance(nodo, ast.Name) else ""


def _funzione(nodo: ast.AST) -> str:
    """Ultimo pezzo del nome della funzione chiamata (`mock.patch.object` -> `object`)."""
    return _punti(nodo.func).rsplit(".", 1)[-1] if isinstance(nodo, ast.Call) else ""


def _testo_di(nodo: ast.expr) -> str | None:
    return nodo.value if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str) else None


class _Analisi:
    """Cosa fa un file Python con il modulo `modulo` (nome puntato)."""

    def __init__(self, albero: ast.Module, percorso: str, modulo: str):
        self.modulo = modulo
        self.corto = modulo.rsplit(".", 1)[-1]
        self.pacchetto = percorso.rsplit("/", 1)[0].replace("/", ".") if "/" in percorso else ""
        self.nodi = list(ast.walk(albero))
        self.alias: set[str] = set()
        self.importati: set[str] = set()
        self.stella = False
        docstring = {id(n.value) for n in self.nodi if isinstance(n, ast.Expr) and _testo_di(n.value) is not None}
        self.stringhe = [n.value for n in self.nodi
                         if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docstring]
        self._leggi_import()

    def _e_il_modulo(self, nome: str) -> bool:
        return bool(nome) and nome in (self.modulo, self.corto)

    def _leggi_import(self) -> None:
        for nodo in self.nodi:
            if isinstance(nodo, ast.Import):
                self.alias.update(a.asname or a.name for a in nodo.names if self._e_il_modulo(a.name))
            elif isinstance(nodo, ast.ImportFrom):
                self._leggi_from(nodo)
            elif isinstance(nodo, ast.Assign) and self._carica_il_modulo(nodo.value):
                self.alias.update(b.id for b in nodo.targets if isinstance(b, ast.Name))

    def _leggi_from(self, nodo: ast.ImportFrom) -> None:
        base = nodo.module or ""
        if nodo.level:
            base = ".".join(p for p in (self.pacchetto, base) if p)
        if self._e_il_modulo(base):
            self.stella = self.stella or any(a.name == "*" for a in nodo.names)
            self.importati.update(a.name for a in nodo.names)
        self.alias.update(a.asname or a.name for a in nodo.names
                          if self._e_il_modulo(f"{base}.{a.name}" if base else a.name))

    def _carica_il_modulo(self, nodo: ast.expr) -> bool:
        return (isinstance(nodo, ast.Call) and _funzione(nodo) in IMPORTA and bool(nodo.args)
                and self._e_il_modulo(_testo_di(nodo.args[0]) or ""))

    def collegato(self) -> bool:
        """Il file ha davvero a che fare con il modulo (lo importa o lo scrive in una stringa)."""
        if self.alias or self.importati:
            return True
        corto = re.escape(self.corto)
        parola = re.compile(rf"(?<!\w){re.escape(self.modulo)}(?!\w)|^{corto}(\.py)?$|/{corto}\.py")
        return any(parola.search(s) for s in self.stringhe)

    def _e_alias(self, nodo: ast.expr) -> bool:
        return _punti(nodo) in self.alias or self._carica_il_modulo(nodo)

    def scritto(self, nome: str) -> str:
        """Uso scritto per esteso: import, `alias.nome`, getattr o patch.object col nome."""
        if nome in self.importati:
            return f"fa `from {self.modulo} import {nome}`"
        if self.stella and any(isinstance(n, ast.Name) and n.id == nome for n in self.nodi):
            return f"importa tutto (`*`) e usa `{nome}`"
        for nodo in self.nodi:
            if isinstance(nodo, ast.Attribute) and nodo.attr == nome and self._e_alias(nodo.value):
                return f"usa `{self.corto}.{nome}` (riga {nodo.lineno})"
            if isinstance(nodo, ast.Call) and self._chiamata_col_nome(nodo, nome):
                return f"lo richiama per nome (riga {nodo.lineno})"
        return ""

    def _chiamata_col_nome(self, nodo: ast.Call, nome: str) -> bool:
        return (_funzione(nodo) in RICHIAMI | {"object"} and len(nodo.args) > 1
                and _testo_di(nodo.args[1]) == nome and self._e_alias(nodo.args[0]))

    def indiretto(self) -> str:
        """Modi di usare il modulo senza scrivere il nome: da soli bastano per il dubbio."""
        for nodo in self.nodi:
            if isinstance(nodo, ast.Attribute) and nodo.attr == "__dict__" and self._e_alias(nodo.value):
                return f"legge `__dict__` del modulo (riga {nodo.lineno})"
            if not isinstance(nodo, ast.Call) or not nodo.args or not self._e_alias(nodo.args[0]):
                continue
            if _funzione(nodo) in RICHIAMI and len(nodo.args) > 1 and _testo_di(nodo.args[1]) is None:
                return f"fa {_funzione(nodo)} sul modulo con un nome calcolato (riga {nodo.lineno})"
            if _funzione(nodo) in {"vars", "dir"}:
                return f"scorre tutti i nomi del modulo (riga {nodo.lineno})"
        return ""

    def import_cieco(self, nome: str) -> str:
        """Importa un modulo di `tools` col nome calcolato (può essere questo) e poi chiama quel nome, o uno calcolato."""
        pacchetto = self.modulo.rsplit(".", 1)[0]
        if not any(s == pacchetto or s.startswith(f"{pacchetto}.") for s in self.stringhe):
            return ""
        ciechi = [n for n in self.nodi if isinstance(n, ast.Call) and _funzione(n) in IMPORTA and n.args
                  and _testo_di(n.args[0]) is None]
        if ciechi and (self.nomina(nome) or self._richiama_a_caso(ciechi)):
            return f"importa un modulo di `{pacchetto}` con il nome calcolato (riga {ciechi[0].lineno})"
        return ""

    def _richiama_a_caso(self, ciechi: list[ast.Call]) -> bool:
        """`getattr(<modulo importato alla cieca>, <nome calcolato>)`."""
        chiamate = {id(c) for c in ciechi}
        dentro = {b.id for n in self.nodi if isinstance(n, ast.Assign) and id(n.value) in chiamate
                  for b in n.targets if isinstance(b, ast.Name)}
        return any(isinstance(n, ast.Call) and _funzione(n) in RICHIAMI and len(n.args) > 1 and _testo_di(n.args[1]) is None
                   and (id(n.args[0]) in chiamate or _punti(n.args[0]) in dentro) for n in self.nodi)

    def passato_in_giro(self) -> bool:
        """Il modulo è usato come valore (argomento, lista, assegnazione): dopo può chiamarsi in altro modo."""
        basi = {id(n.value) for n in self.nodi if isinstance(n, ast.Attribute)}
        basi |= {id(n.args[0]) for n in self.nodi
                 if isinstance(n, ast.Call) and _funzione(n) in RICHIAMI | {"object"} and n.args}
        return any(isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in self.alias
                   and id(n) not in basi for n in self.nodi)

    def nomina(self, nome: str) -> bool:
        """Il nome compare nel codice come attributo o come stringa intera."""
        return nome in self.stringhe or any(isinstance(n, ast.Attribute) and n.attr == nome for n in self.nodi)


def _qualificato(testo: str, modulo: str, nome: str) -> bool:
    """«tools.modulo.nome», «modulo:nome» o «from tools.modulo import … nome» scritti in un testo."""
    corto = re.escape(modulo.rsplit(".", 1)[-1])
    n = re.escape(nome)
    return re.search(rf"\b{corto}(?:\.|::?){n}\b|\bfrom\s+{re.escape(modulo)}\s+import\s+[^\n;]*\b{n}\b", testo) is not None


def _uso_python(percorso: str, a: _Analisi, nome: str, tipo: str) -> Uso | None:
    if tipo == "metodo":
        return _uso_metodo(percorso, a, nome)
    motivo = a.scritto(nome)
    if not motivo and any(_qualificato(s, a.modulo, nome) for s in a.stringhe):
        motivo = "lo scrive per esteso in una stringa"
    if motivo:
        return Uso(percorso, CERTO, motivo)
    # Per gli import contano solo gli usi scritti: «os» o «re» sarebbero un dubbio a ogni giro.
    if tipo == "import":
        return None
    motivo = a.import_cieco(nome) or (_dubbio(a, nome) if a.collegato() else "")
    return Uso(percorso, DUBBIO, motivo) if motivo else None


def _dubbio(a: _Analisi, nome: str) -> str:
    motivo = a.indiretto()
    if motivo:
        return motivo
    if nome in a.stringhe:
        return f"usa il modulo e ha la stringa «{nome}»"
    return f"passa il modulo in giro e usa `.{nome}`" if a.passato_in_giro() and a.nomina(nome) else ""


def _uso_metodo(percorso: str, a: _Analisi, nome: str) -> Uso | None:
    classe, metodo = nome.split(".", 1)
    if not a.collegato() or not (a.scritto(classe) or classe in a.stringhe):
        return None
    return Uso(percorso, DUBBIO, f"usa `{classe}` e nomina `{metodo}`") if a.nomina(metodo) else None


def _uso_testo(percorso: str, testo: str, modulo: str, nome: str, tipo: str) -> Uso | None:
    if _qualificato(testo, modulo, nome):
        return Uso(percorso, CERTO, "lo scrive per esteso")
    # Le guide in Markdown parlano delle funzioni senza chiamarle; per import e metodi basta la forma estesa.
    # «main» negli script è quasi sempre il ramo git: conta solo scritto per esteso.
    if percorso.endswith(".md") or tipo in ("import", "metodo") or nome == "main":
        return None
    righe = "\n".join(r for r in testo.splitlines() if not r.lstrip().startswith(("#", "//")))
    corto = modulo.rsplit(".", 1)[-1]
    if all(re.search(rf"\b{re.escape(p)}\b", righe) for p in (corto, nome)):
        return Uso(percorso, DUBBIO, f"script o configurazione che nomina sia `{corto}` sia `{nome}`")
    return None


def _interno(percorso: str, albero: ast.Module, nome: str, tipo: str) -> Uso | None:
    """Il modulo stesso usa ancora un nome che non definisce più."""
    nodi = list(ast.walk(albero))
    if tipo == "metodo":
        classe, metodo = nome.split(".", 1)
        chiamato = any(isinstance(n, ast.Attribute) and n.attr == metodo and _punti(n.value) in ("self", "cls", classe)
                       for n in nodi)
        return Uso(percorso, DUBBIO, f"il modulo stesso chiama ancora `.{metodo}`") if chiamato else None
    legati = {n.id for n in nodi if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load)}
    legati |= {n.arg for n in nodi if isinstance(n, ast.arg)}
    if nome not in legati and any(isinstance(n, ast.Name) and n.id == nome for n in nodi):
        return Uso(percorso, CERTO, "il modulo stesso lo usa ancora")
    if any(isinstance(n, ast.Assign) and any(_punti(b) == "__all__" for b in n.targets)
           and any(_testo_di(c) == nome for c in ast.walk(n.value) if isinstance(c, ast.expr)) for n in nodi):
        return Uso(percorso, CERTO, "è ancora elencato in `__all__`")
    dinamico = any(_funzione(n) == "globals" or (isinstance(n, ast.Subscript) and _punti(n.value) == "sys.modules")
                   for n in nodi)
    if dinamico and tipo != "import":
        return Uso(percorso, DUBBIO, "il modulo cerca i suoi nomi mentre gira (`globals()`/`sys.modules`)")
    return None


def leggibile(percorso: str) -> bool:
    if percorso.startswith(ESCLUSE):
        return False
    return percorso.endswith(".py") or Path(percorso).suffix.lower() in ESTENSIONI_TESTO


def _uso_in(altro: str, testo: str, percorso: str, nome: str, tipo: str) -> Uso | None:
    modulo = modulo_di(percorso)
    albero = _albero(testo) if altro.endswith(".py") else None
    if altro == percorso:
        return _interno(altro, albero, nome, tipo) if albero else None
    if albero:
        return _uso_python(altro, _Analisi(albero, altro, modulo), nome, tipo)
    return _uso_testo(altro, testo, modulo, nome, tipo)


def usi(nome: str, tipo: str, percorso: str, file: dict[str, str]) -> list[Uso]:
    """Tutti gli usi rimasti di `nome`, tolto dal modulo in `percorso`. Prima i certi."""
    corto = modulo_di(percorso).rsplit(".", 1)[-1]
    ultimo = nome.rsplit(".", 1)[-1]
    # Scarto veloce: chi non scrive né il modulo né il nome non può usarlo.
    trovati = (_uso_in(altro, testo, percorso, nome, tipo) for altro, testo in file.items()
               if altro == percorso or corto in testo or ultimo in testo or "import_module" in testo or "__import__" in testo)
    return sorted((u for u in trovati if u), key=lambda u: (u.livello != CERTO, u.file))


def richiami_file(percorso: str, file: dict[str, str]) -> list[str]:
    """Chi chiama ancora un programma cancellato (`-m tools.x`, `tools/x.py`, `nome.sh`)."""
    forme = [re.escape(percorso)]
    if percorso.endswith(".py"):
        forme.append(rf"-m(?:</string>\s*<string>|[\"',\s])+{re.escape(modulo_di(percorso))}(?![\w.])")
    else:
        forme.append(rf"(?<![\w-]){re.escape(Path(percorso).name)}")
    parola = re.compile("|".join(forme))
    return sorted(p for p, t in file.items() if p != percorso and not p.startswith("tests/") and not p.endswith(".md")
                  and parola.search(t))
