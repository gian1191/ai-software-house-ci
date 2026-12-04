"""Dai test falliti ricava dove sono, così il Developer sa quale test vecchio aggiornare."""
import re

TEST_RE = re.compile(r"^(?:FAIL|ERROR): (\w+) \(([\w.]+)\)", re.M)
FRAME_RE = re.compile(r'File "([^"]+)", line (\d+)')
PERCORSO_TEST_RE = re.compile(r"tests/[\w./-]+\.py")


def suggerimento(failures: str) -> str:
    """Elenco dei test falliti con file e riga; stringa vuota se non se ne riconosce nessuno."""
    righe = []
    blocchi = re.split(r"(?m)^(?=(?:FAIL|ERROR): )", failures or "")
    for blocco in blocchi:
        nome = TEST_RE.match(blocco)
        if not nome:
            continue
        frame = []
        for percorso, riga in FRAME_RE.findall(blocco):
            inizio = percorso.find("tests/")
            if inizio >= 0 and PERCORSO_TEST_RE.fullmatch(percorso, inizio):
                frame.append((percorso[inizio:], riga))
        dove = f" ({frame[-1][0]}:{frame[-1][1]})" if frame else ""
        righe.append(f"- {nome.group(1)}{dove}")
    if not righe:
        return ""
    return ("Test da correggere:\n" + "\n".join(righe[:8])
            + "\nSe il test controlla il vecchio comportamento che il task chiede di cambiare, aggiorna "
              "quel test con un blocco SEARCH di 2-4 righe copiate dal file; altrimenti correggi il codice.")
