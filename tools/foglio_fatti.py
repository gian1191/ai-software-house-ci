"""Il foglio dei fatti: su ogni richiesta aperta un commento corto con i fatti sempre uguali, per il controllore (O28).

Lo scrive il servizio dei giri della macchina Oracle (tools/giri_da_soli.py), con l'aiutante delle richieste che c'è già:
nessuna chiave nuova. Dice quattro cose: quali file protetti cambiano, se cambiano i controlli di GitHub, di quanto il
ramo è indietro rispetto a sviluppo, com'è andato il giro pubblico.

Non rifà nessun controllo: del giro riporta solo l'esito e il link. Non dà giudizi: sono fatti, il voto resta al controllore.
Per un lavoro riservato non scrive nomi di file: solo quanti sono. Titolo e ramo non li riporta mai.
Il commento è uno solo per richiesta: quando un fatto cambia si corregge quello, senza scriverne un altro.
"""
from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from typing import Any

from tools import esito_giro, giri_da_soli, titoli_pubblici, verde_per_unire, workspace
from tools.verde_per_unire import BASE, PRIVATO, NonLetto

SEGNO = "<!-- foglio-dei-fatti -->"
NOMI = 20  # quanti file protetti si nominano, al massimo


def file_toccati(numero: int, esegui: Callable) -> tuple[list[str], bool]:
    """I file della richiesta, con il nome vecchio di quelli rinominati; falso se GitHub non li elenca tutti."""
    nomi: list[str] = []
    for pagina in range(1, giri_da_soli.PAGINE + 1):
        voci = esito_giro._elenco(
            esegui, f"repos/{PRIVATO}/pulls/{numero}/files?per_page={giri_da_soli.FILE_PER_PAGINA}&page={pagina}")
        nomi += [str(voce[nome]) for voce in voci for nome in ("filename", "previous_filename") if voce.get(nome)]
        if len(voci) < giri_da_soli.FILE_PER_PAGINA:
            return list(dict.fromkeys(nomi)), True
    return list(dict.fromkeys(nomi)), False


def _protetti(nomi: list[str], riservata: bool) -> str:
    protetti = sorted(nome for nome in nomi if workspace.check_path(nome, workspace.DEFAULT_PROTECTED))
    if not protetti:
        return "nessuno"
    if riservata:
        return str(len(protetti))
    resto = len(protetti) - NOMI
    return f"{len(protetti)}: " + ", ".join(map(esito_giro.pulita, protetti[:NOMI])) + (f" e altri {resto}" if resto > 0 else "")


def _distanza(sha: str, esegui: Callable) -> str:
    dietro = esito_giro._dentro(verde_per_unire._json(esegui, f"repos/{PRIVATO}/compare/{BASE}...{sha}?per_page=1"), "behind_by")
    if type(dietro) is not int:
        raise NonLetto("GitHub non dice di quanto il ramo è indietro")
    if not dietro:
        return "no, ha dentro tutto"
    return "sì, di 1 salvataggio" if dietro == 1 else f"sì, di {dietro} salvataggi"


def _giro(numero: int, sha: str, voce: dict[str, Any], esegui: Callable) -> str:
    """L'esito scritto nel registro; se di questo salvataggio lì non c'è niente, quello di un giro lanciato da altri."""
    if voce.get("sha") == sha and "esito" in voce:
        stato, link = voce["esito"], voce.get("link", "")
    elif voce.get("sha") == sha and "commit" in voce:
        stato, link = "in corso", ""
    else:
        lettura = esito_giro.leggi(verde_per_unire.richiesta(numero, esegui), esegui=esegui)
        stato, link = lettura.stato, lettura.link
        if stato == esito_giro.ATTESA:
            stato = "in corso" if link else "non ancora partito"
    return f"{stato} ({link})" if link else stato


def testo(numero: int, scheda: dict[str, Any], voce: dict[str, Any], esegui: Callable) -> str:
    """Il commento intero. Se il titolo manca la richiesta vale come riservata."""
    titolo, sha = scheda.get("titolo"), scheda["sha"]
    riservata = not isinstance(titolo, str) or titoli_pubblici.riservato(titolo)
    nomi, tutti = file_toccati(numero, esegui)
    controlli = any(nome.startswith(giri_da_soli.CONTROLLI) for nome in nomi)
    righe = [SEGNO, f"fatti: salvataggio {sha[:8]}", "",
             f"- file protetti toccati: {_protetti(nomi, riservata)}",
             f"- cambia `.github/workflows`: {'sì' if controlli else 'no'}",
             f"- indietro rispetto a {BASE}: {_distanza(sha, esegui)}",
             f"- giro pubblico: {_giro(numero, sha, voce, esegui)}"]
    if not tutti:
        righe.append("- attenzione: i file sono troppi, GitHub non li elenca tutti. Qui manca qualcosa.")
    return "\n".join([*righe, "", f"_Solo fatti, nessun giudizio. Scritto da un programmino {giri_da_soli.MACCHINA}, senza Claude. "
                                  "Se un fatto cambia, questo commento si corregge da solo._"])


def _gia_scritto(numero: int, esegui: Callable) -> dict[str, Any] | None:
    """Il foglio già sulla richiesta. Solo se è di un programma: il testo di una persona non si tocca."""
    for voce in esito_giro._elenco(esegui, f"repos/{PRIVATO}/issues/{numero}/comments?per_page=100"):
        if str(voce.get("body")).startswith(SEGNO) and (voce.get("user") or {}).get("type") == "Bot":
            return voce
    return None


def scrivi(numero: int, corpo: str, esegui: Callable) -> bool:
    """Mette il foglio, o corregge quello che c'è. Falso se era già uguale."""
    vecchio = _gia_scritto(numero, esegui)
    if vecchio and vecchio["body"].replace("\r\n", "\n") == corpo:
        return False
    metodo, percorso = "POST", f"repos/{PRIVATO}/issues/{numero}/comments"
    if vecchio:
        metodo, percorso = "PATCH", f"repos/{PRIVATO}/issues/comments/{int(vecchio['id'])}"
    try:
        fatto = esegui(["gh", "api", "-X", metodo, percorso, "--input", "-"], input=json.dumps({"body": corpo}),
                       capture_output=True, text=True, timeout=verde_per_unire.ATTESA_GH, check=False)
    except (OSError, subprocess.SubprocessError) as errore:
        raise NonLetto(f"gh non ha risposto ({type(errore).__name__})") from errore
    if fatto.returncode != 0:
        raise NonLetto(f"GitHub non ha preso il foglio dei fatti: {verde_per_unire._coda(fatto.stderr)}")
    return True


def aggiorna(giro: giri_da_soli.Giro, richieste: dict[int, dict[str, Any]]) -> None:
    """Il foglio di ogni richiesta. Un guaio su una si dice e non ferma le altre, né i giri."""
    for numero, scheda in sorted(richieste.items()):
        try:
            if scrivi(numero, testo(numero, scheda, giro.voci.get(str(numero), {}), giro.esegui), giro.esegui):
                giro.di(f"{numero}: foglio dei fatti aggiornato.")
        except (NonLetto, KeyError, TypeError, ValueError) as errore:
            giro.di(f"{numero}: foglio dei fatti non scritto: {errore}. Riprovo al prossimo giro.", guaio=True)
