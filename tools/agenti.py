"""Registro degli agenti: un foglio .md per agente nella cartella agenti/.

Aggiungere un agente vuol dire aggiungere un foglio, senza toccare il codice.
Ogni foglio ha in testa, tra due righe `---`:

    name, description, modello, sforzo (basso|medio|alto), ruolo (come in skills/, o vuoto),
    sale_a (un altro agente oppure «Titolare»), casa (facoltativo: cascata di modelli gratuiti).

Comandi:  python -m tools.agenti elenco | abilita | scrivi
"""

import json
import sys
from pathlib import Path

from tools import skills as modulo_skills
from tools.skills import _parse_frontmatter

RADICE = Path(__file__).resolve().parent.parent
CARTELLA = RADICE / "agenti"
CAMPI_OBBLIGATORI = ("name", "description", "modello", "sforzo", "sale_a")
SFORZI = ("basso", "medio", "alto")
UMANO = "Titolare"
CARTELLA_SKILLS = RADICE / "skills"
CARTELLA_CLAUDE = RADICE / ".claude" / "agents"
SFORZO_CLAUDE = {"basso": "low", "medio": "medium", "alto": "high"}


def carica(cartella: Path) -> dict[str, dict]:
    """Gli agenti per nome, letti dai fogli .md della cartella (come tools/skills.py)."""
    agenti: dict[str, dict] = {}
    cartella = Path(cartella)
    if not cartella.is_dir():
        return agenti
    for percorso in sorted(cartella.glob("*.md")):
        testo = percorso.read_text(encoding="utf-8")
        meta, corpo = _parse_frontmatter(testo)
        agente = dict(meta or {})
        agente["corpo"] = corpo.strip()
        agente["file"] = percorso.name
        agenti[agente.get("name") or percorso.stem] = agente
    return agenti


def controlla(agenti: dict[str, dict], skills: list[dict] | None = None) -> list[str]:
    """Frasi semplici per ogni problema del registro; lista vuota se tutto va bene."""
    frasi: list[str] = []
    for nome, agente in agenti.items():
        for campo in CAMPI_OBBLIGATORI:
            if not agente.get(campo):
                frasi.append(f"All'agente «{nome}» manca il campo «{campo}».")
        if agente.get("sforzo") and agente["sforzo"] not in SFORZI:
            frasi.append(f"L'agente «{nome}» ha lo sforzo «{agente['sforzo']}»: deve essere {', '.join(SFORZI)}.")
        sopra = agente.get("sale_a")
        if sopra and sopra != UMANO and sopra not in agenti:
            frasi.append(f"L'agente «{nome}» passa il lavoro a «{sopra}», che non esiste.")
    if skills is not None:
        esistenti = {s["name"] for s in skills}
        for nome, agente in agenti.items():
            for abilita in _come_lista(agente.get("abilita")):
                if abilita not in esistenti:
                    frasi.append(f"L'agente «{nome}» usa l'abilità «{abilita}», che non esiste.")
        for s in skills:
            for nome in _agenti_dell_abilita(s):
                if nome not in agenti:
                    frasi.append(f"L'abilità «{s['name']}» è per l'agente «{nome}», che non esiste.")
    gia_dette: set[frozenset] = set()
    for nome in agenti:
        visti = [nome]
        corrente = agenti[nome].get("sale_a")
        while corrente and corrente != UMANO and corrente in agenti:
            if corrente in visti:
                giro = visti[visti.index(corrente):]
                if frozenset(giro) not in gia_dette:
                    gia_dette.add(frozenset(giro))
                    frasi.append(f"Il passaggio del lavoro gira in tondo: {' → '.join(giro + [corrente])}.")
                break
            visti.append(corrente)
            corrente = agenti[corrente].get("sale_a")
    return frasi


def _come_lista(valore) -> list[str]:
    if not valore:
        return []
    return [valore] if isinstance(valore, str) else list(valore)


def _agenti_dell_abilita(skill: dict) -> list[str]:
    """Campo facoltativo `agenti: [nome]` dell'abilità (letto dal suo file: tools/skills.py non lo conosce)."""
    if "agenti" in skill:
        return _come_lista(skill["agenti"])
    try:
        meta, _ = _parse_frontmatter(Path(skill["path"]).read_text(encoding="utf-8"))
    except (OSError, KeyError):
        return []
    return _come_lista((meta or {}).get("agenti"))


def abilita_di(agente: dict, skills: list[dict]) -> list[str]:
    """Nomi delle abilità che l'agente riceve.

    Se il suo foglio ha `abilita`, quelle nell'ordine scritto, più le abilità che nominano l'agente in `agenti:`.
    Senza `abilita` vale la regola per ruolo di tools/skills.py (senza `roles` vale per tutti).
    """
    if agente.get("abilita"):
        nomi = _come_lista(agente["abilita"])
        nomi += [s["name"] for s in skills if agente.get("name") in _agenti_dell_abilita(s)]
        return list(dict.fromkeys(nomi))
    ruolo = agente.get("ruolo") or ""
    return [s["name"] for s in skills if modulo_skills.for_role(s, ruolo)]


def orfane(agenti: dict[str, dict], skills: list[dict]) -> list[str]:
    """Nomi delle abilità i cui ruoli non corrispondono a nessun agente."""
    ruoli = [a["ruolo"] for a in agenti.values() if a.get("ruolo")]
    return [s["name"] for s in skills
            if s["roles"] and not any(modulo_skills.for_role(s, r) for r in ruoli)]


def foglio_claude(agente: dict, abilita=()) -> str:
    """Testo del foglio che Claude legge in .claude/agents/: copia fatta a macchina, mai ritoccata a mano."""
    sforzo = SFORZO_CLAUDE.get(agente.get("sforzo", ""), agente.get("sforzo", ""))
    riga_abilita = ""
    if abilita:
        percorsi = ", ".join(f"skills/{nome}.md" for nome in abilita)
        riga_abilita = f"Prima di cominciare leggi queste abilità: {percorsi}\n"
    return (f"---\nname: {agente['name']}\ndescription: {json.dumps(agente['description'], ensure_ascii=False)}\n"
            f"model: {agente['modello']}\neffort: {sforzo}\n---\n"
            f"{agente.get('corpo', '').strip()}\n"
            f"{riga_abilita}"
            "Segui l'ordine alla lettera; il criterio di accettazione decide quando hai finito.\n")


def scrivi(agenti: dict[str, dict], cartella: Path, skills: list[dict] | None = None) -> list[Path]:
    """Crea o riscrive un foglio per agente; non tocca gli altri file della cartella."""
    cartella = Path(cartella)
    cartella.mkdir(parents=True, exist_ok=True)
    scritti = []
    for nome, agente in sorted(agenti.items()):
        percorso = cartella / f"{nome}.md"
        completo = {**agente, "name": nome}
        percorso.write_text(foglio_claude(completo, abilita_di(completo, skills or [])), encoding="utf-8")
        scritti.append(percorso)
    return scritti


def tabella(agenti: dict[str, dict]) -> str:
    righe = [("agente", "modello", "sforzo", "ruolo", "sale a")]
    for nome, a in sorted(agenti.items()):
        righe.append((nome, a.get("modello", "?"), a.get("sforzo", "?"), a.get("ruolo") or "-", a.get("sale_a", "?")))
    larghezze = [max(len(r[i]) for r in righe) for i in range(5)]
    return "\n".join("  ".join(c.ljust(w) for c, w in zip(r, larghezze)).rstrip() for r in righe)


def main(argv: list[str] | None = None, cartella: Path | None = None,
         cartella_skills: Path | None = None, cartella_claude: Path | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    comando = argv[0] if argv else "elenco"
    agenti = carica(cartella or CARTELLA)
    lista = list(modulo_skills.load([cartella_skills or CARTELLA_SKILLS]).values())
    if comando == "elenco":
        print(tabella(agenti))
        problemi = controlla(agenti, lista)
        for frase in problemi:
            print(frase)
        return 1 if problemi else 0
    if comando == "abilita":
        for nome, agente in sorted(agenti.items()):
            print(f"{nome}: {', '.join(abilita_di(agente, lista)) or '-'}")
        perse = orfane(agenti, lista)
        for nome in perse:
            print(f"L'abilità «{nome}» nomina ruoli che nessun agente ha: nessuno la riceve.")
        return 1 if perse else 0
    if comando == "scrivi":
        problemi = controlla(agenti, lista)
        if problemi:
            print("Il registro ha dei problemi, non scrivo niente:")
            print("\n".join(problemi))
            return 1
        for percorso in scrivi(agenti, cartella_claude or CARTELLA_CLAUDE, lista):
            print(f"scritto {percorso.name}")
        return 0
    print("Comandi: elenco, abilita, scrivi")
    return 2


if __name__ == "__main__":
    sys.exit(main())
