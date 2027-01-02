"""Disegna il QR dell'app dei codici, senza programmi da installare (ordine O41, seconda parte).

Perché: il QR contiene il segreto dei codici. Disegnarlo qui vuol dire non darlo in mano a una libreria di altri.
Fa un solo tipo di QR (ISO/IEC 18004: versione 6, correzione L, testo a byte, maschera 0), che basta per un indirizzo `otpauth://`.
"""
from __future__ import annotations

LATO = 41
DATI, CORREZIONE = 68, 18  # byte di ognuno dei due blocchi
LUNGO = 134  # byte di testo che ci stanno
FORMATO = 0b111011111000100  # correzione L e maschera 0, già con i suoi segni di controllo


def _per(uno: int, due: int) -> int:
    """La moltiplicazione usata dalla correzione degli errori (GF(256), 0x11D)."""
    fatto = 0
    for bit in range(7, -1, -1):
        fatto = (fatto << 1) ^ ((fatto >> 7) * 0x11D) ^ ((due >> bit & 1) * uno)
    return fatto


def _correzione(blocco: bytes) -> bytes:
    generatore, radice = [0] * (CORREZIONE - 1) + [1], 1
    for _ in range(CORREZIONE):
        generatore = [_per(valore, radice) ^ (generatore[posto + 1] if posto + 1 < CORREZIONE else 0)
                      for posto, valore in enumerate(generatore)]
        radice = _per(radice, 2)
    resto = [0] * CORREZIONE
    for byte in blocco:
        fattore = byte ^ resto.pop(0)
        resto = [valore ^ _per(pezzo, fattore) for valore, pezzo in zip([*resto, 0], generatore, strict=True)]
    return bytes(resto)


def _byte(testo: bytes) -> bytes:
    """I byte nell'ordine in cui si disegnano: testo, riempimento e correzione, un byte per blocco alla volta."""
    grezzo = (0b0100 << 8 | len(testo)) << 8 * len(testo) | int.from_bytes(testo, "big")
    dati = (grezzo << 4).to_bytes(len(testo) + 2, "big")
    dati += (b"\xec\x11" * DATI)[:2 * DATI - len(dati)]
    blocchi = dati[:DATI], dati[DATI:]
    return bytes(byte for lati in (blocchi, [_correzione(blocco) for blocco in blocchi]) for coppia in zip(*lati, strict=True) for byte in coppia)


def quadretti(testo: str) -> list[list[bool]]:
    """Il QR come righe di quadretti: True è nero."""
    scritto = testo.encode()
    if len(scritto) > LUNGO:
        raise ValueError("il testo è troppo lungo per questo QR")
    fissi: dict[tuple[int, int], bool] = {}  # (riga, colonna) → nero
    for posto in range(LATO):
        fissi[6, posto] = fissi[posto, 6] = posto % 2 == 0
    for riga, colonna, raggio in ((3, 3, 4), (3, LATO - 4, 4), (LATO - 4, 3, 4), (34, 34, 2)):  # i tre angoli e il quadratino
        for giu in range(-raggio, raggio + 1):
            for lato in range(-raggio, raggio + 1):
                if 0 <= riga + giu < LATO and 0 <= colonna + lato < LATO:
                    lontano = max(abs(giu), abs(lato))
                    fissi[riga + giu, colonna + lato] = lontano != 1 if raggio == 2 else lontano not in (2, 4)
    for bit in range(15):
        nero = bool(FORMATO >> bit & 1)
        fissi[bit if bit < 6 else bit + 1 if bit < 8 else LATO - 15 + bit, 8] = nero
        fissi[8, LATO - 1 - bit if bit < 8 else 7 if bit == 8 else 14 - bit] = nero
    fissi[LATO - 8, 8] = True
    bit_da_mettere = (byte >> posto & 1 for byte in _byte(scritto) for posto in range(7, -1, -1))
    tela = [[fissi.get((riga, colonna), False) for colonna in range(LATO)] for riga in range(LATO)]
    su = True
    for destra in (*range(LATO - 1, 6, -2), 5, 3, 1):  # a coppie di colonne, da destra, saltando quella a tratti
        for riga in (range(LATO - 1, -1, -1) if su else range(LATO)):
            for colonna in (destra, destra - 1):
                if (riga, colonna) not in fissi:
                    tela[riga][colonna] = bool(next(bit_da_mettere, 0)) != ((riga + colonna) % 2 == 0)
        su = not su
    return tela


def svg(testo: str) -> str:
    """Il QR come disegno da mettere in una pagina, con il bordo bianco che serve alle fotocamere."""
    neri = "".join(f"M{colonna + 4} {riga + 4}h1v1h-1z" for riga, linea in enumerate(quadretti(testo)) for colonna, nero in enumerate(linea) if nero)
    return (f'<svg id="qr" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {LATO + 8} {LATO + 8}" shape-rendering="crispEdges" role="img" '
            f'aria-label="QR per l\'app dei codici"><path fill="#fff" d="M0 0h{LATO + 8}v{LATO + 8}H0z"/><path fill="#000" d="{neri}"/></svg>')
