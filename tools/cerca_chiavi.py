"""C'è una chiave in questo file? Lo chiedono lo specchio verso Oracle e il controllo che gira sulla macchina (ordine O20).

Le regole sono quelle dello scanner che ferma il giro pubblico (tools/pubblico_scanner.py): qui si usano solo quelle
sulle chiavi, perché i registri della casa sono pieni di nomi e percorsi che non sono segreti. Una chiave non viene mai
stampata né scritta: di ogni caso si tiene il tipo e un'impronta.

Due livelli. «Forte»: la forma è proprio quella di una chiave (GitHub, Sonar, Telegram…), oppure è il valore vero di una
chiave di questo computer. «Debole»: somiglia a una password scritta in chiaro, ma nei registri è quasi sempre un esempio.
Nessuno dei due viaggia; solo il primo ferma tutto lo specchio.

Quello che non si sa leggere fino in fondo (un archivio di un altro tipo, un database) non è «pulito»: lo si dice a parte.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from tools import pubblico_scanner

DEBOLI = ("password-scritta", "password-in-url", "chiave-in-uno-schema")
REGOLE = [(categoria, re.compile(regola)) for categoria, regola in pubblico_scanner.SEGRETI]
# In più rispetto allo scanner: ogni `qualcosa.env`, le copie di scorta di un file di chiavi (`.env-backup`, `a.pem.bak`),
# le chiavi di SSH di ogni tipo e le cartelle dove altri programmi tengono le loro
ESEMPIO = r"(?!\.(?:example|sample|template|esempio)(?:/|$))"
NOMI = re.compile(pubblico_scanner.NOMI_VIETATI + r"|(?i:(^|/)(\.env" + ESEMPIO + r"[^/]*|[^/]+\.env" + ESEMPIO + r"([^a-z0-9/][^/]*)?"
                  r"|[^/]+\.(pem|p12|pfx|key|jks|keystore|ppk|kdbx)([^a-z0-9/][^/]*)?|id_(rsa|dsa|ecdsa|ed25519)[^/]*"
                  r"|\.git-credentials[^/]*|\.oci|\.ssh|\.aws|\.gnupg)(/|$))")
NOME_DI_CHIAVE = re.compile(r"KEY|TOKEN|SECRET|PASS|PWD|WEBHOOK|DATABASE_URL|(?:AUTH$)")
RIGA_DI_CHIAVE = re.compile(r"\s*(?:export\s+)?([A-Za-z0-9_]+)\s*=\s*(.*)")
MINIMO = 8  # un valore più corto somiglia a troppe parole comuni
OPACHI = re.compile(pubblico_scanner.OPACHI)
# Come cominciano foto, video e caratteri: non sono testo, ma non sono nemmeno archivi (il contenuto si guarda lo stesso)
FIGURE = (b"\x89PNG", b"\xff\xd8\xff", b"GIF8", b"RIFF", b"\x1aE\xdf\xa3", b"wOFF", b"wOF2", b"\x00\x01\x00\x00", b"\x00\x00\x01\x00")
APRIBILI = (b"PK\x03\x04", b"\x1f\x8b", b"%PDF-")  # li apre lo scanner, e quello che c'è dentro si guarda da solo
# Gli schemi di n8n: dove una chiave si scrive a mano dentro un nodo
VOCE_SEGRETA = re.compile(r"(?i)(authorization|cookie|password|passwd|pwd|passphrase|secret|token|auth"
                          r"|(api|access|secret|private|auth|master|client|subscription|service|signing|encryption)[ _-]?key)$")
NOME_SEGRETO = re.compile(r"(?i)(authorization|cookie|password|passwd|pwd|passphrase|secret|token|auth|key)$")
PORTATORE = re.compile(r"(?i)\bbearer\s+[a-z0-9._~+/=-]{12,}|\bbasic\s+(?=\S*[\d=])[a-z0-9+/=]{12,}|[?&][a-z0-9_-]*(?:key|token|secret|password|sig)=[^&\s{}\"']{8,}")


class FoglioChiuso(Exception):
    """Un foglio di chiavi c'è ma non si legge: senza, il confronto con le chiavi vere non vale."""


@dataclass(frozen=True)
class Caso:
    categoria: str
    impronta: str

    @property
    def forte(self) -> bool:
        return self.categoria not in DEBOLI


def impronta(valore: str) -> str:
    return hashlib.sha256(valore.encode("utf-8", "replace")).hexdigest()[:16]


def nome_da_chiave(percorso: str) -> bool:
    """Vero se il nome dice che è un file di chiavi (`.env`, `.pem`, `.key`, `.p12`, `ambiente.env`…)."""
    return bool(NOMI.search(percorso))


def _valori_del_foglio(testo: str) -> Iterator[tuple[str, str | None]]:
    """Nome e valore di ogni riga: come li legge la casa (python-dotenv) e come si leggono a occhio, riga per riga."""
    from dotenv import dotenv_values  # qui e non in cima: sulla macchina questo modulo gira anche senza librerie
    yield from dotenv_values(stream=io.StringIO(testo)).items()
    for voce in filter(None, map(RIGA_DI_CHIAVE.match, testo.splitlines())):
        intero = voce.group(2).strip()
        fra_virgolette = re.match(r"([\"'])(.*?)\1", intero)
        yield voce.group(1), intero.strip("\"'")
        yield voce.group(1), fra_virgolette.group(2) if fra_virgolette else re.split(r"\s#", intero, maxsplit=1)[0].rstrip()


def valori_veri(file: Iterable[Path]) -> set[str]:
    """I valori delle chiavi scritte in questi file. Servono solo per il confronto: non si stampano e non si salvano.

    Un foglio che non c'è si salta; uno che c'è e non si legge è `FoglioChiuso`."""
    valori = set()
    for foglio in file:
        try:
            testo = foglio.read_text(encoding="utf-8", errors="replace")
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError as errore:
            raise FoglioChiuso(foglio.name) from errore
        valori |= {valore.strip() for nome, valore in _valori_del_foglio(testo) if valore and NOME_DI_CHIAVE.search(nome.upper())}
    return {valore for valore in valori if len(valore) >= MINIMO}


def _testi(dati: bytes) -> list[str]:
    testi = [dati.decode("utf-8", errors="replace")]
    if dati[:2] in (b"\xff\xfe", b"\xfe\xff"):
        testi.append(dati.decode("utf-16", errors="replace"))
    return testi


def _nel_testo(testo: str, veri: Collection[str]) -> set[Caso]:
    casi = {Caso(categoria, impronta(m.group())) for categoria, regola in REGOLE for m in regola.finditer(testo)}
    return casi | {Caso("chiave-vera", impronta(valore)) for valore in veri if valore in testo}


def _si_legge(nome: str, pezzo: bytes, testi: list[str]) -> bool:
    """Vero se il contenuto è un testo, una figura o un archivio che lo scanner apre. Tutto il resto non si sa cosa nasconde."""
    if OPACHI.search(nome) or nome_da_chiave(nome.replace("!", "/")):
        return False
    if "!flusso" in nome or pezzo.startswith(APRIBILI + FIGURE) or pezzo[4:8] == b"ftyp" or pezzo[257:262] == b"ustar":
        return True
    testo = testi[-1]
    return "\0" not in testo and testo.count("\ufffd") * 10 <= len(testo)


def _voci(nodo) -> Iterator[tuple[str, str, bool]]:
    """Ogni testo di uno schema: il nome della sua voce, il testo, e se il nome è scritto accanto (`name` e `value`)."""
    if isinstance(nodo, list):
        for figlio in nodo:
            yield from _voci(figlio)
    elif isinstance(nodo, dict):
        accanto = next((nodo[voce] for voce in ("name", "key") if isinstance(nodo.get(voce), str)), "")
        for nome, figlio in nodo.items():
            if isinstance(figlio, str):
                yield (accanto, figlio, True) if nome == "value" else (nome, figlio, False)
            else:
                yield from _voci(figlio)


def nello_schema(testo: str) -> set[Caso]:
    """Le chiavi scritte a mano dentro uno schema di n8n. ValueError se lo schema non si legge.

    Un valore fra doppie graffe (`{{ … }}`) lo calcola n8n quando lavora: lì la chiave non c'è."""
    casi = set()
    for nome, valore, accanto in _voci(json.loads(testo)):
        casi |= _nel_testo(valore, ()) | {Caso(DEBOLI[-1], impronta(m.group())) for m in PORTATORE.finditer(valore)}
        fisso = max(re.sub(r"\{\{.*?\}\}", " ", valore, flags=re.S).strip("=").split(), key=len, default="")
        if (NOME_SEGRETO if accanto else VOCE_SEGRETA).search(nome) and len(fisso) >= MINIMO:
            casi.add(Caso(DEBOLI[-1], impronta(fisso)))
    return casi


def _e_uno_schema(percorso: str, testo: str) -> bool:
    return percorso.startswith("n8n/") or (testo.lstrip()[:1] in ("{", "[") and '"nodes"' in testo and '"connections"' in testo)


def nei_dati(percorso: str, dati: bytes, veri: Collection[str] = (), visti: Collection[str] = ()) -> tuple[set[Caso], bool]:
    """I casi trovati (anche dentro gli archivi) e se tutto si è potuto leggere. `visti`: impronte già guardate da Titolare.

    Una chiave vera di questo computer non si può segnare come «vista»."""
    casi: set[Caso] = set()
    leggibile = True
    for nome, pezzo, problema in pubblico_scanner.contenuti(percorso, dati):
        testi = _testi(pezzo)
        leggibile = leggibile and not problema and _si_legge(nome, pezzo, testi)
        for testo in testi:
            casi |= _nel_testo(testo, veri)
        if _e_uno_schema(nome, testi[-1]):
            try:
                casi |= nello_schema(testi[-1])
            except (ValueError, RecursionError):
                leggibile = False
    return {caso for caso in casi if caso.categoria == "chiave-vera" or caso.impronta not in visti}, leggibile
