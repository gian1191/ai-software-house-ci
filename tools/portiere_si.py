"""Il sì di Titolare per `main`: un tocco su Telegram e un codice a 6 cifre (ordine O41).

Perché: in `main` entra solo quello che ha approvato lui, e nessuno può fingersi lui. Questo programma gira su Cloudflare, lontano
dalla macchina Oracle e dal Mac. Non porta niente in `main`: dà solo un sì firmato, e chi porta il lavoro lo controlla.

1. Il portiere del progetto chiede un sì per una versione (`/apri`). Il programma legge da sé su GitHub che cosa entra.
2. Il bot dei sì scrive a Titolare che cosa entra, con un numero corto: deve essere uguale a quello che il portiere scrive su GitHub.
3. Titolare tocca il tasto, poi scrive il codice della sua app: due chiavi diverse. Il codice vale una volta sola.
4. Il programma firma il sì per quella versione, sopra quel `main`, per pochi minuti. Il portiere lo ritira rifacendo `/apri`.

La prima volta l'app dei codici si collega con `/app`: la chiede solo il programma che installa, tools/portiere_si_installa.py,
e il QR si vede una volta sola sul computer di Titolare. L'app vale dopo il primo codice giusto scritto al bot.
Per cambiarla c'è un tasto sul bot: vuole un codice dell'app vecchia o uno di riserva, poi dà la riga da lanciare sul Mac. L'app
vecchia vale finché quella nuova non ha dato il suo primo codice giusto.

Ogni dubbio è un no. Senza sì si ferma solo `main`: nessuno entra «perché non ha risposto».
Qui dentro si usa solo Python senza librerie, perché Cloudflare carica questo file da solo. Solo `controlla`, che gira nella casa,
usa una libreria. Pagina: docs/architettura/avvio-servizi.md, «Il sì per main».
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import re
import secrets
import sys
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

PROGETTO = "gian1191/ai-software-house"
SEGNO = b"si-per-main\n"  # davanti a ogni testo firmato: la firma di un'altra cosa non può sembrare un sì
COMMIT = re.compile(r"[0-9a-f]{40}")
PROMOSSO = re.compile(r"Promozione da sviluppo ([0-9a-f]{7,40})\b")
RICHIESTA = re.compile(r"Unisce la PR (\d+): (.+)")
CODICE = re.compile(r"[0-9]{6}", re.ASCII)
DI_RISERVA = re.compile(r"R(-[A-Z2-7]{4}){4}")
CAMBIA = "Cambia app dei codici"  # il tasto sul bot
# Sempre uguale, senza segreti e senza scaricare niente. La guida riporta la stessa: se ne arriva una diversa non va incollata.
RIGA = "~/Ai-Software-House/.venv/bin/python -I ~/Ai-Software-House/tools/portiere_si_installa.py cambia"

PASSO = 30  # secondi di un codice (RFC 6238)
PER_IL_CODICE = 300  # secondi fra il tocco e il codice
VALE = 1800  # secondi in cui il portiere può usare il sì
OROLOGIO = 120  # secondi di differenza fra due orologi
ERRORI = 5
GIORNO = 86400
PER_IL_QR = 300  # secondi per inquadrare il QR e scrivere il primo codice, e prima ancora per lanciare la riga che lo mostra
RISERVA = 10  # codici di riserva, usa e getta
POCHI = 3  # quando ne restano così pochi si dice
GRANDE = 64_000  # byte di una domanda che arriva da fuori
RIGHE = 20  # lavori scritti nel messaggio
PAGINE = 10  # da 100 salvataggi: più indietro di così non si cerca
CARTELLE = 200  # cartelle diverse lette per sapere quali file cambiano

# Serve solo a scrivere «tocca le protezioni» nel messaggio. Dice sì a ogni file dell'elenco vero (tools/workspace.py e
# tools/portiere_progetto.py), e a qualcuno in più: lo controlla tests/test_portiere_si.py.
PROTETTI = re.compile(
    r"[^/]+(?<!\.md)|(.*/)?(\.git|__init__\.[^/]*)(/.*)?|(.*/)?\.git(attributes|modules)|.*\.(so|pyc|plist\.esempio)"
    r"|tests/test_portiere_installa\.py"
    r"|(\.github|\.claude|skills|agenti|tools/hooks|tools/git-hooks|templates/progetto_nuovo)/.*"
    r"|tools/[^/]*\.sh|tools/(portiere|promozione|revision|revisore|sonar|test_mirati)[^/]*"
    r"|tests/(test_office_ux_nonperdita|test_portiere_progetto|test_portiere_si[^/]*|test_si_per_main)\.py|tests/prove_di_regola_tolte\.txt"
    r"|tools/(" + "|".join("""
    allinea_copia ambiente_pulito avviso_attesa cache_controlli cartella_neutra ci_attesa ci_verde comandi_distruttivi_regola
    controlli_pubblici controllo_utf8 copertura_js copertura_prove copertura_righe_nuove copertura_shell copia_accesa
    dati_privati doc_costanti doc_obbligatoria doc_prima_della_pr esito_giro exit_criteria ferma_tutto fila_precedenza
    fila_scadenze file_nuovo_sessione file_vietati fix_con_prova giri_da_oracle land_automatico land_checks land_senza_rifare
    limite_claude limite_tempo load_guard manca_iphone misura_rotta modelli_ammessi modifica_per_ancora modifica_per_funzione
    non_rompere notifica_cliccabile notifica_esito notifica_mac ordine_da_eseguire ordine_nomi_file ordine_semplice
    pacchetti_difetti percorsi percorsi_ordini percorso_sicuro pr_aperte pr_solo_vuoti produzione_manifesto project_config
    promuovi prove_di_regola prove_senza_suite pubblico_giro pubblico_scanner push_unico qa_verdetto rami_locali rami_protetti
    ramo_base ramo_cervello ramo_in_main recinto ricrea_cartella_lavoro riferimento_git riscrittura_sicura
    risposta_file_intero safe_shell scarico_pacchetti si_per_main sistema sovrascrivibile spazio_disco spezzatore stima_coda
    sync_skills_globali telegram_notifica telegram_testi tetto_pr titoli_pubblici unione_giudizio uscita_protetta usi_simboli
    verde_per_unire verde_pubblico_prova workspace
    """.split()) + r")\.[^/]*", re.DOTALL)


class NonSo(Exception):
    """Non si può dire di sì: il perché è una frase per Titolare."""


class NonVale(Exception):
    """La casa rifiuta questo sì."""


def _pulita(testo: str, lunga: int = 110) -> str:
    """Una riga sola, senza segni che non si vedono: un titolo non può imitare un'altra riga del messaggio."""
    pulito = " ".join("".join(segno if segno.isprintable() else " " for segno in testo).split())
    return pulito if len(pulito) <= lunga else pulito[:lunga - 1] + "…"


def _sha(valore: Any) -> str:
    if not isinstance(valore, str) or not COMMIT.fullmatch(valore):
        raise NonSo("GitHub ha risposto in un modo che non capisco")
    return valore


# --- il codice a 6 cifre --------------------------------------------------------------------------------------------

def codice(segreto: str, passo: int) -> str:
    """Il codice di quel mezzo minuto (TOTP, RFC 6238: SHA-256, 6 cifre, 30 secondi)."""
    chiave = base64.b32decode(segreto + "=" * (-len(segreto) % 8))
    impronta = hmac.new(chiave, passo.to_bytes(8, "big"), hashlib.sha256).digest()
    posto = impronta[-1] & 15
    return f"{(int.from_bytes(impronta[posto:posto + 4], 'big') & 0x7FFFFFFF) % 1_000_000:06d}"


def passo_giusto(segreto: str, scritto: str, adesso: float, usato: int) -> int | None:
    """Il mezzo minuto di quel codice: adesso, uno prima o uno dopo, e mai uno già usato o più vecchio. None se è sbagliato."""
    ora = int(adesso // PASSO)
    buoni = [passo for passo in (ora - 1, ora, ora + 1) if hmac.compare_digest(codice(segreto, passo), scritto)]
    return next((passo for passo in buoni if passo > usato), None)


# --- che cosa entra, letto da GitHub --------------------------------------------------------------------------------

Chiedi = Callable[[str, str, dict[str, str], dict[str, Any]], Awaitable[Any]]  # metodo, indirizzo, testate, dati → risposta


@dataclass(frozen=True)
class Entra:
    """Che cosa entrerebbe in `main` con questa punta."""

    base: str
    punta: str
    lavori: list[str]
    protetti: list[str]
    file: int


@dataclass
class GitHub:
    """Legge il progetto con un permesso di sola lettura. Ogni risposta strana è un `NonSo`."""

    chiedi: Chiedi
    chiave: str

    async def _domanda(self, pezzi: str) -> dict[str, Any]:
        chi, nome = PROGETTO.split("/")
        testo = f'{{repository(owner:"{chi}",name:"{nome}"){{{pezzi}}}}}'
        risposta = await self.chiedi("POST", "https://api.github.com/graphql", {
            "Authorization": f"Bearer {self.chiave}", "User-Agent": "si-per-main"}, {"query": testo})
        try:
            dati = None if risposta.get("errors") else risposta["data"]["repository"]
        except (AttributeError, KeyError, TypeError):
            dati = None
        if not isinstance(dati, dict) or None in dati.values():
            raise NonSo("GitHub non mi dice che cosa entra")
        return dati

    async def punte(self) -> tuple[str, str, str]:
        """La punta di `main`, il suo titolo, e la punta di `sviluppo`."""
        dati = await self._domanda('main:object(expression:"refs/heads/main"){...on Commit{oid messageHeadline}}'
                                   'sviluppo:object(expression:"refs/heads/sviluppo"){...on Commit{oid}}')
        return _sha(dati["main"].get("oid")), str(dati["main"].get("messageHeadline")), _sha(dati["sviluppo"].get("oid"))

    async def _linea(self, da: str, fino: str) -> list[dict[str, Any]]:
        """I salvataggi da `da` a `fino`, in fila, seguendo solo il primo genitore: sono le unioni fatte in `sviluppo`."""
        visti: dict[str, dict[str, Any]] = {}
        linea: list[dict[str, Any]] = []
        cerco, dopo = da, ""
        for _ in range(PAGINE):
            dati = await self._domanda(f'da:object(oid:"{da}"){{...on Commit{{history(first:100{dopo}){{'
                                       "nodes{oid messageHeadline tree{oid}parents(first:1){nodes{oid}}}pageInfo{endCursor}}}}")
            storia = dati["da"]["history"]
            visti |= {uno["oid"]: uno for uno in storia["nodes"]}
            while cerco in visti:
                linea.append(visti[cerco])
                if cerco == fino:
                    return linea
                genitori = visti[cerco]["parents"]["nodes"]
                cerco = _sha(genitori[0]["oid"]) if genitori else ""
            dopo = f",after:{json.dumps(storia['pageInfo']['endCursor'])}"
        raise NonSo("non trovo il punto da cui parte questo gruppo di lavori")

    async def _cambiati(self, prima: str, dopo: str) -> list[str]:
        """I file diversi fra due alberi, anche quelli tolti. Si aprono solo le cartelle diverse."""
        coda: list[tuple[str, str | None, str | None]] = [("", prima, dopo)]
        trovati, lette = [], 0
        while coda:
            alberi = sorted({albero for _, *lati in coda for albero in lati if albero})
            lette += len(alberi)
            if lette > CARTELLE:
                raise NonSo("cambiano troppe cartelle: non riesco a guardarle tutte")
            dati = await self._domanda("".join(f'a{albero}:object(oid:"{_sha(albero)}"){{...on Tree{{entries{{name mode type oid}}}}}}'
                                               for albero in alberi))
            prossime: list[tuple[str, str | None, str | None]] = []
            for dove, *lati in coda:
                vecchie, nuove = ({voce["name"]: voce for voce in dati[f"a{lato}"]["entries"]} if lato else {} for lato in lati)
                for nome in sorted(vecchie.keys() | nuove.keys()):
                    due = vecchie.get(nome), nuove.get(nome)
                    if due[0] and due[1] and all(due[0][voce] == due[1][voce] for voce in ("mode", "type", "oid")):
                        continue
                    cartelle = [voce["oid"] if voce and voce["type"] == "tree" else None for voce in due]
                    if any(cartelle):
                        prossime.append((f"{dove}{nome}/", cartelle[0], cartelle[1]))
                    if any(voce and voce["type"] != "tree" for voce in due):
                        trovati.append(dove + nome)
            coda = prossime
        return trovati

    async def entra(self, punta: str) -> Entra:
        """Che cosa entra con quella punta di `sviluppo`. Non ci si fida di chi chiede: si legge tutto da qui."""
        base, titolo, sviluppo = await self.punte()
        promosso = PROMOSSO.match(titolo)
        if not promosso:
            raise NonSo("l'ultimo salvataggio di main non è una promozione: non so da dove parte il gruppo")
        try:
            vecchia = _sha((await self._domanda(f'v:object(expression:"{promosso[1]}"){{...on Commit{{oid}}}}'))["v"].get("oid"))
            if not vecchia.startswith(promosso[1]):  # git preferisce un ramo con quel nome al salvataggio vero
                raise NonSo("un ramo ha il nome dell'ultima promozione: non so da dove parte il gruppo")
            linea = await self._linea(sviluppo, vecchia)
            posto = next((numero for numero, uno in enumerate(linea) if uno["oid"] == punta), None)
            if posto is None:
                raise NonSo("questa versione non è in sviluppo, oppure è già in main")
            del linea[:posto]
            unioni = [uno["oid"] for uno, prima in zip(linea, linea[1:], strict=False) if uno["tree"]["oid"] != prima["tree"]["oid"]]
            if not unioni:
                raise NonSo("non c'è niente di nuovo da portare in main")
            dati = await self._domanda("".join(f'c{uno}:object(oid:"{uno}"){{...on Commit{{message}}}}' for uno in unioni))
            lavori = [self._lavoro(uno, dati[f"c{uno}"]["message"]) for uno in unioni]
            file = await self._cambiati(linea[-1]["tree"]["oid"], linea[0]["tree"]["oid"])
        except (AttributeError, IndexError, KeyError, TypeError):
            raise NonSo("GitHub ha risposto in un modo che non capisco") from None
        # In cima ciò che nessuna richiesta spiega, poi le riparazioni di sicurezza: così non finiscono fra gli «altri».
        lavori.sort(key=lambda riga: (", senza richiesta · " not in riga[:30], "(riservato)" not in riga))
        return Entra(base, punta, lavori, [nome for nome in file if PROTETTI.fullmatch(nome.lower())], len(file))

    @staticmethod
    def _lavoro(sha: str, messaggio: str) -> str:
        prima = messaggio.partition("\n")[0]
        trovata = RICHIESTA.fullmatch(prima)
        return f"{trovata[1]} · {_pulita(trovata[2])}" if trovata else f"{sha[:8]}, senza richiesta · {_pulita(prima)}"


# --- lo sportello ---------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Chiavi:
    """Le chiavi, messe da Titolare su Cloudflare. Nessuna può mancare: una parola vuota aprirebbe a tutti."""

    bot: str = field(repr=False)
    parola_telegram: str = field(repr=False)
    parola_portiere: str = field(repr=False)
    parola_mac: str = field(repr=False)
    padrone: str = field(repr=False)
    codici: str = field(repr=False)  # la radice: il segreto dell'app e le impronte di riserva nascono da qui, e nella memoria non c'è
    github: str = field(repr=False)
    firma: str = field(repr=False)

    def __post_init__(self) -> None:
        if not all(isinstance(valore, str) and valore for valore in vars(self).values()) or not self.padrone.isdecimal():
            raise NonSo("mancano delle chiavi")


def _testo_richiesta(numero: str, entra: Entra) -> str:
    """Il messaggio per Titolare. Prima ciò che conta, poi i titoli, che li ha scritti qualcun altro."""
    nomi = ", ".join(_pulita(nome, 60) for nome in entra.protetti[:5]) + (" e altri" if len(entra.protetti) > 5 else "")
    righe = [f"Numero: {numero}", "Deve essere uguale a quello scritto su GitHub. Se è diverso non toccare niente.", "",
             f"Tocca le protezioni: sì, {len(entra.protetti)} file ({nomi})." if entra.protetti else "Tocca le protezioni: no.",
             f"File che cambiano: {entra.file}.", "",
             f"Che cosa entra in main ({len(entra.lavori)}):", *(f"• {riga}" for riga in entra.lavori[:RIGHE])]
    if len(entra.lavori) > RIGHE:
        righe.append(f"• e altri {len(entra.lavori) - RIGHE}: guardali su GitHub")
    return "\n".join([*righe, "", "Se va bene tocca il tasto. Poi ti chiedo il codice a 6 cifre."])


@dataclass
class Sportello:
    """Una richiesta per volta. `stato` si salva con `salva`, che non aspetta: fra un controllo e il suo ricordo non passa nessuno."""

    chiavi: Chiavi
    stato: dict[str, Any]
    salva: Callable[[dict[str, Any]], None]
    chiedi: Chiedi
    firma: Callable[[str, bytes], Awaitable[bytes]]
    ora: Callable[[], float] = time.time

    def __post_init__(self) -> None:
        """Con una radice nuova (il bot rifatto da capo) tutto quello che era ricordato non vale più."""
        radice = self._impronta("radice")
        if self.stato.get("radice") != radice:
            self.stato.clear()
            self.stato["radice"] = radice

    # --- l'app dei codici ---

    def _impronta(self, cosa: str) -> str:
        return hmac.new(self.chiavi.codici.encode(), cosa.encode(), hashlib.sha256).hexdigest()

    def _segreto(self, app: dict[str, Any]) -> str:
        """Il segreto di quell'app (32 byte). Si rifà ogni volta: nella memoria resta solo `sale`, che da solo non serve a niente."""
        return base64.b32encode(bytes.fromhex(self._impronta(f"app {app['sale']}"))).decode().rstrip("=")

    def _quale(self, app: dict[str, Any]) -> str:
        """Un nome per quell'app, che non è segreto: chi ha mostrato il QR capisce se adesso vale proprio quella."""
        return self._impronta(f"nome {app['sale']}")[:16]

    def _in_prova(self) -> dict[str, Any] | None:
        """L'app che aspetta il suo primo codice, se c'è ancora tempo."""
        nuova = self.stato.get("nuova")
        return nuova if nuova and self.ora() < nuova["scade"] else None

    def app(self, cosa: Any) -> dict[str, Any]:
        """«qr» dà il segreto e i codici di riserva, una volta sola; il resto dice solo a che punto siamo.

        Se un'app c'è già, il QR di una nuova si dà solo nei minuti dopo un codice giusto scritto al bot."""
        if self._in_prova():
            return {"stato": "aspetta"}
        collegata = self.stato.get("app")
        if collegata and not (cosa == "qr" and self.ora() < (self.stato.get("cambio") or {}).get("qr_fino", 0)):
            return {"stato": "accesa", "quale": self._quale(collegata)}
        if cosa != "qr" and not collegata:
            return {"stato": "spenta"}
        riserva = ["R-" + "-".join(pezzo[posto:posto + 4] for posto in range(0, 16, 4))
                   for pezzo in (base64.b32encode(secrets.token_bytes(10)).decode() for _ in range(RISERVA))]
        nuova = {"sale": secrets.token_hex(16), "riserva": [self._impronta(f"riserva {uno}") for uno in riserva],
                 "scade": self.ora() + PER_IL_QR, "errori": 0}
        self.stato |= {"nuova": nuova, "cambio": None}
        self.salva(self.stato)
        return {"stato": "qr", "quale": self._quale(nuova), "segreto": self._segreto(nuova), "riserva": riserva}

    def _primo_codice(self, scritto: str) -> str:
        nuova, vecchia = self._in_prova(), self.stato.get("app")
        if not nuova:
            return "L'app dei codici non è ancora collegata. Rilancia la riga sul Mac: compare il QR da inquadrare."
        if not CODICE.fullmatch(scritto):
            return f"Mi servono solo le 6 cifre che vedi nella tua app{' nuova' if vecchia else ''}."
        passo = passo_giusto(self._segreto(nuova), scritto, self.ora(), 0)
        if passo is None:
            nuova["errori"] += 1
            restano = ERRORI - nuova["errori"]
            if restano <= 0:
                self.stato["nuova"] = None
            self.salva(self.stato)
            if vecchia:
                return (f"Codice sbagliato. Serve quello dell'app nuova. Puoi provare ancora {restano} volte." if restano > 0 else
                        f"Troppi codici sbagliati: questo QR non vale più. Vale ancora l'app vecchia. Per riprovare tocca «{CAMBIA}».")
            return (f"Codice sbagliato. L'app non è ancora collegata. Puoi provare ancora {restano} volte." if restano > 0 else
                    "Troppi codici sbagliati: questo QR non vale più. Rilancia la riga sul Mac per averne uno nuovo.")
        self.stato |= {"app": {"sale": nuova["sale"], "riserva": nuova["riserva"]}, "nuova": None, "usato": passo, "errori": 0,
                       "richiesta": None}  # un sì cominciato o dato con l'app vecchia non vale più: il portiere lo richiede
        self.salva(self.stato)
        if vecchia:
            return ("Codice giusto: adesso vale l'app nuova. Quella vecchia e i suoi codici di riserva non valgono più. "
                    "Salva i codici di riserva nuovi che vedi sul computer.")
        return "Codice giusto: l'app dei codici è collegata. Adesso salva i codici di riserva che vedi sul computer."

    def _vuole_cambiare(self) -> str:
        if self.stato.get("richiesta"):
            self.stato["richiesta"]["toccata"] = None  # il prossimo codice serve al cambio, non a un sì
        self.stato["cambio"] = {"codice_fino": self.ora() + PER_IL_CODICE}
        self.salva(self.stato)
        return ("Vuoi cambiare l'app dei codici. Scrivi qui il codice a 6 cifre dell'app di adesso. Se non ce l'hai più, scrivi un codice "
                "di riserva: comincia con R. Hai 5 minuti. Se non l'hai chiesto tu, non scrivere niente.")

    def _codice_per_cambiare(self, scritto: str) -> str:
        """Un codice giusto apre per pochi minuti la strada al QR nuovo. L'app di adesso continua a valere."""
        app, riserva = self.stato["app"], scritto.upper()
        if DI_RISERVA.fullmatch(riserva):
            impronta = self._impronta(f"riserva {riserva}")
            if impronta not in app["riserva"]:
                return self._sbagliato(self.stato["cambio"])
            app["riserva"].remove(impronta)
        elif CODICE.fullmatch(scritto):
            passo = passo_giusto(self._segreto(app), scritto, self.ora(), self.stato.get("usato", 0))
            if passo is None:
                return self._sbagliato(self.stato["cambio"])
            self.stato["usato"] = passo
        else:
            return "Mi serve il codice a 6 cifre dell'app di adesso, oppure un codice di riserva intero, che comincia con R."
        self.stato |= {"errori": 0, "cambio": {"qr_fino": self.ora() + PER_IL_QR}}
        self.salva(self.stato)
        restano = len(app["riserva"])
        return (f"Codice giusto. Entro 5 minuti incolla questa riga nel Terminale del Mac:\n\n{RIGA}\n\nÈ la stessa scritta nella guida: se è "
                "diversa non incollarla. Il QR si vede solo sul Mac. L'app di adesso vale finché non colleghi quella nuova."
                + (f"\nTi restano {restano} codici di riserva." if restano <= POCHI else ""))

    # --- Telegram ---

    async def _telegram(self, cosa: str, dati: dict[str, Any]) -> bool:
        try:
            risposta = await self.chiedi("POST", f"https://api.telegram.org/bot{self.chiavi.bot}/{cosa}", {}, dati)
        except NonSo:
            return False
        return isinstance(risposta, dict) and risposta.get("ok") is True

    async def _scrivi(self, testo: str, tasto: str = "") -> bool:
        dati: dict[str, Any] = {"chat_id": int(self.chiavi.padrone), "text": testo, "link_preview_options": {"is_disabled": True}}
        if tasto:
            dati["reply_markup"] = {"inline_keyboard": [[{"text": "Sì, portalo in main", "callback_data": f"si:{tasto}"}]]}
        elif self.stato.get("app"):
            dati["reply_markup"] = {"keyboard": [[{"text": CAMBIA}]], "resize_keyboard": True, "is_persistent": True}
        if RIGA in testo:  # si copia con un tocco; Telegram conta le lettere in UTF-16
            dati["entities"] = [{"type": "pre", "offset": len(testo.partition(RIGA)[0].encode("utf-16-le")) // 2, "length": len(RIGA)}]
        return await self._telegram("sendMessage", dati)

    # --- il portiere chiede ---

    def _fermo(self) -> bool:
        return self.ora() < self.stato.get("fermo_fino", 0)

    def _occupata(self, richiesta: dict[str, Any]) -> bool:
        """Titolare sta rispondendo, o il suo sì aspetta di essere usato: non si cambia la domanda sotto le sue dita."""
        return self.ora() < (richiesta["firma"]["scade"] if richiesta["firma"] else (richiesta["toccata"] or 0) + PER_IL_CODICE)

    def _butta(self) -> None:
        self.stato["richiesta"] = None
        self.salva(self.stato)

    async def apri(self, punta: str) -> dict[str, Any]:
        """La domanda del portiere, che la rifà quando vuole: «si» con la firma, oppure «aspetta» con il numero da scrivere su GitHub."""
        if not isinstance(punta, str) or not COMMIT.fullmatch(punta):
            raise NonSo("manca la versione")
        if not self.stato.get("app"):
            raise NonSo("l'app dei codici non è ancora collegata")
        github = GitHub(self.chiedi, self.chiavi.github)
        base = (await github.punte())[0]
        richiesta = self.stato.get("richiesta")
        if richiesta and (richiesta["base"] != base or richiesta["firma"] and not self._occupata(richiesta)):
            self._butta()  # `main` si è mosso, oppure il sì è scaduto senza essere usato
            richiesta = None
        if richiesta and richiesta["punta"] != punta and self._occupata(richiesta):
            return {"stato": "occupato", "numero": richiesta["numero"]}
        if not richiesta or richiesta["punta"] != punta:
            entra = await github.entra(punta)
            if entra.base != base or self.stato.get("richiesta") != richiesta:
                raise NonSo("è cambiato qualcosa proprio adesso: riprova")
            numero = f"{secrets.randbelow(100):02d}-{secrets.randbelow(100):02d}"
            richiesta = {"id": secrets.token_hex(8), "numero": numero, "base": base, "punta": punta, "gruppo": entra.lavori,
                         "testo": _testo_richiesta(numero, entra), "detta": None, "toccata": None, "firma": None}
            self.stato["richiesta"] = richiesta
            self.salva(self.stato)
        if richiesta["firma"]:
            return {"stato": "si", "numero": richiesta["numero"], "testo": richiesta["firma"]["testo"], "firma": richiesta["firma"]["firma"]}
        if self._fermo():
            return {"stato": "fermo", "numero": richiesta["numero"]}
        if richiesta["detta"] is None or self.ora() - richiesta["detta"] >= GIORNO:
            titolo = "C'è un gruppo di lavori pronto." if richiesta["detta"] is None else "Promemoria: questo gruppo aspetta ancora il tuo sì."
            if not await self._scrivi(f"{titolo}\n{richiesta['testo']}", richiesta["id"]):
                raise NonSo("Telegram non risponde")
            richiesta["detta"] = self.ora()
            self.salva(self.stato)
        return {"stato": "aspetta", "numero": richiesta["numero"]}

    # --- Titolare risponde ---

    async def telegram(self, arrivo: dict[str, Any]) -> None:
        """Un messaggio o un tocco, mandato da Telegram. Chi è lo dice Telegram, mai il testo."""
        visti = self.stato.setdefault("visti", [])
        if arrivo.get("update_id") in visti:
            return  # Telegram ripete quello che crede perso
        self.stato["visti"] = [*visti, arrivo.get("update_id")][-20:]
        self.salva(self.stato)
        tocco, messaggio = arrivo.get("callback_query"), arrivo.get("message")
        cosa = tocco or messaggio
        if not isinstance(cosa, dict):
            return
        if str((cosa.get("from") or {}).get("id")) != self.chiavi.padrone:
            await self._estraneo()
        elif tocco:
            await self._telegram("answerCallbackQuery", {"callback_query_id": cosa.get("id")})
            await self._scrivi(await self._tocco(str(cosa.get("data"))))
        elif (cosa.get("chat") or {}).get("type") == "private":
            await self._scrivi(await self._codice("".join(str(cosa.get("text", "")).split())))

    async def _estraneo(self) -> None:
        """Un altro account: nessuna risposta a lui, e un avviso a Titolare, al massimo uno al giorno."""
        if self.ora() - self.stato.get("estraneo", 0) >= GIORNO:
            self.stato["estraneo"] = self.ora()
            self.salva(self.stato)
            await self._scrivi("Attenzione: un altro account ha provato a usare questo bot. L'ho rifiutato. Da te non serve niente.")

    def _cambiata(self, richiesta: dict[str, Any]) -> bool:
        return self.stato.get("richiesta") is not richiesta

    async def _ancora_buona(self, richiesta: dict[str, Any]) -> str:
        """Vuoto se la richiesta vale ancora adesso, se no la frase da dire."""
        try:
            base = (await GitHub(self.chiedi, self.chiavi.github).punte())[0]
        except NonSo:
            return "GitHub non risponde. Non entra niente. Riprova fra poco toccando ancora il tasto."
        if self._cambiata(richiesta):
            return "Intanto è arrivata una richiesta nuova: questa non vale più. Guarda l'ultimo messaggio."
        if base != richiesta["base"]:
            self._butta()
            return "Intanto main è cambiato: questa richiesta non vale più. Te ne arriva una nuova."
        return ""

    async def _tocco(self, dati: str) -> str:
        richiesta = self.stato.get("richiesta")
        if self._fermo():
            return "Troppi codici sbagliati: per un giorno non accetto sì. main resta com'è."
        if not richiesta or dati != f"si:{richiesta['id']}":
            return "Questo messaggio è vecchio: non vale più. Guarda l'ultimo."
        if richiesta["firma"]:
            return "Il sì per questa richiesta c'è già."
        if self._in_prova():
            return "Stai collegando l'app nuova: prima finisci quello, oppure aspetta 5 minuti. Poi tocca ancora il tasto."
        if no := await self._ancora_buona(richiesta):
            return no
        richiesta["toccata"] = self.ora()
        self.stato["cambio"] = None  # il prossimo codice serve a questo sì
        self.salva(self.stato)
        return f"Richiesta {richiesta['numero']}. Scrivi qui il codice a 6 cifre della tua app. Hai 5 minuti."

    async def _codice(self, scritto: str) -> str:
        if self._in_prova() or not self.stato.get("app"):
            return self._primo_codice(scritto)
        richiesta = self.stato.get("richiesta")
        if self._fermo():
            return "Troppi codici sbagliati: per un giorno non accetto sì. main resta com'è."
        if scritto.casefold() == CAMBIA.replace(" ", "").casefold():
            return self._vuole_cambiare()
        if self.ora() < (self.stato.get("cambio") or {}).get("codice_fino", 0):
            return self._codice_per_cambiare(scritto)
        if not richiesta or not richiesta["toccata"] or richiesta["firma"]:
            return "Adesso non aspetto nessun codice. Quando c'è qualcosa da approvare, prima tocca il tasto nel messaggio."
        if not self._occupata(richiesta):
            richiesta["toccata"] = None
            self.salva(self.stato)
            return "Sono passati più di 5 minuti. Tocca di nuovo il tasto."
        if not CODICE.fullmatch(scritto):
            return "Mi servono solo le 6 cifre che vedi nella tua app."
        # Da qui al ricordo non si aspetta nessuno: due messaggi insieme non possono usare lo stesso codice.
        passo = passo_giusto(self._segreto(self.stato["app"]), scritto, self.ora(), self.stato.get("usato", 0))
        if passo is None:
            return self._sbagliato(richiesta)
        self.stato |= {"usato": passo, "errori": 0}
        richiesta["toccata"] = None
        self.salva(self.stato)
        if no := await self._ancora_buona(richiesta):
            return no
        adesso = int(self.ora())
        testo = json.dumps({"progetto": PROGETTO, "base": richiesta["base"], "punta": richiesta["punta"], "gruppo": richiesta["gruppo"],
                            "fatto": adesso, "scade": adesso + VALE}, sort_keys=True)
        firma = base64.b64encode(await self.firma(self.chiavi.firma, SEGNO + testo.encode())).decode()
        if self._cambiata(richiesta):
            return "Intanto è arrivata una richiesta nuova: questa non vale più. Guarda l'ultimo messaggio."
        richiesta["firma"] = {"testo": testo, "firma": firma, "scade": adesso + VALE}
        self.salva(self.stato)
        return f"Codice giusto. Il tuo sì per la richiesta {richiesta['numero']} è pronto: vale 30 minuti, solo per questa versione."

    def _sbagliato(self, aperta: dict[str, Any]) -> str:
        """Gli errori si contano insieme, per un sì e per il cambio dell'app: non si prova a indovinare passando dall'uno all'altro."""
        self.stato["errori"] = self.stato.get("errori", 0) + 1
        restano = ERRORI - self.stato["errori"]
        if restano <= 0:
            self.stato |= {"errori": 0, "fermo_fino": self.ora() + GIORNO}
            aperta["toccata"] = None
        self.salva(self.stato)
        if restano <= 0:
            return "Troppi codici sbagliati: per un giorno non accetto sì. main resta com'è. Se non eri tu, cambia la parola di Telegram."
        return f"Codice sbagliato, o già usato. Non entra niente. Puoi provare ancora {restano} volte."

    # --- la porta ---

    async def porta(self, metodo: str, strada: str, testate: Callable[[str], str | None], corpo: str) -> tuple[int, dict[str, Any]]:
        """Tre sole strade, ognuna con la sua parola segreta. A chi non la sa si risponde sempre uguale."""
        parole = {"/telegram": ("X-Telegram-Bot-Api-Secret-Token", self.chiavi.parola_telegram),
                  "/apri": ("Authorization", f"Bearer {self.chiavi.parola_portiere}"),
                  "/app": ("Authorization", f"Bearer {self.chiavi.parola_mac}")}
        testata, attesa = parole.get(strada, ("", ""))
        detta = (testate(testata) or "") if testata else ""
        if metodo != "POST" or not testata or not hmac.compare_digest(detta.encode(), attesa.encode()):
            return 404, {}
        try:
            dati = json.loads(corpo) if len(corpo) <= GRANDE else None
        except (ValueError, RecursionError):
            dati = None
        if not isinstance(dati, dict):
            return 400, {}
        if strada == "/telegram":
            await self.telegram(dati)
            return 200, {}
        if strada == "/app":
            return 200, self.app(dati.get("cosa"))
        try:
            return 200, await self.apri(dati.get("punta", ""))
        except NonSo as perche:
            return 200, {"stato": "non so", "perche": str(perche)}


# --- nella casa: il sì è vero? --------------------------------------------------------------------------------------

def controlla(testo: str, firma: str, pubblica: bytes, *, base: str, punta: str, adesso: float) -> dict[str, Any]:
    """Il contenuto del sì, oppure `NonVale`. `base` e `punta` li legge chi chiama da git, mai dal sì.

    Un sì non si può usare due volte: dopo la prima `main` è diverso, e `base` non torna più."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    try:
        Ed25519PublicKey.from_public_bytes(pubblica).verify(base64.b64decode(firma, validate=True), SEGNO + testo.encode())
    except (InvalidSignature, ValueError, binascii.Error):
        raise NonVale("la firma non è quella di Titolare") from None
    dati = json.loads(testo)
    if dati["progetto"] != PROGETTO or dati["base"] != base or dati["punta"] != punta:
        raise NonVale("il sì è per un'altra versione")
    if not dati["fatto"] - OROLOGIO <= adesso < dati["scade"]:
        raise NonVale("il sì è scaduto")
    return dati


# --- Cloudflare -----------------------------------------------------------------------------------------------------

if sys.platform == "emscripten":  # il Python di Cloudflare
    import js  # type: ignore[import-not-found]
    from pyodide.ffi import to_js  # type: ignore[import-not-found]
    from workers import DurableObject, Response, WorkerEntrypoint, fetch  # type: ignore[import-not-found]

    async def _chiedi(metodo: str, indirizzo: str, testate: dict[str, str], dati: dict[str, Any]) -> Any:
        """Nell'errore non si scrive mai l'indirizzo: quello di Telegram contiene la chiave del bot."""
        try:
            risposta = await fetch(indirizzo, method=metodo, headers={"Content-Type": "application/json", **testate}, body=json.dumps(dati))
            return json.loads(await risposta.text())
        except Exception:  # qualunque guasto della rete è un «non so»
            raise NonSo("un sito non risponde") from None

    async def _firma(chiave: str, testo: bytes) -> bytes:
        pronta = await js.crypto.subtle.importKey("pkcs8", to_js(base64.b64decode(chiave)), "Ed25519", False, to_js(["sign"]))
        return (await js.crypto.subtle.sign("Ed25519", pronta, to_js(testo))).to_bytes()

    class Ricordo(DurableObject):
        """Un posto solo, con la sua memoria: tutte le domande passano di qui."""

        def __init__(self, ctx: Any, env: Any) -> None:
            super().__init__(ctx, env)
            self.memoria = ctx.storage.kv
            self.sportello = Sportello(Chiavi(**{nome: getattr(env, nome.upper(), "") for nome in Chiavi.__dataclass_fields__}),
                                       json.loads(self.memoria.get("stato") or "{}"), self._salva, _chiedi, _firma)

        def _salva(self, stato: dict[str, Any]) -> None:
            self.memoria.put("stato", json.dumps(stato))

        async def porta(self, metodo: str, strada: str, telegram: str, portiere: str, corpo: str) -> str:
            testate = {"X-Telegram-Bot-Api-Secret-Token": telegram, "Authorization": portiere}
            return json.dumps(await self.sportello.porta(metodo, strada, testate.get, corpo))

    class Default(WorkerEntrypoint):
        async def fetch(self, request: Any) -> Any:
            strada = "/" + request.url.split("?")[0].split("/", 3)[-1]
            testate = [request.headers.get(nome) or "" for nome in ("X-Telegram-Bot-Api-Secret-Token", "Authorization")]
            ricordo = self.env.RICORDO.getByName("uno")
            codice_http, dati = json.loads(await ricordo.porta(request.method, strada, *testate, await request.text()))
            return Response.json(dati, status=codice_http)
