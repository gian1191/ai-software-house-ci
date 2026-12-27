"""Come girano le prove quando sono già chiuse nel recinto (ordine S22).

Il recinto vieta alcune cose che certe prove usano: guardare i programmi accesi (`ps`, `lsof`), aprire un piccolo
server, accendere un altro recinto, leggere un file con un nome da chiave, chiedere quali utenti ha il computer.
Fuori dal recinto qui non cambia niente. Dentro, e solo per quello che è vietato davvero:

- `prepara()` (la chiama tests/__init__.py) mette due sostituti: un `ps` finto che non vede nessun programma (messo
  davanti nel PATH, come l'osascript finto di tools/senza_notifiche) e una rete finta fatta di tubi, che resta in
  questo programma. Il server, chi lo chiama e il tempo massimo restano quelli veri.
- `serve_fuori_dal_recinto(cosa)` è il segno per le prove che vogliono proprio la cosa vera: dentro si saltano, con il
  motivo scritto; fuori girano come sempre. La misura delle righe nuove legge quel motivo e dice «non pesate qui».
- `salta_con_una_chiave(nomi)` è lo stesso segno, deciso mentre la prova gira: vale solo se uno di quei file ha un nome da
  chiave (`.env`, `.key`…), che nel recinto non si legge nemmeno se è finto. Se il nome non conta, meglio cambiarlo.

Il recinto non dice «sei qui»: si riconosce dalla provvisoria e dalla casa finta che dà a ogni comando.
"""
from __future__ import annotations

import collections
import errno
import io
import itertools
import os
import pwd
import re
import select
import socket
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

SERVE_FUORI = "serve fuori dal recinto"  # la stessa frase di tools/sonar_copertura.py, che la cerca nei salti
PROVVISORIA = re.compile(r"/.*/runs/\.provvisorie/recinto-[^/]+")
PS_FINTO = Path(__file__).resolve().parent / "senza_ps"
NOME_DA_CHIAVE = re.compile(r"(?:^|/)\.env(?:\.[^/]*)?$|\.(?:env|pem|key|p12)$", re.IGNORECASE)
# Il git di Apple, con una HOME diversa dal solito, rifà un suo appunto nella cartella provvisoria di macOS (quella di
# `getconf DARWIN_USER_TEMP_DIR`: TMPDIR non la sposta). La stanza di Claude lo vieta: git lo dice con questa riga e va avanti.
APPUNTO_DI_APPLE = re.compile(
    r"^git: error: couldn't create cache file '/[^'\n]*/xcrun_db-\w+' \(errno=Operation not permitted\)\n", re.MULTILINE)
_socket_vero = socket.socket


def senza_appunto_di_apple(errori: str) -> str:
    """Gli errori di un programma senza quella sola riga del git di Apple, per chi li confronta parola per parola (S22d)."""
    return APPUNTO_DI_APPLE.sub("", errori)


def dentro_il_recinto(ambiente=None) -> bool:
    """Vero se questo programma ha la provvisoria e la casa finta che dà solo `recinto.chiuso`."""
    ambiente = os.environ if ambiente is None else ambiente
    provvisoria = ambiente.get("TMPDIR", "")
    return bool(PROVVISORIA.fullmatch(provvisoria)) and ambiente.get("HOME") == f"{provvisoria}/casa"


def _ps() -> None:
    subprocess.run(["ps", "-p", str(os.getpid())], capture_output=True, check=False, timeout=60)


def _server() -> None:
    with _socket_vero(socket.AF_INET) as presa:
        presa.bind(("127.0.0.1", 0))


def _recinto() -> None:
    from tools import recinto
    if Path(recinto.PROGRAMMA_MAC).exists():
        subprocess.run([recinto.PROGRAMMA_MAC, "-p", "(version 1)(allow default)", "/usr/bin/true"],
                       capture_output=True, check=True, timeout=60)
    if Path(recinto.PROGRAMMA_LINUX).exists():  # O05: dentro la stanza di Linux non se ne costruisce un'altra
        motivo = recinto._manca_su_linux()
        if motivo is not None:
            raise PermissionError(errno.EPERM, motivo)


def _cartella() -> None:
    raise PermissionError(errno.EPERM, "la provvisoria del recinto sta sempre in runs/ della casa")


def _chiavi() -> None:
    with tempfile.TemporaryDirectory() as cartella:
        for nome in (".env", "finta.key"):
            (Path(cartella) / nome).write_text("finta\n", encoding="utf-8")
            (Path(cartella) / nome).read_text(encoding="utf-8")


def _utenti() -> None:
    try:
        pwd.getpwnam("root")
    except KeyError as errore:
        raise PermissionError(errno.EPERM, "il sistema non dice quali utenti ci sono") from errore


def _terminale() -> None:
    for canale in os.openpty():
        os.close(canale)


# Le cose che possono mancare, con la prova che lo scopre: i programmi accesi, un server, un recinto dentro il recinto,
# una cartella che non stia in runs/ (alcune regole della casa lì non valgono), i file con un nome da chiave, l'elenco
# degli utenti del computer, un terminale finto.
COSE = {"ps": _ps, "server": _server, "recinto": _recinto, "cartella": _cartella, "chiavi": _chiavi,
        "utenti": _utenti, "terminale": _terminale}


def _vietata(prova) -> bool:
    try:
        prova()
    except (OSError, subprocess.SubprocessError):
        return True
    return False


# Si guarda una volta sola, prima dei sostituti: fuori dal recinto non si guarda nemmeno, niente è vietato.
VIETATE = frozenset(cosa for cosa, prova in COSE.items() if _vietata(prova)) if dentro_il_recinto() else frozenset()


def serve_fuori_dal_recinto(cosa: str, vietate=None):
    """Il segno: la prova (o la classe) vuole davvero `cosa` (un nome di COSE). Dove è vietata si salta."""
    if cosa not in COSE:
        raise ValueError(f"cosa sconosciuta: {cosa} (si può scrivere: {', '.join(COSE)})")
    return unittest.skipIf(cosa in (VIETATE if vietate is None else vietate), f"{SERVE_FUORI}: {cosa}")


def salta_con_una_chiave(*nomi: str, vietate=None) -> None:
    """Il segno deciso mentre la prova gira: la salta se uno di questi file nel recinto non si può leggere."""
    if "chiavi" in (VIETATE if vietate is None else vietate) and any(NOME_DA_CHIAVE.search(nome) for nome in nomi):
        raise unittest.SkipTest(f"{SERVE_FUORI}: chiavi")


class _Lettura(io.RawIOBase):
    def __init__(self, filo):
        super().__init__()
        self.tubo, self.tempo = os.dup(filo.entrata), filo.tempo

    def readable(self):
        return True

    def readinto(self, spazio):
        pezzo = _leggi(self.tubo, len(spazio), self.tempo)
        spazio[:len(pezzo)] = pezzo
        return len(pezzo)

    def close(self):
        if not self.closed:
            os.close(self.tubo)
        super().close()


def _leggi(tubo: int, quanti: int, tempo: float | None) -> bytes:
    if not select.select([tubo], [], [], tempo)[0]:
        raise TimeoutError("timed out")
    return os.read(tubo, quanti)


class Filo:
    """Una presa di rete finta: due tubi dentro questo programma. Risponde solo chi è acceso qui, su 127.0.0.1."""

    accesi: dict[int, Filo] = {}
    porte = itertools.count(50_000)
    family, type, proto = socket.AF_INET, socket.SOCK_STREAM, 0

    def __init__(self, entrata: int | None = None, uscita: int | None = None, nome=("127.0.0.1", 0), altro=None):
        self.entrata, self.uscita, self.nome, self.altro, self.tempo = entrata, uscita, nome, altro, None
        self.coda: collections.deque = collections.deque()
        self.campanello: int | None = None
        self.chiusura = threading.Lock()
        self.lasciato = False

    @staticmethod
    def _solo_qui(indirizzo) -> int:
        if indirizzo[0] not in ("127.0.0.1", "localhost", "", "0.0.0.0", "::1"):  # noqa: S104 - nomi, non un ascolto
            raise PermissionError(errno.EPERM, "Operation not permitted")
        return indirizzo[1]

    def bind(self, indirizzo):
        porta = self._solo_qui(indirizzo) or next(self.porte)
        if porta in self.accesi:
            raise OSError(errno.EADDRINUSE, "Address already in use")
        self.nome = (indirizzo[0], porta)

    def listen(self, _quanti=128):
        self.entrata, self.campanello = os.pipe()
        self.accesi[self.nome[1]] = self

    def accept(self):
        _leggi(self.entrata, 1, self.tempo)
        filo = self.coda.popleft()
        return filo, filo.altro

    def connect(self, indirizzo):
        server = self.accesi.get(self._solo_qui(indirizzo))
        if server is None:
            raise ConnectionRefusedError(errno.ECONNREFUSED, "Connection refused")
        self.nome, self.altro = ("127.0.0.1", next(self.porte)), server.nome
        sua_entrata, self.uscita = os.pipe()
        self.entrata, sua_uscita = os.pipe()
        server.coda.append(Filo(sua_entrata, sua_uscita, server.nome, self.nome))
        os.write(server.campanello, b"x")

    def sendall(self, dati):
        resto = memoryview(dati).cast("B")
        try:
            while resto:
                resto = resto[os.write(self.uscita, resto):]
        except BrokenPipeError:  # come nella rete vera: chi parla si accorge solo la volta dopo che l'altro ha chiuso
            if self.lasciato:
                raise
            self.lasciato = True

    def send(self, dati):
        self.sendall(dati)
        return len(dati)

    def recv(self, quanti):
        return _leggi(self.entrata, quanti, self.tempo)

    def makefile(self, modo="r", *_altro, **_opzioni):
        if modo != "rb":
            raise ValueError(f"la rete finta si legge soltanto a pezzi interi («rb»), non «{modo}»")
        return io.BufferedReader(_Lettura(self))

    def shutdown(self, _come):
        with self.chiusura:
            if self.uscita is not None:
                os.close(self.uscita)
                self.uscita = None

    def close(self):
        self.shutdown(socket.SHUT_WR)
        with self.chiusura:
            if self.accesi.get(self.nome[1]) is self:
                del self.accesi[self.nome[1]]
            for tubo in (self.entrata, self.campanello):
                if tubo is not None:
                    os.close(tubo)
            self.entrata = self.campanello = None

    def fileno(self):
        return -1 if self.entrata is None else self.entrata

    def getsockname(self):
        return self.nome

    def getpeername(self):
        return self.altro

    def settimeout(self, tempo):
        self.tempo = tempo

    def gettimeout(self):
        return self.tempo

    def setsockopt(self, *_opzioni):
        """Un tubo non ha opzioni."""

    def __enter__(self):
        return self

    def __exit__(self, *_errore):
        self.close()


class PresaFinta(_socket_vero):
    """Al posto di `socket.socket`: internet e server passano dai tubi, il resto resta com'è."""

    def __new__(cls, family=-1, type=-1, proto=-1, fileno=None):  # noqa: A002 - i nomi sono quelli di Python
        if cls is PresaFinta and fileno is None and family in (-1, socket.AF_INET, socket.AF_INET6):
            return Filo()
        return super().__new__(cls, family, type, proto, fileno)


def prepara(vietate=None, ambiente=None) -> None:
    """Dentro il recinto mette i sostituti per quello che è vietato; fuori non fa niente."""
    vietate = VIETATE if vietate is None else vietate
    ambiente = os.environ if ambiente is None else ambiente
    if "ps" in vietate:
        ambiente["PATH"] = os.pathsep.join([str(PS_FINTO), ambiente.get("PATH", os.defpath)])
    if "server" in vietate:
        import ssl  # noqa: F401 - prima della presa finta: per sé tiene quella vera
        setattr(socket, "socket", PresaFinta)  # noqa: B010 - si cambia apposta una classe di Python
    if vietate:
        # La provvisoria e la copia misurata stanno dentro la casa, che è un progetto git e nel recinto non si legge
        # tutto. Le prove «fuori da ogni progetto» non devono trovarla: git non sale più su di queste due cartelle.
        # Per le prove che lanciano git senza queste variabili c'è il foglio: git arriva lì, non lo capisce e si ferma.
        ambiente["GIT_CEILING_DIRECTORIES"] = os.pathsep.join([ambiente["TMPDIR"], str(Path.cwd().parent)])
        (Path(ambiente["TMPDIR"]) / ".git").write_text("fuori da ogni progetto\n", encoding="utf-8")
