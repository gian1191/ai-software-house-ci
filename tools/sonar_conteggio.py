"""Conta le segnalazioni aperte su main in SonarCloud e dice se sono aumentate.

Uso: python -m tools.sonar_conteggio salva      # ricorda il numero attuale come buono
     python -m tools.sonar_conteggio controlla  # esce con 1 se il numero è salito
     python -m tools.sonar_conteggio sicurezza  # elenca quelle di sicurezza aperte su main, esce con 1 se ce ne sono

S28: `avvisa_sicurezza` la chiama il giro della promozione (tools/promozione_giro.py). Il cancello di Sonar guarda solo
le segnalazioni nuove di una richiesta: una già aperta su main non faceva partire niente. Ora parte un avviso, uno solo.
"""
import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

from tools import copia_accesa, notifica_esito, sonar_copertura, sonar_segnalazioni

BASE = "https://sonarcloud.io/api"
CASA = Path(__file__).resolve().parent.parent
PROGETTO = "gian1191_ai-software-house"
FILE_BUONO = CASA / "runs" / "sonar-numero-buono.txt"
AVVISATE = "sonar-sicurezza-avvisate.json"  # le segnalazioni di sicurezza già dette con un avviso
PAGINA = 500  # il massimo che Sonar dà in una volta


def peggiorato(prima: int, dopo: int) -> bool:
    """Vero se dopo la pubblicazione ci sono più segnalazioni di prima."""
    return dopo > prima


def conta_aperte() -> int:
    load_dotenv(CASA / ".env")
    params_sonar: dict[str, str | int] = {
        "componentKeys": copia_accesa.progetto_sonar(CASA, PROGETTO),
        "branch": "main",
        "resolved": "false",
        "ps": 1,
    }
    risposta = requests.get(
        f"{BASE}/issues/search",
        params=params_sonar,
        auth=(os.environ["SONAR_TOKEN"], ""),
        timeout=30,
    )
    risposta.raise_for_status()
    return int(risposta.json()["paging"]["total"])


def file_buono() -> Path:
    return copia_accesa.file_del_valore(CASA, FILE_BUONO)


def numero_buono() -> int | None:
    if not file_buono().is_file():
        return None
    return int(file_buono().read_text(encoding="utf-8").strip())


def _di_sicurezza(segnalazione: dict) -> bool:
    """Sonar la dice in due modi: il tipo di sempre, oppure la qualità colpita."""
    return (segnalazione.get("type") == "VULNERABILITY"
            or any(i.get("softwareQuality") == "SECURITY" for i in segnalazione.get("impacts") or []))


def sicurezza_aperte(token: str, casa: Path = CASA) -> list[dict]:
    """Le segnalazioni di sicurezza aperte su main, anche vecchie. ValueError se Sonar non risponde come si deve."""
    trovate: list[dict] = []
    pagina = 1
    try:
        while True:
            parametri: dict[str, str | int] = {
                "componentKeys": copia_accesa.progetto_sonar(casa, PROGETTO), "branch": "main", "resolved": "false",
                "ps": PAGINA, "p": pagina}
            risposta = requests.get(f"{BASE}/issues/search", params=parametri, auth=(token, ""), timeout=30)
            risposta.raise_for_status()
            dati = risposta.json()
            trovate += [s for s in dati["issues"] if _di_sicurezza(s)]
            if pagina * PAGINA >= int(dati["paging"]["total"]):
                return trovate
            pagina += 1
    except (requests.RequestException, KeyError, TypeError, AttributeError) as errore:
        raise ValueError(type(errore).__name__) from errore


def dove(segnalazione: dict) -> str:
    """«file:riga regola»."""
    file = str(segnalazione.get("component", "?")).split(":", 1)[-1]
    return f"{file}:{segnalazione.get('line', '?')} {segnalazione.get('rule', '?')}"


def riassunto_sicurezza(aperte: list[dict]) -> str:
    quante = "1 segnalazione di sicurezza aperta" if len(aperte) == 1 else f"{len(aperte)} segnalazioni di sicurezza aperte"
    return f"Sonar su main: {quante}" + (": " + ", ".join(sorted(map(dove, aperte))) if aperte else "")


def _scrivi_rapporto(casa: Path, aperte: list[dict]) -> None:
    """Il testo in uno dei tre file di sempre (runs/sonar-segnalazioni-*.txt), se non c'è già. Niente blocco: fermerebbe
    anche il lavoro che chiude la segnalazione."""
    testo = "\n".join([riassunto_sicurezza(aperte)] + sorted(f"- {dove(s)} {s.get('message', '')}" for s in aperte)) + "\n"
    try:
        percorsi = sonar_segnalazioni._percorsi(casa)
        if not any(p.is_file() and p.read_text(encoding="utf-8") == testo for p in percorsi):
            sonar_segnalazioni._scegli(percorsi).write_text(testo, encoding="utf-8")
    except (OSError, UnicodeError):
        pass  # un rapporto perso non deve fermare l'avviso


def avvisa_sicurezza(casa: Path, adesso: float | None = None) -> list[str]:
    """Legge main su Sonar e avvisa su Mac e Telegram, una volta sola per segnalazione. Le righe sono per il registro."""
    try:
        token = sonar_copertura.carica_token((Path(casa),))
    except sonar_copertura.CoperturaNonLetta:
        return []  # senza chiave la promozione si ferma già da sé e lo dice
    try:
        aperte = sicurezza_aperte(token, casa)
    except ValueError as errore:
        return [f"sicurezza di main non letta da Sonar ({errore}): riprovo al prossimo giro"]
    if not aperte:
        return []
    _scrivi_rapporto(casa, aperte)
    for segnalazione in aperte:
        file, _, resto = dove(segnalazione).partition(":")
        notifica_esito.manda_una_volta(
            str(segnalazione.get("key") or dove(segnalazione)), f"NON a posto: Sonar segnala la sicurezza di {file}",
            f"Perché: riga e regola {resto}, aperta su main. Serve un ordine che la chiude\nTu: niente, ci pensa Claude",
            Path(casa) / "runs" / AVVISATE, adesso)
    return [riassunto_sicurezza(aperte)]


def main_sicurezza() -> int:
    """A mano: elenca e basta, nessun avviso."""
    try:
        aperte = sicurezza_aperte(sonar_copertura.carica_token())
    except (ValueError, sonar_copertura.CoperturaNonLetta) as errore:
        print(f"Sicurezza di main non letta da Sonar: {errore}")
        return 1
    print(riassunto_sicurezza(aperte))
    return 1 if aperte else 0


def main(argv: list[str]) -> int:
    comando = argv[0] if argv else "controlla"
    if comando == "sicurezza":
        return main_sicurezza()
    adesso = conta_aperte()
    if comando == "salva":
        file_buono().write_text(f"{adesso}\n", encoding="utf-8")
        print(f"Ricordato: {adesso} segnalazioni aperte su main.")
        return 0
    prima = numero_buono()
    if prima is None:
        file_buono().write_text(f"{adesso}\n", encoding="utf-8")
        print(f"Nessun numero buono ricordato: ricordo {adesso} segnalazioni aperte.")
        return 0
    if peggiorato(prima, adesso):
        print(f"SONAR PEGGIORATO: da {prima} a {adesso} segnalazioni aperte su main.")
        return 1
    if adesso < prima:
        file_buono().write_text(f"{adesso}\n", encoding="utf-8")
    print(f"Sonar non peggiorato: {adesso} segnalazioni aperte (prima {prima}).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
