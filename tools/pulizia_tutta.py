"""Pulizia tutta: PR superate, rami e PR già in main, sessioni superate, ordini già in main. Di base mostra soltanto; con --esegui agisce."""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

from tools import attese_ferme, cartella_neutra, ferma_tutto, promozione_giro, pulizia_automatica, pulizia_cestino, pulizia_fila, pulizia_rami_inutili, pulizia_rami_locali
from tools import pulizia_non_pronti, pulizia_runs
from tools import pulizia_sessioni_inutili, pulizia_sessioni_superate, pulizia_superate, tetto_runs
from tools import allarme_rami_casa, doc_giro_settimanale, pulizia_sessioni_archivia, ramo_cervello
from tools.hooks import lucchetto_fuori


def _fase_sviluppo_rosso(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    """Se la CI di sviluppo è rossa mette in fila l'ordine di correzione (c'era nella pulizia_automatica, mancava qui)."""
    if not applica:
        return []
    from tools import sviluppo_rosso
    righe = sviluppo_rosso.passo(cwd, lambda comando: pulizia_automatica._run(comando, cwd))
    pulizia_automatica.registra(cwd, righe)
    return righe


def _fase_copertura(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    """La copertura non deve peggiorare: mette in fila l'ordine se servono prove (c'era nella pulizia_automatica)."""
    if not applica:
        return []
    from tools import copertura_non_peggiora
    righe = copertura_non_peggiora.passo(cwd, lambda comando: pulizia_automatica._run(comando, cwd))
    pulizia_automatica.registra(cwd, righe)
    return righe


def _fase_promozione(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    """Come faceva pulizia_automatica: a ogni giro prova la promozione sviluppo → main (si ferma da sola se spenta o troppo presto)."""
    if not applica:
        return []
    righe = promozione_giro.passo(cwd)
    pulizia_automatica.registra(cwd, righe)
    return righe


def _fase_allarme_rami(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    """G51: il campanello di main e sviluppo, gratis e a ogni giro (dopo la promozione, che scrive in main)."""
    if not applica:
        return []
    righe = allarme_rami_casa.passo(cwd, esegui=esegui)
    pulizia_automatica.registra(cwd, righe)
    return righe


def _fase_cartella(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    """La cartella condivisa non resta su main: con quel nome l'app attacca la PR 633 a ogni thread."""
    righe = cartella_neutra.passo(cwd, applica=applica)
    if applica:
        pulizia_automatica.registra(cwd, righe)
    return righe


def _fase_lucchetto(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    """G57b: la copia del lucchetto dei rami fuori dai file del progetto è uguale a quella di main? (dopo la promozione)"""
    righe = lucchetto_fuori.passo(str(cwd), applica, esegui)
    if applica:
        pulizia_automatica.registra(cwd, righe)
    return righe


def _fase_cervello(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    """G70: il ramo dei dati del secondo cervello arriva sul computer a ogni giro, accanto a main."""
    if not applica or ramo_cervello.prendi(cwd):
        return []
    return ["Il secondo cervello non si è aggiornato da GitHub: resta quello di prima, riprovo al prossimo giro."]


def _fase_rami_locali(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    righe = pulizia_rami_locali.passo(cwd, applica=applica)
    if applica:  # senza registro le righe finivano solo nel log di launchd
        pulizia_automatica.registra(cwd, righe)
    return righe


def _fase_rami_inutili(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    righe = pulizia_rami_inutili.passo(cwd, applica=applica)
    if applica:
        pulizia_automatica.registra(cwd, righe)
    return righe


def _fase_cartelle_runs(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    nomi = pulizia_runs.piano_runs(cwd)
    if not applica:
        return [f"Toglierei la cartella runs/{nome}." for nome in nomi]
    return pulizia_runs.esegui_runs(nomi, cwd, scrivi=lambda _riga: None) if nomi else []


def _fase_non_pronti(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    return pulizia_non_pronti.passo(cwd, oggi, applica=applica)


def _fase_pr_superate(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    if not applica:
        return []
    righe = pulizia_superate.passo(cwd, esegui)
    pulizia_automatica.registra(cwd, righe)
    return righe


def _fase_rami_e_pr(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    lavori = pulizia_automatica.piano(cwd)
    if applica:
        return pulizia_automatica.esegui(lavori, cwd) if lavori else []
    righe = []
    for lavoro in lavori:
        if lavoro.get("pr"):
            righe.append(f"Toglierei la PR #{lavoro['pr']} e il ramo {lavoro['ramo']}: {lavoro['motivo']}.")
        else:
            righe.append(f"Toglierei il ramo {lavoro['ramo']}: {lavoro['motivo']}.")
    return righe


def _fase_sessioni_superate(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    return pulizia_sessioni_superate.passo(cwd / "runs", oggi, applica=applica, esegui=esegui)


def _fase_ordini_in_main(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    righe = pulizia_fila.passo(cwd, oggi, applica=applica, esegui=esegui)
    return righe + attese_ferme.passo(cwd, applica=applica)  # subito dopo: chi aspettava un ordine tolto riparte


def _fase_sessioni_inutili(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    return pulizia_sessioni_inutili.passo(cwd, oggi, applica=applica, esegui=esegui)


def _fase_cestino(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    return pulizia_cestino.passo(cwd, oggi, applica=applica)


def _fase_rami_github(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    from tools import pulizia_rami_remoti
    return pulizia_rami_remoti.fase(cwd, oggi, applica, esegui)


def _fase_rami_fermi(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    """O29: i rami ai/… fermi da 7 giorni e senza richiesta. La prima settimana solo l'elenco."""
    from tools import pulizia_rami_fermi
    return pulizia_rami_fermi.fase(cwd, oggi, applica, esegui)


def _fase_copie_finite(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    """O32: le copie finite di giri e prove in work/. Una volta al giorno; la prima settimana solo l'elenco."""
    from tools import pulizia_copie_finite
    return pulizia_copie_finite.fase(cwd, oggi, applica, esegui)


def _fase_copia_pubblica(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    """Le PR «Controlli» della copia pubblica il cui ramo nel privato non c'è più si chiudono (e il ramo gemello si cancella).

    Prima lo faceva solo la fine del giro di allinea-pr.sh, che spesso non arriva a «FINITO»: le PR restavano aperte.
    Spenta se i controlli pubblici non sono accesi; non tocca la PR di promozione né sviluppo (solo i rami casa/*).
    """
    from tools import controlli_pubblici
    if not applica or not controlli_pubblici.attivi(cwd):
        return []
    chiuse = controlli_pubblici.pulisci()
    righe = [f"Copia pubblica: chiusa la PR del ramo {nome} (il lavoro nel privato non c'è più) e cancellato il ramo." for nome in chiuse]
    pulizia_automatica.registra(cwd, righe)
    return righe


def _fase_tetto_runs(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    return tetto_runs.passo(cwd, oggi, applica=applica)


def _fase_sentinella_recinto(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    """S22: ogni giorno i fogli di prova girano uno per volta nel recinto, pochi per passaggio; se uno cade, avvisa."""
    if not applica:
        return []
    from tools import sentinella_recinto
    righe = sentinella_recinto.passo(cwd, oggi, applica=applica)
    pulizia_automatica.registra(cwd, righe)
    return righe


def _fase_guide(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    """S24: una volta al giorno conta i lavori entrati senza le due guide e, se sono troppi, avvisa (niente rete)."""
    if not applica:
        return []
    righe = doc_giro_settimanale.passo(cwd, oggi)
    pulizia_automatica.registra(cwd, righe)
    return righe


def _fase_specchio(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    """O20: porta su Oracle i lavori fatti, senza chiavi, e dice se il clone è rimasto indietro. Spenta finché non c'è runs/specchio-oracle.txt."""
    if not applica:
        return []
    from tools import specchio_casa
    righe = specchio_casa.passo(cwd)
    pulizia_automatica.registra(cwd, righe)
    return righe


FASI = [("promozione", _fase_promozione), ("allarme rami", _fase_allarme_rami), ("cartella condivisa", _fase_cartella),
        ("secondo cervello", _fase_cervello), ("lucchetto dei rami", _fase_lucchetto),
        ("sviluppo rosso", _fase_sviluppo_rosso), ("PR superate", _fase_pr_superate), ("rami e PR già in main", _fase_rami_e_pr),
        ("rami locali già in main", _fase_rami_locali), ("rami locali inutili", _fase_rami_inutili),
        ("cartelle runs/ senza ramo", _fase_cartelle_runs), ("ordini non pronti", _fase_non_pronti),
        ("sessioni superate", _fase_sessioni_superate), ("sessioni inutili", _fase_sessioni_inutili),
        ("sessioni da archiviare", pulizia_sessioni_archivia.fase),
        ("rami su GitHub", _fase_rami_github), ("rami fermi su GitHub", _fase_rami_fermi),
        ("copie finite di giri e prove", _fase_copie_finite),
        ("PR della copia pubblica", _fase_copia_pubblica),
        ("cestino vecchio", _fase_cestino),
        ("ordini già in main", _fase_ordini_in_main), ("copertura non peggiora", _fase_copertura),
        ("guide aggiornate", _fase_guide), ("sentinella del recinto", _fase_sentinella_recinto),
        ("specchio verso Oracle", _fase_specchio), ("tetto di runs/", _fase_tetto_runs)]
# O45: con «Ferma tutto» restano solo queste due, che proteggono (il campanello di main e il lucchetto dei rami): non sono lavori.
ANCHE_DA_FERMA = ("allarme rami", "lucchetto dei rami")


def passo_tutto(cwd: Path, oggi: str, applica: bool = False, esegui=subprocess.run, fasi=None,
               esiti: list | None = None) -> list[str]:
    """Le fasi girano in ordine e sono isolate: una che fallisce lascia «fase X non riuscita» e le altre vanno avanti.

    Mai svuota il cestino, mai tocca sessioni «in corso», «da rifare», «spezzata» (lo garantiscono le fasi).
    """
    righe: list[str] = []
    for nome, fase in (fasi if fasi is not None else FASI):
        # si rilegge a ogni fase: «Ferma tutto» vale anche a metà di un giro
        if applica and nome not in ANCHE_DA_FERMA and (ferma := ferma_tutto.motivo(cwd / "runs")):
            if (riga := f"Pulizie saltate: {ferma}.") not in righe:
                righe.append(riga)
            continue
        try:
            nuove = fase(cwd, oggi, applica, esegui)
            righe += nuove
            if esiti is not None:
                esiti.append((nome, len(nuove), None))
        except Exception as errore:  # noqa: BLE001 - una fase rotta non deve fermare le altre
            righe.append(f"fase {nome} non riuscita: {errore}")
            if esiti is not None:
                esiti.append((nome, 0, str(errore)))
    return righe


def riepilogo(esiti: list) -> list[str]:
    """Una riga per giro per il registro (anche se nessuna fase ha fatto niente) + una per ogni fase non riuscita."""
    con_righe = sum(1 for _, n, e in esiti if n and not e)
    rotte = [(nome, e) for nome, _, e in esiti if e]
    riga = f"giro pulizia: {len(esiti)} fasi, {con_righe} con novità, {len(rotte)} non riuscite"
    return [riga] + [f"fase {nome} non riuscita: {e}" for nome, e in rotte]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pulizia tutta: rami, PR e sessioni superate")
    parser.add_argument("--esegui", action="store_true", help="Agisce davvero (senza, mostra soltanto)")
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    esiti: list = []
    righe = passo_tutto(args.cwd.resolve(), time.strftime("%Y%m%d"), applica=args.esegui, esiti=esiti)
    if args.esegui:  # il registro mostra sempre che il giro è passato, e quali fasi si sono rotte
        pulizia_automatica.registra(args.cwd.resolve(), riepilogo(esiti))
    print("\n".join(righe) if righe else "Niente da fare.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
