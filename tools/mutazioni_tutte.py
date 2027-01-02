#!/usr/bin/env python3
"""Tutti gli errori finti di un file, uno dopo l'altro, e il voto delle sue prove (misura notturna, non un controllo).

`tools/mutazioni_critici.py` prova ogni notte otto errori a caso: un assaggio. Qui si provano TUTTI i punti di un
file (un `==` che diventa `!=`, un `and` che diventa `or`, un `True` che diventa `False`...), in ordine di riga.
Per ognuno, su una copia del progetto, si lanciano solo le prove che nominano il file: se una diventa rossa
l'errore è «vista», se restano tutte verdi è «sfuggita». Se le prove non finiscono più entro il tempo massimo
l'errore conta come visto «per tempo scaduto» (la regola degli attrezzi di questo tipo), ma solo se le stesse prove
sul file non rovesciato finiscono entro un terzo del tempo massimo: altrimenti è «non misurabile» e resta fuori dal
voto. `not in` e `is not` sono un solo segno (`not in` ↔ `in`, `is` ↔ `is not`); il `in` di un `for` non si
rovescia. Un errore finto che rende il file illeggibile non si conta, ma il rapporto lo elenca con il motivo.
All'avvio si cancellano le copie del progetto rimaste nella cartella temporanea da un lancio interrotto
(prefisso `mutazioni-tutte-`, ferme da più di un'ora). Dopo ogni errore lo stato si salva in
runs/mutazioni-tutte/<nome>.json, così un lancio interrotto riprende da dove era arrivato. Alla fine il rapporto
runs/mutazioni-tutte/<nome>.md dice il totale, i visti da una prova rossa, i visti per tempo scaduto, gli sfuggiti,
la percentuale e l'elenco degli sfuggiti; un file senza punti da rovesciare dà «niente da misurare».
Il voto si confronta con tools/mutazioni_base.json: se scende lo scrive in cima e manda un avviso.
Vale anche per i file .js della pagina, con le prove tests/js/*.test.js. Solo libreria standard; uguale su
Mac e Linux.

Uso:  python -m tools.mutazioni_tutte <file> [--massimo-minuti N] [--da-capo]
      python -m tools.mutazioni_tutte --elenco                 # i file importanti (tools/mutazioni_importanti.txt)
      python -m tools.mutazioni_tutte --aggiorna-base <file>   # l'ultimo voto misurato diventa la base
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tokenize
import zlib
from pathlib import Path
from typing import Callable

from tools import ambiente_pulito, load_guard, notifica_esito, percorsi
from tools import mutazioni_critici as critici

RADICE = Path(__file__).resolve().parent.parent
CARTELLA = percorsi.cartella_ordini().parent / "mutazioni-tutte"  # runs/ come lo trova tools/percorsi.py
PREFISSO = "mutazioni-tutte-"  # le copie del progetto nella cartella temporanea: solo queste si puliscono
UN_ORA = 3600
CONTRARI_PY = {**critici.CONTRARI, "not in": "in", "is": "is not", "is not": "is"}
BASE = RADICE / "tools" / "mutazioni_base.json"
IMPORTANTI = RADICE / "tools" / "mutazioni_importanti.txt"
CONTRARI_JS = {"===": "!==", "!==": "===", "==": "!=", "!=": "==", "<": ">=", ">=": "<", ">": "<=", "<=": ">",
               "&&": "||", "||": "&&", "true": "false", "false": "true"}
# Nel .js i confronti si cercano solo tra spazi (così `=>`, `>>` e `<div>` restano fuori), e `true`/`false` non dopo un punto.
_SEGNI_JS = re.compile(r"(?<=\s)(?:===|!==|==|!=|<=|>=|<|>)(?=\s)|&&|\|\|")
_PAROLE_JS = re.compile(r"(?<![\w$.])(?:true|false)(?![\w$])")
_PRIMA_DI_REGEX = set("(,=:[!&|?{};+-*%<>~^")
ESITI = {"rosse": "vista", "verdi": "sfuggita", "tempo": "tempo scaduto"}
_MODULO_JS = re.compile(r"^\s*(?:import\b(?!\s*\()|export\b)", re.M)


def _fine_testo(testo: str, i: int, chiusura: str, a_capo_chiude: bool) -> int:
    """Dove finisce il testo (stringa o espressione regolare) che inizia in i: l'indice dopo la chiusura."""
    j, classe = i + 1, False
    while j < len(testo):
        c = testo[j]
        if c == "\\":
            j += 2
            continue
        if c == "\n" and a_capo_chiude:
            return j
        if chiusura == "/" and c in "[]":
            classe = c == "["
        elif c == chiusura and not classe:
            return j + 1
        j += 1
    return len(testo)


def _maschera_js(testo: str) -> str:
    """Il testo con stringhe, commenti ed espressioni regolari coperti da «_» (stesse posizioni, stessi a capo)."""
    pezzi, i, prima = list(testo), 0, ""
    while i < len(testo):
        c, dopo = testo[i], testo[i + 1:i + 2]
        if c == "/" and dopo == "/":
            fine = testo.find("\n", i) % (len(testo) + 1)  # -1 (ultima riga) diventa la fine del testo
        elif c == "/" and dopo == "*":
            fine = testo.find("*/", i + 2) % (len(testo) - 1) + 2
        elif c in "'\"`":
            fine = _fine_testo(testo, i, c, c != "`")
        elif c == "/" and (prima in _PRIMA_DI_REGEX or not prima or testo[:i].rstrip().endswith(("return", "typeof"))):
            fine = _fine_testo(testo, i, "/", True)
            while fine < len(testo) and testo[fine].isalpha():
                fine += 1
        else:
            prima = c if not c.isspace() else prima
            i += 1
            continue
        for k in range(i, fine):
            pezzi[k] = pezzi[k] if pezzi[k] == "\n" else "_"
        prima, i = "_", fine
    return "".join(pezzi)


def punti_js(testo: str, modulo: str) -> list[critici.Mutazione]:
    trovati = []
    for numero, riga in enumerate(_maschera_js(testo).split("\n"), 1):
        segni = [*_SEGNI_JS.finditer(riga), *_PAROLE_JS.finditer(riga)]
        trovati += [critici.Mutazione(modulo, numero, m.start(), m[0]) for m in sorted(segni, key=lambda m: m.start())]
    return trovati


def e_js(modulo: str) -> bool:
    return modulo.endswith(".js")


def punti_py(testo: str, modulo: str) -> list[critici.Mutazione]:
    """I punti del .py: `not in` e `is not` sono un solo segno; il `in` di un `for` (anche dentro [...]) non si tocca."""
    try:
        pezzi = [p for p in tokenize.generate_tokens(io.StringIO(testo).readline)
                 if p.type in (tokenize.OP, tokenize.NAME)]
    except (tokenize.TokenError, SyntaxError):
        return []
    trovati, for_aperti, profondita, salta = [], set(), 0, False
    for p, dopo in zip(pezzi, [*pezzi[1:], None]):
        if p.string in "([{" and p.type == tokenize.OP:
            profondita += 1
        elif p.string in ")]}" and p.type == tokenize.OP:
            for_aperti.discard(profondita)
            profondita -= 1
        if salta:
            salta = False
            continue
        if p.string == "for":
            for_aperti.add(profondita)
            continue
        if p.string == "in" and profondita in for_aperti:
            for_aperti.discard(profondita)
            continue
        segno = p.string
        if dopo is not None and dopo.start[0] == p.end[0] and (segno, dopo.string) in (("not", "in"), ("is", "not")):
            segno, salta = p.line[p.start[1]:dopo.end[1]], True
        if " ".join(segno.split()) in CONTRARI_PY and "__name__" not in p.line:
            trovati.append(critici.Mutazione(modulo, p.start[0], p.start[1], segno))
    return trovati


def punti(testo: str, modulo: str) -> list[critici.Mutazione]:
    """TUTTI i punti del file dove si può rovesciare qualcosa, in ordine di riga e di colonna."""
    return punti_js(testo, modulo) if e_js(modulo) else punti_py(testo, modulo)


def contrario(m: critici.Mutazione) -> str:
    return CONTRARI_JS[m.prima] if e_js(m.modulo) else CONTRARI_PY[" ".join(m.prima.split())]


def muta(testo: str, m: critici.Mutazione) -> str:
    righe = testo.split("\n")
    riga = righe[m.riga - 1]
    righe[m.riga - 1] = riga[:m.colonna] + contrario(m) + riga[m.colonna + len(m.prima):]
    return "\n".join(righe)


def prove_di(modulo: str, radice: Path) -> list[str]:
    """Le prove che nominano il file: moduli tests.test_* per il Python, percorsi tests/js/*.test.js per il .js."""
    if not e_js(modulo):
        return critici.prove_del(modulo, radice)
    nome = re.compile(r"[\"'/]" + re.escape(Path(modulo).name) + r"[\"']")
    return sorted(f"tests/js/{p.name}" for p in (radice / "tests" / "js").glob("*.test.js")
                  if nome.search(p.read_text(encoding="utf-8", errors="replace")))


def comando(modulo: str, prove: list[str]) -> list[str]:
    return ["node", "--test", *prove] if e_js(modulo) else [sys.executable, "-m", "unittest", *prove]


def lancia(argv: list[str], copia: Path, limite: float) -> str:
    """«verdi», «rosse» o «tempo» (niente .pyc: una mutazione della stessa lunghezza userebbe il codice vecchio).
    Node, quando c'è, non usa la memoria dei programmi già letti lasciata nella cartella provvisoria (G14).
    Il posto «suite» lo tiene già chi lancia: le prove non rifanno la coda, o aspetterebbero sé stesse (S19c)."""
    try:
        esito = subprocess.run(argv, cwd=copia, capture_output=True, check=False, timeout=limite,
                               env=ambiente_pulito.per_node({**ambiente_pulito.per_prove(), "PYTHONDONTWRITEBYTECODE": "1", "LOAD_GUARD_OFF": "1"}))
    except subprocess.TimeoutExpired:
        return "tempo"
    except OSError:
        return "rosse"
    return "verdi" if esito.returncode == 0 else "rosse"


def perche_non_valido(mutato: str, modulo: str) -> str:
    """"" se il file mutato si legge ancora, altrimenti il motivo: un errore di sintassi non è un errore finto.

    Il .js passa a node dall'ingresso, non come percorso: nessun nome di file finisce tra gli argomenti del comando.
    Un .js con `import`/`export` si controlla come modulo, gli altri come CommonJS."""
    if not e_js(modulo):
        try:
            compile(mutato, modulo, "exec")
        except SyntaxError as errore:
            return f"Python: {errore.msg}"
        return ""
    argv = ["node", "--check", *(["--input-type=module"] if _MODULO_JS.search(mutato) else [])]
    try:
        esito = subprocess.run(argv, input=mutato.encode("utf-8"), capture_output=True, check=False, timeout=60,
                               env=ambiente_pulito.per_node(os.environ))
    except (OSError, subprocess.SubprocessError) as errore:
        return f"node non risponde: {type(errore).__name__}"
    righe = [r for r in esito.stderr.decode("utf-8", "replace").splitlines() if "Error" in r]
    return "" if esito.returncode == 0 else f"node: {righe[0].strip() if righe else 'non si legge'}"


def valido(mutato: str, modulo: str) -> bool:
    return not perche_non_valido(mutato, modulo)


def pulisci_copie(cartella: Path | None = None, adesso: float | None = None, say: Callable[[str], None] = print) -> int:
    """Cancella le copie del progetto lasciate da un lancio interrotto: solo cartelle `mutazioni-tutte-*`, ferme da
    più di un'ora (un lancio vivo le ritocca dopo ogni errore finto). Restituisce quante ne ha tolte."""
    cartella = Path(cartella or tempfile.gettempdir())
    adesso = time.time() if adesso is None else adesso
    tolte = 0
    for voce in cartella.glob(f"{PREFISSO}*"):
        try:
            vecchia = voce.is_dir() and not voce.is_symlink() and adesso - voce.stat().st_mtime > UN_ORA
        except OSError:
            continue
        if vecchia:
            shutil.rmtree(voce, ignore_errors=True)
            tolte += 1
    if tolte:
        say(f"Tolte {tolte} copie del progetto rimaste da lanci interrotti." if tolte > 1
            else "Tolta 1 copia del progetto rimasta da un lancio interrotto.")
    return tolte


def nome_di(modulo: str) -> str:
    return modulo.replace("/", "__")


def scrivi_sicuro(percorso: Path, testo: str) -> None:
    """Prima un file temporaneo nella stessa cartella, poi lo scambio: un'interruzione non lascia mai un file a metà."""
    percorso.parent.mkdir(parents=True, exist_ok=True)
    fd, temporaneo = tempfile.mkstemp(dir=percorso.parent, prefix=f".{percorso.name}.")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(testo)
    os.replace(temporaneo, percorso)


def leggi_stato(percorso: Path, modulo: str, impronta: int, da_capo: bool, say: Callable[[str], None]) -> dict:
    """Lo stato da cui ripartire; da capo se richiesto, se il file è cambiato, se la misura era finita o se è rovinato."""
    nuovo = {"file": modulo, "impronta": impronta, "fatti": [], "finito": False}
    if da_capo or not percorso.exists():
        return nuovo
    try:
        stato = json.loads(percorso.read_text(encoding="utf-8"))
        fatti = stato["fatti"]
        if not isinstance(fatti, list) or stato["file"] != modulo:
            raise ValueError
    except (ValueError, KeyError, TypeError):
        rovinato = percorso.with_suffix(".rovinato.json")
        os.replace(percorso, rovinato)
        say(f"Lo stato di {modulo} era rovinato (messo da parte in {rovinato.name}): riparto da capo.")
        return nuovo
    if stato.get("impronta") != impronta:
        say(f"{modulo} è cambiato dall'ultima volta: riparto da capo.")
        return nuovo
    if stato.get("finito"):
        say(f"La misura di {modulo} era finita: ne comincio una nuova.")
        return nuovo
    if fatti:
        say(f"Riprendo {modulo} dall'errore finto numero {len(fatti) + 1}.")
    return stato


def conti(stato: dict) -> dict:
    """Visti = da una prova rossa + per tempo scaduto; il voto è visti su provati. I non misurabili e i non validi
    restano fuori dal voto."""
    fatti = [f["esito"] for f in stato["fatti"]]
    rosse, sfuggite, tempo = fatti.count("vista"), fatti.count("sfuggita"), fatti.count("tempo scaduto")
    viste = rosse + tempo
    provati = viste + sfuggite
    return {"provati": provati, "viste": viste, "rosse": rosse, "tempo": tempo, "sfuggite": sfuggite,
            "non_misurabili": fatti.count("non misurabile"), "non_validi": fatti.count("non valida"),
            "voto": round(100 * viste / provati) if provati else None}


def quanti(n: int, uno: str, tanti: str) -> str:
    return f"{n} {uno if n == 1 else tanti}"


def leggi_base(percorso: Path = BASE) -> dict:
    try:
        voti = json.loads(percorso.read_text(encoding="utf-8"))["voti"]
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    return voti if isinstance(voti, dict) else {}


def rapporto(stato: dict, base: dict) -> str:
    """Il testo del rapporto: l'eventuale calo, la riga del voto, poi le sfuggite con riga, testo prima e dopo."""
    c, modulo = conti(stato), stato["file"]
    righe = [f"# Errori finti in {modulo}", ""]
    prima = base.get(modulo)
    if isinstance(prima, int) and c["voto"] is not None and c["voto"] < prima:
        righe += [f"⚠️ Voto sceso da {prima}% a {c['voto']}%.", ""]
    if not stato.get("totale", len(stato["fatti"])):
        righe.append(f"{modulo}: niente da misurare (nessun punto da rovesciare).")
    elif stato.get("base_rossa"):
        righe.append(f"{modulo}: le prove sono rosse (o troppo lente) già senza errori finti: non si può misurare.")
    elif stato.get("senza_prove"):
        righe.append(f"{modulo}: nessuna prova nomina questo file: non si può misurare.")
    elif not c["provati"]:
        righe.append(f"{modulo}: niente da misurare (nessun errore finto si è potuto provare).")
    else:
        righe.append(f"{modulo}: {quanti(c['provati'], 'errore finto provato', 'errori finti provati')}, "
                     f"{quanti(c['viste'], 'visto', 'visti')} ({c['voto']}%): {c['rosse']} da una prova rossa, "
                     f"{c['tempo']} per tempo scaduto; {quanti(c['sfuggite'], 'sfuggito', 'sfuggiti')}.")
    if c["non_misurabili"]:
        righe.append(f"Non misurabili, fuori dal voto (tempo scaduto, ma le prove erano lente già senza errori "
                     f"finti): {c['non_misurabili']}.")
    non_validi = [f for f in stato["fatti"] if f["esito"] == "non valida"]
    if non_validi:
        righe.append(f"Non contati, perché il file non si leggeva più: {len(non_validi)}.")
        righe += [f"- riga {f['riga']}: «{f['prima']}» → «{f['dopo']}»: {f.get('motivo') or 'non si legge'}"
                  for f in non_validi]
    sfuggite = [f for f in stato["fatti"] if f["esito"] == "sfuggita"]
    if sfuggite:
        righe += ["", "## Sfuggiti", ""]
        righe += [f"- riga {f['riga']}: «{f['prima']}» → «{f['dopo']}»\n  - prima: `{f['testo_prima'].strip()}`\n"
                  f"  - dopo:  `{f['testo_dopo'].strip()}`" for f in sfuggite]
    return "\n".join(righe) + "\n"


def chiudi(stato: dict, cartella: Path, base_percorso: Path = BASE) -> str:
    """Scrive il rapporto finale e, se il voto è sceso rispetto alla base, manda l'avviso."""
    base = leggi_base(base_percorso)
    testo = rapporto(stato, base)
    scrivi_sicuro(cartella / f"{nome_di(stato['file'])}.md", testo)
    if testo.splitlines()[2].startswith("⚠️ Voto sceso"):
        notifica_esito.manda("Prove più deboli", f"{stato['file']}: {testo.splitlines()[2][2:].strip()}")
    return testo


def misura(modulo: str, radice: Path = RADICE, cartella: Path = CARTELLA, massimo_minuti: float | None = None,
           da_capo: bool = False, say: Callable[[str], None] = print, base: Path = BASE,
           orologio: Callable[[], float] = time.monotonic, temporanea: Path | None = None) -> dict:
    """Prova gli errori finti del file a partire dal primo non ancora fatto; lo stato si salva dopo ognuno."""
    testo = (radice / modulo).read_text(encoding="utf-8")
    tutti = punti(testo, modulo)
    stato_percorso = cartella / f"{nome_di(modulo)}.json"
    stato = leggi_stato(stato_percorso, modulo, zlib.crc32(testo.encode("utf-8")), da_capo, say)
    stato["totale"] = len(tutti)
    inizio = orologio()
    with load_guard.slot("suite", say=say, label=f"errori finti in {modulo}"):
        pulisci_copie(temporanea, say=say)
        if tutti:
            _prova_tutti(modulo, radice, testo, tutti, stato, stato_percorso, massimo_minuti, say, orologio, inizio,
                         temporanea)
        stato["finito"] = stato["finito"] or not tutti
    scrivi_sicuro(stato_percorso, json.dumps(stato, ensure_ascii=False, indent=1) + "\n")
    if stato["finito"]:
        say(chiudi(stato, cartella, base).rstrip())
    return stato


def _prova_tutti(modulo: str, radice: Path, testo: str, tutti: list, stato: dict, stato_percorso: Path,
                 massimo_minuti: float | None, say: Callable[[str], None], orologio: Callable[[], float],
                 inizio: float, temporanea: Path | None) -> None:
    with tempfile.TemporaryDirectory(prefix=PREFISSO, dir=temporanea) as d:
        copia = Path(d) / "copia"
        critici.copia_repo(radice, copia)
        prove = prove_di(modulo, copia)
        stato["senza_prove"] = not prove
        partenza = time.monotonic()
        stato["base_rossa"] = bool(prove) and lancia(comando(modulo, prove), copia, critici.LIMITE_BASE) != "verdi"
        durata = time.monotonic() - partenza
        # il tempo scaduto conta come «visto» solo se le prove, senza errori finti, stanno in un terzo del massimo
        stato["base_lenta"] = durata > critici.LIMITE_BASE / 3
        if not prove or stato["base_rossa"]:
            stato["finito"] = True
        limite = 10 + 3 * durata  # un errore finto può far girare il codice all'infinito
        percorso = copia / modulo
        for m in tutti[len(stato["fatti"]):] if not stato["finito"] else []:
            if massimo_minuti is not None and orologio() - inizio >= 60 * massimo_minuti:
                say(f"Tempo finito: {len(stato['fatti'])} su {len(tutti)}; il prossimo lancio riprende da qui.")
                break
            mutato = muta(testo, m)
            motivo = perche_non_valido(mutato, modulo)
            percorso.write_text(mutato, encoding="utf-8")
            try:
                esito = "non valida" if motivo else ESITI[lancia(comando(modulo, prove), copia, limite)]
            finally:
                percorso.write_text(testo, encoding="utf-8")
            if esito == "tempo scaduto" and stato["base_lenta"]:
                esito = "non misurabile"
            stato["fatti"].append({"riga": m.riga, "colonna": m.colonna, "prima": m.prima, "dopo": contrario(m),
                                   "esito": esito, "testo_prima": testo.split("\n")[m.riga - 1],
                                   "testo_dopo": mutato.split("\n")[m.riga - 1], **({"motivo": motivo} if motivo else {})})
            stato["finito"] = len(stato["fatti"]) == len(tutti)
            scrivi_sicuro(stato_percorso, json.dumps(stato, ensure_ascii=False, indent=1) + "\n")
            os.utime(d)  # la copia è viva: la pulizia di un altro avvio non la tocca
        else:
            stato["finito"] = True


def aggiorna_base(modulo: str, cartella: Path = CARTELLA, base: Path = BASE) -> int | None:
    """L'ultimo voto finito del file diventa la base (None se non c'è una misura finita)."""
    try:
        stato = json.loads((cartella / f"{nome_di(modulo)}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    voto = conti(stato)["voto"] if stato.get("finito") else None
    if voto is not None:
        try:
            dati = json.loads(base.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            dati = {}
        dati.setdefault("voti", {})[modulo] = voto
        scrivi_sicuro(base, json.dumps(dati, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    return voto


def elenco(percorso: Path = IMPORTANTI) -> list[tuple[str, str]]:
    """I file importanti: (percorso, sigla dell'ordine che ha trovato «molto» o «abbastanza»)."""
    voci = []
    for riga in percorso.read_text(encoding="utf-8").splitlines():
        parti = riga.split()
        if parti and not riga.startswith("#"):
            voci.append((parti[0], " ".join(parti[1:])))
    return voci


def main(argv: list[str]) -> int:
    lettore = argparse.ArgumentParser(prog="python -m tools.mutazioni_tutte", description=__doc__.split("\n")[0])
    lettore.add_argument("file", nargs="?")
    lettore.add_argument("--massimo-minuti", type=float)
    lettore.add_argument("--da-capo", action="store_true")
    lettore.add_argument("--elenco", action="store_true")
    lettore.add_argument("--aggiorna-base", action="store_true")
    scelte = lettore.parse_args(argv)
    if scelte.elenco:
        for modulo, sigla in elenco():
            print(f"{modulo}  {sigla}")
        return 0
    if not scelte.file or not scelte.file.endswith((".py", ".js")) or not (RADICE / scelte.file).is_file():
        print("Serve un file .py o .js del progetto, per esempio: python -m tools.mutazioni_tutte tools/gate.py")
        return 2
    if scelte.aggiorna_base:
        voto = aggiorna_base(scelte.file)
        print(f"Base di {scelte.file}: {voto}%" if voto is not None else f"Nessuna misura finita di {scelte.file}.")
        return 0 if voto is not None else 1
    misura(scelte.file, massimo_minuti=scelte.massimo_minuti, da_capo=scelte.da_capo)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
