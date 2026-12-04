"""Giro dello spezzatore: ordini bocciati -> ordini piccoli scritti dal revisore forte (Sonnet, con tetti).

Uso dalla fila, tra un ordine e l'altro:
    python -m tools.spezzatore --modello <cartella-ordini> <fila-stato.txt>
Senza --modello dice solo cosa spezzerebbe. Tetti: 2 ordini per giro, 6 al giorno.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

from tools import da_spezzare_elenco, percorso_sicuro, trova_eseguibile, spezzatore_prompt, spezzatore_scrivi, spezzatore_tetto

MASSIMO_PER_GIRO = 2


def trova_claude() -> str:
    """Percorso di `claude`: il servizio launchd ha un PATH corto senza ~/.local/bin, dove sta installato."""
    return trova_eseguibile.trova("claude", os.environ.get("PATH", ""), str(Path.home())) or "claude"


def trova_file(cartella: Path, nome: str) -> Path | None:
    """File dell'ordine con questo nome di stato: «cartella-1-nome» è anche «cartella/1-nome.txt». None se non c'è."""
    diretto = cartella / f"{nome}.txt"
    if diretto.is_file():
        return diretto
    for file in sorted(cartella.rglob("*.txt")):
        if file.relative_to(cartella).with_suffix("").as_posix().replace("/", "-") == nome:
            return file
    return None


def con_file(nomi: list[str], cartella: Path) -> list[str]:
    """Solo gli ordini che hanno ancora il file: gli altri non devono occupare i posti del giro."""
    return [n for n in nomi if trova_file(cartella, n) is not None]


def nome_gruppo(nome: str) -> str:
    """Nome della cartella degli ordini spezzati: solo minuscole, numeri e trattini, al massimo 30 + «-spezzato»."""
    return re.sub(r"[^a-z0-9-]", "-", nome.lower())[:30].strip("-") + "-spezzato"


def chiedi_a_claude(prompt: str, esegui=subprocess.run) -> str:
    """Chiede la risposta a Claude da riga di comando (piano), modello sonnet. Stringa vuota se fallisce."""
    try:
        esito = esegui([trova_claude(), "-p", "--model", "sonnet", prompt], capture_output=True, text=True, timeout=900)
    except (OSError, subprocess.SubprocessError):
        return ""
    return esito.stdout.strip() if esito.returncode == 0 else ""


def giro(da_spezzare: list[str], cartella: Path, motivo_di, usa_modello: bool = False, chiama=chiedi_a_claude,
         ancora: int = MASSIMO_PER_GIRO) -> list[tuple[str, str]]:
    """[(nome, esito)] con esito «spezzato» / «non spezzato» / «saltato» / «da spezzare». Senza usa_modello non chiama niente."""
    righe: list[tuple[str, str]] = []
    for nome in da_spezzare[:min(MASSIMO_PER_GIRO, ancora)]:
        try:
            file = percorso_sicuro.dentro(trova_file(cartella, nome) or cartella / f"{nome}.txt", cartella)
        except ValueError:
            righe.append((nome, "saltato: nome dell'ordine non valido"))
            continue
        if not usa_modello:
            righe.append((nome, "da spezzare (nessun modello chiamato)"))
            continue
        if not file.is_file():
            righe.append((nome, "saltato: file dell'ordine non trovato"))
            continue
        prompt = spezzatore_prompt.costruisci(nome, file.read_text(encoding="utf-8"), motivo_di(nome))
        riuscito, esito = spezzatore_scrivi.scrivi(chiama(prompt), cartella, nome_gruppo(nome))
        if riuscito:
            spezzatore_scrivi.accoda(cartella / "fila.txt", esito)
            righe.append((nome, f"spezzato in {len(esito)} ordini"))
        else:
            righe.append((nome, f"non spezzato ({'; '.join(esito)})"))
    return righe


def _motivo(righe_stato: list[str]):
    def motivo(nome: str) -> str:
        mie = [r for r in righe_stato if r.startswith(f"{nome}:")]
        return "\n".join(mie[-3:]) or "bocciato"
    return motivo


def main(argv: list[str]) -> int:
    usa = "--modello" in argv
    args = [a for a in argv[1:] if a != "--modello"]
    cartella, stato = percorso_sicuro.dentro(args[0]), percorso_sicuro.dentro(args[1])
    righe = stato.read_text(encoding="utf-8").splitlines() if stato.is_file() else []
    gia = {r.split(":", 1)[0] for r in righe if ": spezzato" in r or ": non-spezzabile" in r}
    nomi = con_file([n for n in da_spezzare_elenco.da_spezzare(stato) if n not in gia], cartella)
    esiti = giro(nomi, cartella, _motivo(righe), usa, ancora=spezzatore_tetto.rimaste(cartella / "spezzatore-tetto"))
    for nome, esito in esiti:
        print(f"{nome}: {esito}")
        if esito.startswith("spezzato"):
            spezzatore_tetto.registra(cartella / "spezzatore-tetto")
            with stato.open("a", encoding="utf-8") as f:
                f.write(f"{nome}: spezzato {esito}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
