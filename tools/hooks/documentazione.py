#!/usr/bin/env python3
"""Hook PreToolUse (Bash): se cambia il codice, devono cambiare anche i documenti (tecnico e semplice).

Blocca al `land` e quando si apre una richiesta di unione o la si segna pronta (S24: `gh pr create`, `gh pr ready`,
`gh api …/pulls`, `…/ready_for_review`); al `git commit` avvisa soltanto.
È un promemoria che arriva presto: nel dubbio lascia passare, perché la porta vera è il controllo di ogni richiesta sulla
copia pubblica (tools/doc_obbligatoria.py --richiesta). Prima della PR conta solo ciò che è già salvato nel ramo."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from tools import doc_obbligatoria  # le regole sono quelle del land: un solo posto

_e_codice = doc_obbligatoria.e_codice  # nome usato anche da registro_novita.py

# B57: anche con `bash`/`sh` davanti allo script, e con `-c chiave=valore` fra `git` e `commit`
COMANDO = re.compile(r"(?:^|&&|\|\||;|\n)\s*(?:(?:(?:ba)?sh\s+)?(?:\S*/)?session_sync\.sh\s+(land)\b"
                     r"|git\s+(?:-[Cc]\s+\S+\s+)*(commit)\b)")

# --- S24: aprire una richiesta di unione, o segnarla pronta ---
FORSE_RICHIESTA = re.compile(r"\bpr\b|\bpulls\b|ready_for_review|PullRequest", re.I)  # senza, non si legge oltre
APRE_PR = ("create", "new", "reopen", "ready")
APRE_API = re.compile(r"/pulls$|/pulls/[^/]+/ccr/ready_for_review$", re.I)
APRE_GRAPHQL = re.compile(r"createPullRequest|markPullRequestReadyForReview|reopenPullRequest")
E_GH = re.compile(r"(?:.*/)?gh|\$\{?\w+\}?")  # anche `$GH pr create`
E_SHELL = re.compile(r"(?:.*/)?(?:ba|z|da|k)?sh|eval")
RAMO = re.compile(r"[A-Za-z0-9][\w./-]*")
PROFONDITA = 4  # comandi uno dentro l'altro
PRIMA_DELLA_PR = " Scrivile e salvale nel ramo (commit), poi apri la richiesta."


def decidi(comando, file_cambiati):
    trovato = COMANDO.search(comando or "")
    if not trovato:
        return None
    mancano = doc_obbligatoria.manca_documentazione(file_cambiati)
    if not mancano:
        return None
    azione = "blocca" if trovato.group(1) else "avvisa"  # al commit si può ancora scrivere i documenti
    return (azione, mancano[0])


def _segmenti(testo, lettore):
    try:
        return lettore._segmenti(testo)
    except ValueError:  # un apice che non si chiude: si legge quello che c'è prima
        return lettore._segmenti(lettore._fino_all_apice_aperto(testo))


def _testi_per_la_shell(segmento, blocchi, prima):
    """I testi che una shell eseguirà: le sue parole, i file e i blocchi in ingresso, il comando a sinistra di `|`."""
    if not any(E_SHELL.fullmatch(p) for p in segmento["parole"]):
        return []
    testi = [*segmento["parole"], *segmento["ingressi"], *(blocchi if segmento["testo_incorporato"] else []),
             *(prima if segmento["da_pipe"] else [])]
    return [testo for testo in testi if re.search(r"\s", testo)]


def _comandi(testo, lettore, profondita=0):
    """I comandi semplici scritti in `testo`, ognuno come elenco di parole; anche quelli dentro `$(…)`, `bash -c "…"`,
    `eval` e i testi dati a una shell. Un testo fra virgolette resta una parola sola: `echo "gh pr create"` non apre
    niente. Il testo lo legge `tools/hooks/main_protetto.py`, come per gli altri guardiani."""
    if profondita > PROFONDITA:
        return
    senza_blocchi, blocchi = lettore._testi_incorporati(lettore._righe_incollate(testo))
    pulito, dentro = lettore._annidati(lettore._senza_commenti(senza_blocchi, True), lettore._chiusura_della_shell)
    prima = []
    for segmento in _segmenti(pulito, lettore):
        parole = segmento["parole"]
        for annidato in _testi_per_la_shell(segmento, blocchi, prima):
            yield from _comandi(annidato, lettore, profondita + 1)
        yield parole
        prima = parole
    for interno in dentro:
        yield from _comandi(interno, lettore, profondita + 1)


def _nomi(argomenti):
    """Le parole che non sono opzioni, senza il progetto di `-R`: `-R a/b pr create` dà «pr», «create»."""
    nomi, salta = [], False
    for parola in argomenti:
        if salta:
            salta = False
        elif parola.startswith("-"):
            salta = parola in ("-R", "--repo")
        else:
            nomi.append(parola)
    return nomi


def _opzione(argomenti, lunga, corta):
    """Il valore di un'opzione: `--base x`, `--base=x`, `-B x`, `-Bx`; vuoto se non c'è."""
    for i, parola in enumerate(argomenti):
        if parola in (lunga, corta):
            return argomenti[i + 1] if i + 1 < len(argomenti) else ""
        for inizio in (lunga + "=", corta):
            if parola.startswith(inizio):
                return parola[len(inizio):].removeprefix("=")
    return ""


def _da_api(argomenti, lettore):
    """(base, ramo) se `gh api …` apre una richiesta o la segna pronta, altrimenti None."""
    metodo, campi, _, indirizzi = lettore._richiesta_api(argomenti)
    if not lettore._scrive(metodo):
        return None
    if not any(map(APRE_API.search, indirizzi)) and not any(APRE_GRAPHQL.search(testo) for _, testo in campi):
        return None
    valori = dict(testo.partition("=")[::2] for _, testo in campi)
    return valori.get("base", ""), valori.get("head", "")


def _apre(parole, lettore):
    """(base, ramo) se il comando apre una richiesta o la segna pronta, altrimenti None. gh può stare anche più avanti:
    `env X=1 gh …`, `timeout 60 gh …`."""
    for i, parola in enumerate(parole):
        argomenti = parole[i + 1:]
        nomi = _nomi(argomenti)[:2] if E_GH.fullmatch(parola) else []
        if nomi[:1] == ["api"]:
            trovata = _da_api(argomenti[argomenti.index("api") + 1:], lettore)
            if trovata:
                return trovata
        elif nomi[:1] == ["pr"] and nomi[-1] in APRE_PR and "--undo" not in argomenti:
            return _opzione(argomenti, "--base", "-B"), _opzione(argomenti, "--head", "-H")
    return None


def _commit(cwd, nomi):
    """Il primo dei nomi che git conosce; vuoto se nessuno."""
    return next((n for n in nomi if comune.git(cwd, "rev-parse", "--verify", "--quiet", n + "^{commit}")), "")


def file_della_richiesta(cwd, base, ramo, con_i_non_salvati=False):
    """I file che la richiesta porterà: quelli salvati nel ramo e, se il comando fa anche un commit, quelli da salvare.
    Vuoto se git non lo sa dire (nel dubbio questo guardiano lascia passare)."""
    ramo = ramo.split(":")[-1]
    da = _commit(cwd, ([f"origin/{base}"] if RAMO.fullmatch(base) else []) + [comune.riferimento()])
    a = _commit(cwd, ([f"refs/heads/{ramo}", f"refs/remotes/origin/{ramo}"] if RAMO.fullmatch(ramo) else []) + ["HEAD"])
    letture = [("diff", "--name-only", "--no-renames", "-z", f"{da}...{a}")] if da and a else []
    if con_i_non_salvati:
        letture += [("diff", "--name-only", "--no-renames", "-z", "HEAD"), ("ls-files", "-z", "--others", "--exclude-standard")]
    return sorted({nome for lettura in letture for nome in comune.git(cwd, *lettura).split("\0") if nome})


def decidi_richiesta(file_cambiati):
    mancano = doc_obbligatoria.manca_documentazione(file_cambiati)
    return ("blocca", mancano[0] + PRIMA_DELLA_PR) if mancano else None


def _da_comando(comando, cwd):
    """Il giudizio di un comando di Bash: segue i `cd` scritti in chiaro e ricorda se prima c'è un `git commit`."""
    if not FORSE_RICHIESTA.search(re.sub(r"[\"'\\]", "", comando)):
        return None
    from tools.hooks import main_protetto as lettore  # solo qui: serve ai pochi comandi che parlano di richieste
    salvato = False
    for parole in _comandi(comando, lettore):
        if parole[:1] == ["cd"] and len(parole) == 2 and "$" not in parole[1]:
            cwd = os.path.join(cwd or ".", os.path.expanduser(parole[1]))
        salvato = salvato or ("git" in parole and "commit" in parole)
        trovata = _apre(parole, lettore)
        risultato = decidi_richiesta(file_della_richiesta(cwd, *trovata, salvato)) if trovata else None
        if risultato:
            return risultato
    return None


def da_evento(evento):
    comando = comune.campo(evento, "command")
    cwd = evento.get("cwd")
    richiesta = _da_comando(comando, cwd)
    if richiesta or not COMANDO.search(comando):
        return richiesta
    file_cambiati = set()
    for argomenti in (("diff", "--name-only", "--cached"), ("diff", "--name-only"),
                      ("diff", "--name-only", f"{comune.riferimento()}...HEAD")):
        file_cambiati.update(comune.git(cwd, *argomenti).splitlines())
    return decidi(comando, sorted(file_cambiati))


if __name__ == "__main__":
    comune.esegui(da_evento)
