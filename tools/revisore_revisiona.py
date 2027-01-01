from tools import pr_solo_vuoti, revisione_firma, revisore_testo
from tools import revisore_controlli, unione_giudizio
from tools.qa_verdetto import ha_verdetto, PROMEMORIA
from tools.revisore import MODELLO, diff_del_ramo, chiama_claude, per_la_casa


def revisiona(radice: str, tema: str, richiesta: str, chiama=None, cartella_lavoro: str | None = None, raccogli=None) -> tuple[bool, str]:
    """
    Esegue la revisione di un ramo: raccoglie le prove, chiede a Claude,
    verifica i controlli automatici e scrive la revisione firmata.
    """
    if chiama is None:
        chiama = chiama_claude
    if raccogli is None:
        raccogli = revisore_controlli.raccogli

    # 1. Ottieni commit e diff del ramo
    commit, diff = diff_del_ramo(radice, tema)
    if not diff:
        return False, "nessuna differenza da rivedere"
    if pr_solo_vuoti.solo_file_vuoti(radice, tema):
        return False, pr_solo_vuoti.FEEDBACK
    # B33: una richiesta bocciata dal Revisore della sua sessione, o vuota, non va avanti (niente chiamata al modello).
    giudizio = unione_giudizio.giudizio_richiesta(radice, tema, diff)
    if giudizio is not None and not giudizio[0]:
        return giudizio
    if revisore_testo.troppo_lungo(diff):
        # K06: il revisore non firma un lavoro che non ha potuto leggere tutto.
        return False, revisore_testo.TROPPO_LUNGO
    if binari := revisore_testo.non_leggibili(diff):
        return False, revisore_testo.NON_LEGGIBILE + ", ".join(binari)

    # 2. Raccogli prove e prepara messaggi
    prove = raccogli(radice, tema, richiesta, cartella_lavoro)
    messaggi = revisore_testo.messaggi(tema, diff, prove)

    # 3. Chiama Claude (prima volta)
    per_la_casa(radice)
    try:
        testo = chiama("Revisore", messaggi)
    except Exception:
        return False, "Claude non risponde: nessuna revisione scritta"

    # 4. Verifica verdetto, al massimo un retry con PROMEMORIA
    if not ha_verdetto(testo) or revisore_testo.leggi_verdetto(testo) is None:
        messaggi_con_promemoria = messaggi + [{"role": "user", "content": PROMEMORIA}]
        try:
            testo = chiama("Revisore", messaggi_con_promemoria)
        except Exception:
            return False, "Claude non risponde: nessuna revisione scritta"
        if not ha_verdetto(testo) or revisore_testo.leggi_verdetto(testo) is None:
            return False, "Claude non ha dato un verdetto: nessuna revisione scritta"

    # 5. Leggi verdetto
    verdetto = revisore_testo.leggi_verdetto(testo)
    if verdetto is None:
        return False, "Claude non ha dato un verdetto: nessuna revisione scritta"

    # 6. Controlli automatici: se non superati, forza approvato=False
    if not revisore_controlli.tutto_ok(prove):
        verdetto["approvato"] = False
        verdetto["feedback"] = "Controlli automatici non superati. " + verdetto["feedback"]

    # 7. Scrive la revisione firmata
    chiave = revisione_firma.leggi_chiave(crea=True)
    if chiave is None:
        return False, "Impossibile ottenere la chiave di firma"

    esito = dict(verdetto, modello=MODELLO, richiesta=richiesta)
    revisione_firma.scrivi(radice, tema, commit, revisione_firma.impronta(diff), esito, chiave)

    return (esito["approvato"], esito["feedback"])
