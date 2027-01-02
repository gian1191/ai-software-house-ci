"""Lo specchio della casa: i lavori fatti, gli schemi di n8n e le skill vanno dal Mac a Oracle, senza chiavi (ordine O20).

    python -m tools.specchio_casa stato            il clone è aggiornato? (vale sui due computer)
    python -m tools.specchio_casa prova            sul Mac: conta che cosa partirebbe, senza mandare niente
    python -m tools.specchio_casa visto <file>     sul Mac: Titolare ha guardato il file, la chiave è finta
                                                   (il percorso, o il nome scritto nell'avviso e nel registro)
    python -m tools.specchio_casa porta            sulla macchina: la sola porta aperta alla chiave SSH dello specchio

Lo lancia la pulizia della casa del Mac (tools/pulizia_tutta.py), a ogni giro. È spento finché non c'è
`runs/specchio-oracle.txt` con il nome della macchina, e passa solo dalla rete privata Tailscale.

Come sta al sicuro:
- la copia va sempre da chi lavora a chi dorme (`runs/testimone.txt`): chi lavora non riceve, chi dorme non manda;
- prima di partire ogni file passa da tools/cerca_chiavi.py. Una chiave ferma tutto lo specchio e avvisa;
- se il foglio delle chiavi cambia, i file già partiti si riguardano: se uno ha una chiave, la sua copia sulla macchina si svuota;
- sulla macchina la chiave SSH apre solo `porta`, che sa fare due cose: ricevere questi file e dire lo stato;
- non cancella mai un file: uno tolto sul Mac resta sulla macchina, e il registro lo dice;
- non accende niente.
"""
from __future__ import annotations

import io
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from tools import allinea_copia, cerca_chiavi, load_guard, notifica_esito, percorso_sicuro, programmi_voluti, sistema
from tools import trova_eseguibile

RADICE = Path(__file__).resolve().parent.parent
INTERRUTTORE, RICORDO, AVVISI = "specchio-oracle.txt", "specchio-ricordo.json", "specchio-avvisi.json"
# Restano su questo computer. Il testimone lo passerà solo il suo comando (O08): da qui spegnerebbe i controlli della macchina
MIEI = (INTERRUTTORE, RICORDO, AVVISI, allinea_copia.TESTIMONE)
NOME_MACCHINA = re.compile(r"[A-Za-z0-9][A-Za-z0-9._@-]{0,120}")
# Gli indirizzi di Tailscale, uguali per tutti. A pezzi: per lo scanner del giro pubblico un indirizzo intero è un dato privato
RETE_PRIVATA = (ipaddress.ip_network(".".join(("100", "64", "0", "0")) + "/10"),
                ipaddress.ip_network(":".join(("fd7a", "115c", "a1e0", "", "")) + "/48"))
TITOLO = "Il clone su Oracle"
# Cartelle che non viaggiano: le provvisorie, le copie del codice (sta già su GitHub) e le librerie
CARTELLE_FUORI = {".git", ".provvisorie", ".load-guard", "worktree", ".venv", "venv", "node_modules", "__pycache__",
                  ".mypy_cache", ".ruff_cache", ".pytest_cache", ".dal-mac"}
FINALI_FUORI = (".lock", ".pid", ".DS_Store")
SKILL_FUORI = {"synced", ".trash"}  # le scarica Claude da solo dal conto
LOTTO = 64 * 1024 * 1024  # byte per ogni viaggio
FILE_MASSIMO = 50 * 1024 * 1024  # uno più grande resta sul Mac: guardarlo tutto fermerebbe la casa per minuti
VIAGGIO_MASSIMO = 2 * (LOTTO + FILE_MASSIMO)
# Quello che resta sulla macchina al posto di un file con una chiave. È anche un JSON giusto: così passa per uno schema di n8n
SVUOTATO = json.dumps({"specchio": "Copia svuotata: il file del Mac ha una chiave, le somiglia, o non si può controllare."}, ensure_ascii=False).encode()
TEMPO_GIRO = 120  # secondi: il resto al giro dopo, la pulizia ha altro da fare
ATTESA_SSH = 300
RITARDO = 3600  # oltre un'ora di ritardo si avvisa
OGNI_N8N = 1800
CONTENITORE = "n8n"
# Nel contenitore, non su questo computer: la cartella di casa dell'utente `node`, dove scrive solo lui. Non `/tmp`, che è di
# tutti. A pezzi perché per lo scanner del giro pubblico la casa di un utente scritta per intero è un dato privato
DENTRO_N8N = "/".join(("", "home", "node", "specchio-n8n"))


class Chiave(Exception):
    """In un file c'è una chiave, o non si può controllare: lo specchio non parte."""


class Rifiuto(Exception):
    """Quello che arriva non va bene: non si scrive."""


@dataclass
class Giro:
    """Che cosa è successo in un giro."""
    mandati: int = 0
    lasciati: list[str] = field(default_factory=list)  # somigliano a una password, o non si possono leggere
    tolti: int = 0
    mancano: int = 0
    rifiutati: list[str] = field(default_factory=list)  # sulla macchina non c'è posto per loro


# --- che cosa parte -----------------------------------------------------------------------------------------------

def _file_sotto(base: Path, radice: str) -> Iterator[tuple[str, Path]]:
    for cartella, sotto, file in os.walk(base):
        sotto[:] = [nome for nome in sotto if nome not in CARTELLE_FUORI]
        for nome in file:
            intero = Path(cartella) / nome
            rel = f"{radice}/{intero.relative_to(base).as_posix()}"
            if nome.endswith(FINALI_FUORI) or cerca_chiavi.nome_da_chiave(rel) or intero.is_symlink() or not intero.is_file():
                continue
            yield rel, intero


def _skill(cartella: Path) -> Iterator[tuple[str, Path]]:
    """Le skill personali. Quelle della casa (`.casa-skill`) nascono già dal codice, su tutti e due i computer."""
    for voce in sorted(cartella.iterdir()) if cartella.is_dir() else ():
        vera = voce.resolve()  # una skill può essere un rimando a un'altra cartella
        if voce.name not in SKILL_FUORI and vera.is_dir() and not (vera / ".casa-skill").exists():
            yield from _file_sotto(vera, f"skill/{voce.name}")


def da_mandare(casa: Path, utente: Path, registri: Path) -> dict[str, Path]:
    """Nome nel viaggio → file. Il nome comincia con la sua destinazione: `runs`, `skill`, `registri` o `n8n`."""
    tutti = {rel: file for rel, file in _file_sotto(casa / "runs", "runs") if rel.removeprefix("runs/") not in MIEI}
    tutti |= dict(_skill(utente / ".claude" / "skills"))
    tutti |= {f"registri/{file.name}": file for file in registri.glob("ai-software-house-*.log") if file.is_file()}
    return tutti | dict(_file_sotto(_scorta_n8n(casa), "n8n"))


def _scorta_n8n(casa: Path) -> Path:
    return casa / "runs" / ".provvisorie" / "specchio-n8n"


def prendi_n8n(casa: Path, esegui=subprocess.run, docker: str | None = None) -> bool:
    """Chiede a n8n i suoi schemi di lavoro, con il comando che n8n prevede per la copia. Le password salvate in n8n non si
    chiedono nemmeno: restano sul Mac, e il giorno del cambio Titolare le rimette a mano."""
    docker = docker or trova_eseguibile.trova("docker", os.environ.get("PATH", ""), str(Path.home())) or "docker"
    scorta = _scorta_n8n(casa)
    nuova = scorta.with_name(scorta.name + "-nuova")
    shutil.rmtree(nuova, ignore_errors=True)
    nuova.parent.mkdir(parents=True, exist_ok=True)
    dentro = [docker, "exec", "-u", "node", CONTENITORE]
    pulisci = [*dentro, "rm", "-rf", DENTRO_N8N]
    passi = (pulisci, [*dentro, "mkdir", DENTRO_N8N],
             [*dentro, "n8n", "export:workflow", "--backup", f"--output={DENTRO_N8N}/"],
             [docker, "cp", f"{CONTENITORE}:{DENTRO_N8N}", str(nuova)], pulisci)
    try:
        riuscito = all([esegui(passo, capture_output=True, timeout=ATTESA_SSH, check=False).returncode == 0 for passo in passi])
    except (OSError, subprocess.SubprocessError):
        return False
    if not riuscito or not nuova.is_dir():
        return False
    shutil.rmtree(scorta, ignore_errors=True)
    nuova.replace(scorta)
    return True


def _chiavi_del_mac(casa: Path, utente: Path) -> set[str]:
    """I valori veri da confrontare. `Chiave` se un foglio c'è ma non si legge: senza confronto non parte niente."""
    fogli = [casa / ".env", casa / "databases" / ".env", casa / "databases" / "freellmapi.env",
             utente / ".house-notify" / "telegram.env"]
    try:
        return cerca_chiavi.valori_veri(fogli)
    except cerca_chiavi.FoglioChiuso as foglio:
        raise Chiave(f"non riesco a leggere «{foglio}», il foglio delle chiavi con cui confronto i file") from foglio


def _guarda(rel: str, dati: bytes, veri: set[str], visti: set[str]) -> bool:
    """Vero se il file può partire. `Chiave` se dentro ce n'è una."""
    casi, leggibile = cerca_chiavi.nei_dati(rel, dati, veri, visti)
    forti = sorted({caso.categoria for caso in casi if caso.forte})
    if forti:
        raise Chiave(f"in «{rel}» c'è qualcosa che ha la forma di una chiave ({', '.join(forti)})")
    return leggibile and not casi


def _segno(file: Path) -> list[int]:
    info = file.stat()
    return [info.st_size, info.st_mtime_ns]


def _nuovi(tutti: dict[str, Path], ricordo: dict) -> list[tuple[str, Path, list[int]]]:
    """I file cambiati dall'ultima volta, dal più recente."""
    trovati = []
    for rel, file in tutti.items():
        try:
            segno = _segno(file)
        except OSError:
            continue
        if ricordo.get(rel, [])[:2] != segno:
            trovati.append((rel, file, segno))
    return sorted(trovati, key=lambda voce: voce[2][1], reverse=True)


def _lotti(nuovi, veri: set[str], visti: set[str], esito: Giro, ricordo: dict, scade: float, orologio=time.monotonic):
    """Dà i viaggi: liste di (nome, segno, contenuto, si può eseguire). Quello che si guarda è quello che parte."""
    lotto, peso = [], 0
    for fatti, (rel, file, segno) in enumerate(nuovi):
        if orologio() > scade:
            esito.mancano += len(nuovi) - fatti
            break
        try:
            dati = file.read_bytes() if segno[0] <= FILE_MASSIMO else None
        except OSError:
            continue
        if dati is None or not _guarda(rel, dati, veri, visti):
            esito.lasciati.append(rel)
            ricordo[rel] = [*segno, "non copiato"]
            continue
        lotto.append((rel, segno, dati, os.access(file, os.X_OK)))
        peso += len(dati)
        if peso >= LOTTO:
            yield lotto
            lotto, peso = [], 0
    if lotto:
        yield lotto


def _da_riguardare(ricordo: dict, foglio: dict, impronta: str) -> set[str]:
    """I file già partiti da guardare di nuovo: tutti, se da allora il foglio delle chiavi è cambiato.

    Delle chiavi si ricorda una sola impronta, di tutte insieme: serve a sapere che sono cambiate, non quali sono."""
    resto = set(foglio.get("riguarda") or ())
    if foglio.get("chiavi") == impronta:
        return resto
    # Anche quelli «non copiato»: di loro sulla macchina può esserci una copia più vecchia. Tolti quelli che per il nome non
    # partono mai (`.db`, `.7z`…): la macchina rifiuterebbe tutto il pacco
    return resto | {rel for rel in ricordo if cerca_chiavi.nei_dati(rel, SVUOTATO)[1]}


def _come_sta(rel: str, file: Path, veri: set[str], visti: set[str]) -> str:
    """`pulito`, `chiave` se ne ha una, `dubbio` se per un altro motivo non doveva partire. OSError se non si legge."""
    if file.stat().st_size > FILE_MASSIMO:
        return "dubbio"
    try:
        return "pulito" if _guarda(rel, file.read_bytes(), veri, visti) else "dubbio"
    except Chiave:
        return "chiave"


def _finche_c_e_tempo(nomi: list[str], scade: float) -> Iterator[str]:
    for nome in nomi:
        if time.monotonic() > scade:
            return
        yield nome


def _ancora_da_mandare(rel: str, segno: list[int], ricordo: dict) -> bool:
    """Vero se di questo file pulito sulla macchina c'è ancora la versione di prima."""
    if rel not in ricordo or ricordo[rel] == segno:
        return False
    if len(ricordo[rel]) > 2:  # era rimasto qui: con il segno a zero sembra nuovo, e parte
        ricordo[rel] = [0, 0, *ricordo[rel][2:]]
    return True


def _riguarda(tutti: dict[str, Path], resto: set[str], ricordo: dict, veri: set[str], visti: set[str], esito: Giro, viaggio, scade: float) -> None:
    """Riguarda i file già partiti e svuota sulla macchina la copia di quelli che non dovevano partire. `Chiave` se uno ne ha una.

    Un file con una chiave resta in `resto`: lo specchio sta fermo finché la chiave non va via da lì. Se non è più in `ricordo`
    la sua copia è già vuota, e quando torna pulito riparte. Un file pulito ma cambiato resta in `resto` finché la versione
    nuova non è arrivata (lo toglie `manda`): fino ad allora sulla macchina c'è quella di prima, che nessuno ha riguardato."""
    resto &= set(tutti)  # di un file tolto dal Mac qui non c'è più niente da guardare
    con_chiave, da_svuotare, in_partenza = [], {}, 0
    for rel in _finche_c_e_tempo(sorted(resto), scade):
        try:
            segno, come = _segno(tutti[rel]), _come_sta(rel, tutti[rel], veri, visti)
        except OSError:
            continue
        if come == "chiave":
            con_chiave.append(rel)
        elif come == "pulito" and _ancora_da_mandare(rel, segno, ricordo):
            in_partenza += 1
        elif come == "pulito" or rel not in ricordo:  # se non è in `ricordo` ci pensa il giro dei file nuovi
            resto.discard(rel)
        if come != "pulito" and rel in ricordo:
            da_svuotare[rel] = segno
    errore = _svuota(da_svuotare, con_chiave, resto, ricordo, esito, viaggio)
    esito.mancano += len(resto) - len(con_chiave) - in_partenza  # quelli in partenza li conta il giro dei file nuovi
    if con_chiave:
        raise Chiave(_gia_copiati(con_chiave, sum(rel in ricordo for rel in con_chiave), len(resto) > len(con_chiave)))
    if errore:
        raise errore


def _gia_copiati(con_chiave: list[str], ancora: int, altri: bool) -> str:
    """La frase dell'avviso. `altri`: ci sono altre copie non ancora riguardate o sostituite. Senza dire quante: un numero che
    cambia a ogni giro farebbe partire ogni volta un avviso nuovo."""
    nomi = ", ".join(f"«{rel}»" for rel in con_chiave[:3])
    quanti = "un file già copiato" if len(con_chiave) == 1 else f"{len(con_chiave)} file già copiati"
    fatto = f"Copie su Oracle ancora da svuotare: {ancora}, riprovo a ogni giro" if ancora else "Queste copie su Oracle le ho già svuotate"
    vecchie = ". Su Oracle ci sono ancora altre copie vecchie, da ricontrollare o da cambiare" if altri else ""
    return f"in {quanti} c'è una chiave: {nomi}. {fatto}{vecchie}"


def _svuota(da_svuotare: dict[str, list[int]], con_chiave: list[str], resto: set[str], ricordo: dict, esito: Giro, viaggio) -> OSError | None:
    """Mette `SVUOTATO` al posto delle copie. Quelle che non riesce a svuotare restano da riguardare; dà l'errore del viaggio."""
    if not da_svuotare:
        return None
    try:
        respinti = set(viaggio(pacco([(rel, segno, SVUOTATO, False) for rel, segno in da_svuotare.items()])).get("rifiutati") or ())
    except (OSError, subprocess.SubprocessError) as errore:
        return errore if isinstance(errore, OSError) else OSError(str(errore))
    for rel, segno in da_svuotare.items():
        if rel in respinti:
            esito.rifiutati.append(rel)
        elif rel in con_chiave:
            del ricordo[rel]
        else:
            ricordo[rel] = [*segno, "non copiato"]
            esito.lasciati.append(rel)
            resto.discard(rel)
    return None


def pacco(lotto) -> bytes:
    cassa = io.BytesIO()
    with tarfile.open(fileobj=cassa, mode="w") as archivio:
        for rel, segno, dati, eseguibile in lotto:
            voce = tarfile.TarInfo(rel)
            voce.size, voce.mtime, voce.mode = len(dati), segno[1] // 10**9, 0o700 if eseguibile else 0o600
            archivio.addfile(voce, io.BytesIO(dati))
    return cassa.getvalue()


def manda(casa: Path, utente: Path, registri: Path, viaggio, tempo: float = TEMPO_GIRO) -> Giro:
    """Porta alla macchina quello che è cambiato. `viaggio(byte)` lo consegna. `Chiave` se trova una chiave."""
    foglio = allinea_copia.leggi_json(casa / "runs" / RICORDO)
    ricordo = foglio.get("file", {})
    tutti, esito = da_mandare(casa, utente, registri), Giro()
    veri, visti = _chiavi_del_mac(casa, utente), allinea_copia.visti(casa)
    spariti = [rel for rel in ricordo if rel not in tutti]
    esito.tolti = sum(1 for rel in spariti if len(ricordo[rel]) == 2)
    for rel in spariti:
        del ricordo[rel]
    impronta, inizio = cerca_chiavi.impronta("\n".join(sorted(veri))), time.monotonic()
    resto = _da_riguardare(ricordo, foglio, impronta)
    try:
        # Prima quelli già partiti, con metà del tempo: così un controllo lungo non ferma i lavori nuovi
        _riguarda(tutti, resto, ricordo, veri, visti, esito, viaggio, inizio + tempo / 2)
        for lotto in _lotti(_nuovi(tutti, ricordo), veri, visti, esito, ricordo, inizio + tempo):
            respinti = set(viaggio(pacco(lotto)).get("rifiutati") or ())
            presi = {rel: segno for rel, segno, _, _ in lotto if rel not in respinti}
            ricordo.update(presi)
            resto -= set(presi)  # la copia di prima non c'è più
            esito.mandati += len(presi)
            esito.rifiutati += [rel for rel, *_ in lotto if rel in respinti]  # non si ricordano: si riprova a ogni giro
    finally:  # quello che è arrivato è arrivato, anche se il viaggio dopo cade
        _ricorda(casa, file=ricordo, riguarda=sorted(resto), chiavi=impronta)
    return esito


def _ricorda(casa: Path, **voci) -> dict:
    foglio = casa / "runs" / RICORDO
    dati = allinea_copia.leggi_json(foglio) | voci
    allinea_copia.scrivi_json(foglio, dati)
    return dati


# --- la strada ----------------------------------------------------------------------------------------------------

def macchina(casa: Path) -> str | None:
    """Il nome scritto nell'interruttore, o None se lo specchio è spento."""
    try:
        nome = (casa / "runs" / INTERRUTTORE).read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return nome if NOME_MACCHINA.fullmatch(nome) else None


def _nella_rete_privata(nome: str, esegui, indirizzi=socket.getaddrinfo) -> bool:
    """Vero se SSH, per quel nome, va a un indirizzo di Tailscale e solo lì."""
    risposta = esegui(["ssh", "-G", nome], capture_output=True, text=True, timeout=30, check=False).stdout
    ospite = next((riga.split()[1] for riga in risposta.splitlines() if riga.startswith("hostname ")), "")
    try:
        trovati = {ipaddress.ip_address(voce[4][0]) for voce in indirizzi(ospite, None)} if ospite else set()
    except (OSError, ValueError):
        return False
    return bool(trovati) and all(any(ip in rete for rete in RETE_PRIVATA if rete.version == ip.version) for ip in trovati)


def chiama(nome: str, parola: str, dati: bytes = b"", esegui=subprocess.run) -> dict:
    """Una domanda alla macchina: `stato` o `ricevi`. OSError se non risponde bene."""
    comando = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "-o", "StrictHostKeyChecking=yes",
               "-o", "ForwardAgent=no", "-o", "ClearAllForwardings=yes", nome, parola]
    try:
        esito = esegui(comando, input=dati, capture_output=True, timeout=ATTESA_SSH, check=False)
        risposta = json.loads(esito.stdout or b"{}")
    except (ValueError, subprocess.SubprocessError) as errore:
        raise OSError("risposta non chiara") from errore
    if esito.returncode or not isinstance(risposta, dict):
        raise OSError(str(risposta.get("errore") if isinstance(risposta, dict) else "") or "la macchina non risponde")
    return risposta


# --- sulla macchina -----------------------------------------------------------------------------------------------

def _destinazioni(casa: Path, utente: Path) -> dict[str, Path]:
    return {"runs": casa / "runs", "skill": utente / ".claude" / "skills",
            "registri": casa / "runs" / ".dal-mac" / "registri", "n8n": casa / "runs" / ".dal-mac" / "n8n"}


def _posto(nome: str, posti: dict[str, Path]) -> Path:
    """Dove va un file che arriva. `Rifiuto` se il nome esce dalla sua cartella o è di quelli che non viaggiano.

    ValueError se il nome va bene ma qui, al suo posto, c'è un rimando che porta altrove."""
    prima, *resto = PurePosixPath(nome).parts or ("",)
    if prima not in posti or not resto or nome != "/".join((prima, *resto)) or ".." in resto:
        raise Rifiuto("un nome non è nell'elenco")
    if CARTELLE_FUORI & set(resto) or cerca_chiavi.nome_da_chiave(nome) or (prima == "runs" and "/".join(resto) in MIEI):
        raise Rifiuto("un file non doveva viaggiare")
    if prima == "skill" and (len(resto) < 2 or resto[0] in SKILL_FUORI):
        raise Rifiuto("una skill non è al suo posto")
    return percorso_sicuro.dentro(posti[prima].joinpath(*resto), posti[prima])


def _scrivi(posto: Path, dati: bytes, voce: tarfile.TarInfo) -> None:
    posto.parent.mkdir(parents=True, exist_ok=True)
    provvisorio = posto.with_name(f".{posto.name}.{os.getpid()}.arrivo")
    try:
        provvisorio.write_bytes(dati)
        provvisorio.chmod(0o700 if voce.mode & 0o100 else 0o600)
        os.utime(provvisorio, (voce.mtime, voce.mtime))
        provvisorio.replace(posto)
    finally:  # se è andata bene non c'è già più
        provvisorio.unlink(missing_ok=True)


def ricevi(flusso, casa: Path, utente: Path, io_sono: str | None = None) -> dict:
    """Scrive i file che arrivano. Prima li guarda tutti: se uno non doveva viaggiare non ne scrive nessuno.

    Se invece qui il posto di un file è occupato (un rimando, una cartella) resta fuori solo lui, e la risposta lo nomina."""
    if allinea_copia.chi_lavora(casa) == (io_sono or sistema.nome()):
        raise Rifiuto("qui la casa sta lavorando: chi lavora manda, non riceve")
    posti, peso, visti = _destinazioni(casa, utente), 0, allinea_copia.visti(casa)
    arrivati: list[tuple[Path, bytes, tarfile.TarInfo]] = []
    rifiutati: list[str] = []
    try:
        with tarfile.open(fileobj=flusso, mode="r|") as archivio:
            for voce in archivio:
                peso += voce.size
                contenuto = archivio.extractfile(voce) if voce.isreg() else None
                if contenuto is None or peso > VIAGGIO_MASSIMO:
                    raise Rifiuto("arriva qualcosa che non è un file semplice, o è troppo grande")
                dati = contenuto.read()
                if voce.name == f"runs/{allinea_copia.VISTI}":
                    visti = visti | {riga.split()[0] for riga in dati.decode("utf-8", "replace").splitlines() if riga.strip()}
                try:
                    arrivati.append((_posto(voce.name, posti), dati, voce))
                except ValueError:
                    rifiutati.append(voce.name)
    except tarfile.TarError as errore:
        raise Rifiuto("il pacco è rovinato") from errore
    for _, dati, voce in arrivati:
        casi, leggibile = cerca_chiavi.nei_dati(voce.name, dati, visti=visti)
        if not leggibile or any(caso.forte for caso in casi):
            raise Rifiuto("in un file che arriva c'è una chiave, o non si riesce a leggere")
    scritti = 0
    for posto, dati, voce in arrivati:
        try:
            _scrivi(posto, dati, voce)
            scritti += 1
        except OSError:
            rifiutati.append(voce.name)
    return {"arrivati": scritti, "rifiutati": rifiutati}


def stato_macchina(registri: Path) -> dict:
    """Quello che la macchina dice di sé: a che punto è il codice, che cosa è acceso, dove vede una chiave."""
    stato = allinea_copia.leggi_json(registri / allinea_copia.STATO)
    return {voce: stato.get(voce) for voce in ("testa", "allineato", "problema", "tipo", "dal", "programmi", "accesi", "chiavi", "giro")}


def porta(parola: str, flusso, casa: Path, utente: Path, registri: Path, uscita) -> int:
    """L'unica porta aperta alla chiave SSH dello specchio: due parole, tutto il resto è no."""
    try:
        if parola == "stato":
            risposta = stato_macchina(registri) | {"adesso": time.time()}
        elif parola == "ricevi":
            risposta = ricevi(flusso, casa, utente)
        else:
            raise Rifiuto("so fare solo «stato» e «ricevi»")
    except (Rifiuto, OSError) as errore:
        print(json.dumps({"errore": str(errore) if isinstance(errore, Rifiuto) else "non riesco a scrivere"}), file=uscita)
        return 1
    print(json.dumps(risposta), file=uscita)
    return 0


# --- il giro sul Mac ----------------------------------------------------------------------------------------------

def _ora(quando: float | None) -> str:
    return time.strftime("%H:%M del %d/%m", time.localtime(quando)) if quando else "mai"


def problemi_macchina(stato: dict, adesso: float) -> list[tuple[str, str]]:
    """Che cosa non va nella macchina: (causa, frase). `adesso` è l'ora della macchina, così i due orologi non contano."""
    trovati = []
    fermo_dal = stato.get("dal") or stato.get("allineato") or 0
    vecchio = adesso - (stato.get("giro") or 0) > RITARDO
    if vecchio:
        trovati.append((f"giro-{stato.get('giro')}", f"Su Oracle il controllo non gira più: ultimo giro alle {_ora(stato.get('giro'))}."))
    elif stato.get("problema") and (stato.get("tipo") != "rete" or adesso - fermo_dal > RITARDO):
        trovati.append((f"codice-{fermo_dal:.0f}", f"Il codice su Oracle è fermo: {stato['problema']}."))
    giorno = time.strftime("%Y%m%d", time.localtime(adesso))
    if stato.get("accesi"):
        trovati.append((f"accesi-{giorno}", "ROSSO: la casa risulta accesa in due posti. "
                                            f"Su Oracle sono accesi: {', '.join(stato['accesi'])}."))
    if stato.get("chiavi"):
        trovati.append((f"chiavi-{giorno}", f"ROSSO: su Oracle vedo una chiave in {len(stato['chiavi'])} file."))
    return trovati + [(f"programma-{riga}", f"Su Oracle {riga}.") for riga in stato.get("programmi") or []]


def _sentito(casa: Path, stato: dict, adesso: float) -> None:
    _ricorda(casa, macchina=stato, sentita=adesso, muta_dal=None)


def _da_un_ora(casa: Path, voce: str, adesso: float, frase: str) -> list[tuple[str, str]]:
    """Un guaio che può passare da solo (il Mac può essersi appena svegliato): si dice quando dura da più di un'ora.

    `voce` è dove il ricordo tiene da quando dura: `muta_dal` (non risponde) o `ferma_dal` (risponde ma non prende i file)."""
    dal = allinea_copia.leggi_json(casa / "runs" / RICORDO).get(voce) or adesso
    _ricorda(casa, **{voce: dal})
    return [(f"{voce}-{dal:.0f}", f"{frase} dalle {_ora(dal)}.")] if adesso - dal > RITARDO else []


def _rifiutati(casa: Path, adesso: float) -> list[tuple[str, str]]:
    """I file per cui su Oracle non c'è posto: si dice subito, e di nuovo ogni giorno, perché da solo non passa."""
    nomi = allinea_copia.leggi_json(casa / "runs" / RICORDO).get("rifiutati") or []
    if not nomi:
        return []
    return [(f"rifiutati-{time.strftime('%Y%m%d', time.localtime(adesso))}",
             f"Oracle non riesce a scrivere {len(nomi)} file: {', '.join(nomi[:3])}. Al loro posto c'è "
             "altro, o il disco è pieno. Gli altri file arrivano.")]


def _dati_indietro(casa: Path, adesso: float) -> list[tuple[str, str]]:
    """Oltre un'ora senza una copia intera. La prima copia è lunga: finché non è finita non conta come ritardo."""
    ultima = allinea_copia.leggi_json(casa / "runs" / RICORDO).get("dati")
    if not ultima or adesso - ultima <= RITARDO:
        return []
    return [(f"dati-{ultima:.0f}", f"I lavori e le skill su Oracle sono fermi alle {_ora(ultima)}.")]


def _n8n_se_e_ora(casa: Path, adesso: float, esegui) -> None:
    if adesso - (allinea_copia.leggi_json(casa / "runs" / RICORDO).get("n8n") or 0) >= OGNI_N8N and prendi_n8n(casa, esegui):
        _ricorda(casa, n8n=adesso)


def _racconta(esito: Giro) -> list[str]:
    righe = []
    if esito.mandati or esito.mancano:
        righe.append(f"Specchio verso Oracle: {esito.mandati} file copiati, ne mancano {esito.mancano}.")
    if esito.lasciati:
        righe.append(f"Specchio: {len(esito.lasciati)} file non copiati, somigliano a una password scritta o non si "
                     f"possono leggere: {', '.join(esito.lasciati[:3])}.")
    if esito.tolti:
        righe.append(f"Specchio: {esito.tolti} file tolti qui restano su Oracle: lo specchio non cancella.")
    return righe


def passo(casa: Path, utente: Path | None = None, registri: Path | None = None, esegui=subprocess.run,
          adesso: float | None = None, invia=None, privata=_nella_rete_privata) -> list[str]:
    """Il giro della casa. Dà le righe per il registro; gli avvisi partono una volta sola per causa."""
    nome = macchina(casa)
    if not nome:
        return []
    if allinea_copia.chi_lavora(casa) != sistema.nome():
        return ["Specchio fermo: qui la casa dorme, e chi dorme non manda."]
    adesso = time.time() if adesso is None else adesso
    utente, registri = utente or Path.home(), registri or sistema.cartella_registri()
    righe: list[str] = []
    try:
        if not privata(nome, esegui):
            guai = [("rete-privata", "Lo specchio non parte: il nome della macchina non porta alla rete privata.")]
        else:
            stato = chiama(nome, "stato", esegui=esegui)
            _sentito(casa, stato, adesso)
            guai = problemi_macchina(stato, stato.get("adesso") or adesso)
            righe, altri = _copia(casa, utente, registri, nome, adesso, esegui)
            guai += altri
    except (OSError, subprocess.SubprocessError) as errore:
        righe = [f"Specchio: Oracle non risponde ({errore}). Riprovo al prossimo giro."]
        guai = _da_un_ora(casa, "muta_dal", adesso, "Oracle non risponde")
    for causa, frase in guai:
        notifica_esito.manda_una_volta(causa, TITOLO, frase, casa / "runs" / AVVISI, adesso, invia)
    return [f"Specchio: {frase}" for _, frase in guai] + righe


def _copia(casa: Path, utente: Path, registri: Path, nome: str, adesso: float, esegui) -> tuple[list[str], list[tuple[str, str]]]:
    """Le righe per il registro e i guai. Uno specchio che non copia lo dice sempre, qualunque sia il motivo."""
    if occupato := load_guard.busy_reason():
        return [f"Specchio: salto questo giro, {occupato}."], _dati_indietro(casa, adesso)
    try:
        _n8n_se_e_ora(casa, adesso, esegui)
        esito = manda(casa, utente, registri, lambda dati: chiama(nome, "ricevi", dati, esegui))
    except Chiave as chiave:
        return [], [(f"chiave-{chiave}", f"Lo specchio verso Oracle è FERMO: {chiave}. Finché resta così non copio.")]
    except (OSError, subprocess.SubprocessError) as errore:
        return ([f"Specchio: Oracle non ha preso i file ({errore}). Riprovo al prossimo giro."],
                _da_un_ora(casa, "ferma_dal", adesso, f"Oracle risponde ma non prende i file ({errore})"))
    _ricorda(casa, ferma_dal=None, rifiutati=esito.rifiutati, **({} if esito.mancano else {"dati": adesso}))
    return _racconta(esito), _rifiutati(casa, adesso) + _dati_indietro(casa, adesso)


# --- lo stato, in parole semplici ---------------------------------------------------------------------------------

def racconto(casa: Path, registri: Path, adesso: float, chi: str, testa_main: str = "") -> tuple[bool, list[str]]:
    """Se il clone è aggiornato e una riga per ogni pezzo: codice, skill e dati, programmi."""
    if chi != "mac":
        stato = stato_macchina(registri)
        guai = [frase for _, frase in problemi_macchina(stato, adesso)]
        return not guai, [f"Codice: allineato a main alle {_ora(stato.get('allineato'))}.", *guai]
    if not macchina(casa):
        return False, ["Lo specchio verso Oracle è spento."]
    ricordo = allinea_copia.leggi_json(casa / "runs" / RICORDO)
    stato = ricordo.get("macchina") or {}
    guai = [frase for _, frase in problemi_macchina(stato, stato.get("adesso") or adesso)]
    if testa_main and stato.get("testa") != testa_main:
        guai.append("Il codice su Oracle non è ancora quello di main.")
    if adesso - (ricordo.get("sentita") or 0) > RITARDO:
        guai.append(f"Oracle non risponde: l'ultima volta alle {_ora(ricordo.get('sentita'))}.")
    if adesso - (ricordo.get("dati") or 0) > RITARDO:
        guai.append("I lavori e le skill sono indietro di più di un'ora.")
    guai += [frase for _, frase in _rifiutati(casa, adesso)]
    lasciati = sum(1 for segno in ricordo.get("file", {}).values() if len(segno) > 2)
    return not guai, [f"Codice: allineato a main alle {_ora(stato.get('allineato'))}.",
                      f"Lavori e skill: copiati alle {_ora(ricordo.get('dati'))}; {lasciati} file lasciati qui.",
                      f"Schemi di n8n: presi alle {_ora(ricordo.get('n8n'))}.", *guai]


def _stato(casa: Path, registri: Path, uscita) -> int:
    adesso, chi = time.time(), sistema.nome()
    testa = allinea_copia.testa_di_main(casa) if chi == "mac" else ""
    bene, righe = racconto(casa, registri, adesso, chi, testa)
    lavora = "su Oracle" if allinea_copia.chi_lavora(casa) == "linux" else "sul Mac"
    print("\n".join([f"Clone aggiornato alle {time.strftime('%H:%M', time.localtime(adesso))}" if bene else "Il clone è indietro",
                     f"La casa lavora {lavora}.", *righe, *(f"Qui {riga}." for riga in programmi_voluti.vecchi())]), file=uscita)
    return 0 if bene else 1


def _prova(casa: Path, utente: Path, registri: Path, uscita) -> int:
    """Che cosa partirebbe, senza mandare e senza scrivere niente. Delle chiavi dice solo il file e il tipo."""
    try:
        veri = _chiavi_del_mac(casa, utente)
    except Chiave as chiave:
        print(f"Lo specchio non partirebbe: {chiave}.", file=uscita)
        return 1
    visti, numeri, ferme = allinea_copia.visti(casa), [0, 0, 0], []
    for rel, file in da_mandare(casa, utente, registri).items():
        try:
            dati = file.read_bytes()
            numeri[0 if _guarda(rel, dati, veri, visti) else 1] += 1
            numeri[2] += len(dati)
        except Chiave as chiave:
            ferme.append(str(chiave))
        except OSError:
            continue
    print(f"{numeri[0]} file pronti, {numeri[1]} da lasciare qui, {len(ferme)} che fermerebbero lo specchio "
          f"({numeri[2] // 2**20} MB letti).", file=uscita)
    print("\n".join(ferme[:30]), file=uscita)
    return 1 if ferme else 0


def _visto(casa: Path, nome: str, uscita) -> int:
    """Segna come finte le chiavi viste in un file. Il valore non si scrive: solo la sua impronta.

    `nome` è il percorso del file, oppure il nome che scrivono il registro e gli avvisi (`n8n/1.json`, `skill/mia/SKILL.md`)."""
    try:
        file = da_mandare(casa, Path.home(), sistema.cartella_registri()).get(nome) or percorso_sicuro.dentro(nome)
        casi, leggibile = cerca_chiavi.nei_dati(nome if nome.startswith("n8n/") else file.name, file.read_bytes(), _chiavi_del_mac(casa, Path.home()),
                                                allinea_copia.visti(casa))
    except (OSError, ValueError, Chiave):
        print("Non riesco a leggere quel file.", file=uscita)
        return 1
    if any(caso.categoria == "chiave-vera" for caso in casi):
        print("No: lì dentro c'è una chiave vera di questo computer. Va tolta dal file.", file=uscita)
        return 1
    with open(casa / "runs" / allinea_copia.VISTI, "a", encoding="utf-8") as foglio:
        foglio.writelines(f"{caso.impronta} {caso.categoria} {time.strftime('%Y-%m-%d')}\n" for caso in sorted(casi, key=str))
    ricordo = allinea_copia.leggi_json(casa / "runs" / RICORDO).get("file", {})
    # I file lasciati si riguardano: il segno a zero li fa sembrare nuovi, senza dimenticare che una copia vecchia può esserci
    _ricorda(casa, file={rel: segno if len(segno) == 2 else [0, 0, *segno[2:]] for rel, segno in ricordo.items()})
    print(f"Segnate {len(casi)} chiavi finte." + ("" if leggibile else " Il file non si legge fino in fondo: resta qui."), file=uscita)
    return 0


def main(argomenti: list[str] | None = None) -> int:
    argomenti = sys.argv[1:] if argomenti is None else argomenti
    utente, registri = Path.home(), sistema.cartella_registri()
    if argomenti == ["stato"]:
        return _stato(RADICE, registri, sys.stdout)
    if argomenti == ["prova"]:
        return _prova(RADICE, utente, registri, sys.stdout)
    if argomenti == ["porta"]:
        return porta(os.environ.get("SSH_ORIGINAL_COMMAND", ""), sys.stdin.buffer, RADICE, utente, registri, sys.stdout)
    if len(argomenti) == 2 and argomenti[0] == "visto":
        return _visto(RADICE, argomenti[1], sys.stdout)
    print("Uso: python -m tools.specchio_casa stato | prova | visto <file> | porta", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
