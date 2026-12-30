"""La sentinella del recinto: ogni giorno prova i fogli di tests/ uno per volta nel recinto (ordine S22).

La misura delle righe nuove (tools/sonar_copertura.py) gira nel recinto: una prova che lì cade la ferma. Una prova così
si scopriva solo al primo lavoro che toccava quel file, anche settimane dopo. Qui si scopre il giorno stesso: se un
foglio cade nel recinto e non si salta con il segno di tests/nel_recinto.py, parte un avviso con il suo nome.

La chiama la pulizia della casa (tools/pulizia_tutta.py), che passa ogni pochi minuti e fa anche la promozione: per non
fermarla, ogni passaggio prova pochi fogli (SECONDI_PER_GIRO) e il giro intero si completa nella giornata. Ogni foglio
prende il posto «suite» di tools/load_guard.py; se è occupato, o se il computer è carico, si smette e si riprova dopo.
Si prova la copia pubblica di sviluppo, la stessa che usa la misura. Dove il recinto non c'è (cloud, Linux) non fa niente.

In che ordine (S22f): prima i fogli nuovi o cambiati, poi quelli guardati da più tempo. Il registro ricorda di ogni foglio
l'impronta e il giorno in cui è stato guardato, così un giorno con poco tempo non fa ripartire dal primo in ordine
alfabetico. Se alla fine di una giornata un foglio aspetta da più di GIORNI_PER_GIRO giorni, arriva un avviso.

Quando avvisa (S22g): un guasto è «lo stesso» se sono uguali il foglio E la causa. Il campanello di misura_rotta guarda solo
la causa, e due fogli diversi fermati su due file diversi gli sembrano uguali: il secondo cadeva in silenzio. Perché non
piovano avvisi, i fogli caduti si raccolgono e partono insieme: i nuovi e i cambiati appena sono stati guardati tutti, gli
altri a fine giro, o al primo passaggio del giorno dopo se il giro non è finito. Un foglio che resta rotto si dice una volta
sola; se viene riparato e poi si rompe di nuovo, si dice di nuovo (S22h).
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

from tools import ambiente_pulito, load_guard, misura_rotta, notifica_esito, recinto, sistema, sonar_copertura, telegram_testi

RAMO = "origin/sviluppo"
# In runs/ della casa. Del giorno: i fogli già provati, quelli caduti, i secondi, se il giro è finito, le attese già dette.
# Per sempre: `fogli` (di ognuno l'impronta e il giorno in cui è stato guardato, vuoto se mai) e `iniziato`, il primo giorno;
# `da_dire` (i caduti che aspettano l'avviso), `segnalati` (foglio e causa già detti, con l'ultimo giorno in cui si sono
# rivisti) e `in_corso` (il foglio che gira adesso e quante volte è partito senza arrivare in fondo).
STATO = "sentinella-recinto.json"
GIORNI_PER_GIRO = 7  # in quanti giorni, al massimo, ogni foglio va riguardato: lo dice anche docs/guida/recinto.md
SECONDI_PER_GIRO = 120  # dopo questi secondi non comincia un altro foglio
ATTESA_FOGLIO = 1800  # un foglio che non finisce non deve fermare la pulizia per sempre
GIORNI_DI_SILENZIO = notifica_esito.SILENZIO // 86400  # un guasto che non si vede da tanti giorni, se torna, è nuovo
NOMI_NELL_AVVISO = 5  # degli altri fogli caduti l'avviso dice solo quanti sono; il registro della pulizia li nomina tutti
PARTENZE = 2  # un foglio partito tante volte senza che la pulizia arrivasse in fondo conta come caduto, e si va avanti
SENZA_PROVE = 5  # unittest esce così se nel foglio non c'è nessuna prova


def _nuovo(oggi: str) -> dict:
    return {"giorno": oggi, "fatti": [], "caduti": [], "secondi": 0, "finito": False, "attese": [], "iniziato": oggi, "fogli": {},
            "da_dire": {}, "segnalati": {}, "in_corso": {}}


def _leggi(stato: Path, oggi: str) -> dict:
    """Lo stato dell'ultimo giorno in cui la sentinella è passata; se manca o è rovinato si riparte da zero, da oggi."""
    try:
        dati = {**_nuovo(oggi), **json.loads(stato.read_text(encoding="utf-8"))}
        for giorno in (dati["giorno"], dati["iniziato"], *dati["segnalati"].values(),
                       *(voce["guardato"] or oggi for voce in dati["fogli"].values())):
            date.fromisoformat(giorno)
        testi = [voce["impronta"] for voce in dati["fogli"].values()]
        testi += [voce[chiave] for voce in dati["da_dire"].values() for chiave in ("errore", "causa")]
        sani = all(isinstance(testo, str) for testo in testi) and all(isinstance(n, int) for n in dati["in_corso"].values())
        return dati if sani else _nuovo(oggi)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return _nuovo(oggi)


def _scrivi(stato: Path, dati: dict) -> None:
    stato.parent.mkdir(parents=True, exist_ok=True)
    provvisorio = stato.with_name(stato.name + ".nuovo")
    provvisorio.write_text(json.dumps(dati, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    provvisorio.replace(stato)


def prova_nel_recinto(foglio: str, copia: Path, esegui=subprocess.run) -> str | None:
    """None se il foglio sta in piedi nel recinto; altrimenti quello che ha scritto.

    L'uscita va in un file, non in un tubo: un programma lasciato acceso terrebbe aperto il tubo oltre il tempo massimo.
    Anche un foglio che lascia acceso un programma che non si spegne è un foglio caduto, non un recinto che manca."""
    try:
        return _lancia(foglio, copia, esegui)
    except recinto.ProgrammaRimastoAcceso as errore:
        return f"ProgrammaRimastoAcceso: {errore}"


def _lancia(foglio: str, copia: Path, esegui) -> str | None:
    with recinto.chiuso([sys.executable, "-m", "unittest", f"tests.{Path(foglio).stem}"], copia) as dentro:
        ambiente = {**ambiente_pulito.ambiente(dentro.casa_finta), "LOAD_GUARD_OFF": "1"}
        registro = dentro.provvisoria / "uscita-della-prova.txt"
        with registro.open("w", encoding="utf-8") as uscita:
            try:
                codice = esegui(dentro.argv, cwd=copia, env=ambiente, stdout=uscita, stderr=subprocess.STDOUT,
                                timeout=ATTESA_FOGLIO, check=False).returncode
            except subprocess.TimeoutExpired:
                return f"TimeoutError: il foglio non ha finito in {ATTESA_FOGLIO // 60} minuti"
        return None if codice in (0, SENZA_PROVE) else registro.read_text(encoding="utf-8", errors="replace")


def _un_foglio(foglio: str, copia: Path, prova) -> tuple[str | None, str | None]:
    """(perché non si può provare adesso, uscita se è caduto). Non aspetta mai in coda: ci riprova il passaggio dopo."""
    posto = load_guard._try_take("suite")
    if posto is None:
        return "sta girando un'altra suite di prove", None
    try:
        if occupato := load_guard.busy_reason():
            return occupato, None
        return None, prova(foglio, copia)
    finally:
        posto.kind = "sentinella"  # le durate corte di qui non devono falsare la stima della coda delle suite vere
        posto.release()


def _aspetta(cwd: Path, dati: dict, motivo: str) -> list[str]:
    """La riga che dice che si aspetta e perché: una volta al giorno per lo stesso motivo, il passaggio è ogni pochi minuti."""
    genere = motivo.split(" (")[0]  # fra parentesi ci sono i numeri del momento, che cambiano sempre
    if genere in dati["attese"]:
        return []
    dati["attese"].append(genere)
    _scrivi(cwd / "runs" / STATO, dati)
    return [f"Sentinella del recinto: aspetto che il computer si liberi ({motivo}); oggi ho guardato {len(dati['fatti'])} "
            "fogli, poi riprendo dal prossimo."]


def _giro_lungo(cwd: Path, dati: dict) -> list[str]:
    """Alla fine di una giornata: se un foglio aspetta da più di GIORNI_PER_GIRO giorni lo dice, con un avviso solo.

    Si conta fino all'ultimo giorno in cui la sentinella è passata: un computer rimasto spento non è un giro che non si chiude."""
    fine = date.fromisoformat(dati["giorno"])
    giorni = [(fine - date.fromisoformat(voce["guardato"] or dati["iniziato"])).days for voce in dati["fogli"].values()]
    vecchi = [quanti for quanti in giorni if quanti > GIORNI_PER_GIRO]
    if not vecchi:
        return []
    perche = f"{len(vecchi)} fogli di prove aspettano da più di {GIORNI_PER_GIRO} giorni, il Mac è sempre occupato"
    titolo, testo = telegram_testi.tre_righe("NON riuscito: guardare tutte le prove nella stanza chiusa", f"Perché: {perche}",
                                             "lascia il Mac acceso e senza altri lavori per qualche ora")
    notifica_esito.manda_una_volta("sentinella del recinto: giro troppo lungo", titolo, testo,
                                   cwd / "runs" / misura_rotta.REGISTRO)
    return [f"Sentinella del recinto: {perche} (il più vecchio da {max(vecchi)})."]


def _caduto(dati: dict, foglio: str, uscita: str, novita: bool) -> str:
    """Segna un foglio caduto; la riga per il registro della pulizia. Se è un guasto già detto non lo rimette fra i da dire."""
    errore = misura_rotta.primo_errore(uscita)
    causa = f"{foglio}: {misura_rotta.causa(errore, misura_rotta.prima_prova(uscita))}"
    dati["caduti"].append(foglio)
    oggi = date.fromisoformat(dati["giorno"])
    detto = dati["segnalati"].get(causa)
    if detto and (oggi - date.fromisoformat(detto)).days <= GIORNI_DI_SILENZIO:
        dati["segnalati"][causa] = dati["giorno"]
    else:
        dati["da_dire"][foglio] = {"errore": errore, "causa": causa, "novita": novita}
    return f"Sentinella del recinto: {foglio} cade nel recinto e non ha il segno «{misura_rotta.SERVE_FUORI}» ({errore})."


def _avvisa(cwd: Path, dati: dict, solo_novita: bool = False) -> None:
    """Un avviso solo per tutti i fogli caduti che aspettano. Se non parte restano lì, e si riprova al passaggio dopo."""
    pronti = {foglio: voce for foglio, voce in dati["da_dire"].items() if voce.get("novita") or not solo_novita}
    if not pronti:
        return
    fogli = sorted(pronti, key=lambda foglio: not pronti[foglio].get("novita"))  # i nuovi davanti: il loro nome si legge sempre
    nomi = ", ".join(Path(foglio).stem for foglio in fogli[:NOMI_NELL_AVVISO])
    altri = f" e altre {len(fogli) - NOMI_NELL_AVVISO}" if len(fogli) > NOMI_NELL_AVVISO else ""
    errore = misura_rotta._semplice(pronti[fogli[0]]["errore"])
    cosa = f"cade la prova {nomi} ({errore})" if len(fogli) == 1 else f"cadono {len(fogli)} prove: {nomi}{altri} (la prima: {errore})"
    titolo, testo = telegram_testi.tre_righe("NON riuscito: pesare quante righe nuove sono provate",
                                             f"Perché: nella stanza chiusa {cosa}", misura_rotta.DILLO)
    if not notifica_esito.manda(titolo, testo):
        return
    oggi = date.fromisoformat(dati["giorno"])
    dati["segnalati"] = {causa: giorno for causa, giorno in dati["segnalati"].items()
                         if (oggi - date.fromisoformat(giorno)).days <= GIORNI_DI_SILENZIO}
    dati["segnalati"].update({voce["causa"]: dati["giorno"] for voce in pronti.values()})
    dati["da_dire"] = {foglio: voce for foglio, voce in dati["da_dire"].items() if foglio not in pronti}
    _scrivi(cwd / "runs" / STATO, dati)


def _in_fila(copia: Path, dati: dict) -> dict[str, str]:
    """I fogli da guardare oggi, nell'ordine giusto, con la loro impronta: prima i nuovi e i cambiati, poi i più vecchi.

    La prima volta di tutte nessun foglio è «nuovo»: si segnano tutti come mai guardati, così uno che nasce domani si vede."""
    impronte = {f"tests/{f.name}": hashlib.sha256(f.read_bytes()).hexdigest()[:16] for f in sorted((copia / "tests").glob("test_*.py"))}
    noti = {foglio: voce for foglio, voce in dati["fogli"].items() if foglio in impronte} or {
        foglio: {"impronta": impronta, "guardato": ""} for foglio, impronta in impronte.items()}
    dati["fogli"] = noti
    diversi = [foglio for foglio, impronta in impronte.items() if foglio not in noti or noti[foglio]["impronta"] != impronta]
    uguali = sorted(impronte.keys() - set(diversi), key=lambda foglio: (noti[foglio]["guardato"], foglio))
    return {foglio: impronte[foglio] for foglio in diversi + uguali if foglio not in dati["fatti"]}


def _giro(cwd: Path, copia: Path, dati: dict, prova, orologio) -> list[str]:
    """Prova i fogli che mancano finché c'è tempo; le righe da scrivere nel registro della pulizia."""
    righe = []
    inizio = orologio()
    impronte = _in_fila(copia, dati)
    da_fare = list(impronte)
    novita = {foglio for foglio in da_fare if dati["fogli"].get(foglio, {}).get("impronta") != impronte[foglio]}

    def segnata(foglio: str, copia: Path) -> str | None:
        """Prima di partire lo scrive: se la pulizia muore qui, il passaggio dopo sa quale foglio stava guardando."""
        partenze = dati["in_corso"].get(foglio, 0)
        if partenze >= PARTENZE:
            return f"la pulizia si è fermata {partenze} volte mentre guardava questo foglio"
        dati["in_corso"] = {foglio: partenze + 1}
        _scrivi(cwd / "runs" / STATO, dati)
        return prova(foglio, copia)

    if not da_fare and dati["fatti"]:  # l'ultimo foglio che mancava non c'è più: il giro è finito lo stesso
        dati["finito"] = True
        _scrivi(cwd / "runs" / STATO, dati)
    for foglio in da_fare:
        partenza = orologio()
        if partenza - inizio >= SECONDI_PER_GIRO:
            break
        attesa, uscita = _un_foglio(foglio, copia, segnata)
        if attesa:
            righe += _aspetta(cwd, dati, attesa)
            break
        dati["finito"] = foglio == da_fare[-1]
        dati["fatti"].append(foglio)
        dati["fogli"][foglio] = {"impronta": impronte[foglio], "guardato": dati["giorno"]}
        dati["secondi"] += round(orologio() - partenza, 1)
        dati["in_corso"] = {}
        dati["da_dire"].pop(foglio, None)
        if uscita is not None:
            righe.append(_caduto(dati, foglio, uscita, foglio in novita))
        else:  # sta in piedi: se un giorno ricade è un guasto nuovo (S22h)
            dati["segnalati"] = {causa: giorno for causa, giorno in dati["segnalati"].items() if not causa.startswith(f"{foglio}: ")}
        if dati["finito"]:
            righe.append(f"Sentinella del recinto: giro di oggi finito, {len(dati['fatti'])} fogli in "
                         f"{dati['secondi'] / 60:.0f} minuti, {len(dati['caduti'])} caduti.")
        _scrivi(cwd / "runs" / STATO, dati)
    if dati["finito"] or novita <= set(dati["fatti"]):
        _avvisa(cwd, dati, solo_novita=not dati["finito"])
    return righe


def passo(cwd: Path, oggi: str, applica: bool = False, prova=prova_nel_recinto, orologio=time.monotonic) -> list[str]:
    """Un passaggio della pulizia: qualche foglio in più, finché oggi non li ha provati tutti."""
    if not applica or sistema.nome() != "mac" or os.environ.get("LOAD_GUARD_OFF") == "1":
        return []
    dati = _leggi(cwd / "runs" / STATO, oggi)
    righe = []
    if dati["giorno"] != oggi:
        righe = _giro_lungo(cwd, dati)
        restano = ("iniziato", "fogli", "da_dire", "segnalati", "in_corso")
        dati = {**_nuovo(oggi), **{chiave: dati[chiave] for chiave in restano}}
        # Ieri il giro non è finito: chi è caduto non aspetta la fine di quello di oggi. Detto oggi, vale da oggi (S22h).
        _avvisa(cwd, dati)
        _scrivi(cwd / "runs" / STATO, dati)
    if dati["finito"]:
        _avvisa(cwd, dati)  # di solito non c'è niente: serve se l'avviso di fine giro non era partito
        return righe
    if occupato := load_guard.busy_reason():
        return righe + _aspetta(cwd, dati, occupato)
    try:
        with sonar_copertura.copia_pubblica(cwd, RAMO, RAMO) as copia:
            return righe + _giro(cwd, copia, dati, prova, orologio)
    except recinto.RecintoMancante as errore:
        dati["in_corso"] = {}  # è il recinto che manca: il foglio non c'entra
        _scrivi(cwd / "runs" / STATO, dati)
        misura_rotta.avvisa([], f"recinto: {errore}", misura_rotta.DILLO, cwd / "runs" / misura_rotta.REGISTRO)
        return [*righe, f"Sentinella del recinto: il recinto non si accende ({errore})."]
