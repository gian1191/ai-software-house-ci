"""Con che cosa si guarda una pagina «come sul telefono»: l'iPhone finto del Mac oppure il browser (ordine O07).

L'iPhone finto è un programma di Apple e c'è solo sul Mac. Dove manca, la pagina si apre in un browser largo come un
telefono. Non è la stessa cosa: chi legge il risultato deve trovarci scritto NOTA_BROWSER.

    python -m tools.telefono_di_prova http://127.0.0.1:8000/pagina.html
La foto va in una cartella nuova fra i file provvisori, e il comando dice quale. Il posto non si sceglie: così un
indirizzo sbagliato non può scrivere sopra un altro file.
Esce con 0 (foto fatta) o 3 («NON PROVATO», con il perché).
"""
from __future__ import annotations

import os
import sys
import tempfile
import urllib.parse
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from tools import render_check, sistema

SIMULATORE, BROWSER = "simulatore", "browser"
FATTO, NON_PROVATO = 0, 3
LARGHEZZA, ALTEZZA = 390, 844
NOTA_BROWSER = "provato nel browser, non sull'iPhone finto"
ATTESA_PAGINA = 30_000  # millisecondi concessi alla pagina per ogni risposta: una pagina bloccata non ferma la casa
MAX_ELEMENTI = 80
FUORI_FOTO = " (più in basso, fuori dalla foto)"

# I testi e i comandi visibili di tutta la pagina, con il centro in punti dello schermo. Una pagina non pensata per
# il telefono viene rimpicciolita per starci: `scala` riporta le sue misure a quelle dello schermo.
ELEMENTI_SCRIPT = """
  const scala = __LARGHEZZA__ / window.innerWidth, trovati = [];
  const tipi = {A: 'Link', BUTTON: 'Button', INPUT: 'TextField', TEXTAREA: 'TextView', SELECT: 'Picker', SUMMARY: 'Button'};
  for (const e of document.querySelectorAll('body *')) {
    const comando = e.closest('a,button,summary,select,textarea');
    if (comando && comando !== e) continue;
    const suo = [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    if (!tipi[e.tagName] && !suo) continue;
    if (['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE'].includes(e.tagName) || e.type === 'hidden') continue;
    const r = e.getBoundingClientRect(), x = (r.left + r.width / 2) * scala, y = (r.top + r.height / 2) * scala;
    if (r.width < 2 || r.height < 2 || x < 0 || x > __LARGHEZZA__ || y < 0) continue;
    if (!e.checkVisibility({opacityProperty: true, visibilityProperty: true})) continue;
    const testo = (e.getAttribute('aria-label') || e.innerText || e.getAttribute('placeholder')
      || (e.type === 'password' ? '' : e.value) || '').trim().replace(/\\s+/g, ' ');
    trovati.push({tipo: tipi[e.tagName] || 'StaticText', testo: testo.slice(0, 60), x: Math.round(x), y: Math.round(y),
                  spento: !!e.disabled});
    if (trovati.length >= __MASSIMO__) break;
  }
  return trovati;
"""


class NonProvato(RuntimeError):
    """La pagina non si è potuta guardare: il messaggio dice perché."""


def quale(sistema: str, ambiente: Mapping[str, str] = os.environ) -> str:
    """«simulatore» solo sul Mac con un iPhone finto scelto (IOS_SIMULATOR_UDID); altrimenti «browser»."""
    return SIMULATORE if sistema == "mac" and ambiente.get("IOS_SIMULATOR_UDID") else BROWSER


def _di_questo_computer(url: str) -> tuple[str, str]:
    """L'indirizzo da aprire e il suo «nome:porta», l'unico posto che il browser potrà raggiungere."""
    parti = urllib.parse.urlsplit(url)
    if parti.scheme != "http" or parti.hostname not in ("127.0.0.1", "localhost"):
        raise NonProvato("il browser di prova apre solo pagine di questo computer (http://127.0.0.1:…)")
    casa = f"127.0.0.1:{parti.port or 80}"
    return urllib.parse.urlunsplit(parti._replace(netloc=casa)), casa


def _apri(p, casa: str):
    """Su Linux WebKit (il motore di Safari) se è installato, altrimenti il browser delle altre prove. Chiusi alla rete.

    Sul Mac mai WebKit: lì l'eccezione `casa` con la porta non vale, e la pagina non si apre (promozione del 31/12/2026).
    """
    if sistema.nome() == "linux" and Path(p.webkit.executable_path).exists():
        return p.webkit.launch(proxy={"server": "http://127.0.0.1:9", "bypass": casa})
    return render_check.apri_browser(p, casa)


def _chiedi(pagina, corpo: str) -> Any:
    """Esegue `corpo` (con il suo `return`) nella pagina. `evaluate` aspetterebbe per sempre una pagina bloccata."""
    risposta = pagina.wait_for_function(f"() => ({{valore: (() => {{ {corpo}\n }})()}})", timeout=ATTESA_PAGINA)
    return risposta.json_value().get("valore")


def _prepara(pagina, script: str) -> Any:
    """Esegue `script` una volta sola, anche se cambia pagina (in quel caso il suo risultato non si sa: None)."""
    pagina.evaluate("() => { window.__prepara = {}; setTimeout(() => { try { window.__prepara.esito = {valore: "
                    f"(() => {{ {script}\n }})()}} }} catch (e) {{ window.__prepara.esito = {{errore: String(e)}} }} }}, 0) }}")
    aspetta = "() => window.__prepara ? window.__prepara.esito : {valore: null}"
    try:
        esito = pagina.wait_for_function(aspetta, timeout=ATTESA_PAGINA).json_value()
    except Exception as err:  # noqa: BLE001 - la pagina è cambiata mentre si leggeva il risultato
        if "context was destroyed" not in str(err):
            raise
        esito = {}
    if esito.get("errore"):
        raise NonProvato(f"mobile.setup_js si è fermato: {esito['errore'][:200]}")
    return esito.get("valore")


def _in_parole(elemento: dict, altezza: int) -> str:
    """Una riga come quelle dell'iPhone finto: tipo, testo e centro in punti."""
    return (f"{elemento['tipo']} '{elemento['testo']}' @ {elemento['x']},{elemento['y']}"
            + (" (disabilitato)" if elemento["spento"] else "") + (FUORI_FOTO if elemento["y"] > altezza else ""))


def _guarda_con(p, url: str, larghezza: int, altezza: int, prepara: str, attesa: float) -> dict:
    indirizzo, casa = _di_questo_computer(url)
    browser = _apri(p, casa)
    try:
        contesto = browser.new_context(viewport={"width": larghezza, "height": altezza}, device_scale_factor=2,
                                       is_mobile=True, has_touch=True, locale="it-IT", service_workers="block")
        contesto.add_init_script("delete window.RTCPeerConnection; delete window.webkitRTCPeerConnection;")
        fuori: list[str] = []

        def ferma(rotta) -> None:
            fuori.append(rotta.request.url)
            rotta.abort()

        contesto.route(lambda altro: urllib.parse.urlsplit(altro).scheme in ("http", "https")
                       and urllib.parse.urlsplit(altro).netloc != casa, ferma)
        pagina = contesto.new_page()
        risposta = pagina.goto(indirizzo, wait_until="load", timeout=ATTESA_PAGINA)
        if risposta is None or not risposta.ok:
            raise NonProvato(f"la pagina non si apre (risposta {risposta.status if risposta else 'assente'})")
        pagina.wait_for_timeout(attesa * 1000)
        visto: dict = {"motore": browser.browser_type.name}
        if prepara:
            visto["skipped_screen"] = _chiedi(pagina, "return (document.body.innerText || '').trim().slice(0, 600)")
            visto["setup_result"] = _prepara(pagina, prepara)
            pagina.wait_for_timeout(attesa * 1000)
        elementi = _chiedi(pagina, ELEMENTI_SCRIPT.replace("__LARGHEZZA__", str(larghezza))
                           .replace("__MASSIMO__", str(MAX_ELEMENTI)))
        visto["elementi"] = [_in_parole(e, altezza) for e in elementi]
        visto["foto"] = pagina.screenshot(timeout=ATTESA_PAGINA)
        visto["fermate"] = len(fuori)
        return visto
    finally:
        browser.close()


def guarda(url: str, larghezza: int = LARGHEZZA, altezza: int = ALTEZZA, prepara: str = "", attesa: float = 1) -> dict:
    """Apre la pagina e restituisce foto (PNG), elementi, motore usato e quante cose di internet sono state fermate.

    `prepara` è lo script mobile.setup_js, `attesa` i secondi dopo l'apertura. Se non si riesce solleva NonProvato.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as err:
        raise NonProvato("manca Playwright") from err
    try:
        with sync_playwright() as p:
            return _guarda_con(p, url, larghezza, altezza, prepara, attesa)
    except NonProvato:
        raise
    except Exception as err:  # noqa: BLE001 - browser assente o pagina bloccata: non provato, con il perché
        raise NonProvato(f"{type(err).__name__}: {(str(err).splitlines() or [''])[0][:300]}") from err


def screenshot_browser(url: str, uscita: Path, larghezza: int = LARGHEZZA, altezza: int = ALTEZZA) -> int:
    """Salva in `uscita` la pagina vista nel browser. Restituisce 0, oppure 3 scrivendo «NON PROVATO» e il perché."""
    try:
        visto = guarda(url, larghezza, altezza)
    except NonProvato as err:
        print(f"NON PROVATO: {err}")
        return NON_PROVATO
    Path(uscita).write_bytes(visto["foto"])
    print(f"Foto fatta: {NOTA_BROWSER} (motore {visto['motore']}, {larghezza} punti, {len(visto['elementi'])} elementi, "
          f"{visto['fermate']} richieste a internet fermate)")
    return FATTO


def main(argomenti: list[str] | None = None) -> int:
    argomenti = sys.argv[1:] if argomenti is None else argomenti
    if len(argomenti) != 1:
        print("Uso: python -m tools.telefono_di_prova http://127.0.0.1:<porta>/<pagina>", file=sys.stderr)
        return 2
    foto = Path(tempfile.mkdtemp(prefix="telefono-di-prova-")) / "foto.png"
    codice = screenshot_browser(argomenti[0], foto)
    if codice == FATTO:
        print(f"La foto è in {foto}")
    else:
        foto.parent.rmdir()
    return codice


if __name__ == "__main__":
    sys.exit(main())
