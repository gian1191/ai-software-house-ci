"""Archivia le sessioni non approvate rimaste appese. Di base mostra soltanto; con --esegui agisce.

Casi: (D) c'è un successore (stesso ordine approvato, già pubblicato o spezzato, oppure PR unita): archivia e toglie;
(H) ferma da più di 3 giorni senza successore: archivia, toglie e rimette l'ordine in fila spezzato (2 a giro, solo
con meno di 5 PR aperte); se era già un rifacimento va in runs/pulizia-scartati.md;
(I) interrotta da meno di 3 giorni: resta, con la riga «da rilanciare».

Archiviare = patch in runs/pulizia-archivio-patch/ e ramo origin/archivio/<sessione>, controllati entrambi PRIMA di
togliere qualcosa. La cartella va nel cestino delle sessioni (mai cancellata). Il ramo di archivio scade dopo 30 giorni.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

from tools import (percorso_sicuro, pulizia_automatica, pulizia_fila, pulizia_sessioni_inutili, rimetti_non_pronti,
                   sessione_unica_togli, sessioni_superate, sessioni_unite, spezzatore, spezzatore_tetto, stati_sessione)
from tools.fila_casa import nome_ordine
from tools.percorsi_ordini import cartella_ordini
from tools.ramo_base import ramo_base, riferimento
from tools.sessione_unica import stato_di

GIORNI_FERMA = 3
ORE_RIFACIMENTO = 24
GIORNI_ARCHIVIO = 30
TETTO_RAMI = 40
PER_GIRO = 2
PR_MASSIME = 5
ARCHIVIO = "archivio/"
REGISTRO = "pulizia-archiviate.md"
SCARTATI = "pulizia-scartati.md"
CAMPI = ("sessione", "ordine", "motivo", "tipo", "commit", "archiviata", "scadenza", "stato")
NOME_SESSIONE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,100}")
RIGA_LOG = re.compile(r"Sessione: ([A-Za-z0-9_-]+)")
RIGA_STATO = re.compile(r"^([^:]+): finito .*\(sessione '([^']+)'\)")
# tipi di voce nel registro: per far posto si tolgono solo le scartate (quelle già pubblicate scadono da sole)
SUPERATA, SCARTATA, IN_FILA, RIMESSA = "superata", "scartata", "in fila", "rimessa"
IN_ARCHIVIO = "in archivio"


def _git(esegui, cwd: Path, *args: str, **extra):
    return esegui(["git", *args], cwd=str(cwd), capture_output=True, text=True, **extra)


def _testo(percorso: Path) -> str:
    try:
        return percorso.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


# --- chi ha lavorato a quale ordine ---

def ordini_per_sessione(cartella: Path) -> dict[str, str]:
    """{sessione: ordine} dai registri «fila-<ordine>.log» e dalle righe «finito» di fila-stato.txt."""
    trovati: dict[str, str] = {}
    for log in sorted(cartella.glob("fila-*.log")):
        for sessione in RIGA_LOG.findall(_testo(log)):
            trovati[sessione] = log.name[len("fila-"):-len(".log")]
    for riga in _testo(cartella / "fila-stato.txt").splitlines():
        esito = RIGA_STATO.match(riga)
        if esito:
            trovati[esito.group(2)] = esito.group(1).strip()
    return trovati


def _in_fila(cartella: Path, ordine: str) -> bool:
    """Vero se l'ordine è ancora in fila: attivo, oppure in pausa o in attesa."""
    for riga in _testo(cartella / "fila.txt").splitlines():
        testo = riga.strip()
        if testo.startswith("#"):
            if "(IN PAUSA" not in testo and "(IN ATTESA" not in testo:
                continue
            testo = testo.lstrip("# ").split(" (")[0]
        if testo and nome_ordine(testo) == ordine:
            return True
    return False


def _spezzato(cartella: Path, ordine: str, righe_stato: list[str]) -> bool:
    if any(r.startswith(f"{ordine}: spezzato") for r in righe_stato):
        return True
    gruppo = cartella / spezzatore.nome_gruppo(ordine)
    # con nomi più lunghi di 30 lettere la cartella è troncata e potrebbe essere di un altro ordine
    return len(ordine) <= 30 and gruppo.is_dir() and any(gruppo.glob("*.txt"))


def ordine_pubblicato(cartella: Path, ordine: str, leggi) -> bool:
    """Vero solo se i file e le modifiche dell'ordine si vedono nel ramo letto da `leggi`. Nel dubbio no."""
    if not ordine:
        return False
    file = spezzatore.trova_file(cartella, ordine)
    if file is None:
        file = next(iter(sorted(cartella.glob(f"archivio-ordini-inutili-*/{ordine}.txt"))), None)
    return file is not None and pulizia_fila.gia_in_main(_testo(file), leggi)[0]


# --- cosa fare di una sessione ---

def _approvata_altrove(info: dict, contesto: dict) -> str:
    nome = info["session"]
    ordine = contesto["ordini"].get(nome, "")
    chiave = sessioni_unite.chiave_lavoro(info)
    for altra in contesto["sommari"]:
        if altra["session"] == nome or stato_di(altra) != "approvata":
            continue
        stesso = ordine and contesto["ordini"].get(altra["session"]) == ordine
        if stesso or (chiave and sessioni_unite.chiave_lavoro(altra) == chiave):
            return altra["session"]
    return ""


def successore(info: dict, contesto: dict) -> str:
    """Perché il lavoro di questa sessione è già andato avanti altrove ('' se non è così)."""
    if sessioni_superate.PREFISSO + info["session"] in contesto["unite"]:
        return "la sua PR è già unita"
    approvata = _approvata_altrove(info, contesto)
    if approvata:
        return f"lo stesso ordine è approvato nella sessione {approvata}"
    ordine = contesto["ordini"].get(info["session"], "")
    if not ordine:
        return ""
    ultime = [r for r in contesto["righe_stato"] if r.startswith(f"{ordine}:")]
    if ultime and "✅" in ultime[-1]:
        return "l'ordine risulta approvato nella fila"
    if _spezzato(contesto["cartella"], ordine, contesto["righe_stato"]):
        return "l'ordine è stato spezzato in ordini più piccoli"
    if ordine_pubblicato(contesto["cartella"], ordine, contesto["leggi"]):
        return f"il lavoro dell'ordine è già in {ramo_base()}"
    return ""


def _interrotta(info: dict) -> bool:
    stato = str(info.get("status") or "").lower()
    return stato.startswith("interrotta") or info.get("outcome") in ("dead", "rilancio_fallito")


def _piu_nuova(info: dict, contesto: dict) -> str:
    ordine = contesto["ordini"].get(info["session"])
    if not ordine:
        return ""
    nuove = [s for s in contesto["sommari"] if contesto["ordini"].get(s["session"]) == ordine
             and (s.get("last") or 0) > (info.get("last") or 0)]
    return nuove[-1]["session"] if nuove else ""


def classifica(info: dict, contesto: dict, adesso: float) -> dict | None:
    """{"session", "ordine", "azione", "tipo", "motivo"}; azione: archivia, rimetti o rilancia. None = non toccare."""
    ordine = contesto["ordini"].get(info["session"], "")
    ore = (adesso - (info.get("last") or adesso)) / 3600
    voce = {"session": info["session"], "ordine": ordine, "azione": "archivia"}
    perche = successore(info, contesto)
    if perche:
        soglia = ORE_RIFACIMENTO if ordine.startswith("rilavora-") else GIORNI_FERMA * 24
        return dict(voce, tipo=SUPERATA, motivo=perche) if ore > soglia else None
    if ore <= GIORNI_FERMA * 24:
        if _interrotta(info):
            return dict(voce, azione="rilancia", tipo="", motivo="interrotta da meno di 3 giorni, da rilanciare")
        return None
    ferma = f"ferma da più di {GIORNI_FERMA} giorni senza successore né PR"
    nuova = _piu_nuova(info, contesto)
    if nuova:
        return dict(voce, tipo=SUPERATA, motivo=f"c'è la sessione più nuova {nuova} dello stesso ordine")
    if stato_di(info) == "scartata":
        return dict(voce, tipo=SCARTATA, motivo=f"chiusa e {ferma}")
    return _classifica_ferma(voce, ferma, contesto)


def _motivo_scarto(ordine: str, contesto: dict) -> str:
    if not ordine or spezzatore.trova_file(contesto["cartella"], ordine) is None:
        if ordine and any(contesto["cartella"].glob(f"archivio-ordini-*/{ordine}.txt")):
            return "l'ordine era già stato tolto dalla fila e archiviato"
        return "non trovo il file dell'ordine"
    if "-spezzato" in ordine or ordine in contesto["gia_rimessi"]:
        return "seconda bocciatura: l'ordine era già stato rifatto"
    if any(r.startswith(f"{ordine}: non-spezzabile") for r in contesto["righe_stato"]):
        return "l'ordine non si può spezzare"
    return ""


def _classifica_ferma(voce: dict, ferma: str, contesto: dict) -> dict:
    ordine = voce["ordine"]
    if ordine and _in_fila(contesto["cartella"], ordine):
        return dict(voce, tipo=IN_FILA, motivo=f"{ferma}; l'ordine è ancora in fila")
    scarto = _motivo_scarto(ordine, contesto)
    if scarto:
        return dict(voce, tipo=SCARTATA, motivo=f"{ferma}; {scarto}", scarto=scarto)
    return dict(voce, azione="rimetti", tipo=RIMESSA, motivo=ferma)


def intoccabile(info: dict, contesto: dict, vivo) -> bool:
    nome = info["session"]
    if not NOME_SESSIONE.fullmatch(nome) or stato_di(info) in ("approvata", "in corso"):
        return True
    if sessioni_superate.da_tenere(contesto["runs"], nome) \
            and stati_sessione.leggi(contesto["runs"] / nome)["stato"] != "spezzata":
        return True
    return bool(info.get("pid") and vivo(info["pid"])) or sessioni_superate.PREFISSO + nome in contesto["aperte"]


def cartella_pulita(cwd: Path, nome: str, esegui) -> bool:
    """Vero se la cartella di lavoro non c'è, oppure è sul ramo della sessione e senza modifiche."""
    lavoro = cwd / "runs" / nome / "worktree"
    if not lavoro.is_dir():
        return True
    testa = _git(esegui, lavoro, "rev-parse", "--abbrev-ref", "HEAD")
    if testa.returncode != 0 or testa.stdout.strip() != sessioni_superate.PREFISSO + nome:
        return False
    stato = _git(esegui, lavoro, "status", "--porcelain")
    return stato.returncode == 0 and not stato.stdout.strip()


# --- registro ---

def leggi_registro(runs: Path) -> list[dict]:
    voci = []
    for riga in _testo(runs / REGISTRO).splitlines():
        celle = [c.strip() for c in riga.strip().strip("|").split("|")]
        if riga.startswith("|") and len(celle) == len(CAMPI) and celle[0] != CAMPI[0] \
                and NOME_SESSIONE.fullmatch(celle[0]):
            voci.append(dict(zip(CAMPI, celle)))
    return voci


def scrivi_registro(runs: Path, voci: list[dict]) -> None:
    righe = ["# Sessioni archiviate (ramo origin/archivio/<sessione>, patch in pulizia-archivio-patch)", "",
             "| " + " | ".join(CAMPI) + " |", "|" + "---|" * len(CAMPI)]
    righe += ["| " + " | ".join(str(v[c]).replace("|", "/").replace("\n", " ") for c in CAMPI) + " |" for v in voci]
    temporaneo = runs / (REGISTRO + ".nuovo")
    temporaneo.write_text("\n".join(righe) + "\n", encoding="utf-8")
    os.replace(temporaneo, runs / REGISTRO)


def _annota(runs: Path, voce: dict, sha: str, oggi: str) -> None:
    giorno = datetime.strptime(oggi, "%Y%m%d")
    nuova = {"sessione": voce["session"], "ordine": voce["ordine"], "motivo": voce["motivo"], "tipo": voce["tipo"],
             "commit": sha, "archiviata": oggi, "stato": IN_ARCHIVIO,
             "scadenza": (giorno + timedelta(days=GIORNI_ARCHIVIO)).strftime("%Y%m%d")}
    scrivi_registro(runs, [v for v in leggi_registro(runs) if v["sessione"] != voce["session"]] + [nuova])


def gia_rimessi(runs: Path) -> set[str]:
    """Ordini che questo giro ha già rimesso in fila una volta (la sessione di allora è stata tolta)."""
    return {v["ordine"] for v in leggi_registro(runs) if v["tipo"] == RIMESSA and not (runs / v["sessione"]).is_dir()}


# --- archivio ---

def _sul_remoto(esegui, cwd: Path, nome: str) -> str:
    rif = f"refs/heads/{ARCHIVIO}{nome}"
    esito = _git(esegui, cwd, "ls-remote", "origin", rif)
    for riga in esito.stdout.splitlines() if esito.returncode == 0 else []:
        sha, _tab, trovato = riga.partition("\t")
        if trovato.strip() == rif:
            return sha.strip()
    return ""


def _patch_si_applica(esegui, cwd: Path, base: str, sha: str, patch: Path) -> bool:
    """Applica la patch all'albero pulito di `base` (indice temporaneo) e controlla di riottenere l'albero del ramo."""
    albero = _git(esegui, cwd, "rev-parse", f"{sha}^{{tree}}").stdout.strip()
    with tempfile.TemporaryDirectory() as tmp:
        ambiente = {**os.environ, "GIT_INDEX_FILE": os.path.join(tmp, "indice")}
        if _git(esegui, cwd, "read-tree", base, env=ambiente).returncode != 0:
            return False
        if patch.stat().st_size and _git(esegui, cwd, "apply", "--cached", "--whitespace=nowarn", str(patch),
                                         env=ambiente).returncode != 0:
            return False
        rifatto = _git(esegui, cwd, "write-tree", env=ambiente)
    return bool(albero) and rifatto.returncode == 0 and rifatto.stdout.strip() == albero


def _salva_patch(esegui, cwd: Path, nome: str, sha: str) -> str:
    """'' se la patch dal punto di partenza è salvata e si applica; altrimenti perché no."""
    base = _git(esegui, cwd, "merge-base", riferimento(), sha)
    if base.returncode != 0 or not base.stdout.strip():
        return f"non trovo il punto di partenza da {ramo_base()}"
    cartella = cwd / "runs" / "pulizia-archivio-patch"
    cartella.mkdir(parents=True, exist_ok=True)
    patch = (cartella / f"{nome}.patch").resolve()
    diff = _git(esegui, cwd, "diff", "--binary", "--full-index", "--no-renames", "--no-ext-diff", "--no-textconv",
                f"--output={patch}", base.stdout.strip(), sha)
    if diff.returncode != 0 or not patch.is_file():
        return "non riesco a salvare la patch"
    if not _patch_si_applica(esegui, cwd, base.stdout.strip(), sha, patch):
        return "la patch non si applica a un albero pulito"
    return ""


def archivia(cwd: Path, nome: str, esegui=subprocess.run) -> tuple[str, str]:
    """(sha, '') se ramo e patch sono al sicuro e controllati; ('', perché) altrimenti. Non cancella niente."""
    if not cartella_pulita(cwd, nome, esegui):
        from tools import archivio_lavoro
        errore = archivio_lavoro.stacca(esegui, cwd, nome)
        if errore:
            return "", errore
    _rif, sha = pulizia_sessioni_inutili._punta_a(esegui, cwd, sessioni_superate.PREFISSO + nome)
    if not sha:
        return "", "non trovo il suo ramo"
    errore = _salva_patch(esegui, cwd, nome, sha)
    if errore:
        return "", errore
    if _git(esegui, cwd, "push", "-q", "origin", f"{sha}:refs/heads/{ARCHIVIO}{nome}").returncode != 0:
        return "", "non riesco a spingere il ramo di archivio"
    if _sul_remoto(esegui, cwd, nome) != sha:
        return "", "il ramo di archivio non risulta su origin"
    return sha, ""


def togli(cwd: Path, voce: dict, oggi: str, esegui) -> str:
    """Toglie worktree, cartella (nel cestino) e ramo locale. '' se fatto, altrimenti perché no."""
    nome = voce["session"]
    lavoro = cwd / "runs" / nome / "worktree"
    if not cartella_pulita(cwd, nome, esegui):
        return "la cartella di lavoro non è più pulita"
    if lavoro.is_dir() and _git(esegui, cwd, "worktree", "remove", str(lavoro)).returncode != 0:
        return "git non toglie la cartella di lavoro"
    if not sessione_unica_togli.sposta_nel_cestino(cwd / "runs", [voce], oggi):
        return "non trovo la cartella della sessione"
    _git(esegui, cwd, "worktree", "prune")
    ramo = sessioni_superate.PREFISSO + nome
    if _git(esegui, cwd, "rev-parse", "--verify", "-q", f"refs/heads/{ramo}").returncode == 0:
        _git(esegui, cwd, "branch", "-D", ramo)
    return ""


def spezza_ordine(cartella: Path, ordine: str, righe_stato: list[str], chiama=spezzatore.chiedi_a_claude) -> str:
    """Rimette l'ordine in fila diviso in pezzi con lo spezzatore esistente, contando nel tetto del giorno."""
    esiti = spezzatore.giro([ordine], cartella, spezzatore._motivo(righe_stato), usa_modello=True, chiama=chiama, ancora=1)
    esito = esiti[0][1] if esiti else "saltato"
    if esito.startswith("spezzato"):
        spezzatore_tetto.registra(cartella / "spezzatore-tetto")
        from tools import archivio_lavoro
        archivio_lavoro.in_testa(cartella / "fila.txt", spezzatore.nome_gruppo(ordine))
        with (cartella / "fila-stato.txt").open("a", encoding="utf-8") as f:
            f.write(f"{ordine}: spezzato {esito}\n")
    return esito


# --- scadenze dei rami di archivio ---

def da_scadere(voci: list[dict], oggi: str, pubblicato, tetto: int = TETTO_RAMI) -> list[tuple[str, str]]:
    """(sessione, perché) dei rami di archivio da cancellare: scaduti, ordine già in main, oppure oltre il tetto."""
    vive = [v for v in voci if v["stato"] == IN_ARCHIVIO]
    fatte = {v["sessione"] for v in vive if pubblicato(v["ordine"])}
    via: dict[str, str] = {}
    for v in vive:
        if oggi >= v["scadenza"]:
            via[v["sessione"]] = f"sono passati {GIORNI_ARCHIVIO} giorni"
        elif v["sessione"] in fatte:
            via[v["sessione"]] = "il suo ordine è già in main"
    candidate_ = sorted((v for v in vive if v["sessione"] not in via and v["tipo"] == SCARTATA),
                        key=lambda v: v["archiviata"])
    for v in candidate_[:max(0, len(vive) - len(via) - tetto)]:
        via[v["sessione"]] = f"più di {tetto} rami di archivio e il suo ordine è scartato"
    return list(via.items())


def _cancella_ramo(esegui, cwd: Path, voce: dict) -> bool:
    """Cancella origin/archivio/<sessione> solo se punta ancora al commit scritto nel registro."""
    remoto = _sul_remoto(esegui, cwd, voce["sessione"])
    if not remoto:
        return True
    if remoto != voce["commit"]:
        return False
    return _git(esegui, cwd, "push", "-q", "origin", "--delete",
                f"refs/heads/{ARCHIVIO}{voce['sessione']}").returncode == 0


def scadenze(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    runs = cwd / "runs"
    voci = leggi_registro(runs)
    cartella, leggi = cartella_ordini(runs), _leggi_ramo(cwd, "origin/main", esegui)
    righe = []
    for nome, perche in da_scadere(voci, oggi, lambda o: ordine_pubblicato(cartella, o, leggi)):
        if not applica:
            righe.append(f"Cancellerei il ramo {ARCHIVIO}{nome}: {perche}.")
            continue
        voce = next(v for v in voci if v["sessione"] == nome)
        if _cancella_ramo(esegui, cwd, voce):
            voce["stato"] = f"ramo cancellato il {oggi}"
            righe.append(f"Cancello il ramo {ARCHIVIO}{nome}: {perche}.")
        else:
            righe.append(f"Non ho potuto cancellare il ramo {ARCHIVIO}{nome}: {perche}.")
    if applica and righe:
        scrivi_registro(runs, voci)
    return righe


# --- giro ---

def rami_pr(cwd: Path, esegui, stato: str) -> set[str] | None:
    """Rami delle PR nello stato dato. None se gh non risponde."""
    try:
        esito = esegui(["gh", "pr", "list", "--state", stato, "--limit", "1000", "--json", "headRefName"],
                       cwd=str(cwd), capture_output=True, text=True)
        if esito.returncode != 0:
            return None
        return {p["headRefName"] for p in json.loads(esito.stdout or "[]")}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _leggi_ramo(cwd: Path, rif: str, esegui):
    def leggi(percorso: str) -> str | None:
        esito = _git(esegui, cwd, "show", f"{rif}:{percorso}")
        return esito.stdout if esito.returncode == 0 else None
    return leggi


def _sommari(runs: Path) -> list[dict]:
    from tools.visual_office import Office
    ufficio = Office(runs)
    ufficio.scan()
    return ufficio.summaries()


def candidate(cwd: Path, contesto: dict, adesso: float, esegui, vivo) -> list[dict]:
    voci = []
    for info in sorted(contesto["sommari"], key=lambda s: s.get("last") or 0):
        nome = info["session"]
        if intoccabile(info, contesto, vivo) or not (cwd / "runs" / nome).is_dir():
            continue
        if not pulizia_sessioni_inutili._punta_a(esegui, cwd, sessioni_superate.PREFISSO + nome)[1]:
            continue  # senza ramo in questo repository: non è lavoro da archiviare qui
        voce = classifica(info, contesto, adesso)
        if voce and voce["azione"] != "rilancia" and not cartella_pulita(cwd, nome, esegui):
            voce = dict(voce, motivo=voce["motivo"] + "; salvo prima le modifiche non salvate")
        if voce:
            voci.append(voce)
    return voci


def _rimetti(voce: dict, contesto: dict, gia_provata: bool, spezza) -> tuple[dict, str]:
    """(voce aggiornata, '') se si può togliere; (voce, riga) se la sessione resta per riprovare."""
    esito = spezza(contesto["cartella"], voce["ordine"], contesto["righe_stato"])
    if esito.startswith("spezzato"):
        return voce, ""
    if not gia_provata:
        return voce, (f"Tengo la sessione {voce['session']}: non riesco a rimettere in fila l'ordine "
                      f"{voce['ordine']} ({esito}), riprovo.")
    scarto = f"due tentativi di spezzarlo falliti ({esito})"
    return dict(voce, azione="archivia", tipo=SCARTATA, scarto=scarto, motivo=f"{voce['motivo']}; {scarto}"), ""


def _esegui_voce(cwd: Path, voce: dict, contesto: dict, oggi: str, esegui, spezza) -> str:
    nome, runs = voce["session"], cwd / "runs"
    gia_provata = any(v["sessione"] == nome and v["tipo"] == RIMESSA for v in leggi_registro(runs))
    sha, errore = archivia(cwd, nome, esegui)
    if errore:
        return f"Non tolgo la sessione {nome}: {errore}."
    _annota(runs, voce, sha, oggi)
    if voce["azione"] == "rimetti":
        voce, resta = _rimetti(voce, contesto, gia_provata, spezza)
        if resta:
            return resta
        _annota(runs, voce, sha, oggi)
    errore = togli(cwd, voce, oggi, esegui)
    if errore:
        return f"Non tolgo la sessione {nome}: {errore}."
    ordine = voce["ordine"] or "sconosciuto"
    if voce.get("scarto"):
        with (runs / SCARTATI).open("a", encoding="utf-8") as f:
            f.write(f"- {oggi} ordine {ordine} (sessione {nome}): {voce['scarto']}\n")
    coda = "; ordine rimesso in fila spezzato" if voce["azione"] == "rimetti" else ""
    return f"Archivio la sessione {nome} (ordine {ordine}): {voce['motivo']}{coda}."


def _riga(cwd: Path, voce: dict, contesto: dict, oggi: str, applica: bool, esegui, spezza) -> str:
    nome, ordine = voce["session"], voce["ordine"] or "sconosciuto"
    if voce["azione"] == "rilancia":
        return f"Tengo la sessione {nome}: {voce['motivo']}."
    if voce["azione"] == "rimetti":
        if contesto["posti"] <= 0:
            return f"Tengo la sessione {nome}: {voce['motivo']}; l'ordine {ordine} aspetta il suo turno per tornare in fila."
        contesto["posti"] -= 1
    if applica:
        return _esegui_voce(cwd, voce, contesto, oggi, esegui, spezza)
    coda = "; rimetterei l'ordine in fila spezzato" if voce["azione"] == "rimetti" else ""
    coda += "; ordine negli scartati" if voce.get("scarto") else ""
    return f"Archivierei la sessione {nome} (ordine {ordine}): {voce['motivo']}{coda}."


def _contesto(cwd: Path, esegui, sommari, aperte: set[str], unite: set[str]) -> dict:
    runs = cwd / "runs"
    cartella = cartella_ordini(runs)
    numero = rimetti_non_pronti.pr_aperte(cwd, esegui)
    posti = 0
    if numero is not None and numero < PR_MASSIME:
        posti = min(PER_GIRO, spezzatore_tetto.rimaste(cartella / "spezzatore-tetto"))
    return {"runs": runs, "cartella": cartella, "aperte": aperte, "unite": unite, "posti": posti,
            "sommari": _sommari(runs) if sommari is None else sommari,
            "ordini": ordini_per_sessione(cartella),
            "righe_stato": _testo(cartella / "fila-stato.txt").splitlines(),
            "gia_rimessi": gia_rimessi(runs),
            "leggi": _leggi_ramo(cwd, riferimento(), esegui)}


def passo(cwd: Path, oggi: str, applica: bool = False, esegui=subprocess.run, sommari=None, adesso: float | None = None,
          vivo=pulizia_sessioni_inutili._vivo, spezza=spezza_ordine, registra=None) -> list[str]:
    """Un giro. Se gh o git fetch non rispondono non tocca niente."""
    aperte, unite = rami_pr(cwd, esegui, "open"), rami_pr(cwd, esegui, "merged")
    if aperte is None or unite is None:
        return ["Non riesco a leggere le PR con gh: non archivio nessuna sessione."]
    if _git(esegui, cwd, "fetch", "-q", "origin", "main", ramo_base()).returncode != 0:
        return ["git fetch non riuscito: non archivio nessuna sessione."]
    contesto = _contesto(cwd, esegui, sommari, aperte, unite)
    adesso = time.time() if adesso is None else adesso
    righe = [_riga(cwd, v, contesto, oggi, applica, esegui, spezza)
             for v in candidate(cwd, contesto, adesso, esegui, vivo)]
    righe += scadenze(cwd, oggi, applica, esegui)
    if applica and righe:
        (registra or (lambda r: pulizia_automatica.registra(cwd, r)))(righe)
    return righe


def fase(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    """La forma che vuole la lista FASI della pulizia tutta."""
    from tools import archivio_destino
    righe = passo(cwd, oggi, applica=applica, esegui=esegui, spezza=archivio_destino.rimetti(cwd))
    return righe + archivio_destino.passo(cwd, oggi, applica=applica, esegui=esegui)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Archivia le sessioni non approvate rimaste appese")
    parser.add_argument("--esegui", action="store_true", help="Agisce davvero (senza, mostra soltanto)")
    parser.add_argument("--cwd", default=".", help="Cartella del progetto, dentro quella corrente")
    args = parser.parse_args(argv)
    righe = passo(percorso_sicuro.dentro(args.cwd), time.strftime("%Y%m%d"), applica=args.esegui)
    print("\n".join(righe) if righe else "Niente da archiviare.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
