"""Inventario della casa: elenco di skill, strumenti e pacchetti per i modelli."""
import ast
from pathlib import Path


def _legge_frontmatter(path: Path) -> tuple[str, str]:
    """Estrae name e description dal frontmatter YAML tra due '---'.
    Ritorna (name, description). Se manca il frontmatter o i campi, usa il nome file.
    """
    try:
        testo = path.read_text(encoding="utf-8")
    except OSError:
        return path.stem, ""

    if not testo.startswith("---"):
        return path.stem, ""

    # Trova il secondo '---'
    primo_nl = testo.find("\n", 3)
    if primo_nl == -1:
        return path.stem, ""

    chiusura = testo.find("\n---", primo_nl + 1)
    if chiusura == -1:
        return path.stem, ""

    frontmatter = testo[primo_nl + 1:chiusura]
    name = ""
    description = ""
    for riga in frontmatter.splitlines():
        riga = riga.strip()
        if riga.startswith("name:"):
            name = riga.split(":", 1)[1].strip().strip("\"'")
        elif riga.startswith("description:"):
            description = riga.split(":", 1)[1].strip().strip("\"'")

    if not name:
        name = path.stem
    return name, description


def _docstring_modulo(path: Path) -> str:
    """Legge la prima riga della docstring del modulo Python, o stringa vuota."""
    try:
        testo = path.read_text(encoding="utf-8")
    except OSError:
        return ""
    try:
        albero = ast.parse(testo)
        doc = ast.get_docstring(albero)
        if doc:
            return doc.splitlines()[0].strip()
    except SyntaxError:
        pass
    return ""


def _taglia_riga(riga: str, max_len: int = 160) -> str:
    """Taglia una riga a max_len caratteri."""
    if len(riga) <= max_len:
        return riga
    return riga[:max_len - 3] + "..."


def inventario(casa: str | Path | None = None, limite: int = 14000) -> str:
    """Descrive in italiano cosa c'è nella casa per darlo a un modello come elenco di fatti.

    Args:
        casa: cartella radice (Path o str). Default: parent della cartella di questo file.
        limite: massimo caratteri totali del testo restituito.

    Returns:
        Testo con tre blocchi: Skill, Strumenti, Pacchetti.
    """
    if casa is None:
        casa = Path(__file__).resolve().parent.parent
    else:
        casa = Path(casa)

    righe: list[str] = []

    # 1) Skill: una riga per ogni file skills/*.md
    skills_dir = casa / "skills"
    if skills_dir.is_dir():
        righe.append("Skill:")
        for skill_path in sorted(skills_dir.glob("*.md")):
            name, desc = _legge_frontmatter(skill_path)
            if desc:
                riga = f"  {name}: {desc}"
            else:
                riga = f"  {name}"
            righe.append(_taglia_riga(riga))

    # 2) Strumenti: una riga per ogni file tools/*.py (escluso __init__.py)
    tools_dir = casa / "tools"
    if tools_dir.is_dir():
        righe.append("Strumenti:")
        for tool_path in sorted(tools_dir.glob("*.py")):
            if tool_path.name == "__init__.py":
                continue
            nome_modulo = tool_path.stem
            doc = _docstring_modulo(tool_path)
            if doc:
                riga = f"  {nome_modulo}: {doc}"
            else:
                riga = f"  {nome_modulo}"
            righe.append(_taglia_riga(riga))

    # 3) Pacchetti: cartelle in casa che contengono __init__.py
    righe.append("Pacchetti:")
    for item in sorted(casa.iterdir()):
        if item.is_dir() and (item / "__init__.py").is_file():
            # Esclude skills e tools che sono già elencati sopra
            if item.name not in ("skills", "tools"):
                righe.append(f"  {item.name}")

    testo = "\n".join(righe)

    # Taglio totale a 'limite' caratteri
    if len(testo) > limite:
        # Spazio per " [...]"
        taglio = limite - 6
        if taglio > 0:
            testo = testo[:taglio] + " [...]"
        else:
            testo = testo[:limite]

    return testo
