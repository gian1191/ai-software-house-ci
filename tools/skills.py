"""Skill della Ai-Software-House: regole brevi in Markdown date solo agli agenti a cui servono.

Una skill è un file .md con frontmatter nel formato di ECC (MIT), più i ruoli:

    ---
    name: sicurezza-web
    description: Sicurezza di pagine web: XSS, input, segreti nel codice.
    roles: [Developer_Agent, QA_Agent]
    ---
    - regole...

Si leggono da ~/Ai-Software-House/skills/ e da skills/ nel progetto (quelle del progetto
vincono a parità di name). Le descrizioni stanno nella collezione Chroma ash-skill, con
chiave l'hash del file, così si reindicizza solo ciò che cambia; per ogni agente si
prendono le `k` più vicine al task tra quelle del suo ruolo. Senza Chroma si confrontano
le parole del task con le descrizioni.
"""

import hashlib
import logging
import re
from pathlib import Path

from tools import memory

log = logging.getLogger("skills")

COLLECTION = "ash-skill"
WORD_RE = re.compile(r"[a-zàèéìòù0-9]{4,}", re.I)


def _parse_frontmatter(text: str) -> tuple[dict | None, str]:
    """Estrae frontmatter e body senza regex (prestazioni lineari).
    Ritorna (meta_dict, body) oppure (None, testo_intero) se non c'è frontmatter valido.
    """
    if not text.startswith("---"):
        return None, text
    # Cerca il newline dopo i primi "---"
    first_nl = text.find("\n", 3)
    if first_nl == -1:
        return None, text
    # Cerca il marcatore di chiusura "\n---"
    closing = text.find("\n---", first_nl + 1)
    if closing == -1:
        return None, text
    # Frontmatter è il testo tra i due "---"
    frontmatter_text = text[first_nl + 1:closing]
    # Body è tutto dopo il marcatore di chiusura (salta il newline dopo "---" se presente)
    body_start = closing + 4  # len("\n---")
    if body_start < len(text) and text[body_start] == "\n":
        body_start += 1
    body = text[body_start:]
    
    meta: dict = {}
    key = None
    for line in frontmatter_text.splitlines():
        if re.match(r"^\s+-\s+", line) and key:  # elenco YAML su più righe
            meta.setdefault(key, []).append(line.split("-", 1)[1].strip().strip("\"'"))
        elif ":" in line:
            key, value = (part.strip() for part in line.split(":", 1))
            if value.startswith("[") and value.endswith("]"):
                meta[key] = [v.strip().strip("\"'") for v in value[1:-1].split(",") if v.strip()]
            elif value:
                meta[key] = value.strip("\"'")
    return meta, body


def parse(path: Path) -> dict | None:
    """Legge una skill; None se manca il frontmatter con name e description."""
    text = path.read_text(encoding="utf-8")
    meta, body = _parse_frontmatter(text)
    if meta is None:
        return None
    if not meta.get("name") or not meta.get("description"):
        return None
    roles = meta.get("roles") or []
    return {"name": meta["name"], "description": meta["description"],
            "roles": [roles] if isinstance(roles, str) else roles, "body": body.strip(),
            "hash": hashlib.sha1(text.encode()).hexdigest()[:16], "path": str(path)}


def load(dirs: list) -> dict:
    """Skill per name; le cartelle dopo vincono su quelle prima (progetto dopo la house)."""
    skills: dict = {}
    for folder in dirs:
        folder = Path(folder).expanduser()
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.md")):
            try:
                skill = parse(path)
            except OSError as err:
                log.warning("skill %s non letta: %s", path, err)
                continue
            if skill:
                skills[skill["name"]] = skill
    return skills


def for_role(skill: dict, role: str) -> bool:
    """Senza roles la skill vale per tutti; i ruoli si possono scrivere anche corti (QA, Developer)."""
    if not skill["roles"]:
        return True
    return any(role.lower().startswith(r.lower()) for r in skill["roles"])


def _keyword_rank(candidates: list[dict], query: str) -> list[dict]:
    words = {w.lower() for w in WORD_RE.findall(query)}
    scored = [(len(words & {w.lower() for w in WORD_RE.findall(s["name"] + " " + s["description"])}), s)
              for s in candidates]
    return [s for score, s in sorted(scored, key=lambda x: -x[0]) if score > 0]


def _chroma_rank(candidates: list[dict], query: str, memory_cfg: dict, max_distance: float) -> list[dict] | None:
    collection = memory._get_collection(memory_cfg["url"], COLLECTION) if memory_cfg.get("url") else None
    if collection is None:
        return None
    try:
        by_hash = {s["hash"]: s for s in candidates}
        known = set(collection.get(ids=list(by_hash)).get("ids", []))
        missing = [s for h, s in by_hash.items() if h not in known]
        if missing:
            collection.add(ids=[s["hash"] for s in missing], documents=[s["description"] for s in missing],
                           metadatas=[{"name": s["name"]} for s in missing])
        found = collection.query(query_texts=[query], n_results=len(by_hash),
                                 where={"name": {"$in": [s["name"] for s in candidates]}}, include=["distances"])
    except Exception as err:  # noqa: BLE001 - le skill sono un aiuto, non un requisito
        log.warning("ricerca delle skill su Chroma non riuscita (%s), uso le parole chiave", err)
        return None
    ids, dists = found.get("ids", [[]])[0], (found.get("distances") or [[]])[0]
    return [by_hash[i] for i, d in zip(ids, dists) if i in by_hash and d <= max_distance]


def select(skills: dict, query: str, role: str, k: int = 2, memory_cfg: dict | None = None,
           max_distance: float = 1.3) -> list[dict]:
    """Le skill del ruolo più pertinenti a `query`, al massimo `k`."""
    candidates = [s for s in skills.values() if for_role(s, role)]
    if not candidates or k <= 0:
        return []
    ranked = None
    if memory_cfg:
        ranked = _chroma_rank(candidates, query, memory_cfg, max_distance)
    if ranked is None:
        ranked = _keyword_rank(candidates, query)
    return ranked[:k]


def render(selected: list[dict], max_chars: int = 2000) -> str:
    """Testo del messaggio "Skill da seguire", tagliato a `max_chars` senza spezzare una skill a metà riga."""
    if not selected:
        return ""
    text = "Skill da seguire:"
    for skill in selected:
        block = f"\n\n## {skill['name']}\n{skill['body']}"
        room = max_chars - len(text)
        if room <= 0:
            break
        if len(block) > room:
            block = block[:room].rsplit("\n", 1)[0]
        text += block
    return text
