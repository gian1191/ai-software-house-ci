"""La porta d'uscita della macchina Oracle: si parla solo con i siti di un elenco (ordine O52).

Comandi di Titolare, da amministratore (sudo), sulla copia installata in /opt/siti-permessi:
    siti_permessi.py installa           la prima volta: accende in «solo avviso», niente viene fermato
    siti_permessi.py chiudi             ferma i siti fuori elenco, per prova: dopo 5 minuti torna «solo avviso» da sola
    siti_permessi.py conferma           da un collegamento NUOVO: si entra ancora, quindi resta chiusa
    siti_permessi.py avviso             torna a «solo avviso»
    siti_permessi.py metti <nome> [http] [solo:chi,chi] <perché>      aggiunge un sito all'elenco
    siti_permessi.py togli <nome>       toglie un sito dall'elenco
    siti_permessi.py spegni             toglie tutto (solo in emergenza)
Per tutti: `stato`. Per la macchina: `regole`, `servi`, `avvisa`, `torna`.

Come funziona:
- le regole di rete di Ubuntu (nft) mandano ogni collegamento in uscita, di ogni utente e di ogni contenitore, a un
  portiere. Il portiere legge il NOME del sito nel primo messaggio, lo cerca nell'elenco e apre lui il collegamento verso
  l'indirizzo che trova lui. Chi chiama un indirizzo senza nome non passa;
- anche le domande «che indirizzo ha questo nome?» passano di qui: se no il codice uscirebbe nascosto lì dentro;
- l'elenco sta in /etc/siti-permessi e lo scrive solo l'amministratore. Se manca o è rovinato non esce più niente;
- chi entra non è toccato: le risposte a chi si collega da fuori passano sempre.

Che cosa NON protegge: chi comanda tutta la macchina (root) può togliere le regole; e un sito dell'elenco che accetta file
da chiunque (GitHub, Telegram) resta una strada per chi ci ha un conto suo.
"""
from __future__ import annotations

import asyncio
import contextlib
import http.client
import ipaddress
import json
import os
import pwd
import re
import secrets
import socket
import ssl
import stat
import struct
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

UTENTE = "siti-permessi"
PROGRAMMA = Path("/opt/siti-permessi/siti_permessi.py")
CARTELLA = Path("/etc/siti-permessi")       # la scrive solo l'amministratore
FERMATI = Path("/var/lib/siti-permessi/fermati.json")       # lo scrive il portiere
AVVISATI = Path("/var/lib/siti-permessi-avvisi/avvisati.json")  # lo scrive chi manda gli avvisi
ELENCO, MODO, RETE = "elenco.txt", "modo.json", "rete.txt"
AVVISO, CHIUSO = "avviso", "chiuso"
PADRONE = 0                 # di chi devono essere i fogli: root

_A_CHI = getattr(socket, "IP_PKTINFO", 8)    # «dimmi a quale indirizzo è arrivato»; Python 3.12 non ha il nome
PORTA_TLS, PORTA_WEB, PORTA_ALTRO, PORTA_NOMI = 3181, 3182, 3183, 3184
ATTESA = 10                 # secondi: per il primo messaggio, per aprire, per una domanda sui nomi
PRIMO_MASSIMO = 65536       # byte del primo messaggio
PROVA = 300                 # secondi: poi la porta chiusa e non confermata torna «solo avviso»
GIORNO, ORA = 86400, 3600
VOCI_MASSIME = 200          # siti fermati tenuti a mente
SEGNO = {AVVISO: 0x51000000, CHIUSO: 0x52000000}  # marca i collegamenti già accettati, diversa per ogni modo
PORTACHIAVI, PORTA_PORTACHIAVI = Path("/run/portachiavi/porta.sock"), 3101
PROVATI = ("api.anthropic.com", "api.github.com")  # «conferma» vuole che rispondano: se no Claude resta fuori
CONTENITORI, SCONOSCIUTO = "contenitori", "sconosciuto"
TROPPI = "altri siti"
SENZA_NOME = "indirizzo senza nome"
# nomi della rete di casa: non escono e non fanno avviso
DI_CASA = (".arpa", ".local", ".internal", ".localdomain", ".home", ".lan", ".oraclevcn.com", ".ts.net")

_NOME = re.compile(r"(?=.{4,253}$)(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]")

# L'elenco di partenza. Una riga = nome, [http] se serve anche senza lucchetto, [solo:chi], # perché.
# «no nome» = fuori elenco ma si sa già: fermato senza avviso.
DI_PARTENZA = "\n".join((
    "# Siti con cui questa macchina può parlare (ordine O52). Lo cambia solo l'amministratore.",
    "# --- Claude che lavora qui",
    "api.anthropic.com # Claude: domande e collegamento dal telefono",
    "claude.ai # Claude: accesso",
    "platform.claude.com # Claude: rinnovo dell'accesso",
    "downloads.claude.ai # Claude: aggiornamenti",
    "no http-intake.logs.us5.datadoghq.com # conteggi facoltativi di Claude: funziona anche senza",
    "no browser-intake-us5-datadoghq.com # segnalazioni facoltative di Claude: funziona anche senza",
    "# --- il progetto, i giri pubblici e i controlli",
    "github.com # il codice del progetto",
    "api.github.com # richieste di unione e giri",
    "codeload.github.com # scaricare un progetto intero",
    "raw.githubusercontent.com # leggere un file di un progetto",
    "objects.githubusercontent.com # programmi pubblicati su GitHub",
    "release-assets.githubusercontent.com # programmi pubblicati su GitHub",
    *(f"productionresultssa{n}.blob.core.windows.net # registri dei giri di GitHub" for n in range(20)),
    "sonarcloud.io # controllo della qualità",
    "pypi.org # librerie di Python",
    "files.pythonhosted.org # librerie di Python",
    "registry.npmjs.org # librerie di Node",
    "# --- la casa",
    "api.telegram.org solo:casa,portachiavi # avvisi a Titolare",
    "image.pollinations.ai solo:casa # immagini gratuite (tools/imagegen.py)",
    "www.youtube.com solo:casa # ricerca nei video",
    "youtube.com solo:casa # ricerca nei video",
    "m.youtube.com solo:casa # ricerca nei video",
    "i.ytimg.com solo:casa # copertine dei video",
    "*.googlevideo.com solo:casa # audio dei video",
    "# --- i modelli: ci parla solo FreeLLMAPI, dal suo contenitore",
    "generativelanguage.googleapis.com solo:contenitori # modelli di Google",
    "integrate.api.nvidia.com solo:contenitori # modelli di NVIDIA",
    "ai.api.nvidia.com solo:contenitori # immagini di NVIDIA",
    "api.cloudflare.com solo:contenitori # modelli di Cloudflare",
    "api.cohere.com solo:contenitori # modelli di Cohere",
    "api.cohere.ai solo:contenitori # modelli di Cohere",
    "api.groq.com solo:contenitori # modelli di Groq",
    "openrouter.ai solo:contenitori # modelli di OpenRouter",
    "# --- aggiornamenti della macchina: solo il sistema",
    "ports.ubuntu.com http solo:root,_apt # aggiornamenti di Ubuntu",
    "*.clouds.ports.ubuntu.com http solo:root,_apt # aggiornamenti di Ubuntu, copia dentro Oracle",
    "esm.ubuntu.com solo:root,_apt # aggiornamenti di sicurezza di Ubuntu",
    "ntp.ubuntu.com solo:root # l'ora giusta",
    "no motd.ubuntu.com # notizie di Ubuntu: non servono",
    "api.snapcraft.io solo:root # aggiornamenti dei programmi snap (Tailscale)",
    "*.snapcraftcontent.com solo:root # aggiornamenti dei programmi snap (Tailscale)",
    "*.tailscale.com http solo:root # la rete privata da cui entra Titolare",
    "registry-1.docker.io solo:root # immagini dei contenitori",
    "auth.docker.io solo:root # immagini dei contenitori",
    "production.cloudflare.docker.com solo:root # immagini dei contenitori",
    "ghcr.io solo:root # immagine di FreeLLMAPI",
    "pkg-containers.githubusercontent.com solo:root # immagine di FreeLLMAPI",
)) + "\n"


class Rifiuto(RuntimeError):
    """Il programma dice di no, con il motivo a parole."""


def _registra(testo: str) -> None:
    print(testo, flush=True)


# --- i fogli dell'amministratore --------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Voce:
    nome: str                       # «*.nome» vale per tutto ciò che sta sotto quel nome
    perche: str
    http: bool = False
    solo: frozenset[str] = frozenset()  # vuoto = tutti
    no: bool = False


def _leggi_foglio(foglio: Path, massimo: int = 1 << 20) -> str:
    """Solo un file vero, del padrone giusto, che gli altri non possono scrivere. Un tubo non blocca chi legge."""
    numero = os.open(foglio, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
    with os.fdopen(numero, encoding="utf-8") as aperto:
        dati = os.fstat(numero)
        if not stat.S_ISREG(dati.st_mode) or dati.st_size > massimo:
            raise Rifiuto(f"{foglio.name} non è un foglio normale")
        if dati.st_uid != PADRONE or dati.st_mode & 0o022:
            raise Rifiuto(f"{foglio.name} lo può scrivere qualcuno che non è l'amministratore")
        return aperto.read()


def nome_buono(testo: str) -> str:
    """Il nome scritto sempre allo stesso modo, o "" se non è il nome di un sito (un indirizzo di numeri non lo è)."""
    nome = testo.lower().removesuffix(".")
    return nome if _NOME.fullmatch(nome) else ""


def leggi_riga(riga: str) -> Voce | None:
    """Una riga dell'elenco. None se è vuota o solo di commento; Rifiuto se è scritta male."""
    dati, _, perche = riga.partition("#")
    parole = dati.split()
    if not parole:
        return None
    no = parole[0] == "no"
    nome, *altro = parole[no:] or [""]
    http, solo = False, frozenset[str]()
    for parola in altro:
        if parola == "http":
            http = True
        elif re.fullmatch(r"solo:[a-z_][a-z0-9_-]*(,[a-z_][a-z0-9_-]*)*", parola):
            solo = frozenset(parola[5:].split(","))
        else:
            raise Rifiuto(f"parola sconosciuta nell'elenco: {parola[:40]}")
    # «*.com» aprirebbe mezzo mondo: sotto l'asterisco servono almeno due pezzi
    if not nome or nome_buono(nome.removeprefix("*.")) != nome.removeprefix("*."):
        raise Rifiuto(f"nome scritto male nell'elenco: {nome[:60]}")
    if not perche.strip():
        raise Rifiuto(f"nell'elenco manca il perché di {nome}")
    return Voce(nome, perche.strip(), http, solo, no)


def leggi_testo(testo: str) -> dict[str, Voce]:
    """Tutto l'elenco. Una riga sola sbagliata lo rende rovinato: meglio chiuso che mezzo letto."""
    voci: dict[str, Voce] = {}
    for riga in testo.splitlines():
        voce = leggi_riga(riga)
        if voce is not None:
            if voce.nome in voci:
                raise Rifiuto(f"nell'elenco c'è due volte {voce.nome}")
            voci[voce.nome] = voce
    if not voci:
        raise Rifiuto("l'elenco è vuoto")
    return voci


def leggi_elenco(cartella: Path) -> dict[str, Voce]:
    try:
        return leggi_testo(_leggi_foglio(cartella / ELENCO))
    except (OSError, ValueError) as errore:
        raise Rifiuto(f"l'elenco non si legge ({type(errore).__name__})") from None


def trova(voci: dict[str, Voce], nome: str) -> Voce | None:
    """La riga che parla di questo nome: prima quella precisa, poi gli asterischi dal più stretto al più largo."""
    if nome in voci:
        return voci[nome]
    pezzi = nome.split(".")
    return next((voci[f"*.{sotto}"] for n in range(1, len(pezzi)) if f"*.{(sotto := '.'.join(pezzi[n:]))}" in voci), None)


def leggi_modo(cartella: Path) -> dict[str, Any]:
    """«solo avviso» o «chiuso». Se il foglio manca o è rovinato vale chiuso."""
    with contextlib.suppress(OSError, ValueError, Rifiuto):
        dato = json.loads(_leggi_foglio(cartella / MODO))
        if isinstance(dato, dict) and dato.get("modo") in SEGNO and isinstance(dato.get("prova", 0), (int, float)):
            return {"modo": dato["modo"], "prova": dato.get("prova", 0), "motivo": str(dato.get("motivo", ""))}
    return {"modo": CHIUSO, "prova": 0, "motivo": ""}


def leggi_dns(cartella: Path) -> str:
    """Chi sa gli indirizzi dei siti, scritto nel foglio dell'amministratore. "" se manca o è strano: allora non esce niente.

    Vale solo un indirizzo della rete interna (quella che non esce mai dalla macchina di Oracle): mai uno di internet.
    """
    with contextlib.suppress(OSError, ValueError, Rifiuto):
        indirizzo = ipaddress.IPv4Address(_leggi_foglio(cartella / RETE, 100).strip())
        return str(indirizzo) if indirizzo.is_link_local else ""
    return ""


def dns_del_sistema(foglio: Path = Path("/run/systemd/resolve/resolv.conf")) -> str:
    """Solo per «installa»: l'indirizzo che la rete di Oracle ha dato alla macchina. Deve essercene uno solo."""
    trovati = set()
    for riga in foglio.read_text(encoding="utf-8").splitlines():
        parola, _, valore = riga.partition(" ")
        with contextlib.suppress(ValueError):
            if parola == "nameserver" and (indirizzo := ipaddress.IPv4Address(valore.strip())).is_link_local:
                trovati.add(str(indirizzo))
    if len(trovati) != 1:
        raise Rifiuto("non capisco chi dà i nomi dei siti a questa macchina: non cambio niente. Dillo a Claude")
    return trovati.pop()


def _scrivi(foglio: Path, testo: str) -> None:
    """Tutto o niente: chi legge trova il foglio vecchio o quello nuovo, mai mezzo."""
    provvisorio = foglio.with_name(f".{foglio.name}.{secrets.token_hex(4)}")
    provvisorio.write_text(testo, encoding="utf-8")
    provvisorio.chmod(0o644)
    provvisorio.replace(foglio)


# --- le regole di rete ------------------------------------------------------------------------------------------------

def testo_regole(modo: str, portiere: int, orologio: int | None, dns: str) -> str:
    """Le regole per nft: si cambiano tutte insieme, senza un momento scoperto.

    Il segno 0x80000 lo mette Tailscale ai suoi collegamenti, e può metterlo solo chi è amministratore.
    La rete interna di Oracle (disco, ora, dati della macchina) si ricava da `dns`: non è internet. Se `dns` manca si chiude
    sempre: restano l'ingresso, Tailscale e, solo per root, il disco.
    """
    modo = modo if dns else CHIUSO
    chiuso = modo == CHIUSO
    dentro = str(ipaddress.ip_network(f"{dns}/16", strict=False)) if dns else ""
    passa = f"ct mark set ct mark and 0x00ffffff or {SEGNO[modo]:#x} accept"
    registro = 'limit rate 10/minute burst 20 packets log prefix "siti-permessi: "'
    resto = [registro, "reject"] if chiuso else [registro, passa]
    porte = f"{{ {PORTA_TLS}, {PORTA_WEB}, {PORTA_ALTRO}, {PORTA_NOMI} }}"
    righe = [
        "add table inet siti_permessi", "delete table inet siti_permessi", "table inet siti_permessi {",
        " counter tailscale { }",
        " chain devia {",
        "  meta nfproto ipv6 return",
        "  fib daddr type != unicast return",
        f"  udp dport 53 redirect to :{PORTA_NOMI}",
        *([f"  meta skuid 0 ip daddr {dentro} return", f"  ip daddr {dentro} tcp dport 3260 return",
           f"  ip daddr {dns} udp dport {{ 67, 123 }} return"] if dns else ["  meta skuid 0 tcp dport 3260 return"]),
        *([f"  meta skuid {orologio} udp dport 123 return"] if orologio is not None else []),
        f"  tcp dport 443 redirect to :{PORTA_TLS}",
        f"  tcp dport 80 redirect to :{PORTA_WEB}",
        f"  meta l4proto tcp redirect to :{PORTA_ALTRO}",
        *([f"  meta l4proto udp {registro}", f"  meta l4proto udp redirect to :{PORTA_ALTRO}"] if chiuso else []),
        " }",
        " chain nomi_uscita {",
        "  type nat hook output priority -110; policy accept;",
        f"  meta skuid {portiere} return",
        "  meta skuid 0 meta mark and 0xff0000 == 0x80000 return",
        '  oifname "docker0" return', '  oifname "br-*" return',
        '  meta skuid 0 oifname "tailscale0" udp dport != 53 return',
        '  meta skuid 0 oifname "tailscale0" meta l4proto tcp return',
        "  jump devia",
        " }",
        " chain nomi_contenitori {",
        "  type nat hook prerouting priority -110; policy accept;",
        '  fib daddr oifname "docker0" return', '  fib daddr oifname "br-*" return',
        '  iifname "docker0" jump devia', '  iifname "br-*" jump devia',  # solo i contenitori: chi bussa da fuori no
        " }",
        " chain entra {",
        "  type filter hook input priority 10; policy accept;",
        '  iifname "lo" accept', "  ct status dnat accept",
        f"  tcp dport {porte} drop", f"  udp dport {porte} drop",
        " }",
        " chain esce {",
        "  type filter hook output priority 10; policy drop;",
        "  ct state invalid drop",
        "  ct direction reply accept",
        "  meta l4proto { icmp, ipv6-icmp } ct state related accept",
        "  fib daddr type local accept",
        '  oifname "docker0" accept', '  oifname "br-*" accept',
        f"  ct mark and 0xff000000 == {SEGNO[modo]:#x} accept",
        f"  meta skuid 0 meta mark and 0xff0000 == 0x80000 counter name tailscale {passa}",
        f'  meta skuid 0 oifname "tailscale0" {passa}',
        *([f"  meta skuid {portiere} tcp dport {{ 80, 443 }} {passa}"] if chiuso else [f"  meta skuid {portiere} {passa}"]),
        *([f"  meta skuid {portiere} ip daddr {dns} udp dport 53 {passa}", f"  meta skuid 0 ip daddr {dentro} {passa}",
           f"  ip daddr {dentro} tcp dport 3260 {passa}", f"  ip daddr {dns} udp dport {{ 67, 123 }} {passa}"]
          if dns else [f"  meta skuid 0 tcp dport 3260 {passa}"]),
        "  ip daddr 255.255.255.255 udp sport 68 udp dport 67 accept",
        *([f"  meta skuid {orologio} udp dport 123 {passa}"] if orologio is not None else []),
        "  icmpv6 type { nd-router-solicit, nd-neighbor-solicit, nd-neighbor-advert, mld-listener-report, mld2-listener-report } accept",
        "  fib daddr type { broadcast, multicast } drop",
        *(f"  {riga}" for riga in resto),
        " }",
        " chain attraversa {",
        "  type filter hook forward priority 10; policy drop;",
        "  ct state invalid drop",
        "  ct direction reply accept",
        "  meta l4proto { icmp, ipv6-icmp } ct state related accept",
        '  oifname "docker0" accept', '  oifname "br-*" accept',
        f"  ct mark and 0xff000000 == {SEGNO[modo]:#x} accept",
        *(f"  {riga}" for riga in resto),
        " }",
        "}", ""]
    return "\n".join(righe)


def _uid(nome: str) -> int | None:
    try:
        return pwd.getpwnam(nome).pw_uid
    except KeyError:
        return None


# Le regole già presenti di Oracle rifiutano chi bussa da un contenitore: queste fanno passare solo ciò che nft ha
# appena mandato al portiere, e solo sulle sue porte.
_PASSAGGI = tuple(["INPUT", "-p", tipo, "-m", "conntrack", "--ctstate", "DNAT", "-m", "multiport", "--dports", porte, "-j", "ACCEPT"]
                  for tipo, porte in (("tcp", f"{PORTA_TLS},{PORTA_WEB},{PORTA_ALTRO}"), ("udp", f"{PORTA_ALTRO},{PORTA_NOMI}")))


def metti_regole(cartella: Path, modo: str, esegui=subprocess.run, uid=None) -> None:
    uid = uid or _uid
    portiere = uid(UTENTE)
    if portiere is None:
        raise Rifiuto(f"manca l'utente «{UTENTE}»: serve «installa»")
    esegui(["/usr/sbin/nft", "-f", "-"], input=testo_regole(modo, portiere, uid("systemd-timesync"), leggi_dns(cartella)), text=True, check=True)
    for regola in _PASSAGGI:
        if esegui(["/usr/sbin/iptables", "-w", "-C", *regola], capture_output=True, check=False).returncode:
            esegui(["/usr/sbin/iptables", "-w", "-I", *regola], check=True)


# --- leggere il nome nel primo messaggio ------------------------------------------------------------------------------

def nome_tls(dati: bytes) -> str | None:
    """Il nome scritto nel primo messaggio con il lucchetto. None = serve altro testo; "" = nome assente o strano."""
    messaggio, posto = b"", 0
    while len(messaggio) < 4 or len(messaggio) < 4 + int.from_bytes(messaggio[1:4]):
        testata = dati[posto:posto + 5]
        if testata[:1] not in (b"", b"\x16") or messaggio[:1] not in (b"", b"\x01"):
            return ""
        if len(testata) < 5:
            return None
        lungo = int.from_bytes(testata[3:5])
        pezzo = dati[posto + 5:posto + 5 + lungo]
        if not lungo:
            return ""
        if len(pezzo) < lungo:
            return None
        messaggio, posto = messaggio + pezzo, posto + 5 + lungo
    try:
        return _nome_nel_saluto(messaggio[4:4 + int.from_bytes(messaggio[1:4])]) if messaggio[0] == 1 else ""
    except (IndexError, struct.error, UnicodeDecodeError):
        return ""


def _nome_nel_saluto(saluto: bytes) -> str:
    posto = 34                                                          # versione e numeri a caso
    posto += 1 + saluto[posto]                                          # numero della sessione
    posto += 2 + struct.unpack_from("!H", saluto, posto)[0]             # cifrari
    posto += 1 + saluto[posto]                                          # compressioni
    fine = posto + 2 + struct.unpack_from("!H", saluto, posto)[0]
    posto += 2
    nomi = []
    while posto < fine:
        tipo, lungo = struct.unpack_from("!HH", saluto, posto)
        if tipo == 0:
            totale, specie, quanto = struct.unpack_from("!HBH", saluto, posto + 4)
            if specie or totale != quanto + 3 or lungo != totale + 2:
                return ""
            nomi.append(saluto[posto + 9:posto + 9 + quanto].decode("ascii"))
        posto += 4 + lungo
    return nome_buono(nomi[0]) if len(nomi) == 1 else ""


def nome_web(dati: bytes) -> str | None:
    """Il nome nella riga «Host» di una domanda senza lucchetto. None = serve altro testo; "" = assente o strano."""
    testate, finite, _ = dati.partition(b"\r\n\r\n")
    if not finite:
        return None
    nomi = [riga.split(b":", 1)[1].strip().decode("latin-1") for riga in testate.split(b"\r\n")[1:] if riga.lower().startswith(b"host:")]
    return nome_buono(nomi[0].removesuffix(":80")) if len(nomi) == 1 else ""


# --- le domande sui nomi ----------------------------------------------------------------------------------------------

def leggi_domanda(dati: bytes) -> tuple[bytes, str, int, bytes]:
    """(numero, nome, tipo, pezzo della domanda) di una richiesta «che indirizzo ha…». ValueError se è scritta male."""
    if len(dati) < 12 or dati[2] & 0xF8 or dati[4:6] != b"\x00\x01":
        raise ValueError
    pezzi, posto = [], 12
    while posto < len(dati) and dati[posto]:
        if dati[posto] > 63:
            raise ValueError
        pezzi.append(dati[posto + 1:posto + 1 + dati[posto]].decode("ascii", "replace"))
        posto += 1 + dati[posto]
    fine = posto + 5
    if fine > len(dati):
        raise ValueError
    return dati[:2], ".".join(pezzi).lower(), int.from_bytes(dati[posto + 1:posto + 3]), dati[12:fine]


def scrivi_domanda(nome: str) -> bytes:
    """La domanda verso Oracle si riscrive da capo: di quella ricevuta passa solo il nome, già trovato nell'elenco."""
    pezzi = b"".join(bytes([len(p)]) + p.encode("ascii") for p in nome.split("."))
    return secrets.token_bytes(2) + b"\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00" + pezzi + b"\x00\x00\x01\x00\x01"


def _salta_nome(dati: bytes, posto: int) -> int:
    while dati[posto]:
        if dati[posto] >= 0xC0:
            return posto + 2
        posto += 1 + dati[posto]
    return posto + 1


def leggi_indirizzi(dati: bytes) -> list[str]:
    """Gli indirizzi dentro una risposta."""
    try:
        posto = _salta_nome(dati, 12) + 4
        trovati = []
        for _ in range(int.from_bytes(dati[6:8])):
            posto = _salta_nome(dati, posto)
            tipo, _, _, lungo = struct.unpack_from("!HHIH", dati, posto)
            if tipo == 1 and lungo == 4:
                trovati.append(str(ipaddress.IPv4Address(dati[posto + 10:posto + 14])))
            posto += 10 + lungo
        return trovati
    except (IndexError, struct.error, ValueError):
        return []


def scrivi_risposta(numero: bytes, domanda: bytes, indirizzi: list[str], esito: int = 0) -> bytes:
    righe = b"".join(b"\xc0\x0c\x00\x01\x00\x01\x00\x00\x00\x3c\x00\x04" + ipaddress.IPv4Address(i).packed for i in indirizzi)
    return numero + bytes([0x81, 0x80 | esito]) + struct.pack("!HHHH", bool(domanda), len(indirizzi), 0, 0) + domanda + righe


class _Domanda(asyncio.DatagramProtocol):
    def __init__(self) -> None:
        self.risposta: asyncio.Future[bytes] = asyncio.get_running_loop().create_future()

    def datagram_received(self, data: bytes, addr: Any) -> None:
        if not self.risposta.done():
            self.risposta.set_result(data)

    def error_received(self, exc: Exception) -> None:
        self.datagram_received(b"", None)


async def chiedi_dns(pacchetto: bytes, dove: tuple[str, int]) -> bytes:
    """La risposta di chi sa i nomi, o b"" se non risponde."""
    canale, attesa = await asyncio.get_running_loop().create_datagram_endpoint(_Domanda, remote_addr=dove)
    try:
        canale.sendto(pacchetto)
        risposta = await asyncio.wait_for(attesa.risposta, ATTESA)
        return risposta if risposta[:2] == pacchetto[:2] else b""
    except TimeoutError:
        return b""
    finally:
        canale.close()


# --- chi chiama -------------------------------------------------------------------------------------------------------

def destinazione_vera(linea: Any) -> tuple[str, int]:
    """Dove voleva andare chi chiama, prima che le regole lo mandassero qui."""
    _, porta, indirizzo = struct.unpack("!HH4s8x", linea.getsockopt(socket.IPPROTO_IP, 80, 16))
    return str(ipaddress.IPv4Address(indirizzo)), porta


def _di_qui(indirizzo: str) -> bool:
    """Vero se l'indirizzo è di questa macchina e non di un contenitore."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as prova:
        try:
            prova.bind((indirizzo, 0))
        except OSError:
            return False
        return True


def _come_proc(indirizzo: str, porta: int) -> str:
    return f"{ipaddress.IPv4Address(indirizzo).packed[::-1].hex().upper()}:{porta:04X}"


def chi_chiama(da: tuple[str, int], verso: tuple[str, int], fogli=("/proc/net/tcp", "/proc/net/tcp6"), di_qui=_di_qui) -> str:
    """Il nome dell'utente dall'altra parte, «contenitori», o «sconosciuto» se non si trova (vale meno di tutti)."""
    if not di_qui(da[0]):
        return CONTENITORI
    cerco = (_come_proc(*da), _come_proc(*verso))
    for foglio in fogli:
        with contextlib.suppress(OSError):
            for riga in Path(foglio).read_text(encoding="ascii").splitlines()[1:]:
                pezzi = riga.split()
                # 01 = collegamento vivo; chi ha già chiuso risulta di root anche se non lo è
                if pezzi[3] == "01" and (pezzi[1][-13:], pezzi[2][-13:]) == cerco:
                    try:
                        return pwd.getpwuid(int(pezzi[7])).pw_name
                    except KeyError:
                        return f"utente {pezzi[7]}"
    return SCONOSCIUTO


# --- il portiere ------------------------------------------------------------------------------------------------------

class Registro:
    """I siti fermati (o, in «solo avviso», quelli che lo sarebbero). Da qui partono gli avvisi."""

    def __init__(self, foglio: Path, orologio: Callable[[], float] = time.time, registra=_registra) -> None:
        self.foglio, self.orologio, self.registra = foglio, orologio, registra
        self.voci: dict[str, dict[str, Any]] = {}
        self.nuovo = False
        with contextlib.suppress(OSError, ValueError, AttributeError):
            self.voci = {str(k): dict(v) for k, v in json.loads(foglio.read_text(encoding="utf-8")).items()}

    def segna(self, che_cosa: str, chi: str, modo: str) -> None:
        adesso = self.orologio()
        self.voci = {k: v for k, v in self.voci.items() if v["ultima"] > adesso - GIORNO}
        if che_cosa not in self.voci and len(self.voci) >= VOCI_MASSIME:
            che_cosa = TROPPI
        voce = self.voci.setdefault(che_cosa, {"prima": adesso, "ultima": 0, "volte": 0, "chi": []})
        if voce["ultima"] < adesso - 60:
            self.registra(f"{'FERMATO' if modo == CHIUSO else 'fuori elenco, lasciato passare'}: {che_cosa} (da {chi})")
        voce.update(ultima=adesso, volte=voce["volte"] + 1, chi=sorted({*voce["chi"], chi})[:5], modo=modo)
        self.nuovo = True

    def salva(self) -> None:
        if self.nuovo:
            self.nuovo = False
            _scrivi(self.foglio, json.dumps(self.voci, ensure_ascii=False))


@dataclass
class Portiere:
    cartella: Path
    registro: Registro
    porta_dns: int = 53
    chi: Callable[[tuple[str, int], tuple[str, int]], str] = chi_chiama
    verso: Callable[[Any], tuple[str, int]] = destinazione_vera
    apri: Callable[..., Any] = asyncio.open_connection
    lavori: set[asyncio.Task] = field(default_factory=set)

    def giudica(self, nome: str, porta: int, chi: str) -> tuple[bool, bool]:
        """(passa, avvisa). Nel dubbio non passa."""
        try:
            voce = trova(leggi_elenco(self.cartella), nome) if nome else None
        except Rifiuto as motivo:
            self.registro.segna(str(motivo), "amministratore", CHIUSO)
            return False, False
        if voce is None or voce.no:
            return False, voce is None
        buono = (porta == 443 or voce.http) and (not voce.solo or chi in voce.solo)
        return buono, not buono

    def aperto(self) -> bool:
        """Vero solo in «solo avviso» e con i fogli sani: un foglio rovinato chiude sempre."""
        if leggi_modo(self.cartella)["modo"] != AVVISO or not leggi_dns(self.cartella):
            return False
        try:
            return bool(leggi_elenco(self.cartella))
        except Rifiuto:
            return False

    async def _chiedi(self, pacchetto: bytes) -> bytes:
        dns = leggi_dns(self.cartella)
        return await chiedi_dns(pacchetto, (dns, self.porta_dns)) if dns else b""

    async def indirizzi(self, nome: str) -> list[str]:
        """Gli indirizzi del sito, chiesti da qui e non a chi chiama. Solo quelli di internet."""
        trovati = leggi_indirizzi(await self._chiedi(scrivi_domanda(nome)))
        return [i for i in trovati if ipaddress.ip_address(i).is_global]

    async def _sportello(self, da, per, porta: int, leggi: Callable[[bytes], str | None] | None) -> None:
        """Un collegamento, dall'inizio alla fine."""
        altro = None
        try:
            linea = per.get_extra_info("socket")
            verso = self.verso(linea)
            if verso == linea.getsockname():
                return  # ha bussato direttamente al portiere: non andava da nessuna parte
            chi = self.chi(per.get_extra_info("peername"), verso)
            primo, nome = await self._primo(da, leggi) if leggi else (b"", "")
            passa, avvisa = self.giudica(nome, porta, chi)
            modo = AVVISO if self.aperto() else CHIUSO
            if avvisa:
                detto = f"{nome} senza lucchetto" if porta == 80 else nome
                self.registro.segna(detto if nome else f"{SENZA_NOME}: {verso[0]} porta {verso[1]}", chi, modo)
            if not passa and modo == CHIUSO:
                return
            altro = await self._apri(await self.indirizzi(nome) if passa else [verso[0]], porta if passa else verso[1])
            if altro is not None:
                for presa in (linea, altro[1].get_extra_info("socket")):
                    _senti_se_vive(presa)
                altro[1].write(primo)
                await asyncio.gather(_travasa(da, altro[1]), _travasa(altro[0], per))
        except OSError:
            pass  # uno dei due se n'è andato
        finally:
            for aperto in (per, altro and altro[1]):
                if aperto:
                    aperto.close()

    @staticmethod
    async def _primo(da, leggi) -> tuple[bytes, str]:
        """Legge finché il nome si vede. Chi non lo dice, o ci mette troppo, resta senza nome."""
        dati = b""
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(ATTESA):
                while len(dati) < PRIMO_MASSIMO and (pezzo := await da.read(16384)):
                    dati += pezzo
                    if (nome := leggi(dati)) is not None:
                        return dati, nome
        return dati, ""

    async def _apri(self, dove: list[str], porta: int) -> tuple[Any, Any] | None:
        for indirizzo in dove[:4]:
            with contextlib.suppress(OSError):  # anche il tempo scaduto
                async with asyncio.timeout(ATTESA):
                    return await self.apri(indirizzo, porta)
        return None

    async def tls(self, da, per) -> None:
        await self._sportello(da, per, 443, nome_tls)

    async def web(self, da, per) -> None:
        await self._sportello(da, per, 80, nome_web)

    async def altro(self, da, per) -> None:
        await self._sportello(da, per, 0, None)

    async def nomi(self, dati: bytes) -> bytes:
        """La risposta a una domanda sui nomi. In «solo avviso» passa tutto, ma ciò che è fuori elenco si segna."""
        try:
            numero, nome, tipo, domanda = leggi_domanda(dati)
        except ValueError:
            return b""
        buono = nome_buono(nome)
        try:
            voce = trova(leggi_elenco(self.cartella), buono) if buono else None
        except Rifiuto as motivo:
            self.registro.segna(str(motivo), "amministratore", CHIUSO)
            return scrivi_risposta(numero, domanda, [], 5)
        aperto = self.aperto()
        if voce is None and buono and not f".{buono}".endswith(DI_CASA):
            self.registro.segna(buono, "domanda sul nome", AVVISO if aperto else CHIUSO)
        if aperto:
            return await self._chiedi(dati)
        if voce is None or voce.no:
            return scrivi_risposta(numero, domanda, [], 5)
        if tipo != 1:
            return scrivi_risposta(numero, domanda, [])
        trovati = await self.indirizzi(buono)
        return scrivi_risposta(numero, domanda, trovati[:8], 0 if trovati else 2)


def _senti_se_vive(presa: Any) -> None:
    """Chi sparisce senza salutare si scopre dopo un paio di minuti, non mai."""
    presa.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    if hasattr(socket, "TCP_KEEPIDLE"):
        presa.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE, 60)


async def _travasa(da, per) -> None:
    """Copia da una parte all'altra finché c'è qualcosa, poi dice «ho finito» solo a chi riceve."""
    while pezzo := await da.read(65536):
        per.write(pezzo)
        await per.drain()
    if per.can_write_eof():
        per.write_eof()


class _SportelloNomi:
    """Le domande sui nomi. La risposta parte dallo stesso indirizzo a cui è arrivata la domanda.

    Senza questa cura la macchina sceglie lei da dove rispondere: le regole di rete non riconoscono la risposta, e chi ha
    chiesto la butta via perché arriva da uno sconosciuto. `systemd-resolved` fa così (visto su Oracle il 1/1/2027).
    """

    def __init__(self, portiere: Portiere, presa: socket.socket) -> None:
        self.portiere, self.presa = portiere, presa
        presa.setsockopt(socket.IPPROTO_IP, _A_CHI, 1)

    def leggi(self) -> None:
        try:
            dati, note, _, chi = self.presa.recvmsg(65535, socket.CMSG_SPACE(12))
        except OSError:
            return
        if len(self.portiere.lavori) < 1000:
            lavoro = asyncio.ensure_future(self._rispondi(dati, chi, note))
            self.portiere.lavori.add(lavoro)
            lavoro.add_done_callback(self.portiere.lavori.discard)

    async def _rispondi(self, dati: bytes, chi: Any, note: list[Any]) -> None:
        if risposta := await self.portiere.nomi(dati):
            # la nota dice: scheda di rete, indirizzo nostro, indirizzo scritto nella domanda. Si tiene solo l'ultimo
            da = [(livello, tipo, bytes(4) + nota[8:12] + bytes(4)) for livello, tipo, nota in note]
            with contextlib.suppress(OSError):
                self.presa.sendmsg([risposta], da, 0, chi)


class _SportelloAltro(asyncio.DatagramProtocol):
    """Messaggi UDP verso un posto qualunque: arrivano qui solo a porta chiusa, e qui finiscono."""

    def __init__(self, portiere: Portiere) -> None:
        self.portiere = portiere

    def datagram_received(self, data: bytes, addr: Any) -> None:
        self.portiere.registro.segna("messaggi UDP (dove, è nel registro della macchina)", CONTENITORI if not _di_qui(addr[0]) else SCONOSCIUTO, CHIUSO)


async def servi(portiere: Portiere, prese: list[socket.socket], giri: int | None = None, pausa: float = 2) -> None:
    """Il programma sempre acceso. Le prese le apre systemd: così non c'è un momento senza, nemmeno quando riparte."""
    tls, web, altro, altro_udp, nomi = prese
    giro = asyncio.get_running_loop()
    sportelli = [await asyncio.start_server(chi, sock=presa) for chi, presa in ((portiere.tls, tls), (portiere.web, web), (portiere.altro, altro))]
    canali = [(await giro.create_datagram_endpoint(lambda: _SportelloAltro(portiere), sock=altro_udp))[0]]
    giro.add_reader(nomi, _SportelloNomi(portiere, nomi).leggi)
    try:
        while giri is None or giri > 0:
            await asyncio.sleep(pausa)
            portiere.registro.salva()
            giri = None if giri is None else giri - 1
    finally:
        for sportello in sportelli:
            sportello.close()
        for canale in canali:
            canale.close()
        giro.remove_reader(nomi)
        nomi.close()


def prese_di_systemd(ambiente=os.environ) -> list[socket.socket]:
    if ambiente.get("LISTEN_PID") != str(os.getpid()) or ambiente.get("LISTEN_FDS") != "5":
        raise Rifiuto("lo accende systemd, non si lancia a mano")
    prese = [socket.socket(fileno=numero) for numero in range(3, 8)]
    for presa in prese:
        presa.setblocking(False)
    return prese


# --- gli avvisi -------------------------------------------------------------------------------------------------------

def manda(testo: str, porta: Path = PORTACHIAVI, numero: int = PORTA_PORTACHIAVI) -> bool:
    """Un messaggio a Titolare, passando dal portachiavi (O39). Falso se non è partito: si riprova dopo."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as linea:
            linea.settimeout(ATTESA)
            linea.connect(str(porta))
            linea.sendall(b'{"cosa": "biglietto", "servizio": "avvisi", "azione": "avviso"}\n')
            with linea.makefile("rb") as risposta:
                biglietto = json.loads(risposta.readline(65536))["ok"]
        canale = http.client.HTTPConnection("127.0.0.1", numero, timeout=2 * ATTESA)
        with contextlib.closing(canale):
            canale.request("POST", "/avvisi/sendMessage", json.dumps({"text": testo}), {"Authorization": f"Bearer {biglietto}", "Content-Type": "application/json"})
            return canale.getresponse().status == 200
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
        return False


def _leggi_dato(foglio: Path) -> dict[str, Any]:
    """Un foglio scritto da un programma meno protetto: solo un file vero, piccolo, e mai un errore."""
    try:
        numero = os.open(foglio, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
        with os.fdopen(numero, "rb") as aperto:
            dato = json.loads(aperto.read(1 << 20)) if stat.S_ISREG(os.fstat(numero).st_mode) else {}
    except (OSError, ValueError):
        return {}
    return dato if isinstance(dato, dict) else {}


def _siti_fermati(foglio: Path, adesso: float) -> dict[str, dict[str, Any]]:
    """Quelli dell'ultimo giorno."""
    return {k: v for k, v in _leggi_dato(foglio).items()
            if isinstance(v, dict) and isinstance(v.get("ultima"), (int, float)) and v["ultima"] > adesso - GIORNO}


def _da(voce: dict[str, Any]) -> str:
    return f"{_pulito(voce.get('volte'))} volte, da {_pulito(voce.get('chi'))}"


def _pulito(testo: Any) -> str:
    return re.sub(r"[^\w .,:()«»'-]", "?", ", ".join(map(str, testo)) if isinstance(testo, list) else str(testo))[:120]


def avvisa(cartella: Path = CARTELLA, fermati: Path = FERMATI, avvisati: Path = AVVISATI, manda=manda,
           esegui=subprocess.run, orologio=time.time) -> bool:
    """Ogni minuto. Un avviso solo per ogni sito al giorno, e al massimo un messaggio all'ora."""
    adesso = orologio()
    gia = _leggi_dato(avvisati)
    visti = {k: v for k, v in gia.get("siti", {}).items() if v > adesso - GIORNO}
    righe, modo = [], leggi_modo(cartella)
    if esegui(["/usr/sbin/nft", "list", "table", "inet", "siti_permessi"], capture_output=True, check=False).returncode:
        metti_regole(cartella, modo["modo"], esegui)
        righe.append("Le regole della porta erano sparite: le ho rimesse.")
    if modo["motivo"]:
        righe.append(f"La porta è tornata in «solo avviso»: {modo['motivo']}.")
    righe = [r for r in righe if r not in visti]
    # lasciato passare e poi fermato sono due notizie: il modo fa parte del segno
    siti = {k: v for k, v in _siti_fermati(fermati, adesso).items() if f"{v.get('modo')} {k}" not in visti}
    if not righe and not siti or gia.get("ultimo", 0) > adesso - ORA:
        return False
    segni = [*(f"{v.get('modo')} {k}" for k, v in siti.items()), *righe]
    for nome, voce in list(siti.items())[:15]:
        fatto = "fermato" if voce.get("modo") == CHIUSO else "fuori elenco (per ora passa)"
        righe.append(f"• {_pulito(nome)}: {fatto}, {_da(voce)}")
    if len(siti) > 15:
        righe.append(f"… e altri {len(siti) - 15}")
    if not manda("🚪 Porta di Oracle\n" + "\n".join(righe) + "\nSe non sai perché, chiedi a Claude."):
        return False
    _scrivi(avvisati, json.dumps({"ultimo": adesso, "siti": visti | dict.fromkeys(segni, adesso)}))
    return True


# --- accendere, chiudere, confermare ----------------------------------------------------------------------------------

_DURO = """NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictNamespaces=yes
LockPersonality=yes
MemoryDenyWriteExecute=yes
SystemCallArchitectures=native
"""
_UNITA = Path("/etc/systemd/system")
FOGLI = {
    "siti-permessi-regole.service": f"""[Unit]
Description=Porta d'uscita: le regole di rete (O52)
DefaultDependencies=no
After=local-fs.target netfilter-persistent.service nftables.service
Before=network-pre.target shutdown.target
Wants=network-pre.target
Conflicts=shutdown.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/bin/python3 -I {PROGRAMMA} regole

[Install]
WantedBy=multi-user.target
""",
    "siti-permessi.socket": f"""[Unit]
Description=Porta d'uscita: le prese del portiere (O52)

[Socket]
ListenStream=0.0.0.0:{PORTA_TLS}
ListenStream=0.0.0.0:{PORTA_WEB}
ListenStream=0.0.0.0:{PORTA_ALTRO}
ListenDatagram=0.0.0.0:{PORTA_ALTRO}
ListenDatagram=0.0.0.0:{PORTA_NOMI}
Backlog=1024

[Install]
WantedBy=sockets.target
""",
    "siti-permessi.service": f"""[Unit]
Description=Porta d'uscita: il portiere (O52)
Requires=siti-permessi.socket
After=siti-permessi-regole.service
StartLimitIntervalSec=0

[Service]
User={UTENTE}
ExecStart=/usr/bin/python3 -I {PROGRAMMA} servi
Restart=always
RestartSec=1
StateDirectory=siti-permessi
LimitNOFILE=65536
MemoryMax=1G
CapabilityBoundingSet=
RestrictAddressFamilies=AF_INET AF_UNIX
{_DURO}
[Install]
WantedBy=multi-user.target
""",
    "siti-permessi-avvisi.service": f"""[Unit]
Description=Porta d'uscita: manda gli avvisi (O52)

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 -I {PROGRAMMA} avvisa
StateDirectory=siti-permessi-avvisi
CapabilityBoundingSet=CAP_NET_ADMIN CAP_NET_RAW
{_DURO}# iptables tiene lì il suo lucchetto
ReadWritePaths=/run
""",
    "siti-permessi-avvisi.timer": """[Unit]
Description=Porta d'uscita: ogni minuto guarda se c'è da avvisare (O52)

[Timer]
OnBootSec=60
OnUnitActiveSec=60

[Install]
WantedBy=timers.target
""",
}
_ACCESI = ("siti-permessi-regole.service", "siti-permessi.socket", "siti-permessi.service", "siti-permessi-avvisi.timer")


def cambia_modo(cartella: Path, modo: str, prova: float = 0, motivo: str = "", esegui=subprocess.run) -> None:
    """Prima il foglio, poi le regole, poi il portiere riparte: i collegamenti aperti con le regole di prima si chiudono."""
    _scrivi(cartella / MODO, json.dumps({"modo": modo, "prova": prova, "motivo": motivo}, ensure_ascii=False))
    metti_regole(cartella, modo, esegui)
    esegui(["systemctl", "restart", "siti-permessi.service"], check=True)


def installa(radice: Path = Path("/"), io: Path = Path(__file__).resolve(), esegui=subprocess.run, uid=_uid,
             trova_dns=dns_del_sistema) -> list[str]:
    """Si può rilanciare: programma e servizi si aggiornano, l'elenco e il modo già scelti restano."""
    casa = uid("casa")
    if casa is not None and any(posto.stat().st_uid == casa for posto in (io, *io.parents)):
        raise Rifiuto("questa copia la può riscrivere la casa: parti da una copia nuova di main, in una cartella tua")
    def dentro(posto: Path) -> Path:
        return radice / str(posto).lstrip("/")

    dns = leggi_dns(dentro(CARTELLA)) or trova_dns()
    if uid(UTENTE) is None:
        esegui(["useradd", "--system", "--no-create-home", "--shell", "/usr/sbin/nologin", UTENTE], check=True)
    testi = {dentro(PROGRAMMA): io.read_text(encoding="utf-8")} | {dentro(_UNITA / nome): testo for nome, testo in FOGLI.items()}
    cartella, righe = dentro(CARTELLA), []
    if (cartella / ELENCO).exists():
        mancano = sorted(set(leggi_testo(DI_PARTENZA)) - set(leggi_elenco(cartella)))
        righe += [f"L'elenco resta il tuo. Nel progetto ci sono anche: {', '.join(mancano)}"] if mancano else []
    else:
        testi[cartella / ELENCO] = DI_PARTENZA
    if not (cartella / MODO).exists():
        testi[cartella / MODO] = json.dumps({"modo": AVVISO, "prova": 0, "motivo": ""})
    testi[cartella / RETE] = dns + "\n"
    for foglio, testo in testi.items():
        foglio.parent.mkdir(parents=True, exist_ok=True)
        _scrivi(foglio, testo)
    esegui(["systemctl", "daemon-reload"], check=True)
    esegui(["systemctl", "enable", *_ACCESI], check=True)
    # il portiere deve rispondere prima che le regole gli mandino qualcuno
    for nome in (*_ACCESI[1:], _ACCESI[0]):
        esegui(["systemctl", "restart", nome], check=True)
    return [*righe, f"Porta accesa: {leggi_modo(cartella)['modo']}. Guarda fra qualche giorno con «stato»."]


def sito_risponde(nome: str) -> bool:
    """Prova vera, attraverso il portiere, con il certificato controllato."""
    try:
        with socket.create_connection((nome, 443), timeout=ATTESA) as linea, \
                ssl.create_default_context().wrap_socket(linea, server_hostname=nome):
            return True
    except OSError:
        return False


def _siti_che_servono(risponde) -> None:
    if muti := [nome for nome in PROVATI if not risponde(nome)]:
        raise Rifiuto(f"attraverso la porta non rispondono: {', '.join(muti)}")


def chiudi(cartella: Path = CARTELLA, esegui=subprocess.run, risponde=sito_risponde, orologio=time.time) -> list[str]:
    """Chiude per prova. Il ritorno automatico si prepara PRIMA: se non si può preparare, non si chiude."""
    if leggi_modo(cartella)["modo"] != AVVISO:
        raise Rifiuto("la porta è già chiusa")
    leggi_elenco(cartella)
    _siti_che_servono(risponde)
    conto = esegui(["/usr/sbin/nft", "list", "counter", "inet", "siti_permessi", "tailscale"], capture_output=True, text=True, check=True).stdout
    if not re.search(r"packets [1-9]", conto):
        raise Rifiuto("non riconosco i collegamenti di Tailscale: chiudendo potresti restare fuori. Dillo a Claude")
    esegui(["systemctl", "stop", "siti-permessi-ritorno.timer"], capture_output=True, check=False)
    esegui(["systemd-run", f"--on-active={PROVA}", "--timer-property=AccuracySec=1", "--unit=siti-permessi-ritorno", "--collect",
            "/usr/bin/python3", "-I", str(PROGRAMMA), "torna"], check=True)
    cambia_modo(cartella, CHIUSO, prova=orologio(), esegui=esegui)
    return [f"Porta chiusa, per prova. Hai {PROVA // 60} minuti: apri un collegamento NUOVO e lancia «conferma». Se no torna da sola come prima."]


def torna(cartella: Path = CARTELLA, esegui=subprocess.run) -> list[str]:
    """Nessuno ha confermato: meglio «solo avviso» che Titolare chiuso fuori."""
    if not leggi_modo(cartella)["prova"]:
        return ["La porta è confermata: resta com'è."]
    cambia_modo(cartella, AVVISO, motivo="nessuno ha confermato in tempo che si entra ancora", esegui=esegui)
    return ["Nessuna conferma: la porta è tornata in «solo avviso»."]


def regole(cartella: Path = CARTELLA, esegui=subprocess.run) -> list[str]:
    """All'accensione della macchina. Una prova mai confermata non sopravvive a un riavvio."""
    modo = leggi_modo(cartella)
    if modo["prova"]:
        modo = {"modo": AVVISO, "prova": 0, "motivo": "la macchina è ripartita prima della conferma"}
        _scrivi(cartella / MODO, json.dumps(modo, ensure_ascii=False))
    metti_regole(cartella, modo["modo"], esegui)
    return [f"Regole messe: {modo['modo']}."]


def entrato_dopo(quando: float, proc: Path = Path("/proc"), io: int | None = None) -> bool:
    """Vero se questo comando arriva da un collegamento SSH aperto dopo `quando`: una finestra vecchia non prova niente."""
    partita = next(int(r.split()[1]) for r in (proc / "stat").read_text(encoding="ascii").splitlines() if r.startswith("btime"))
    numero = os.getpid() if io is None else io
    while numero > 1:
        nome, _, resto = (proc / str(numero) / "stat").read_text(encoding="utf-8", errors="replace").partition("(")[2].rpartition(")")
        pezzi = resto.split()
        if nome.startswith("sshd") and partita + int(pezzi[19]) / os.sysconf("SC_CLK_TCK") > quando:
            return True
        numero = int(pezzi[1])
    return False


def conferma(cartella: Path = CARTELLA, esegui=subprocess.run, risponde=sito_risponde, entrato=entrato_dopo) -> list[str]:
    modo = leggi_modo(cartella)
    if not modo["prova"]:
        raise Rifiuto("non c'è niente da confermare: la porta non è chiusa per prova")
    if not entrato(modo["prova"]):
        raise Rifiuto("questa finestra era già aperta prima: apri un collegamento nuovo e lancialo da lì")
    _siti_che_servono(risponde)
    _scrivi(cartella / MODO, json.dumps({"modo": CHIUSO, "prova": 0, "motivo": ""}))
    esegui(["systemctl", "stop", "siti-permessi-ritorno.timer"], check=False)
    return ["Confermato: la porta resta chiusa ai siti fuori elenco."]


def spegni(esegui=subprocess.run) -> list[str]:
    esegui(["systemctl", "disable", "--now", *reversed(_ACCESI)], check=False)
    esegui(["/usr/sbin/nft", "delete", "table", "inet", "siti_permessi"], check=False)
    for regola in _PASSAGGI:
        esegui(["/usr/sbin/iptables", "-w", "-D", *regola], check=False)
    return ["Porta tolta: adesso la macchina parla con tutti, come prima. Per rimetterla: «installa»."]


def cambia_elenco(parole: list[str], cartella: Path = CARTELLA) -> list[str]:
    """Aggiunge o toglie una riga. L'elenco nuovo si rilegge per intero prima di scriverlo."""
    righe = _leggi_foglio(cartella / ELENCO).splitlines()
    cosa, nome, *altro = parole
    if cosa == "togli":
        nuove = [r for r in righe if (v := leggi_riga(r)) is None or v.nome != nome]
        if nuove == righe:
            raise Rifiuto(f"{_pulito(nome)} non è nell'elenco")
    else:
        opzioni = []
        while altro and (altro[0] == "http" or altro[0].startswith("solo:")):
            opzioni.append(altro.pop(0))
        nuove = [*righe, " ".join([nome, *opzioni, "#", " ".join(" ".join(altro).split())])]
    testo = "\n".join(nuove) + "\n"
    leggi_testo(testo)
    _scrivi(cartella / ELENCO, testo)
    return [f"Fatto: {cosa} {nome}. Vale da subito."]


def stato(cartella: Path = CARTELLA, fermati: Path = FERMATI) -> list[str]:
    modo = leggi_modo(cartella)
    righe = ["CHIUSA: passano solo i siti dell'elenco" if modo["modo"] == CHIUSO else "SOLO AVVISO: passa tutto, ma i siti fuori elenco si segnano"]
    if modo["prova"]:
        righe.append("Aspetta una conferma: se non arriva torna da sola in «solo avviso»")
    if modo["motivo"]:
        righe.append(f"È tornata in «solo avviso» perché {modo['motivo']}")
    try:
        righe.append(f"Siti nell'elenco: {sum(not v.no for v in leggi_elenco(cartella).values())}")
    except Rifiuto as motivo:
        righe.append(f"ATTENZIONE: {motivo}. Finché non si aggiusta non esce niente")
    if not leggi_dns(cartella):
        righe.append("ATTENZIONE: il foglio della rete manca o è rovinato. Finché non si rilancia «installa» non esce niente")
    siti = _siti_fermati(fermati, time.time())
    righe.append(f"Fuori elenco nell'ultimo giorno: {len(siti) or 'nessuno'}")
    return righe + [f"- {_pulito(k)}: {_da(v)}" for k, v in siti.items()]


def _comando(parole: list[str]) -> list[str]:
    semplici: dict[str, Callable[[], list[str]]] = {"installa": installa, "chiudi": chiudi, "conferma": conferma, "torna": torna, "regole": regole, "spegni": spegni}
    match parole:
        case ["stato"]:
            return stato()
        case ["servi"]:
            asyncio.run(servi(Portiere(CARTELLA, Registro(FERMATI)), prese_di_systemd()))
            return []
        case ["avvisa"]:
            return ["avviso mandato"] if avvisa() else []
    if os.geteuid() != 0:
        raise Rifiuto("serve sudo")
    match parole:
        case [cosa] if cosa in semplici:
            return semplici[cosa]()
        case ["avviso"]:
            cambia_modo(CARTELLA, AVVISO)
            return ["La porta è in «solo avviso»."]
        case ["metti", _, _, *_] | ["togli", _]:
            return cambia_elenco(parole)
    raise Rifiuto("uso: siti_permessi.py installa | stato | chiudi | conferma | avviso | metti <nome> [http] [solo:chi] <perché> | togli <nome> | spegni")


def main(parole: list[str] | None = None) -> int:
    try:
        for riga in _comando(sys.argv[1:] if parole is None else parole):
            print(riga)
        return 0
    except (Rifiuto, OSError, subprocess.SubprocessError) as motivo:
        print(f"No: {motivo}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
