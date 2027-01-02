"""Mette il portiere del progetto su questo Mac, con due utenti suoi e con programmi che la casa non può cambiare (ordine O38).

La prima volta, da una copia nuova di `main`, la riga la lancia Titolare:
    sudo /usr/bin/python3 -I tools/portiere_installa.py installa
Dopo ci sono i comandi:
    sudo /opt/portiere/portiere stato | accendi | spegni | si <commit intero> | giro | chiavi | togli

Che cosa fa `installa` (si può rilanciare: aggiorna tutto e non tocca chiavi, sì già dati e lavori ricordati):
- due utenti di sistema senza poteri: `_portiere`, che avrà la chiave di GitHub, e `_controllore`, che non ne ha. Si parlano
  solo con la cartella `posta`;
- in /opt/portiere, che scrive solo l'amministratore: Python, gh e le librerie, scaricati e accettati solo se l'impronta è
  quella scritta qui o nel progetto; Claude, copiato solo se ha la firma di Anthropic; il codice, preso dal commit di `main`;
- in /var/lib/portiere-progetto: le cartelle, le parole private e le impronte delle chiavi di questo Mac (mai le chiavi);
- tre servizi che ripartono da soli all'accensione. Il terzo gira con l'utente di Titolare e copia per gli altri due lo stato di
  «Ferma tutto», che loro non possono leggere: con la casa ferma, o se la copia è vecchia, non lavorano.
NON accende il portiere: senza `accendi`, che vuole le chiavi, resta tutto fermo.

Questo file parte con il Python di Apple, che è vecchio (3.9): in cima usa solo la libreria standard.
"""
from __future__ import annotations

import contextlib
import getpass
import hashlib
import io
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional

PROGETTO = "gian1191/ai-software-house"
PORTIERE, CONTROLLORE, POSTA = "_portiere", "_controllore", "_postaportiere"
NUMERI = range(360, 400)  # quelli che macOS lascia ai programmi; si prendono i primi liberi
DATI_DI_TUTTI = "var/lib"  # dell'amministratore: le due cartelle dei dati stanno qui
CASA_PROGRAMMI, DATI, DATI_CONTROLLORE = "opt/portiere", "var/lib/portiere-progetto", "var/lib/portiere-controllore"
REGISTRI, SERVIZI, ROTAZIONE = "var/log/portiere-progetto", "Library/LaunchDaemons", "etc/newsyslog.d/portiere-progetto.conf"
APPLE = "Library/Developer/CommandLineTools/usr/bin"  # il git di Apple: lo cambia solo l'amministratore
PADRONE = "padrone"  # sta per l'utente di Titolare: il nome vero si chiede al Mac
OGNI = {"giro": (PORTIERE, 600), "controllore": (CONTROLLORE, 300), "interruttore": (PADRONE, 120)}  # servizio → (utente, ogni quanti secondi)
CASA = "Ai-Software-House"  # dentro la cartella di Titolare
LAUNCHCTL = "/bin/launchctl"  # solo-mac: ok (il portiere sta sul Mac, scelta di Titolare del 30/12/2026)
CHIAVE, SCARICATA = "portiere.pem", "*.private-key.pem"  # il foglio della chiave di GitHub, e come si chiama appena scaricato
UNISCI = "com.ai-software-house.unisci"  # le unioni da sole (O37): mai insieme al portiere

# Programma → (indirizzo, impronta). Si cambiano insieme, guardando l'elenco delle impronte pubblicato accanto al file.
SCARICHI = {
    "python": ("https://github.com/astral-sh/python-build-standalone/releases/download/20260718/"
               "cpython-3.14.6%2B20260718-aarch64-apple-darwin-install_only_stripped.tar.gz",
               "5e8e0746cb0108d138f510cfbb28c4b031b9ed63bbbe3e43a34c77d4663c4fa1"),
    "gh": ("https://github.com/cli/cli/releases/download/v2.108.0/gh_2.108.0_macOS_arm64.zip",
           "1d64e18a3b08c9c22109179b4c7e71efee59851afdcf36a67f0dbedbb77dc509"),
}
LIBRERIE = ("certifi", "cffi", "charset-normalizer", "cryptography", "idna", "pycparser", "pyjwt", "python-dotenv", "requests", "urllib3")
FIRMA_CLAUDE = '=anchor apple generic and identifier "com.anthropic.claude-code" and certificate leaf[subject.OU] = "Q6L2SF6YDW"'
COMANDO = """#!/bin/bash
# I comandi di Titolare: sudo /opt/portiere/portiere stato | accendi | spegni | si <commit> | giro | chiavi | togli
cd /opt/portiere/codice || exit 1
exec /usr/bin/env -i PATH=/usr/bin:/bin:/usr/sbin:/sbin SUDO_UID="${SUDO_UID:-}" PYTHONDONTWRITEBYTECODE=1 \\
  /opt/portiere/python/bin/python3 -m tools.portiere_installa "$@"
"""


class Fermo(Exception):
    """Non si può andare avanti: la frase dice perché."""


@dataclass
class Mac:
    """Dove e come si lavora. Nelle prove `radice` è una cartella finta ed `esegui` non lancia niente."""

    radice: Path = Path("/")
    esegui: Callable[..., Any] = subprocess.run
    padrone: int = 0  # il numero di chi deve possedere i programmi: l'amministratore
    chown: Callable[..., None] = os.chown
    aspetta: Callable[[float], None] = time.sleep

    def fai(self, *comando: str, **scelte: Any) -> bytes:
        try:
            fatto = self.esegui(list(comando), **{"capture_output": True, "check": False, **scelte})
        except OSError as errore:
            raise Fermo(f"non riesco a lanciare «{Path(comando[0]).name}» ({type(errore).__name__})") from None
        if fatto.returncode != 0:
            detto = (fatto.stderr or b"").decode("utf-8", "replace").strip()[-300:]
            raise Fermo(f"«{' '.join(comando[:3])}» non è riuscito: {detto}")
        return bytes(fatto.stdout or b"")

    def riesce(self, *comando: str) -> bool:
        return self.esegui(list(comando), capture_output=True, check=False).returncode == 0

    @property
    def programmi(self) -> Path:
        return self.radice / CASA_PROGRAMMI

    @property
    def dati(self) -> Path:
        return self.radice / DATI


# --- i controlli di partenza ------------------------------------------------------------------------------------------

def _solo_di_root(mac: Mac, posto: Path) -> None:
    """`Fermo` se qualcun altro può cambiare quel posto o una delle cartelle che ci portano."""
    vero = posto.resolve()
    for pezzo in (vero, *vero.parents):
        scheda = pezzo.stat()
        if scheda.st_uid != mac.padrone or scheda.st_mode & 0o022:
            raise Fermo(f"{pezzo} lo può cambiare anche chi non è amministratore: lì il portiere non sarebbe al sicuro")
        if pezzo == mac.radice.resolve():
            break


def _versione(mac: Mac, copia: Path, chi: str) -> str:
    """Il commit da installare: la copia deve essere di questo progetto e ferma proprio su `main`."""
    def git(*domanda: str) -> str:
        return mac.fai("/usr/bin/sudo", "-u", f"#{chi}", "/usr/bin/git", "-C", str(copia), *domanda).decode().strip()

    if not re.fullmatch(rf"(https://github\.com/|git@github\.com:){re.escape(PROGETTO)}(\.git)?", git("remote", "get-url", "origin")):
        raise Fermo("questa cartella non è una copia del progetto")
    testa = git("rev-parse", "HEAD")
    if testa != git("rev-parse", "refs/remotes/origin/main"):
        raise Fermo("il portiere si installa solo da una copia nuova di main")
    return testa


# --- gli utenti -------------------------------------------------------------------------------------------------------

def _numeri(mac: Mac, elenco: str, voce: str) -> Dict[str, int]:
    righe = (riga.split() for riga in mac.fai("/usr/bin/dscl", ".", "-list", elenco, voce).decode().splitlines())
    return {riga[0]: int(riga[-1]) for riga in righe if len(riga) == 2}


def _utenti(mac: Mac) -> Dict[str, int]:
    """Fa gruppi e utenti che mancano. Dice il numero di ognuno: l'utente e il suo gruppo hanno lo stesso."""
    utenti, gruppi = _numeri(mac, "/Users", "UniqueID"), _numeri(mac, "/Groups", "PrimaryGroupID")
    presi = {*utenti.values(), *gruppi.values()}
    liberi = iter([numero for numero in NUMERI if numero not in presi])

    def crea(dove: str, voci: Dict[str, str]) -> None:
        mac.fai("/usr/bin/dscl", ".", "-create", dove)
        for nome, valore in voci.items():
            mac.fai("/usr/bin/dscl", ".", "-create", dove, nome, valore)

    for nome in (PORTIERE, CONTROLLORE, POSTA):
        if nome not in gruppi:
            numero = next(liberi, None) if nome not in utenti else utenti[nome]
            if numero is None:
                raise Fermo("non ci sono numeri liberi per gli utenti nuovi")
            gruppi[nome] = numero
            crea(f"/Groups/{nome}", {"PrimaryGroupID": str(numero), "RealName": "Portiere del progetto", "Password": "*"})
    for nome, casa in ((PORTIERE, f"/{DATI}/casa"), (CONTROLLORE, f"/{DATI_CONTROLLORE}")):
        if nome not in utenti:
            crea(f"/Users/{nome}", {"UniqueID": str(gruppi[nome]), "PrimaryGroupID": str(gruppi[nome]), "UserShell": "/usr/bin/false",
                                    "NFSHomeDirectory": casa, "RealName": "Portiere del progetto", "IsHidden": "1", "Password": "*"})
        elif utenti[nome] != gruppi[nome]:
            raise Fermo(f"l'utente {nome} c'è già, ma non è quello del portiere")
        mac.fai("/usr/sbin/dseditgroup", "-o", "edit", "-a", nome, "-t", "user", POSTA)
    return {nome: gruppi[nome] for nome in (PORTIERE, CONTROLLORE, POSTA)}


# --- i programmi ------------------------------------------------------------------------------------------------------

def _scarica(mac: Mac, nome: str) -> bytes:
    indirizzo, impronta = SCARICHI[nome]
    dati = mac.fai("/usr/bin/curl", "--fail", "--silent", "--show-error", "--location", "--proto", "=https", "--max-time", "900", indirizzo)
    if hashlib.sha256(dati).hexdigest() != impronta:
        raise Fermo(f"il file scaricato per «{nome}» non è quello giusto: non lo uso")
    return dati


def librerie(foglio: str) -> str:
    """Dal foglio delle librerie della casa, solo quelle del portiere, con le loro impronte."""
    pezzi = {pezzo.split("==")[0].lower(): pezzo for pezzo in re.split(r"\n(?=[A-Za-z0-9])", foglio) if "==" in pezzo}
    mancano = [nome for nome in LIBRERIE if "--hash=sha256:" not in pezzi.get(nome, "")]
    if mancano:
        raise Fermo(f"nel foglio delle librerie manca l'impronta di {', '.join(mancano)}")
    return "\n".join(riga for nome in LIBRERIE for riga in pezzi[nome].splitlines() if not riga.lstrip().startswith("#")) + "\n"


def _chiudi(mac: Mac, cartella: Path) -> None:
    """Tutto dell'amministratore, e nessun altro ci scrive."""
    for dove, cartelle, file in os.walk(cartella):
        for posto in (Path(dove), *(Path(dove) / nome for nome in (*cartelle, *file))):
            mac.chown(posto, mac.padrone, 0, follow_symlinks=False)
            if not posto.is_symlink():
                posto.chmod((posto.stat().st_mode | 0o444) & 0o755)


def _prepara_programmi(mac: Mac, copia: Path, versione: str, chi: str, claude: Path) -> Path:
    """La cartella nuova dei programmi, pronta accanto a quella di adesso: se qualcosa va storto quella vecchia resta."""
    nuova = mac.programmi.with_name("portiere.nuovo")
    if nuova.exists():
        shutil.rmtree(nuova)
    (nuova / "bin").mkdir(parents=True)
    nuova.chmod(0o755)
    mac.fai("/usr/bin/tar", "-xzf", "-", "-C", str(nuova), input=_scarica(mac, "python"))
    with zipfile.ZipFile(io.BytesIO(_scarica(mac, "gh"))) as pacco:
        (nuova / "bin" / "gh").write_bytes(pacco.read(next(nome for nome in pacco.namelist() if nome.endswith("/bin/gh"))))
    shutil.copyfile(claude, nuova / "bin" / "claude")
    mac.fai("/usr/bin/codesign", "--verify", "--strict", "-R", FIRMA_CLAUDE, str(nuova / "bin" / "claude"))
    codice = mac.fai("/usr/bin/sudo", "-u", f"#{chi}", "/usr/bin/git", "-C", str(copia), "archive", "--format=tar", versione, "tools", "requirements-ci.txt")
    (nuova / "codice").mkdir()
    mac.fai("/usr/bin/tar", "-xf", "-", "-C", str(nuova / "codice"), input=codice)
    (nuova / "versione.txt").write_text(versione + "\n", encoding="utf-8")
    (nuova / "portiere").write_text(COMANDO, encoding="utf-8")
    elenco = nuova / "librerie.txt"
    elenco.write_text(librerie((nuova / "codice" / "requirements-ci.txt").read_text(encoding="utf-8")), encoding="utf-8")
    for programma in ("bin/gh", "bin/claude", "portiere"):
        (nuova / programma).chmod(0o755)
    _chiudi(mac, nuova)
    mac.fai(str(nuova / "python" / "bin" / "python3"), "-I", "-m", "pip", "install", "--quiet", "--require-hashes", "--only-binary=:all:",
            "--no-deps", "--no-cache-dir", "--disable-pip-version-check", "--root-user-action=ignore", "-r", str(elenco),
            env={"PATH": "/usr/bin:/bin", "PIP_CONFIG_FILE": os.devnull, "HOME": "/var/empty"})
    _chiudi(mac, nuova)
    return nuova


# --- cartelle e servizi -----------------------------------------------------------------------------------------------

def _cartelle(mac: Mac, numeri: Dict[str, int]) -> None:
    """Chi può entrare dove. Il controllore passa per la cartella del portiere ma ci vede solo `posta`."""
    portiere, controllore, posta = (numeri[nome] for nome in (PORTIERE, CONTROLLORE, POSTA))
    for nome, utente, gruppo, modo in (
            (DATI, portiere, portiere, 0o711),
            *((f"{DATI}/{dentro}", portiere, portiere, 0o700) for dentro in ("casa", "casa/provvisori", "chiavi", "elenchi", "si")),
            (f"{DATI}/posta", portiere, posta, 0o750), (f"{DATI}/posta/biglietti", portiere, posta, 0o750),
            (f"{DATI}/posta/risposte", controllore, posta, 0o750), (f"{DATI}/interruttore", numeri[PADRONE], posta, 0o750),
            (DATI_CONTROLLORE, controllore, controllore, 0o700), (f"{DATI_CONTROLLORE}/provvisori", controllore, controllore, 0o700),
            (REGISTRI, mac.padrone, 0, 0o755)):
        cartella = mac.radice / nome
        if cartella.is_symlink():
            raise Fermo(f"{cartella} è un collegamento: non ci scrivo")
        cartella.mkdir(parents=True, exist_ok=True)
        cartella.chmod(modo)
        mac.chown(cartella, utente, gruppo, follow_symlinks=False)
    for servizio, (chi, _) in OGNI.items():
        foglio = mac.radice / REGISTRI / f"{servizio}.log"
        foglio.touch()
        foglio.chmod(0o644)
        mac.chown(foglio, numeri[chi], 0)


@contextlib.contextmanager
def _aperta(mac: Mac, cartella: Path) -> Iterator[int]:
    """La cartella aperta, un pezzo per volta, senza mai passare da un collegamento.

    `var/lib` è dell'amministratore; da lì in giù le cartelle sono dei due utenti, e uno rubato potrebbe scambiarle."""
    sopra = mac.radice / DATI_DI_TUTTI
    numero = os.open(sopra, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for pezzo in cartella.relative_to(sopra).parts:
            try:
                dentro = os.open(pezzo, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=numero)
            except OSError:
                raise Fermo(f"{cartella} non è una cartella vera: non ci scrivo") from None
            os.close(numero)
            numero = dentro
        yield numero
    finally:
        os.close(numero)


def _scrivi_chiuso(mac: Mac, file: Path, testo: str, numero: int) -> None:
    """Un foglio che legge solo il suo utente. Nasce già chiuso, e quello di prima resta finché il nuovo non è intero."""
    nuovo = f".{file.name}.nuovo"
    with _aperta(mac, file.parent) as qui:  # da qui in poi vale questa cartella, anche se qualcuno ne cambia il nome
        with contextlib.suppress(FileNotFoundError):
            os.unlink(nuovo, dir_fd=qui)
        with os.fdopen(os.open(nuovo, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=qui), "w", encoding="utf-8") as foglio:
            foglio.write(testo)
            mac.chown(foglio.fileno(), numero, numero)  # il foglio aperto, non il nome: la cartella è di un altro utente
        os.replace(nuovo, file.name, src_dir_fd=qui, dst_dir_fd=qui)


def elenchi() -> str:
    """Parole private e impronte delle chiavi di questo Mac. Gira con l'utente di Titolare, che è l'unico a poterle leggere."""
    from tools import giri_da_oracle

    return json.dumps(giri_da_oracle.fagotto_del_mac("0"), ensure_ascii=False)


def _leggi_elenchi(mac: Mac, programmi: Path, chi: str) -> str:
    return mac.fai("/usr/bin/sudo", "-H", "-u", f"#{chi}", "/usr/bin/env", "PYTHONDONTWRITEBYTECODE=1",
                   str(programmi / "python" / "bin" / "python3"), "-m", "tools.portiere_installa", "elenchi", cwd=str(programmi / "codice")).decode()


def _metti_elenchi(mac: Mac, testo: str, numeri: Dict[str, int]) -> None:
    fagotto, mio = json.loads(testo), numeri[PORTIERE]
    _scrivi_chiuso(mac, mac.dati / "dal-mac.json", testo, mio)
    _scrivi_chiuso(mac, mac.dati / "casa-vera.txt", fagotto["casa"] + "\n", mio)
    for nome, elenco in fagotto["elenchi"].items():
        _scrivi_chiuso(mac, mac.dati / "elenchi" / Path(nome).name, elenco + "\n", mio)


def ambiente(utente: str) -> Dict[str, str]:
    """Le voci con cui girano i due utenti nuovi. Nessun segreto: il foglio del servizio lo leggono tutti."""
    casa = f"/{DATI}/casa" if utente == PORTIERE else f"/{DATI_CONTROLLORE}"
    return {"PATH": f"/{CASA_PROGRAMMI}/bin:/{APPLE}:/usr/bin:/bin:/usr/sbin:/sbin", "HOME": casa, "TMPDIR": f"{casa}/provvisori", "LANG": "it_IT.UTF-8",
            "PUBBLICO_GIRO_CARTELLA": f"/{DATI}/elenchi", "PYTHONDONTWRITEBYTECODE": "1", "DISABLE_AUTOUPDATER": "1"}


def _riga(servizio: str) -> List[str]:
    return [f"/{CASA_PROGRAMMI}/python/bin/python3", "-m", "tools.portiere_installa", "corri", servizio]


def _nome(servizio: str) -> str:
    return f"com.ai-software-house.portiere-{servizio}"


def foglio_servizio(servizio: str, nome: str, casa: Path) -> bytes:
    """`nome` e `casa` sono di Titolare: servono solo al servizio che copia l'interruttore."""
    utente, ogni = OGNI[servizio]
    registro = f"/{REGISTRI}/{servizio}.log"
    voci: Dict[str, Any] = {
        "Label": _nome(servizio), "ProgramArguments": _riga(servizio), "WorkingDirectory": f"/{CASA_PROGRAMMI}/codice",
        "UserName": utente, "InitGroups": True, "Umask": 0o027, "EnvironmentVariables": ambiente(utente),
        "StartInterval": ogni, "RunAtLoad": True, "ProcessType": "Background", "StandardOutPath": registro, "StandardErrorPath": registro}
    if utente == PADRONE:
        runs = f"{casa}/{CASA}/runs"  # WatchPaths: appena si preme il pulsante parte subito, senza aspettare il suo turno
        voci.update(ProgramArguments=[*_riga(servizio), runs], UserName=nome, WatchPaths=[f"{runs}/ferma-tutto.txt"],
                    EnvironmentVariables={"PATH": "/usr/bin:/bin", "HOME": str(casa), "PYTHONDONTWRITEBYTECODE": "1"})
    return plistlib.dumps(voci)


def _spegni_servizi(mac: Mac) -> None:
    for servizio in OGNI:
        if mac.riesce(LAUNCHCTL, "print", f"system/{_nome(servizio)}"):
            mac.fai(LAUNCHCTL, "bootout", f"system/{_nome(servizio)}")
            for _ in range(60):  # si ferma con calma: riaccenderlo troppo presto dà errore
                if not mac.riesce(LAUNCHCTL, "print", f"system/{_nome(servizio)}"):
                    break
                mac.aspetta(1)
            else:
                raise Fermo(f"il servizio «{servizio}» non si ferma")


def _accendi_servizi(mac: Mac, nome: str, casa: Path) -> None:
    for servizio in OGNI:
        foglio = mac.radice / SERVIZI / f"{_nome(servizio)}.plist"
        foglio.write_bytes(foglio_servizio(servizio, nome, casa))
        foglio.chmod(0o644)
        mac.chown(foglio, mac.padrone, 0)
        mac.fai(LAUNCHCTL, "bootstrap", "system", str(foglio))


def _scambia(mac: Mac, nuova: Path) -> None:
    vecchia = mac.programmi.with_name("portiere.vecchio")
    if vecchia.exists():
        shutil.rmtree(vecchia)
    if mac.programmi.exists():
        mac.programmi.rename(vecchia)
    nuova.rename(mac.programmi)
    if vecchia.exists():
        shutil.rmtree(vecchia)


def installa(mac: Mac, copia: Path, chi: str, casa: Path) -> str:
    """Prima tutto ciò che può andare storto, poi i servizi: fermarsi a metà lascia il portiere di prima, o nessuno."""
    for posto in (APPLE, CASA_PROGRAMMI.split("/")[0], "var/lib", SERVIZI):
        _solo_di_root(mac, mac.radice / posto)
    claude = casa / ".local/bin/claude"
    if not claude.is_file():
        raise Fermo("non trovo Claude nella cartella di Titolare")
    nome = mac.fai("/usr/bin/id", "-un", chi).decode().strip()
    versione = _versione(mac, copia, chi)
    nuova = _prepara_programmi(mac, copia, versione, chi, claude)
    testo = _leggi_elenchi(mac, nuova, chi)
    numeri = {**_utenti(mac), PADRONE: int(chi)}
    _spegni_servizi(mac)  # da qui nessuno dei due utenti lavora: le loro cartelle si possono toccare da amministratore
    _cartelle(mac, numeri)
    _metti_elenchi(mac, testo, numeri)
    _scambia(mac, nuova)
    rotazione = mac.radice / ROTAZIONE
    rotazione.write_text("".join(f"/{REGISTRI}/{servizio}.log {nome if utente == PADRONE else utente}:wheel 644 3 1024 * N\n"
                                 for servizio, (utente, _) in OGNI.items()), encoding="utf-8")
    rotazione.chmod(0o644)
    _accendi_servizi(mac, nome, casa)
    return f"Installato dalla versione {versione[:8]} di main. " + _stato(mac)


# --- i comandi dopo ---------------------------------------------------------------------------------------------------

def _come(mac: Mac, utente: str, *parole: str) -> str:
    """Un comando del portiere, lanciato dal suo utente e non dall'amministratore."""
    voci = [f"{nome}={valore}" for nome, valore in ambiente(utente).items()]
    return mac.fai("/usr/bin/sudo", "-u", utente, "/usr/bin/env", "-i", *voci, *_riga(parole[0]), *parole[1:],
                   cwd=str(mac.programmi / "codice")).decode().strip()


def _stato(mac: Mac) -> str:
    pezzi = [_come(mac, PORTIERE, "stato")]
    for servizio in OGNI:
        vivo = mac.riesce(LAUNCHCTL, "print", f"system/{_nome(servizio)}")
        pezzi.append(f"Servizio «{servizio}»: {'al suo posto' if vivo else 'MANCA'}.")
    fogli = {"chiave di GitHub": mac.dati / "chiavi" / CHIAVE, "Telegram": mac.dati / "chiavi/telegram.json",
             "gettone di Claude": mac.radice / DATI_CONTROLLORE / "claude.json"}
    pezzi.append("Chiavi: " + ", ".join(f"{nome} {'sì' if foglio.is_file() else 'no'}" for nome, foglio in fogli.items()) + ".")
    return "\n".join(pezzi)


def _accendi(mac: Mac, chi: str) -> str:
    if mac.riesce(LAUNCHCTL, "print", f"gui/{chi}/{UNISCI}"):
        raise Fermo("le unioni da sole (O37) sono accese: prima si spengono quelle, mai tutti e due insieme")
    return _come(mac, PORTIERE, "accendi")


def chiavi(mac: Mac, scaricati: Path, chiedi: Callable[[str], str] = input, nascosto: Callable[[str], str] = getpass.getpass) -> str:
    """Mette le chiavi, una per volta. Invio vuoto = quella resta com'è. Non si vedono mentre si scrivono e non passano da una riga."""
    numeri, fatte = _numeri(mac, "/Users", "UniqueID"), []
    if PORTIERE not in numeri or CONTROLLORE not in numeri:
        raise Fermo("il portiere non è installato")
    if numero := chiedi("Numero dell'App di GitHub del portiere (App ID): ").strip():
        fogli = sorted(scaricati.glob(SCARICATA), key=lambda foglio: foglio.stat().st_mtime)
        if not re.fullmatch(r"[0-9]+", numero) or not fogli:
            raise Fermo("il numero ha solo cifre, e la chiave dell'App deve essere fra i file scaricati")
        _scrivi_chiuso(mac, mac.dati / "chiavi" / CHIAVE, fogli[-1].read_text(encoding="utf-8"), numeri[PORTIERE])
        _scrivi_chiuso(mac, mac.dati / "chiavi/portiere.txt", numero + "\n", numeri[PORTIERE])
        fatte.append(f"chiave di GitHub (ora butta {fogli[-1].name} dai file scaricati)")
    if gettone := nascosto("Gettone di Claude per il controllore, da «claude setup-token» (non si vede): ").strip():
        _scrivi_chiuso(mac, mac.radice / DATI_CONTROLLORE / "claude.json", json.dumps({"CLAUDE_CODE_OAUTH_TOKEN": gettone}), numeri[CONTROLLORE])
        fatte.append("gettone di Claude")
    if gettone := nascosto("Chiave del bot di Telegram (non si vede): ").strip():
        voci = {"TELEGRAM_BOT_TOKEN": gettone, "TELEGRAM_CHAT_ID": chiedi("Numero della chat di Telegram: ").strip()}
        _scrivi_chiuso(mac, mac.dati / "chiavi/telegram.json", json.dumps(voci), numeri[PORTIERE])
        fatte.append("Telegram")
    return f"Messe: {', '.join(fatte) or 'nessuna'}. Il portiere resta com'era: per accenderlo serve «accendi»."


def togli(mac: Mac) -> str:
    """Via servizi e programmi. Restano i dati, le chiavi e i due utenti: così si può rimettere."""
    _spegni_servizi(mac)
    for servizio in OGNI:
        (mac.radice / SERVIZI / f"{_nome(servizio)}.plist").unlink(missing_ok=True)
    (mac.radice / ROTAZIONE).unlink(missing_ok=True)
    if mac.programmi.exists():
        shutil.rmtree(mac.programmi)
    return f"Portiere tolto: non entra più niente da lì. Restano le chiavi e i ricordi, in /{DATI} e /{DATI_CONTROLLORE}."


def copia_interruttore(runs: Path, dove: Path) -> None:
    """Con l'utente di Titolare: scrive lo stato di «Ferma tutto» dove i due utenti lo leggono. Se non trova la casa dice «fermo»."""
    from tools import ferma_tutto

    fermo = ferma_tutto.motivo(runs) if runs.is_dir() else "non trovo la casa"
    quando = ferma_tutto.da_quando(runs)
    ferma_tutto._scrivi(dove, f"{ferma_tutto.SPENTO} {quando}\n" if fermo else f"{ferma_tutto.ACCESO}\n")


def corri(argv: List[str], radice: Path = Path("/")) -> int:
    """Quello che lanciano i servizi: legge il segreto del suo utente, se c'è, e chiama il portiere."""
    from tools import portiere_progetto

    os.umask(0o027)
    if argv[0] == "interruttore":
        copia_interruttore(Path(argv[1]), radice / DATI / portiere_progetto.INTERRUTTORE)
        return 0
    foglio = radice / DATI_CONTROLLORE / "claude.json" if argv == ["controllore"] else radice / DATI / "chiavi/telegram.json"
    with contextlib.suppress(FileNotFoundError):
        os.environ.update(json.loads(foglio.read_text(encoding="utf-8")))
    return portiere_progetto.main(argv, radice / DATI)


def _azione(argv: List[str], mac: Mac, chi: str, casa: Callable[[str], Path]) -> str:
    if not re.fullmatch(r"[1-9][0-9]*", chi):
        raise Fermo("va lanciato con sudo, dal tuo utente")
    if argv == ["installa"]:
        return installa(mac, Path(__file__).resolve().parent.parent, chi, casa(chi))
    if argv == ["chiavi"]:
        return chiavi(mac, casa(chi) / "Downloads")
    if argv == ["togli"]:
        return togli(mac)
    if argv == ["stato"]:
        return _stato(mac)
    if argv == ["accendi"]:
        return _accendi(mac, chi)
    if argv in (["spegni"], ["giro"]) or len(argv) == 2 and argv[0] == "si":
        return _come(mac, PORTIERE, *argv)
    raise Fermo("comandi: installa, stato, accendi, spegni, si <commit intero>, giro, chiavi, togli")


def _casa_di(chi: str) -> Path:
    import pwd

    return Path(pwd.getpwuid(int(chi)).pw_dir)


def main(argv: Optional[List[str]] = None, mac: Optional[Mac] = None, sistema: str = sys.platform) -> int:
    parole = sys.argv[1:] if argv is None else argv
    if parole == ["elenchi"]:
        print(elenchi())
        return 0
    if parole[:1] == ["corri"]:
        return corri(parole[1:])
    try:
        if sistema != "darwin":  # solo-mac: ok (il portiere sta sul Mac, scelta di Titolare del 30/12/2026)
            raise Fermo("il portiere si installa solo sul Mac")
        if mac is None and os.geteuid() != 0:
            raise Fermo("serve sudo")
        print(_azione(parole, mac or Mac(), os.environ.get("SUDO_UID", ""), _casa_di))
    except (Fermo, OSError, ValueError, KeyError) as errore:
        print(f"NON FATTO: {errore}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
