"""Com'è andato il giro pubblico di una richiesta, letto da GitHub: prove, Sonar, e in caso di rosso file e riga (O24).

    python -m tools.esito_giro <numero della richiesta>

Legge soltanto, con `gh api`, e risponde uguale dalla macchina Oracle, dal Mac e dal cloud: anche il voto di Sonar viene
da GitHub (il controllo «SonarCloud Code Analysis»), quindi non serve nessuna chiave di Sonar. Non manda niente: a
rilanciare un giro è tools/giri_da_soli.py. Esce 0 verde, 1 rosso, 3 in corso, 2 «non so» (mai verde nel dubbio).

Il giro deve essere di questo salvataggio. Chi lo ha lanciato (giri_da_soli) sa quale commit della copia ha mandato e
lo passa; se non si sa, si prende l'ultimo giro del ramo e vale solo se è partito dopo l'arrivo del salvataggio su GitHub.
Non misura le righe del lavoro unito: quello resta a tools/verde_per_unire.py, che dice il «sì» per unire.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import quote

from tools import controlli_pubblici, verde_per_unire
from tools.verde_per_unire import COPIA, PRIVATO, NonLetto, Richiesta

VERDE, ROSSO, ATTESA, NON_SO = "verde", "rosso", "attesa", "non so"
USCITE = {VERDE: 0, ROSSO: 1, NON_SO: 2, ATTESA: 3}
PROVE = ("github-actions", "Test e controlli")  # programma e nome del controllo: il nome sta in .github/workflows/ci.yml
SONAR = ("sonarqubecloud", "SonarCloud Code Analysis")
MASSIMO = 10  # righe rosse nel commento
_PROBLEMI = re.compile(r"\b(\d+) New issues?\b")
_DA_RIVEDERE = re.compile(r"\b(\d+) Security Hotspots?\b")
_COPERTURA = re.compile(r"\b(\d+(?:\.\d+)?)% Coverage on New Code")
_RIPETUTE = re.compile(r"\b(\d+(?:\.\d+)?)% Duplication on New Code")
_STATO_MAIN = re.compile(r"^Stato di main \(copia anonimizzata\) ([0-9a-f]{8})\b")
_ORA_DEL_REGISTRO = re.compile(r"^\S+Z ", re.MULTILINE)
_PROVA_ROSSA = re.compile(r"^(?:FAIL|ERROR): (\S+)")
_RIGA = re.compile(r'^  File "([^"]+)", line (\d+)')


@dataclass(frozen=True)
class Voto:
    """Quello che Sonar ha scritto su GitHub. None: quel numero non c'è."""

    passato: bool
    problemi: int | None = None
    da_rivedere: int | None = None
    copertura: float | None = None
    ripetute: float | None = None

    @property
    def pulito(self) -> bool:
        return self.passato and self.problemi == 0 and self.da_rivedere == 0


@dataclass(frozen=True)
class Lettura:
    stato: str
    frase: str
    link: str = ""
    voto: Voto | None = None
    rossi: tuple[str, ...] = ()
    letto: bool = True  # falso se GitHub non ha risposto: può passare da solo, si riprova

    def testo(self) -> str:
        """Le righe per la richiesta. Le due righe fisse ci sono solo se sono vere."""
        righe = [f"**Giro {self.stato}.** {self.frase}" if self.stato in (VERDE, ROSSO) else f"**Giro: {self.stato}.** {self.frase}"]
        fisse = [f"verde della copia pubblica: sì ({self.link})"] if self.stato == VERDE else []
        if self.voto and self.voto.pulito and self.stato in (VERDE, ROSSO):
            fisse.append("Sonar: 0 segnalazioni nuove")
        righe += ["", *fisse] if fisse else []
        righe += ["", *(f"- {voce}" for voce in self.rossi)] if self.rossi else []
        if self.link and self.stato != VERDE:
            righe += ["", f"Giro: {self.link}"]
        return "\n".join(righe)


def pulita(testo: object, lunga: int = 160) -> str:
    """Un testo arrivato da fuori, su una riga corta e senza segni che GitHub trasformerebbe in un richiamo o in un link."""
    return "`" + " ".join(str(testo).replace("`", "'").split())[:lunga] + "`"


def main_indietro(esegui: Callable = subprocess.run) -> bool:
    """Vero se il main della copia pubblica non è quello di adesso del progetto privato (o se non si capisce)."""
    scritto = _STATO_MAIN.match(str(_dentro(verde_per_unire._json(esegui, f"repos/{COPIA}/commits/main"), "commit", "message")))
    vero = str(_dentro(verde_per_unire._json(esegui, f"repos/{PRIVATO}/commits/main"), "sha"))
    return not scritto or not vero.startswith(scritto[1])


def _dentro(dati: object, *strada: str) -> object:
    for nome in strada:
        if not isinstance(dati, dict) or nome not in dati:
            raise NonLetto(f"GitHub ha risposto senza «{nome}»")
        dati = dati[nome]
    return dati


def _elenco(esegui: Callable, percorso: str) -> list[dict]:
    """Come verde_per_unire._json, per le risposte che sono un elenco."""
    try:
        dati = json.loads(verde_per_unire._chiedi(esegui, percorso))
    except ValueError as errore:
        raise NonLetto(f"GitHub ha risposto su {percorso} con un testo che non capisco") from errore
    if not isinstance(dati, list) or not all(isinstance(voce, dict) for voce in dati):
        raise NonLetto(f"GitHub ha risposto su {percorso} senza un elenco")
    return dati


def _arrivato(chiesta: Richiesta, esegui: Callable) -> datetime:
    """Quando l'ultimo salvataggio è arrivato su GitHub. L'ora del salvataggio non basta: si può spingere molto dopo."""
    ramo = quote(f"refs/heads/{chiesta.ramo}", safe="")
    for voce in _elenco(esegui, f"repos/{PRIVATO}/activity?ref={ramo}&per_page=100"):
        if voce.get("after") == chiesta.testa:
            return verde_per_unire._ora(voce.get("timestamp"))
    raise NonLetto("GitHub non dice quando è arrivato l'ultimo salvataggio")


def _giro_di(chiesta: Richiesta, commit: str | None, esegui: Callable) -> tuple[int, dict] | None:
    """L'ultimo giro di quel commit della copia; se il commit non si sa, l'ultimo giro partito dopo il salvataggio."""
    giri = verde_per_unire._giri(controlli_pubblici.ramo_copia(chiesta.ramo), esegui)
    if commit:
        giri = [giro for giro in giri if giro[2].get("head_sha") == commit]
    elif giri:
        arrivato = _arrivato(chiesta, esegui)
        giri = [giro for giro in giri if giro[0] > arrivato]
    if not giri:
        return None
    _, numero, giro = max(giri, key=lambda voce: voce[:2])
    return numero, giro


def _controlli(commit: str, esegui: Callable) -> dict[tuple[str, str], dict]:
    """(programma, nome) → l'ultimo controllo. Conta anche chi lo ha scritto: il nome da solo si può imitare."""
    trovati: dict[tuple[str, str], dict] = {}
    voci = _dentro(verde_per_unire._json(esegui, f"repos/{COPIA}/commits/{commit}/check-runs?per_page=100"), "check_runs")
    for voce in voci if isinstance(voci, list) else []:
        chi = (str(_dentro(voce, "app", "slug")), str(_dentro(voce, "name")))
        if chi not in trovati or int(str(_dentro(voce, "id"))) > int(trovati[chi]["id"]):
            trovati[chi] = voce
    return trovati


def leggi_voto(controllo: dict) -> Voto:
    riassunto = str((controllo.get("output") or {}).get("summary") or "")

    def numero(forma: re.Pattern[str]) -> float | None:
        trovato = forma.search(riassunto)
        return float(trovato[1]) if trovato else None
    problemi, da_rivedere = numero(_PROBLEMI), numero(_DA_RIVEDERE)
    return Voto(controllo.get("conclusion") == "success", None if problemi is None else int(problemi),
                None if da_rivedere is None else int(da_rivedere), numero(_COPERTURA), numero(_RIPETUTE))


def _posto(riga: str) -> str:
    """«tests/x.py:12» se la riga del registro nomina un file della casa, se no niente."""
    if trovata := _RIGA.match(riga):
        for cartella in ("tests", "tools"):
            _, dentro, resto = trovata[1].partition(f"/{cartella}/")
            if dentro:
                return f"{cartella}/{resto}:{trovata[2]}"
    return ""


def rosse_nel_registro(registro: str) -> list[str]:
    """«tests/x.py:12 — nome della prova» per ogni prova rossa: l'ultima riga nei file della casa prima del blocco dopo."""
    voci: list[str] = []
    nome = dove = ""
    for riga in [*_ORA_DEL_REGISTRO.sub("", registro).splitlines(), "FAIL: fine"]:
        if trovata := _PROVA_ROSSA.match(riga):
            if nome:
                voci.append(f"{dove or 'file non scritto nel registro'} — {pulita(nome)}")
            nome, dove = trovata[1], ""
        elif nome and (posto := _posto(riga)) and (posto.startswith("tests/") or not dove):
            dove = posto
    return list(dict.fromkeys(voci))


def _rossi_delle_prove(numero: int, esegui: Callable) -> list[str]:
    voci: list[str] = []
    try:
        for lavoro in verde_per_unire._lavori(numero, esegui):
            if lavoro.get("conclusion") == "success":
                continue
            prove = rosse_nel_registro(verde_per_unire._chiedi(esegui, f"repos/{COPIA}/actions/jobs/{int(lavoro['id'])}/logs"))
            passi = [f"passo rosso: {pulita(passo.get('name'))}" for passo in verde_per_unire._passi(lavoro) if passo.get("conclusion") == "failure"]
            voci += prove or passi
    except (NonLetto, KeyError, TypeError, ValueError):
        voci.append("il registro delle prove non si legge")
    return voci


def _rossi_di_sonar(controllo: dict, esegui: Callable) -> list[str]:
    try:
        note = _elenco(esegui, f"repos/{COPIA}/check-runs/{int(controllo['id'])}/annotations?per_page=50")
        return [f"{nota['path']}:{nota['start_line']} — {pulita(nota.get('title') or 'problema di Sonar')}" for nota in note]
    except (NonLetto, KeyError, TypeError, ValueError):
        return ["le segnalazioni di Sonar non si leggono"]


def _perche_no(voto: Voto) -> str | None:
    """Il motivo del rosso di Sonar; None se è a posto."""
    if voto.problemi or voto.da_rivedere:
        return f"Sonar ha {voto.problemi or 0} segnalazioni nuove e {voto.da_rivedere or 0} punti di sicurezza da rivedere"
    if not voto.passato:
        return "Sonar dice di no"
    if voto.copertura is not None and voto.copertura < controlli_pubblici.COPERTURA_NUOVA_MINIMA:
        return f"le righe nuove provate sono il {voto.copertura:g}%: troppo poche"
    return None


def _senza_il_main_di_adesso(commit: str, esegui: Callable) -> bool:
    dietro = _dentro(verde_per_unire._json(esegui, f"repos/{COPIA}/compare/main...{commit}?per_page=1"), "behind_by")
    return dietro != 0 or main_indietro(esegui)


def _giudizio(numero: int, giro: dict, esegui: Callable) -> Lettura:
    link = f"https://github.com/{COPIA}/actions/runs/{numero}"
    commit = verde_per_unire._sha(giro.get("head_sha"), "il commit del giro")
    controlli = _controlli(commit, esegui)
    prove, sonar = controlli.get(PROVE), controlli.get(SONAR)
    finito = giro.get("status") == "completed" and all(voce is None or voce.get("status") == "completed" for voce in (prove, sonar))
    if not finito:
        return Lettura(ATTESA, "Le prove non sono ancora finite.", link)
    voto = leggi_voto(sonar) if sonar else None
    motivi, rossi = [], []
    if giro.get("conclusion") != "success" or (prove and prove.get("conclusion") != "success"):
        motivi.append("i controlli non sono riusciti")
        rossi += _rossi_delle_prove(numero, esegui)
    if sonar and voto and (perche := _perche_no(voto)):
        motivi.append(perche)
        rossi += _rossi_di_sonar(sonar, esegui)
    if motivi:
        resto = len(rossi) - MASSIMO
        frase = "; ".join(motivi)
        return Lettura(ROSSO, f"{frase[0].upper()}{frase[1:]}.", link, voto,
                       (*rossi[:MASSIMO], *([f"e altri {resto}"] if resto > 0 else [])))
    if not prove:
        return Lettura(NON_SO, f"Nel giro non trovo il controllo «{PROVE[1]}».", link)
    if voto is None:
        return Lettura(ATTESA, "Le prove sono verdi, ma il voto di Sonar non c'è ancora.", link)
    if not voto.pulito:
        return Lettura(NON_SO, "Le prove sono verdi, ma non trovo il numero dei problemi di Sonar.", link, voto)
    if (voto.copertura != 100 or voto.ripetute != 0) and _senza_il_main_di_adesso(commit, esegui):
        return Lettura(NON_SO, "Le prove sono verdi, ma il main della copia era indietro: i numeri di Sonar mescolano righe di "
                               "altri lavori. Serve un giro nuovo, quando il Mac ha aggiornato quel main.", link, voto)
    copertura = "nessuna riga nuova da misurare" if voto.copertura is None else f"copertura {voto.copertura:g}%"
    return Lettura(VERDE, f"Sonar 0 problemi, {copertura}.", link, voto)


def leggi(chiesta: Richiesta, commit: str | None = None, esegui: Callable = subprocess.run) -> Lettura:
    """La lettura per una richiesta. `commit`: quello mandato alla copia, se si sa. Quello che non si legge è «non so»."""
    try:
        trovato = _giro_di(chiesta, commit, esegui)
        if trovato is None:
            return Lettura(ATTESA, "Per questo salvataggio non c'è ancora un giro.")
        return _giudizio(*trovato, esegui)
    except ValueError as errore:
        return Lettura(NON_SO, f"{errore}.")
    except NonLetto as errore:
        return Lettura(NON_SO, f"Non riesco a leggere: {errore}.", letto=False)


def main(argv: list[str] | None = None, esegui: Callable = subprocess.run) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1 or not re.fullmatch(r"[0-9]{1,9}", argv[0]):
        print("Uso: python -m tools.esito_giro <numero della richiesta>", file=sys.stderr)
        return 2
    try:
        chiesta = verde_per_unire.richiesta(int(argv[0]), esegui)
    except NonLetto as errore:
        print(f"Non riesco a leggere la richiesta: {errore}.")
        return 2
    lettura = leggi(chiesta, esegui=esegui)
    print(f"Richiesta {chiesta.numero}, salvataggio {chiesta.testa[:8]}\n{lettura.testo()}")
    return USCITE[lettura.stato]


if __name__ == "__main__":
    sys.exit(main())
