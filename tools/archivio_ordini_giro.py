"""Il giro che applica il destino agli ordini archiviati: prima la copia di sicurezza, poi lo spostamento."""
from __future__ import annotations

import re
import subprocess
import time
from pathlib import Path

from tools import archivio_ordini_destino, archivio_ordini_spezza, ordini_fermi, percorso_sicuro, spezzatore
from tools.archivio_ordini_sposta import elimina, sposta
from tools.archivio_destino_regole import FATTO, RILAVORA, SCARTA, SPEZZA
from tools.fila_casa import nome_ordine
from tools.percorsi_ordini import cartella_ordini

PER_GIRO = 2
SMISTATI = ("scartati", "spezzati")
STATO = "STATO-ordini-archiviati.md"
ARCHIVIO = "archivio-ordini-fermi-20261204"
RIMESSI = "rimessi"
DESTINI = (FATTO, SCARTA, RILAVORA, SPEZZA)


def _chiave(riga: tuple[str, str, str]) -> list:
    """Ordine naturale: «2-x» prima di «10-x», così il pezzo 1 passa prima degli altri."""
    return [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in re.split(r"(\d+)", riga[0])]


def _scrivi_stato(archivio: Path, mosse: list[str], restano: int) -> None:
    righe = ["# Ordini archiviati: smistamento", "", f"Ultimo giro: {time.strftime('%Y-%m-%d %H:%M:%S')}",
             f"Ancora da smistare: {restano}", ""]
    righe += mosse or ["Nessun ordine spostato in questo giro."]
    (archivio / STATO).write_text("\n".join(righe) + "\n", encoding="utf-8")


def giro(archivio: Path, ordini: Path, copia: Path, file_in_main: set[str], righe_stato: list[str],
         per_giro: int = PER_GIRO, rimettibili: int | None = None) -> dict:
    """Smista gli ordini dell'archivio; quelli già fatti si eliminano. Conteggi per destino, `restano` e `da_mettere_in_fila`.

    `rimettibili` abbassa il limite dei soli ordini da rifare (quanti posti liberi ci sono in fila).
    """
    esito: dict = {destino: 0 for destino in DESTINI}
    esito.update(restano=0, da_mettere_in_fila=[])
    if not archivio.is_dir():
        return esito
    arrivi = {SCARTA: archivio / SMISTATI[0],
              RILAVORA: ordini / RIMESSI, SPEZZA: ordini / archivio_ordini_spezza.DA_SPEZZARE}
    righe = [r for r in archivio_ordini_destino.rapporto(archivio, file_in_main, righe_stato)
             if r[0].split("/", 1)[0] not in SMISTATI and r[0] != STATO]
    limiti = {RILAVORA: per_giro if rimettibili is None else min(per_giro, rimettibili), SPEZZA: per_giro}
    mosse: list[str] = []
    for relativo, destino, perche in sorted(righe, key=_chiave):
        if destino not in (FATTO, *arrivi) or esito[destino] >= limiti.get(destino, len(righe)):
            esito["restano"] += 1
            continue
        file = percorso_sicuro.dentro(archivio / relativo, archivio)
        esito[destino] += 1
        mosse.append(f"- {relativo}: {destino} ({perche})")
        if destino == FATTO:
            elimina(file, relativo, copia)
            continue
        arrivato = sposta(file, relativo, arrivi[destino], copia)
        if destino == RILAVORA:
            esito["da_mettere_in_fila"].append(f"{RIMESSI}/{arrivato}")
    _scrivi_stato(archivio, mosse, esito["restano"])
    return esito


def in_corso(righe_fila: list[str], righe_stato: list[str]) -> set[str]:
    """Nomi degli ordini rimessi ancora da finire: attivi in fila, o partiti e senza «finito»."""
    attivi = {nome_ordine(r.split()[0]) for r in righe_fila if r.startswith(f"{RIMESSI}/")}
    partiti = {r.partition(":")[0] for r in righe_stato if r.startswith(f"{RIMESSI}-")}
    return (attivi | partiti) - set(ordini_fermi.ultimi_finiti(righe_stato))


def _righe(file: Path) -> list[str]:
    return file.read_text(encoding="utf-8", errors="replace").splitlines() if file.is_file() else []


def _metti_in_fila(fila: Path, nomi: list[str]) -> None:
    """Aggiunge in fondo le righe attive, senza «#»: la casa le esegue da sola. La fila non si riscrive."""
    if not nomi:
        return
    with open(fila, "a", encoding="utf-8") as scritto:
        scritto.write("\n# --- ordini ripresi dall'archivio ---\n" + "".join(f"{n}\n" for n in nomi))


def main(cwd: Path | None = None, esegui=subprocess.run, chiama=spezzatore.chiedi_a_claude) -> int:
    """Un giro sull'archivio vero della casa, con i file di main presi da `git ls-files`."""
    radice = cwd or Path.cwd()
    elenco = esegui(["git", "ls-files"], cwd=str(radice), capture_output=True, text=True, check=False)
    if elenco.returncode != 0:
        print("Archivio ordini: git non risponde, non sposto nulla.")
        return 1
    ordini = cartella_ordini(radice / "runs")
    righe = _righe(ordini / "fila-stato.txt")
    liberi = max(0, PER_GIRO - len(in_corso(_righe(ordini / "fila.txt"), righe)))  # nuovi solo se i rimessi finiscono
    archivio, copia = ordini / ARCHIVIO, radice / "runs" / "copia-ordini-archivio"
    esito = giro(archivio, ordini, copia, set(elenco.stdout.splitlines()), righe, rimettibili=liberi)
    _metti_in_fila(ordini / "fila.txt", esito["da_mettere_in_fila"])
    conti = ", ".join(f"{d}: {esito[d]}" for d in DESTINI)
    print(f"Archivio ordini: {conti}; ancora da smistare: {esito['restano']}.")
    for riga in archivio_ordini_spezza.spezza(archivio, ordini, copia, chiama):
        print(riga)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
