"""Il registro a catena: la storia dei sì, dei no e delle entrate, scritta in modo che un cambio si veda (ordine O42).

    python -m tools.registro_catena controlla               # «il registro è intero», oppure quale riga non torna (uscita 1)
    python -m tools.registro_catena controlla <impronta>    # in più: l'impronta arrivata a Titolare è ancora nella storia?
    python -m tools.registro_catena mostra                  # le ultime righe, in parole
    python -m tools.registro_catena crea                    # una volta sola, all'inizio

Ogni riga porta l'impronta (SHA-256) di quella prima, come gli anelli di una catena. Chi scrive è solo il portiere.
- Riga cambiata, tolta o spostata: non torna più un'impronta, e si dice quale riga.
- Ultime righe tagliate, o storia riscritta tutta da capo: non è più uguale alla copia, che sta in un secondo posto dove il
  portiere può solo aggiungere. L'ultima impronta arriva anche a Titolare, e la ricorda anche chi guarda `main`.
- Corrente via a metà riga: prima si scrive il registro e poi la copia, così si sa sempre che cosa è rimasto a metà. La riga
  a metà si toglie o si finisce; quelle buone restano.

Prima di aggiungere una riga si rilegge tutta la catena: se non torna non si scrive, e quindi non si entra.
Nelle righe non c'è testo libero: solo numeri, sigle e impronte. Così non ci finisce una chiave né il racconto di un lavoro riservato.
Pagina: docs/architettura/avvio-servizi.md, «Il registro a catena e il ripristino».
"""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import re
import stat
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tools.giri_da_oracle import NonPronto

REGISTRO = Path("/var/lib/registro-si/catena.txt")
COPIA = Path("/var/lib/registro-si-copia/catena.txt")
FERME = "entrate-ferme.txt"  # accanto alla copia: lo mette e lo toglie chi guarda `main`, non il portiere
INIZIO = "0" * 64
ARRIVO, ENTRATA = "in arrivo", "entrata"  # prima e dopo l'invio a GitHub
COSE = ("si", "no", "blocco", ARRIVO, ENTRATA)
FORME = {
    "cosa": re.compile("|".join(COSE)),
    "dove": re.compile("sviluppo|main"),
    "chi": re.compile("padrone|portiere|controllore"),
    "richiesta": re.compile(r"([0-9]{1,6}|[A-Z][0-9]{1,3}[a-z]?)?"),  # il numero, o la sigla
    "punta": re.compile(r"[0-9a-f]{40}"),
    "base": re.compile(r"([0-9a-f]{40})?"),
    "contenuto": re.compile(r"([0-9a-f]{40})?"),  # l'albero di git: dice i file, uno per uno
}
RIGA = re.compile(rb"([0-9a-f]{64}) (.+)")
GRANDE = 50_000_000  # byte: decine di migliaia di righe. Di più non è un diario, è qualcuno che vuole bloccare chi legge
ATTESA = 5.0  # secondi: una riga si scrive in un attimo


class Rotto(NonPronto):
    """La storia non torna, o le entrate sono chiuse. Il portiere conosce già `NonPronto`: si ferma e lo dice una volta."""


def _impronta(corpo: bytes) -> str:
    return hashlib.sha256(corpo).hexdigest()


def leggi_righe(dati: bytes) -> list[dict[str, Any]]:
    """Le righe intere di una catena, ognuna con la sua `impronta`. `Rotto` con il numero della prima che non torna."""
    righe: list[dict[str, Any]] = []
    prima = INIZIO
    for numero, riga in enumerate(dati.split(b"\n")[:-1], 1):
        trovata = RIGA.fullmatch(riga)
        if not trovata or _impronta(trovata[2]) != trovata[1].decode():
            raise Rotto(f"la riga {numero} del registro è stata cambiata")
        try:
            voce = json.loads(trovata[2])
            attacca = voce["n"] == numero and voce["prima"] == prima
            if type(voce["ora"]) is not int or not all(forma.fullmatch(voce[nome]) for nome, forma in FORME.items()):
                raise ValueError
        except (ValueError, KeyError, TypeError, RecursionError):
            raise Rotto(f"la riga {numero} del registro non si capisce") from None
        if not attacca:
            raise Rotto(f"la riga {numero} del registro non si attacca a quella prima: manca qualcosa, o la storia è stata cambiata")
        prima = trovata[1].decode()
        righe.append({**voce, "impronta": prima})
    return righe


def _confronta(registro: bytes, copia: bytes) -> None:
    """La copia è l'inizio del registro. Può restare indietro solo dell'ultima riga, se la corrente è andata via lì."""
    intere = registro[:registro.rfind(b"\n") + 1]
    if intere.startswith(copia):
        if intere[len(copia):].count(b"\n") > 1:
            raise Rotto("alla copia del registro mancano delle righe")
        return
    if copia.startswith(intere):
        restano = intere.count(b"\n")
        raise Rotto(f"al registro mancano le ultime righe: la copia va oltre la riga {restano}")
    numero = next(n for n, (una, altra) in enumerate(zip(intere.split(b"\n"), copia.split(b"\n")), 1) if una != altra)
    raise Rotto(f"la riga {numero} del registro è diversa dalla copia: la storia è stata riscritta")


def _chiudi_agli_altri(foglio: int, come: int) -> None:
    fine = time.monotonic() + ATTESA
    while True:
        try:
            fcntl.flock(foglio, come | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            if time.monotonic() > fine:
                raise Rotto("il registro resta occupato") from None
        time.sleep(0.05)


@dataclass(frozen=True)
class Catena:
    registro: Path = REGISTRO
    copia: Path = COPIA

    @contextlib.contextmanager
    def _aperti(self, scrive: bool) -> Iterator[tuple[int, int]]:
        """I due fogli, con il registro chiuso agli altri intanto che si lavora."""
        aperti: list[int] = []
        try:
            for foglio, modo in ((self.registro, os.O_RDWR), (self.copia, os.O_RDWR | os.O_APPEND)):
                try:
                    aperti.append(os.open(foglio, (modo if scrive else os.O_RDONLY) | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK))
                    com_e = os.fstat(aperti[-1])
                    if not stat.S_ISREG(com_e.st_mode) or com_e.st_size > GRANDE:  # un tubo farebbe aspettare per sempre chi legge
                        raise OSError
                except OSError as errore:
                    nome = "il registro" if foglio is self.registro else "la copia del registro"
                    raise Rotto(f"{nome} non si apre ({type(errore).__name__})") from None
            _chiudi_agli_altri(aperti[0], fcntl.LOCK_EX if scrive else fcntl.LOCK_SH)
            yield aperti[0], aperti[1]
        finally:
            for uno in aperti:
                os.close(uno)

    @staticmethod
    def _tutto(foglio: int) -> bytes:
        with open(foglio, "rb", closefd=False) as lettura:
            return lettura.read()

    def crea(self) -> None:
        """I due fogli vuoti. Se ce n'è già uno si rifiuta: una storia non si ricomincia."""
        for foglio in (self.registro, self.copia):
            if os.path.lexists(foglio):
                raise Rotto("il registro c'è già: non si ricomincia da capo")
        for foglio in (self.registro, self.copia):
            foglio.parent.mkdir(parents=True, exist_ok=True)
            os.close(os.open(foglio, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644))

    def controlla(self, visto: tuple[int, str] | None = None) -> list[dict[str, Any]]:
        """Tutte le righe, se la storia è intera. `visto` è una riga che chi chiama ricorda: deve esserci ancora, uguale."""
        with self._aperti(scrive=False) as (registro, copia):
            dati, seconda = self._tutto(registro), self._tutto(copia)
        righe = leggi_righe(dati)
        _confronta(dati, seconda)
        if visto and (len(righe) < visto[0] or visto[0] and righe[visto[0] - 1]["impronta"] != visto[1]):
            raise Rotto(f"la riga {visto[0]} del registro non è più quella di prima: la storia è stata riscritta")
        return righe

    def scrivi(self, cosa: str, *, dove: str, punta: str, chi: str = "portiere", richiesta: str = "", base: str = "",
               contenuto: str = "", si: dict[str, str] | None = None, adesso: float | None = None) -> dict[str, Any]:
        """Aggiunge una riga, dopo aver riletto tutta la catena. `si` è il sì firmato: il testo e la firma di portiere_si.

        «in arrivo» si scrive PRIMA di mandare a GitHub, «entrata» dopo: se la corrente va via in mezzo si sa che cosa succedeva."""
        campi = {"cosa": cosa, "dove": dove, "chi": chi, "richiesta": richiesta, "punta": punta, "base": base, "contenuto": contenuto}
        for nome, valore in campi.items():
            if not FORME[nome].fullmatch(valore):
                raise ValueError(f"nel registro «{nome}» non può avere questo valore")  # il valore non si ripete: può essere privato
        if cosa in (ARRIVO, ENTRATA) and not contenuto:
            raise ValueError("un'entrata dice sempre quali file contiene")
        if cosa == ARRIVO and (motivo := self.ferme()):
            raise Rotto(motivo)
        with self._aperti(scrive=True) as (registro, copia):
            dati, seconda = self._tutto(registro), self._tutto(copia)
            righe = leggi_righe(dati)
            _confronta(dati, seconda)
            buoni = dati[:dati.rfind(b"\n") + 1]
            os.ftruncate(registro, len(buoni))  # la riga rimasta a metà non è mai arrivata alla copia
            voce = {"n": len(righe) + 1, "ora": int(time.time() if adesso is None else adesso), **campi,
                    **({"si": {"testo": si["testo"], "firma": si["firma"]}} if si else {}),
                    "prima": righe[-1]["impronta"] if righe else INIZIO}
            corpo = json.dumps(voce, ensure_ascii=False).encode()
            nuova = _impronta(corpo).encode() + b" " + corpo + b"\n"
            os.lseek(registro, 0, os.SEEK_END)
            _metti(registro, nuova)
            _metti(copia, buoni[len(seconda):] + nuova)  # se l'ultima volta la copia era rimasta a metà, qui si finisce
        return {**voce, "impronta": nuova[:64].decode()}

    # --- il fermo alle entrate ---

    def ferme(self) -> str:
        """Perché non si può entrare; vuoto se si può. Un foglio che non si legge vale «fermo»."""
        foglio = self.copia.with_name(FERME)
        return "le entrate sono ferme: in main o nel registro c'è qualcosa che non torna" if os.path.lexists(foglio) else ""

    def ferma(self) -> None:
        self.copia.with_name(FERME).touch()

    def riapri(self) -> None:
        self.copia.with_name(FERME).unlink(missing_ok=True)


def _metti(foglio: int, dati: bytes) -> None:
    while dati:
        dati = dati[os.write(foglio, dati):]
    os.fsync(foglio)


def conferma(riga: dict[str, Any]) -> str:
    """La frase per Titolare dopo un'entrata: con questa impronta un giorno si può controllare che la storia sia la stessa."""
    return f"Registro: riga {riga['n']}, impronta {riga['impronta'][:16]}."


def _racconta(riga: dict[str, Any]) -> str:
    quando = time.strftime("%d/%m/%Y %H:%M", time.localtime(riga["ora"]))
    lavoro = f", lavoro {riga['richiesta']}" if riga["richiesta"] else ""
    return f"{riga['n']}. {quando} · {riga['cosa']} · {riga['dove']}{lavoro}, versione {riga['punta'][:8]} ({riga['chi']})"


def _azione(argv: list[str], catena: Catena) -> str:
    if argv == ["crea"]:
        catena.crea()
        return "Il registro è nato, vuoto."
    if argv == ["mostra"]:
        return "\n".join(map(_racconta, catena.controlla()[-20:])) or "Il registro è vuoto."
    if argv[:1] == ["controlla"] and len(argv) <= 2:
        righe = catena.controlla()
        if len(argv) == 1:
            return "Il registro è intero. " + (conferma(righe[-1]) if righe else "Non c'è ancora nessuna riga.")
        trovata = next((riga for riga in righe if len(argv[1]) >= 16 and riga["impronta"].startswith(argv[1])), None)
        if not trovata:
            raise Rotto("questa impronta nel registro non c'è: o è scritta male, o la storia è stata riscritta")
        return f"Il registro è intero, e quell'impronta c'è: {_racconta(trovata)}"
    raise NonPronto("comando sconosciuto: controlla [impronta], mostra, crea")


def main(argv: list[str] | None = None, catena: Catena | None = None) -> int:
    try:
        print(_azione(sys.argv[1:] if argv is None else argv, catena or Catena()))
    except (NonPronto, OSError) as errore:
        print(f"NO: {errore}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
