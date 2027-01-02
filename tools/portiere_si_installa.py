"""Mette il programma dei sì su Cloudflare, collega l'app dei codici e fa una prova (ordine O41).

La riga la lancia Titolare, da una copia nuova di `main` (docs/guida/mac-o-oracle.md, tappa 5). Chiede tre chiavi, che si incollano
senza vederle: GitHub in sola lettura, Cloudflare e il bot nuovo di Telegram. Nessuna finisce su disco, nei registri o sullo schermo.

1. Guarda che ogni chiave sia giusta, e che quella di GitHub non possa scrivere.
2. Riconosce l'account Telegram di Titolare con un numero che lui scrive al bot.
3. Crea da sé le altre parole segrete, mette il programma su Cloudflare e gli collega il bot.
4. Mostra il QR e i codici di riserva in una pagina che si apre solo su questo computer, una volta, per 5 minuti.
5. Fa una prova vera: un codice sbagliato e uno giusto. Il sì della prova si controlla e si butta: in `main` non entra niente.

Si può rilanciare: rifà tutto da capo, e quello di prima non vale più.

Con «cambia» mostra solo il QR di un'app nuova. Funziona solo sul computer che ha acceso il programma, per 5 minuti dopo che Titolare
ha toccato «Cambia app dei codici» sul bot e scritto un codice giusto. Per questo sul computer resta un foglio, che legge solo il suo
utente, con l'indirizzo del programma e la parola del computer: da sola non dà nessun sì e non fa vedere nessun QR.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import getpass
import json
import os
import secrets
import sys
import threading
import time
import webbrowser
from collections.abc import Callable
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import requests
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

if __name__ == "__main__":  # lanciato con «python -I»: la cartella del progetto si aggiunge a mano
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools import notifica_esito, portiere_si as si
from tools.portiere_si_qr import svg

CLOUDFLARE, TELEGRAM, GITHUB = "https://api.cloudflare.com/client/v4", "https://api.telegram.org", "https://api.github.com"
NOME = "si-per-main"
FOGLIO = Path.home() / ".config" / NOME / "computer.json"
MEMORIA = "uno"  # il nome della prima forma della memoria: si crea una volta sola
# Dopo questa data Cloudflare non mette più da solo la sua libreria `workers`, e servirebbe un programma in più per caricarla.
DATA = "2026-04-20"
ATTESA_BOT, ATTESA_SVEGLIA, ATTESA_PROVA = 300, 180, 900  # secondi
TESTATE_PAGINA = {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                  "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY"}


class Fermo(Exception):
    """Ci si ferma: il perché è una frase per Titolare."""


Domanda = Callable[..., tuple[int, Any]]


def chiedi_vero(metodo: str, indirizzo: str, testate: dict[str, str] | None = None, **scelte: Any) -> tuple[int, Any]:
    """Il numero della risposta e il suo contenuto. Nell'errore non si scrive l'indirizzo: quello di Telegram contiene la chiave."""
    try:
        # Con un `auth` suo, requests non va a prendere un'altra chiave dal foglio ~/.netrc del computer.
        risposta = requests.request(metodo, indirizzo, headers={"User-Agent": NOME, **(testate or {})}, timeout=40, allow_redirects=False,
                                    auth=lambda domanda: domanda, **scelte)
    except requests.RequestException:
        raise Fermo("un sito non risponde: guarda la connessione e rilancia la stessa riga") from None
    try:
        return risposta.status_code, risposta.json()
    except ValueError:
        return risposta.status_code, None


@dataclass
class Attrezzi:
    """Quello che tocca il mondo: nelle prove è finto."""

    chiedi: Domanda = chiedi_vero
    nascosto: Callable[[str], str] = getpass.getpass
    scritto: Callable[[str], str] = input
    di: Callable[[str], None] = print
    apri: Callable[[str], Any] = webbrowser.open
    ora: Callable[[], float] = time.time
    dormi: Callable[[float], None] = time.sleep
    avvisa: Callable[[str, str], Any] = notifica_esito.manda  # il bot degli avvisi, che non è quello dei sì
    foglio: Path = FOGLIO


# --- le tre chiavi --------------------------------------------------------------------------------------------------

@dataclass
class Cloudflare:
    attrezzi: Attrezzi
    chiave: str
    conto: str = ""

    def __call__(self, metodo: str, strada: str, **scelte: Any) -> Any:
        codice, dati = self.attrezzi.chiedi(metodo, CLOUDFLARE + strada, {"Authorization": f"Bearer {self.chiave}"}, **scelte)
        if codice != 200 or not isinstance(dati, dict) or dati.get("success") is not True:
            errori = dati.get("errors") if isinstance(dati, dict) else None
            perche = "; ".join(si._pulita(str(uno.get("message"))) for uno in errori or [] if isinstance(uno, dict))
            raise Fermo(f"Cloudflare dice di no ({codice}){': ' + perche if perche else ''}")
        return dati.get("result")

    def trova_conto(self) -> None:
        conti = self("GET", "/accounts") or []
        if len(conti) != 1:
            raise Fermo(f"la chiave di Cloudflare deve vedere un conto solo, e ne vede {len(conti)}: rifalla dal link della guida")
        self.conto = f"/accounts/{conti[0]['id']}/workers"


@dataclass
class Bot:
    attrezzi: Attrezzi
    chiave: str

    def __call__(self, cosa: str, **dati: Any) -> Any:
        codice, risposta = self.attrezzi.chiedi("POST", f"{TELEGRAM}/bot{self.chiave}/{cosa}", json=dati)
        if codice != 200 or not isinstance(risposta, dict) or risposta.get("ok") is not True:
            raise Fermo(f"Telegram dice di no ({codice}): la chiave del bot non è giusta, oppure il bot è usato da un altro programma")
        return risposta.get("result")


def _chiave(attrezzi: Attrezzi, nome: str) -> str:
    valore = attrezzi.nascosto(f"Incolla {nome} e premi Invio (non si vede niente, è giusto così): ").strip()
    if not valore or not valore.isascii() or not valore.isprintable() or "/" in valore or " " in valore:
        raise Fermo("quella non sembra una chiave: rilancia la stessa riga e riprova")
    return valore


def guarda_github(attrezzi: Attrezzi, chiave: str) -> str:
    """La punta di `sviluppo` da usare per la prova. Si ferma se la chiave può scrivere o se non c'è niente da approvare."""
    async def chiedi(metodo: str, indirizzo: str, testate: dict[str, str], dati: dict[str, Any]) -> Any:
        return attrezzi.chiedi(metodo, indirizzo, testate, json=dati)[1]

    async def guarda() -> str:
        github = si.GitHub(chiedi, chiave)
        punta = (await github.punte())[2]
        await github.entra(punta)
        return punta

    # Un ramo senza nome non può nascere: chi può scrivere riceve «domanda sbagliata», chi può solo leggere «vietato».
    codice, _ = attrezzi.chiedi("POST", f"{GITHUB}/repos/{si.PROGETTO}/git/refs", {"Authorization": f"Bearer {chiave}"},
                                json={"ref": "refs/heads/", "sha": "0" * 40})
    if codice != 403:
        raise Fermo("la chiave di GitHub deve vedere solo questo progetto e solo leggere: rifalla dal link della guida")
    try:
        return asyncio.run(guarda())
    except si.NonSo as perche:
        raise Fermo(f"non posso fare la prova adesso: {perche}") from None


def riconosci(attrezzi: Attrezzi, bot: Bot) -> str:
    """Il numero dell'account di Titolare, letto da Telegram: è di chi scrive al bot il numero che si vede solo qui."""
    nome = si._pulita(str(bot("getMe").get("username")))
    if attrezzi.scritto(f"Il bot è @{nome}. È quello nuovo, fatto solo per i sì? Scrivi sì o no: ").strip().lower() not in ("sì", "si"):
        raise Fermo("serve un bot nuovo: quello degli avvisi non va bene")
    bot("deleteWebhook", drop_pending_updates=True)
    numero = f"{secrets.randbelow(10 ** 6):06d}"
    attrezzi.di(f"\nApri Telegram, cerca @{nome}, tocca Avvia e scrivigli questo numero: {numero}")
    fine, dopo = attrezzi.ora() + ATTESA_BOT, 0
    while attrezzi.ora() < fine:
        for arrivo in bot("getUpdates", offset=dopo, timeout=20, allowed_updates=["message"]):
            dopo = arrivo["update_id"] + 1
            messaggio = arrivo.get("message") or {}
            if (messaggio.get("chat") or {}).get("type") == "private" and str(messaggio.get("text", "")).strip() == numero:
                attrezzi.di("Ti ho riconosciuto.")
                return str(messaggio["from"]["id"])
    raise Fermo("non è arrivato il numero sul bot: rilancia la stessa riga")


# --- il programma su Cloudflare -------------------------------------------------------------------------------------

def carica(cloudflare: Cloudflare, chiavi: si.Chiavi) -> str:
    """Mette il programma e le sue chiavi su Cloudflare. Risponde con il suo indirizzo."""
    # L'indirizzo del conto viene prima di tutto: finché manca, Cloudflare rifiuta il programma (403, visto dal vero il 2/1/2027).
    try:
        sotto = (cloudflare("GET", f"{cloudflare.conto}/subdomain") or {}).get("subdomain")
    except Fermo:  # un conto nuovo non ce l'ha ancora
        sotto = None
    if not sotto:
        sotto = cloudflare("PUT", f"{cloudflare.conto}/subdomain", json={"subdomain": f"casa-{secrets.token_hex(5)}"})["subdomain"]
    presenti = {uno.get("id"): uno.get("migration_tag") for uno in cloudflare("GET", f"{cloudflare.conto}/scripts") or []}
    modulo = Path(si.__file__).name
    foglio: dict[str, Any] = {
        "main_module": modulo, "compatibility_date": DATA, "compatibility_flags": ["python_workers"],
        "observability": {"enabled": False}, "logpush": False,
        "bindings": [{"type": "durable_object_namespace", "name": "RICORDO", "class_name": "Ricordo"},
                     *({"type": "secret_text", "name": nome.upper(), "text": valore} for nome, valore in vars(chiavi).items())]}
    if presenti.get(NOME) != MEMORIA:
        foglio["migrations"] = {"new_tag": MEMORIA, "steps": [{"new_sqlite_classes": ["Ricordo"]}]}
    cloudflare("PUT", f"{cloudflare.conto}/scripts/{NOME}", files={
        "metadata": (None, json.dumps(foglio), "application/json"),
        modulo: (modulo, Path(si.__file__).read_bytes(), "text/x-python")})
    cloudflare("POST", f"{cloudflare.conto}/scripts/{NOME}/subdomain", json={"enabled": True, "previews_enabled": False})
    return f"https://{NOME}.{sotto}.workers.dev"


@dataclass
class Programma:
    """Il programma dei sì, chiamato dal computer."""

    attrezzi: Attrezzi
    indirizzo: str
    parola_mac: str
    parola_portiere: str = ""

    def __call__(self, strada: str, dati: dict[str, Any]) -> dict[str, Any] | None:
        """La risposta, oppure None se per adesso non risponde come deve."""
        parola = self.parola_mac if strada == "/app" else self.parola_portiere
        try:
            codice, risposta = self.attrezzi.chiedi("POST", self.indirizzo + strada, {"Authorization": f"Bearer {parola}"}, json=dati)
        except Fermo:
            return None
        return risposta if codice == 200 and isinstance(risposta, dict) and "stato" in risposta else None

    def sveglia(self) -> None:
        """Aspetta che Cloudflare lo faccia partire con le chiavi nuove: la prima volta ci mette un po'."""
        fine = self.attrezzi.ora() + ATTESA_SVEGLIA
        while self.attrezzi.ora() < fine:
            if (self("/app", {}) or {}).get("stato") == "spenta":
                return
            self.attrezzi.dormi(5)
        raise Fermo("il programma è su Cloudflare ma non risponde: rilancia la stessa riga fra 10 minuti, e se succede ancora scrivilo a Claude")


def ricorda(foglio: Path, programma: Programma) -> None:
    """Salva come si chiama il programma da questo computer, in un foglio che legge solo questo utente."""
    foglio.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    provvisorio = foglio.with_name(f"{foglio.name}.{secrets.token_hex(4)}")
    with open(os.open(provvisorio, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as aperto:
        json.dump({"indirizzo": programma.indirizzo, "parola": programma.parola_mac}, aperto)
    provvisorio.replace(foglio)


# --- la pagina con il QR --------------------------------------------------------------------------------------------

def pagina(indirizzo: str, riserva: list[str], segno: str) -> str:
    """La pagina da inquadrare. `segno` lascia partire solo lo stile e il programma scritti qui."""
    segreto = indirizzo.partition("secret=")[2].partition("&")[0]
    codici = "".join(f"<li>{uno}</li>" for uno in riserva)
    return f"""<!doctype html><html lang="it"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>App dei codici</title>
<style nonce="{segno}">body{{font:18px/1.5 system-ui;max-width:40rem;margin:2rem auto;padding:0 1rem;color:#111;background:#fff}}
svg{{width:min(20rem,100%)}}code,li{{font:16px/1.7 ui-monospace,monospace;overflow-wrap:anywhere}}button{{font:inherit;padding:.6rem 1rem}}
@media print{{#app,button{{display:none}}}}</style>
<h1>App dei codici</h1><p id="stato" role="status">Hai 5 minuti.</p>
<div id="app"><ol><li>Con il telefono inquadra il QR e salvalo nell'app Password.</li><li>Scrivi al bot dei sì il codice a 6 cifre che vedi.</li></ol>
{svg(indirizzo)}
<p>Non riesci a inquadrarlo? Questo è il segreto da scrivere a mano, con SHA-256: <code>{segreto}</code></p></div>
<div id="riserva"><h2>Codici di riserva</h2><p>Servono se perdi il telefono. Ognuno vale una volta. Tienine una copia su carta. Dopo non si vedono più.</p>
<ul>{codici}</ul><button type="button">Stampa</button></div>
<script nonce="{segno}">
const via = nome => document.getElementById(nome)?.remove(), stato = document.getElementById("stato");
document.querySelector("button").onclick = () => print();
const giro = setInterval(async () => {{
  let dice = "scaduta";
  try {{ dice = await (await fetch(location.href + "/stato", {{cache: "no-store"}})).text(); }} catch {{}}
  if (dice === "aspetta") return;
  clearInterval(giro); via("app");
  if (dice === "accesa") stato.textContent = "App collegata. Salva i codici di riserva qui sotto, poi chiudi la pagina.";
  else {{ via("riserva"); stato.textContent = "Pagina scaduta. Butta quello che hai salvato e rilancia la riga nel Terminale."; }}
}}, 2000);
</script></html>"""


class Pagina:
    """Un posto che ascolta solo su questo computer e dà la pagina una volta sola, a chi sa il suo indirizzo segreto."""

    def __init__(self, indirizzo_app: str, riserva: list[str]) -> None:
        self.stato, self.viste = "aspetta", 0
        strada, segno, lucchetto = f"/{secrets.token_urlsafe(32)}", secrets.token_urlsafe(16), threading.Lock()
        testo = pagina(indirizzo_app, riserva, segno).encode()
        regole = f"default-src 'none'; style-src 'nonce-{segno}'; script-src 'nonce-{segno}'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"
        fuori = self

        class Risponde(BaseHTTPRequestHandler):
            timeout = 10

            def do_GET(self) -> None:  # il nome lo vuole Python
                codice, corpo = 404, b""
                if self.headers.get("Host") == fuori.posto:  # un sito che si finge questo computer ha un altro nome
                    if self.path == strada + "/stato":
                        codice, corpo = 200, fuori.stato.encode()
                    elif self.path == strada:
                        with lucchetto:
                            fuori.viste += 1
                            prima = fuori.viste == 1 and fuori.stato == "aspetta"
                        codice, corpo = (200, testo) if prima else (410, "Questa pagina si apre una volta sola.".encode())
                self.send_response(codice)
                for nome, valore in {**TESTATE_PAGINA, "Content-Security-Policy": regole, "Content-Length": str(len(corpo))}.items():
                    self.send_header(nome, valore)
                self.end_headers()
                self.wfile.write(corpo)

            def log_message(self, *_: Any) -> None:
                """Nessun registro: l'indirizzo è segreto."""

        self.servizio = ThreadingHTTPServer(("127.0.0.1", 0), Risponde)
        self.posto = f"127.0.0.1:{self.servizio.server_port}"
        self.indirizzo = f"http://127.0.0.1:{self.servizio.server_port}{strada}"
        threading.Thread(target=self.servizio.serve_forever, daemon=True).start()


def collega_app(attrezzi: Attrezzi, programma: Programma) -> None:
    """Il QR sul computer, il primo codice sul bot."""
    dato = programma("/app", {"cosa": "qr"})
    if dato and dato["stato"] == "accesa":
        raise Fermo(f"prima tocca «{si.CAMBIA}» sul bot dei sì e scrivi un codice. Poi hai 5 minuti per lanciare questa riga")
    if not dato or dato["stato"] != "qr":
        raise Fermo("il programma non mi ha dato il QR: aspetta 5 minuti e rilancia la stessa riga")
    mostra = Pagina(f"otpauth://totp/Casa:main?secret={dato['segreto']}&issuer=Casa&algorithm=SHA256&digits=6&period=30", dato["riserva"])
    try:
        attrezzi.di("\nSi apre una pagina con il QR. Inquadralo con il telefono, poi scrivi al bot il codice a 6 cifre. Hai 5 minuti.")
        attrezzi.apri(mostra.indirizzo)
        fine = attrezzi.ora() + si.PER_IL_QR
        while mostra.stato == "aspetta":
            attrezzi.dormi(3)
            risposta = programma("/app", {}) or {"stato": "aspetta"}
            if mostra.viste > 1:
                mostra.stato = "scaduta"
                raise Fermo("la pagina del QR è stata aperta due volte: non scrivere nessun codice al bot, aspetta 5 minuti e rilancia la stessa riga")
            if risposta["stato"] == "accesa" and risposta["quale"] == dato["quale"]:  # un'altra app accesa è quella vecchia
                mostra.stato = "accesa"
            elif risposta["stato"] != "aspetta" or attrezzi.ora() >= fine:
                mostra.stato = "scaduta"
                raise Fermo("il tempo per il QR è finito: butta quello che hai salvato nell'app e rilancia la stessa riga")
        attrezzi.scritto("App collegata. Salva i codici di riserva che vedi nella pagina, poi premi Invio qui: ")
    finally:
        attrezzi.dormi(4)  # la pagina chiede ogni 2 secondi: così fa in tempo a pulirsi
        mostra.servizio.shutdown()
        mostra.servizio.server_close()


# --- la prova vera --------------------------------------------------------------------------------------------------

def prova(attrezzi: Attrezzi, programma: Programma, punta: str, pubblica: bytes) -> None:
    """Un sì vero dall'inizio alla fine. Lo riceve solo questo programma, che lo controlla e lo butta."""
    attrezzi.di("\nAdesso la prova. In main non entra niente: questo sì lo controllo e lo butto.")
    fine, detto = attrezzi.ora() + ATTESA_PROVA, ""
    while attrezzi.ora() < fine:
        risposta = programma("/apri", {"punta": punta}) or {"stato": "non so", "perche": "non risponde"}
        if risposta["stato"] == "si":
            base = json.loads(risposta["testo"])["base"]
            try:
                si.controlla(risposta["testo"], risposta["firma"], pubblica, base=base, punta=punta, adesso=attrezzi.ora())
            except si.NonVale as perche:
                raise Fermo(f"la prova non è riuscita: {perche}") from None
            attrezzi.di("Prova riuscita: il sì è firmato bene. L'ho buttato, main non è cambiato.")
            return
        if risposta["stato"] == "fermo":
            raise Fermo("troppi codici sbagliati: il bot si è fermato per un giorno, come deve")
        frase = (f"Ti è arrivato un messaggio dal bot. Il numero deve essere {risposta['numero']}.\n"
                 "1. Tocca il tasto e scrivi un codice sbagliato, per esempio 000000: deve dirti di no.\n"
                 "2. Aspetta che nell'app il codice cambi, poi scrivi quello giusto." if risposta["stato"] == "aspetta"
                 else f"Aspetto: {risposta.get('perche', risposta['stato'])}")
        if frase != detto:
            attrezzi.di(frase)
            detto = frase
        attrezzi.dormi(5)
    raise Fermo("la prova non è finita in tempo: il bot è acceso, ma scrivi a Claude che la prova manca")


def accendi(attrezzi: Attrezzi) -> None:
    attrezzi.di("Ti chiedo tre chiavi. Non scriverle mai in chat. La guida dice dove si creano.\n")
    github = _chiave(attrezzi, "la chiave di GitHub")
    punta = guarda_github(attrezzi, github)
    cloudflare = Cloudflare(attrezzi, _chiave(attrezzi, "la chiave di Cloudflare"))
    cloudflare.trova_conto()
    bot = Bot(attrezzi, _chiave(attrezzi, "la chiave del bot nuovo"))
    padrone = riconosci(attrezzi, bot)
    firma = Ed25519PrivateKey.generate()
    pubblica = firma.public_key().public_bytes_raw()
    privata = firma.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    chiavi = si.Chiavi(bot=bot.chiave, github=github, padrone=padrone, firma=base64.b64encode(privata).decode(),
                       **{nome: secrets.token_urlsafe(32) for nome in ("parola_telegram", "parola_portiere", "parola_mac", "codici")})
    attrezzi.di("\nMetto il programma su Cloudflare. Ci vuole un minuto o due.")
    programma = Programma(attrezzi, carica(cloudflare, chiavi), chiavi.parola_mac, chiavi.parola_portiere)
    ricorda(attrezzi.foglio, programma)
    programma.sveglia()
    bot("setWebhook", url=programma.indirizzo + "/telegram", secret_token=chiavi.parola_telegram, allowed_updates=["message", "callback_query"],
        drop_pending_updates=True)
    collega_app(attrezzi, programma)
    prova(attrezzi, programma, punta, pubblica)
    attrezzi.di("\nFatto. Adesso due cose:\n1. Togli la chiave di Cloudflare, non serve più: https://dash.cloudflare.com/profile/api-tokens\n"
                f"2. Copia a Claude questa riga. Non è segreta:\nchiave pubblica dei sì: {base64.b64encode(pubblica).decode()}")


def cambia(attrezzi: Attrezzi) -> None:
    """Il QR di un'app nuova. Il permesso lo dà il programma dei sì, dopo un codice giusto scritto al bot."""
    try:
        dati = json.loads(attrezzi.foglio.read_text(encoding="utf-8"))
        programma = Programma(attrezzi, dati["indirizzo"], dati["parola"])
    except (OSError, ValueError, KeyError, TypeError):
        raise Fermo("questo computer non è quello che ha acceso il bot dei sì: lancia la riga su quello, oppure rifai l'accensione") from None
    collega_app(attrezzi, programma)
    attrezzi.avvisa("Riuscito: cambiata l'app dei codici",
                     "Adesso per i sì vale quella nuova.\nTu: se non l'hai cambiata tu, tocca «Ferma tutto» nell'ufficio")
    attrezzi.di("\nFatto: adesso vale l'app nuova. Togli quella vecchia dal telefono e butta i codici di riserva di prima.")


def main(attrezzi: Attrezzi | None = None, fai: Callable[[Attrezzi], None] | None = None) -> int:
    attrezzi = attrezzi or Attrezzi()
    try:
        (fai or accendi)(attrezzi)
    except Fermo as perche:
        attrezzi.di(f"\nMi fermo: {perche}.")
        return 1
    except (KeyboardInterrupt, EOFError):
        attrezzi.di("\nFermato da te. Per riprovare rilancia la stessa riga.")
        return 1
    return 0


if __name__ == "__main__":
    with contextlib.suppress(BrokenPipeError):
        sys.exit(main(fai=cambia if sys.argv[1:] == ["cambia"] else None))
