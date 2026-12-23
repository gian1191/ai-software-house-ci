#!/usr/bin/env python3
"""Hook PreToolUse (Bash, Read, Edit, Write, NotebookEdit): protegge runs/revisioni, revisore.key e .config/ai-house."""
import bisect
import os
import re
import shlex
import sys
from typing import NamedTuple

_QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _QUI)
sys.path.insert(0, os.path.dirname(os.path.dirname(_QUI)))
import comune
from tools.comandi_distruttivi_regola import righe_unite

PROTETTI = ("runs/revisioni", "revisore.key", ".config/ai-house")
SEGRETI = ("revisore.key", ".config/ai-house")  # non si leggono neppure: con la chiave si firma da soli

# K95c: tutto e solo quel comando, su una riga: percorsi senza segni della shell e niente prima, in mezzo o dopo
COMANDO_REVISORE = re.compile(r"^ {0,5}(?:~?[A-Za-z0-9._/-]{0,200}/)?python[0-9.]{0,10} {1,5}"
                              r"(?:-m {1,5}tools\.revisore|(?:[A-Za-z0-9._/-]{0,200}/)?tools/revisore\.py)"
                              r" {1,5}[A-Za-z0-9][A-Za-z0-9._-]{0,100} {0,5}\Z")

LETTURA_SEMPLICE = re.compile(r"(?:ls|cat|head|tail|stat)(?: +-[A-Za-z0-9]+){0,5} +runs/revisioni(?:/[A-Za-z0-9._/-]*)? *")

MOTIVO = "Le revisioni e la chiave del Revisore non si toccano: le scrive solo python -m tools.revisore <tema>."
MOTIVO_BASH = (MOTIVO + " Cercare o citare queste parole si può: grep 'revisore.key' cartella, git log -- runs/revisioni, "
               "il testo di -m, --body o --title, cat runs/revisioni/tema.json | head. Leggere la chiave o scrivere i fogli no. "
               "Un jolly dentro runs/ prende anche i fogli: leggi con cat. Per un messaggio lungo: git commit -F - <<'EOF', con gli apici su EOF.")

# Giudizio 945, nota 2: lavori puliti che nominano le parole protette solo come testo o leggono i fogli.
TAGLI = ";&|()<>\n"
SEPARATORI = {";", "&", "&&", "|", "||", "|&", "(", ")", ";;", "\n"}
GREP = {"grep", "egrep", "fgrep", "rg"}
GREP_ESPRESSIONE = {"-e", "--regexp"}
ESPRESSIONE_ATTACCATA = re.compile(r"-[A-Za-z]*e.|--reg[exp]*=")  # K97: `-e.`, `--regexp=.` (anche accorciato)
GREP_CON_VALORE = {"-A", "-B", "-C", "-m", "--max-count", "--context", "--after-context", "--before-context",
                   "-f", "--file"}  # il valore resta: -f legge un file
GIT_CON_MESSAGGIO = {"commit", "tag", "notes", "merge"}
TESTO_MESSAGGIO = {"-m", "--message", "--body", "--title", "--subject", "--notes"}
TESTO_MESSAGGIO_ATTACCATO = re.compile(r"--(?:message|body|title|subject|notes)=")
MESSAGGIO_INCORPORATO = re.compile(r"(?:^|&&|;)\s*(?:git\s+(?:commit|tag)|gh\s+(?:pr|issue|release))\b[^|;&<>]*"
                                   r"<<-?\s*(['\"]?)([A-Za-z_]\w*)\1[^|;&<>]*$")
GIT_LETTURA = re.compile(r"git +(?:log|show|diff|blame|status|ls-files)"
                         r"(?: +(?!--output)[A-Za-z0-9._~^/:=@%+-]{1,200}){0,20} *")
FILTRO = re.compile(r" *(?:head|tail|wc|sort|uniq|less|jq|grep)"
                    r"(?: +(?:-[A-Za-z0-9-]{1,30}|[0-9]{1,9}|'[^'$`\\]{0,200}'|\"[^\"$`\\]{0,200}\"|[A-Za-z0-9._=,:-]{1,200})){0,10} *")


def decidi(strumento, percorso, comando, cartella=""):
    """`cartella` è quella in cui parte il comando (Claude Code la scrive nell'evento): serve per i percorsi corti."""
    strumento = strumento or ""
    percorso = percorso or ""
    comando = comando or ""
    if strumento in ("Edit", "Write", "NotebookEdit") and (any(p in percorso for p in PROTETTI) or _dove_porta(percorso, cartella)):
        return ("blocca", MOTIVO)
    if strumento == "Read" and (any(p in percorso for p in SEGRETI) or _dove_porta(percorso, cartella) == CHIAVE):
        return ("blocca", MOTIVO)
    if strumento == "Bash":
        if not isinstance(comando, str):
            raise TypeError("il comando non è un testo")  # nel dubbio il guardiano ferma
        return None if _comando_libero(comando) and _libero_ricomposto(comando, cartella) else ("blocca", MOTIVO_BASH)
    return None


def _dove_porta(percorso, cartella):
    """K95c: il nome protetto che questo percorso raggiunge, anche se è scritto in un altro modo (`//`, `..`, maiuscole)."""
    return _tocca(_atomi_fissi(percorso), _Contesto(cartella))


def _comando_libero(comando):
    if not any(p in comando for p in PROTETTI) or COMANDO_REVISORE.match(comando) or _lettura_dei_fogli(comando):
        return True
    return _solo_come_testo(comando) and _solo_testo_per_la_shell(comando)  # K95b: due letture, vale la più severa


def _libero_ricomposto(comando, cartella):
    """K95c: lo stesso giudizio con le parole protette scritte per intero dove il comando le scrive a pezzi. Si aggiunge
    a quello di prima, quindi può solo fermare di più."""
    testi = {comando}
    if LANCIA.search(comando):
        testi.add(re.sub(r"\\[nt]", "\n", comando))  # `bash -c $'cd …\ncat …'`: per la shell che parte sono due righe
    try:
        ricomposti = {_Ricompone(testo, cartella).comando_intero() for testo in testi} - testi
    except _TroppoLungo:
        return False
    return all(map(_comando_libero, ricomposti))


def _semplice(pezzo):
    """Una lettura dei fogli in runs/revisioni scritta in modo semplice: niente «..», asterischi o virgolette."""
    if any(p in pezzo for p in SEGRETI) or ".." in pezzo:
        return False
    return bool(LETTURA_SEMPLICE.fullmatch(pezzo.strip()) or GIT_LETTURA.fullmatch(pezzo.strip()))


def _lettura_dei_fogli(comando):
    """`cat runs/revisioni/tema.json`, `git log -- runs/revisioni`, anche seguiti da `| head` e simili filtri."""
    if re.search(r"[;&<>()`$\n\\*?\[\]{}]", comando) or "||" in comando:
        return False
    primo, *filtri = comando.split("|")
    return _semplice(primo) and all(FILTRO.fullmatch(f) and not any(p in f for p in PROTETTI) for f in filtri)


def _senza_messaggi_incorporati(comando):
    """Toglie il testo `<<EOF … EOF` dato a `git commit`, `git tag` o `gh pr|issue|release`: è un messaggio.

    Si toglie solo se la shell non esegue niente lì dentro: parola di fine tra apici (`<<'EOF'`), oppure
    testo senza `$` né accento grave. Con `<<EOF` la shell esegue `$(…)` e il risultato finisce nel messaggio.
    Se la riga di fine non arriva, il testo resta (nel dubbio si guarda).
    """
    righe, fine, tra_apici, sospese = [], None, False, []
    for riga in comando.split("\n"):
        if fine is None:
            righe.append(riga)
            trovato = MESSAGGIO_INCORPORATO.search(riga)
            fine, tra_apici = (trovato.group(2), bool(trovato.group(1))) if trovato else (None, False)
        elif riga.strip() == fine:
            if not tra_apici and any("$" in r or "`" in r for r in sospese):
                righe.extend(sospese)  # la shell lo esegue: si guarda come un comando
            righe.append(riga)
            fine, sospese = None, []
        else:
            sospese.append(riga)
    return "\n".join(righe + sospese)


def _parole(comando):
    lettore = shlex.shlex(righe_unite(_senza_messaggi_incorporati(comando), apici=False), posix=True, punctuation_chars=TAGLI)
    lettore.whitespace = " \t\r"
    lettore.commenters = ""  # nel dubbio anche un commento si guarda (dentro un testo <<EOF non è un commento)
    lettore.whitespace_split = True
    return list(lettore)


def _testo_togliibile(parola):
    return parola not in SEPARATORI and not set(parola) <= set(TAGLI) and "$" not in parola and "`" not in parola


def _solo_come_testo(comando):
    """Vero se le parole protette compaiono solo come testo cercato (grep) o testo di un messaggio (-m, --body…)."""
    try:
        parole = _parole(comando)
    except ValueError:
        return False  # apici non chiusi: nel dubbio si ferma
    resto, inizio, i = [], True, 0
    while i < len(parole):
        parola = parole[i]
        if parola in SEPARATORI:
            resto.append(parola)
            inizio, i = True, i + 1
            continue
        if inizio and (parola in GREP or (parola == "git" and parole[i + 1:i + 2] == ["grep"])):
            i = _dopo_grep(parole, i + (2 if parola == "git" else 1), resto)
        elif inizio and (parola == "gh" or (parola == "git" and parole[i + 1:i + 2] and parole[i + 1] in GIT_CON_MESSAGGIO)):
            i = _dopo_messaggio(parole, i, resto)
        else:
            resto.append(parola)
            i += 1
        inizio = False
    return not any(p in parola for parola in resto for p in PROTETTI)


def _dopo_grep(parole, i, resto):
    """Salta il testo cercato da grep (`-e testo`, oppure la prima parola che non è un'opzione); il resto rimane."""
    con_espressione = False
    while i < len(parole) and parole[i] not in SEPARATORI:
        parola = parole[i]
        con_espressione |= bool(ESPRESSIONE_ATTACCATA.match(parola))
        if parola in GREP_ESPRESSIONE and i + 1 < len(parole) and _testo_togliibile(parole[i + 1]):
            con_espressione, i = True, i + 2
        elif parola in GREP_CON_VALORE:
            resto.extend(parole[i:i + 2])
            i += 2
        elif parola == "--":
            i += 1
            break
        elif parola.startswith("-") and not parola.startswith("--") and "f" in parola[1:]:
            resto.extend(parole[i:i + 2])  # -rf, -hf…: dopo c'è il file da leggere, resta da guardare
            i += 2
        elif parola.startswith("-"):
            resto.append(parola)
            i += 1
        else:
            break
    if not con_espressione and i < len(parole) and _testo_togliibile(parole[i]):
        i += 1
    while i < len(parole) and parole[i] not in SEPARATORI:
        resto.append(parole[i])
        i += 1
    return i


def _dopo_messaggio(parole, i, resto):
    """In `git …` e `gh …` salta il testo dopo -m, --message, --body, --title; il resto rimane."""
    while i < len(parole) and parole[i] not in SEPARATORI:
        parola = parole[i]
        if parola in TESTO_MESSAGGIO and i + 1 < len(parole) and _testo_togliibile(parole[i + 1]):
            i += 2
        elif TESTO_MESSAGGIO_ATTACCATO.match(parola) and _testo_togliibile(parola):
            i += 1
        else:
            resto.append(parola)
            i += 1
    return i


# K97: gli strumenti Grep e Glob. Grep legge i file, anche quelli nascosti sotto la cartella da cui parte: non parte né
# dentro la cartella della chiave né da una che la contiene. Glob dà solo i nomi: si ferma quando cerca lì dentro.
CASA_DELLA_CHIAVE = "~/.config/ai-house"
SPAZI = " \t\n\v\f\r\x85\xa0\u1680\u2028\u2029\u202f\u205f\u3000\ufeff" + "".join(map(chr, range(0x2000, 0x200b)))
MOTIVO_RICERCA = ("Questa ricerca passa dalla cartella della chiave del Revisore, che non si legge. "
                  "Cerca in una cartella più piccola, per esempio quella del progetto. "
                  "Cercare la parola 'revisore.key' nel codice si può.")


def _stesso_posto(uno, altro):
    """La stessa cartella, anche con un altro nome: sul disco del Mac maiuscole e minuscole sono uguali."""
    try:
        return os.path.samefile(uno, altro)
    except OSError:
        return False  # una delle due non c'è


def _dentro(cartella, sopra):
    """Vero se `cartella` è `sopra` o ci sta dentro."""
    while not _stesso_posto(cartella, sopra):
        cartella, prima = os.path.dirname(cartella), cartella
        if cartella == prima:
            return False
    return True


def _ricerca_vietata(strumento, dati, cartella):
    """Il blocco per una ricerca che arriva alla chiave, oppure None. Il testo cercato da Grep è solo testo."""
    percorso, filtro = (dati.get(nome) or "" for nome in ("path", "glob" if strumento == "Grep" else "pattern"))
    if not isinstance(percorso, str) or not isinstance(filtro, str):
        raise TypeError("la ricerca non è un testo")  # nel dubbio il guardiano ferma
    percorso, filtro = percorso.strip(SPAZI), filtro.strip(SPAZI)  # lo strumento li toglie prima di aprire
    partenza = os.path.join(cartella, os.path.expanduser(percorso))
    if strumento == "Glob":  # il modello può portare altrove: conta la parte prima del primo jolly
        partenza = os.path.join(partenza, os.path.expanduser(re.split(r"[*?\[{]", filtro)[0]))
    partenza, chiave = os.path.realpath(partenza), os.path.realpath(os.path.expanduser(CASA_DELLA_CHIAVE))
    if (any(p in testo.casefold() for p in SEGRETI for testo in (percorso, filtro)) or _dentro(partenza, chiave)
            or (strumento == "Grep" and _dentro(chiave, partenza))):
        return ("blocca", MOTIVO_RICERCA)
    return None


# ---------------------------------------------------------------------------------------------------------------
# K95b: la seconda lettura. `_solo_come_testo` resta com'era e questa si aggiunge: il comando passa solo se tutte e due
# dicono che le parole protette sono testo. Dove cominciano e finiscono i testi incorporati lo dice il lettore di
# main_protetto (ordini G80a e G80b), lo stesso per i due guardiani. In ogni dubbio la risposta è no.
# ---------------------------------------------------------------------------------------------------------------
TETTO = 100_000  # caratteri: un comando più lungo che nomina le parole protette non si legge, si ferma
SEGNO_DI_BLOCCO = re.compile(r"\.blocco(\d+)\.")
# un segno che apre un file o un testo (`2>`, `<<`), un segno che separa o una parola con gli apici ancora dentro; quello che non è né l'uno né l'altro è un dubbio
GETTONE = re.compile(r"(?P<porta>&>>?|(?:\d+|\{\w+\})?(?:[<>]&|>\||<<<|<<|<>|>>|[<>]))|(?P<segno>\|&|\|\||&&|[;&|()\n])|"
                     r"(?P<parola>(?:\\.|'[^']*'|\"(?:[^\"\\]|\\.)*\"|[^ \t\n;&|()<>'\"\\])+)", re.S)
GIT_CON_BLOCCO = {("git", "commit"), ("git", "tag"), ("gh", "pr"), ("gh", "issue"), ("gh", "release")}
# `$(cat <<EOF … EOF)` e basta: il testo diventa il valore di un'opzione. `cat` con altro intorno non è solo testo
SOLO_CAT = re.compile(r"\s*cat(?:[ \t]+-)?[ \t]*<<\.blocco(\d+)\.\s*")
FRA_VIRGOLETTE = re.compile(r"(?P<opzione>--(?:message|body|title|subject|notes)=|-m)?\"(?:[^\"\\]|\\.)*\"", re.S)
SPARISCE = re.compile(r"\$[^\"'\\]*")  # un valore senza virgolette: se è vuoto, la shell toglie la parola
SEGNI_SENZA_COMMENTI = re.compile(r"\\.|'[^']*(?:'|$)|\"(?:[^\"\\]|\\.)*(?:\"|$)|`(?:[^`\\]|\\.)*(?:`|$)|[()]", re.S)
SEGNI_DEL_BASH_VECCHIO = re.compile(r"(?<!\S)#[^\n]*|" + SEGNI_SENZA_COMMENTI.pattern, re.S)
_NOMI = r"(?:git|gh|cat|rg|[ef]?grep)"
RIDEFINITO = re.compile(rf"(?<![\w./-]){_NOMI}[ \t]*\([ \t]*\)|\bfunction[ \t]+{_NOMI}\b|\balias\b[^\n;|&]{{0,200}}\b{_NOMI}=")
# K95c: i comandi che ridefiniscono un nome scritto a pezzi (anche gli elenchi di zsh), e le variabili che cambiano le
# opzioni di grep, l'ordine in cui le legge o l'editor di git e gh
RIDEFINISCE = re.compile(r"(?:^|[;&|\n(){}]|\b(?:do|then|else|builtin|command)\b)[ \t]*(?:eval\b|hash[ \t]+-p|"
                         r"(?:functions|(?:g|s)?aliases|commands)\[)")
CAMBIA_LE_OPZIONI = re.compile(r"(?<![\w$])(?:GREP_OPTIONS|RIPGREP_CONFIG_PATH|POSIXLY_CORRECT|"
                               r"(?:GIT_|GH_|GIT_SEQUENCE_)?EDITOR|VISUAL|GIT_CONFIG\w*)=")


def _nomina(testo):
    """Il testo nomina una parola protetta, anche spezzata da apici o barre."""
    pulito = re.sub(r"\\\n|[\"'\\]", "", testo)
    return any(p in testo or p in pulito for p in PROTETTI)


def _solo_testo_per_la_shell(comando):
    """K95b: vero se, letto come lo legge la shell, il comando usa le parole protette solo come testo."""
    if len(comando) > TETTO:
        return False
    from tools.hooks import main_protetto  # solo qui: serve ai pochi comandi che nominano le parole protette
    lettore = main_protetto._blocchi_della_shell(comando)
    if lettore.dubbio is not None or len(lettore.pila) > 1 or _fine_spezzata(comando, lettore):
        return False
    aperture = [taglio for taglio in lettore.tagli if taglio[2]]  # una per ogni testo, nello stesso ordine
    segnati = [(inizio, fine, f"<<.blocco{n}.") for n, (inizio, fine, _) in enumerate(aperture)]
    pezzi, da = [], 0
    for inizio, fine, al_posto in sorted([*segnati, *(t for t in lettore.tagli if not t[2]), *lettore.commenti]):
        pezzi += [comando[da:inizio], al_posto]
        da = fine
    testo = re.sub(r"(\\\\)|\\\n", lambda trovato: trovato.group(1) or "", "".join([*pezzi, comando[da:]]))
    if any(r.search(t) for r in (RIDEFINITO, RIDEFINISCE, CAMBIA_LE_OPZIONI) for t in (testo, re.sub(r"[\"'\\]", "", testo))):
        return False  # `git() { sh; }`: il testo non lo legge più git
    if "$'" in testo and "\\'" in testo:
        return False  # `$'\''`: l'apice si chiude o no secondo la shell
    pericolosi = {n for n, (_, _, corpo) in enumerate(lettore.blocchi) if _nomina(corpo)}
    if any(_la_shell_ci_guarda(*lettore.blocchi[n][1:]) for n in pericolosi):
        return False
    return not _annidati_incerti(testo, lettore.blocchi, main_protetto) and _solo_testo(testo, pericolosi, main_protetto)


def _fine_spezzata(comando, lettore):
    """Una riga di fine scritta su due righe (`EO\\` e a capo `F`): per bash e zsh il testo finisce lì, per dash e ksh no."""
    testi = "".join(comando[inizio:fine] for inizio, fine, al_posto in lettore.tagli if not al_posto)
    com_e, unite = ([riga.strip("\t") for riga in t.split("\n")] for t in (testi, testi.replace("\\\n", "")))
    return any(com_e.count(parola) != unite.count(parola) for _, parola, _ in lettore.blocchi)


def _la_shell_ci_guarda(parola, corpo):
    """Con la parola di fine senza apici la shell esegue `$(…)` e gli apici rovesci: basta un `$` per non fidarsi."""
    return not re.search(r"[\"'\\]", parola) and ("$" in corpo or "`" in corpo)


def _annidati_incerti(testo, blocchi, lettura):
    """Vero se un testo incorporato dentro `$(…)` può finire prima per una delle shell: allora qualcosa parte."""
    fuori, dentro = lettura._annidati(testo, lettura._chiusura_della_shell)
    fra_virgolette = [g for grezze, _, _ in _comandi_della_shell(fuori) or [] for g in grezze if FRA_VIRGOLETTE.fullmatch(g)]
    for n, interno in enumerate(dentro):
        valore = SOLO_CAT.fullmatch(interno) and any(lettura._SEGNAPOSTO.format(n) in g for g in fra_virgolette)
        if any(_finisce_prima(*blocchi[int(b)][1:], valore) for b in SEGNO_DI_BLOCCO.findall(interno)):
            return True
    return False


def _finisce_prima(parola, corpo, valore):
    """Dentro `$(…)` non tutte le shell finiscono un testo incorporato nello stesso punto. Al bash nuovo basta una riga che
    comincia con la parola di fine. Il bash 3.2 (quello del Mac) lì dentro i testi non li riconosce: incolla le righe che
    finiscono con una barra, e la prima parentesi spaiata chiude il `$(`. Con `valore` (`"$(cat <<…)"`) quello che segue è
    fra virgolette: partono solo i `$`, gli apici rovesci e quello che viene dopo altre virgolette."""
    fine = re.sub(r"[\"'\\]", "", parola)
    righe = (corpo + "\n" + corpo.replace("\\\n", "")).split("\n")
    if any(riga.lstrip().startswith(fine) for riga in righe):
        return True
    resti = [corpo[da:] for da in map(_parentesi_spaiata, (SEGNI_DEL_BASH_VECCHIO, SEGNI_SENZA_COMMENTI), (corpo, corpo)) if da]
    return any(not valore or re.search(r"[$\"]", resto) or resto.count("`") % 2 or ("`" in resto and _nomina(resto))
               for resto in resti)


def _parentesi_spaiata(segni, corpo):
    """Dove finisce la prima parentesi chiusa che nessuno ha aperto; 0 se non c'è."""
    aperte = 0
    for segno in segni.finditer(corpo):
        aperte += {"(": 1, ")": -1}.get(segno.group(), 0)
        if aperte < 0:
            return segno.end()
    return 0


def _solo_testo(testo, pericolosi, lettura):
    """Il giudizio di un testo senza blocchi né commenti, e dei comandi che ha dentro (`$(…)`, `<(…)`, apici rovesci).

    `pericolosi` sono i numeri dei blocchi che nominano le parole protette."""
    if not _nomina(testo) and not _blocchi_in(testo, pericolosi):
        return True
    fuori, dentro = lettura._annidati(testo, lettura._chiusura_della_shell)
    messaggi = set()
    for n, interno in enumerate(dentro):
        if SOLO_CAT.fullmatch(interno):
            messaggi |= {lettura._SEGNAPOSTO.format(n)} if _blocchi_in(interno, pericolosi) else set()
        elif not _solo_testo(interno, pericolosi, lettura):
            return False
    comandi = _comandi_della_shell(fuori)
    return comandi is not None and all(_comando_di_solo_testo(c, pericolosi, messaggi, lettura) for c in comandi)


def _blocchi_in(testo, pericolosi):
    return any(int(n) in pericolosi for n in SEGNO_DI_BLOCCO.findall(testo))


def _comandi_della_shell(testo):
    """Il testo diviso in comandi: terne (parole, terne di ogni `>` `<` `<<`: segno, file e quante
    parole ha davanti, separatore che viene dopo). None se un pezzo non si capisce."""
    comandi, parole, porte, i = [], [], [], 0
    while i < len(testo):
        if testo[i] in " \t":
            i += 1
            continue
        trovato = GETTONE.match(testo, i)
        if not trovato:
            return None  # un apice che non si chiude
        i = trovato.end()
        if trovato["segno"]:
            comandi.append((parole, porte, trovato["segno"]))
            parole, porte = [], []
        elif trovato["porta"]:
            porte.append((trovato["porta"], "", len(parole)))
        elif porte and not porte[-1][1]:
            porte[-1] = (porte[-1][0], trovato["parola"], len(parole))
        else:
            parole.append(trovato["parola"])
    return [*comandi, (parole, porte, "")]


def _comando_di_solo_testo(comando, pericolosi, messaggi, lettura):
    """Un comando solo: i testi incorporati vanno a git o a gh come messaggio, e fuori da lì niente parole protette."""
    grezze, porte, dopo = comando
    parole = [lettura._parola_senza_apici(grezza) for grezza in grezze]
    con_messaggio = tuple(parole[:2]) in GIT_CON_BLOCCO and dopo not in ("|", "|&")
    testi = _testi_del_comando(parole, grezze)
    if not all(_porta_sicura(n, porte, len(grezze), con_messaggio, pericolosi, messaggi) for n in range(len(porte))):
        return False
    valori = [i for i, grezza in enumerate(grezze) if any(m in grezza for m in messaggi)]
    if not all(con_messaggio and i in testi and FRA_VIRGOLETTE.fullmatch(grezze[i]) for i in valori):
        return False
    sparite = [i for i in range(1, len(grezze) - 1) if SPARISCE.fullmatch(grezze[i]) and parole[i - 1][:1] == "-"]
    if any(map(_nomina, parole)) and any(parole[i + 1][:1] == "-" for i in sparite):
        return False  # `--body $X --title testo`: con X vuota il valore di --body è `--title`, e il testo resta da solo
    return not any(_nomina(p) for i, p in enumerate(parole) if i not in testi or not _testo_togliibile(p))


def _porta_sicura(n, porte, quante, con_messaggio, pericolosi, messaggi):
    """La `n`-esima porta (`>`, `<`, `<<`) non tocca le parole protette e non dà un testo che le nomina a chi lo esegue."""
    segno, file, davanti = porte[n]
    if segno[0] == "{" or (segno[0] == "&" and (davanti, n + 1) != (quante, len(porte))):
        return False  # per dash `a &> b c` sono due comandi, e `{x}>` è una parola
    if segno.endswith("<<") and not SEGNO_DI_BLOCCO.fullmatch(file):
        return False  # un `<<` che il lettore non ha visto
    return not (_nomina(file) or any(m in file for m in messaggi) or (_blocchi_in(file, pericolosi) and not con_messaggio))


# ---------------------------------------------------------------------------------------------------------------
# K95c: quali parole di grep, git e gh sono testo, leggendo le opzioni in fila come le legge il programma: un'opzione che
# aspetta un valore prende la parola dopo, anche se quella sembra un'altra opzione.
# ---------------------------------------------------------------------------------------------------------------


class _Opzioni(NamedTuple):
    """Le opzioni di un programma: quelle che ricevono un testo, quelle con un altro valore, quelle da sole. Quelle che non
    ci sono, o che cambiano secondo il sottocomando, sono un dubbio: non si sa se prendono la parola dopo."""
    testo: frozenset
    valore: frozenset
    sole: frozenset


def _opzioni(testo, valore, sole):
    """Ogni elenco è un testo: prima le lettere delle opzioni corte, poi i nomi di quelle lunghe."""
    return _Opzioni(*(frozenset([*corte, *lunghe]) for corte, *lunghe in (e.split(" ") for e in (testo, valore, sole))))


_SOLE_DI_GREP = ("recursive line-number ignore-case files-with-matches files-without-match count invert-match word-regexp "
                 "line-regexp only-matching quiet silent no-messages with-filename no-filename text extended-regexp "
                 "fixed-strings perl-regexp basic-regexp null hidden no-ignore untracked no-index cached")
_VALORI_DI_GREP = "file after-context before-context max-count include exclude exclude-dir exclude-from max-depth"
OPZIONI = {
    "grep": _opzioni("e regexp", f"fABCmdD {_VALORI_DI_GREP}", f"EFGPTivwxcLlqsobHhnaIrRUzZ0123456789 {_SOLE_DI_GREP}"),
    "rg": _opzioni("e regexp", f"fABCEMTdgjmrt {_VALORI_DI_GREP} glob iglob type type-not",
                   f"inNvwxclLoqsSuUzaFPHI0. {_SOLE_DI_GREP}"),
    "git grep": _opzioni("e regexp", f"fABCm {_VALORI_DI_GREP}", f"aIivwhHEGPFnlLzocpWqr0123456789 {_SOLE_DI_GREP}"),
    "git": _opzioni("m message", "FCct file author date reuse-message fixup trailer cleanup template",
                    "aqvnsif all amend no-edit no-verify signoff allow-empty allow-empty-message quiet verbose annotate "
                    "force sign no-ff ff-only no-gpg-sign"),
    "gh": _opzioni("btn body title subject notes",
                   "RFBHlTq repo body-file notes-file base head label reviewer assignee milestone project template target "
                   "notes-start-tag discussion-category add-label remove-label add-reviewer remove-reviewer add-assignee "
                   "match-head-commit json jq",
                   " draft fill web prerelease latest verify-tag generate-notes squash merge rebase delete-branch auto admin"),
}
APRE_L_EDITOR = re.compile(r"--edit(?:or)?|-[a-df-zA-Z]*e[a-zA-Z]*")
SI_ALLARGA = re.compile(r"(?:^\"?[$`])|[*?\[{]")  # la shell può metterci al posto altre parole, anche un'opzione


class _Lettura:
    """Le opzioni di un comando lette in fila. `testi` e `nude` (le parole senza opzione) sono numeri di parole."""

    def __init__(self, parole, grezze, da, opzioni):
        self.parole, self.grezze, self.opzioni = parole, grezze, opzioni
        self.testi, self.nude, self.dubbio, self.espressione = set(), [], False, False
        while da < len(parole):
            parola = parole[da]
            if parola == "--":
                self.nude += range(da + 1, len(parole))
                break
            if parola[:1] == "-" and parola != "-":
                da += self._opzione(da, parola)
                continue
            self.nude.append(da)
            self.dubbio = self.dubbio or bool(SI_ALLARGA.search(re.sub(r"'[^']*'|(?<!^)\"[^\"]*\"", "", grezze[da])))
            da += 1

    def _opzione(self, i, parola):
        """Segna l'opzione e dice quante parole prende: una, o due se il suo valore è la parola dopo."""
        if parola[:2] == "--":
            nome, attaccato, _ = parola[2:].partition("=")
            nome = "regexp" if nome[:3] == "reg" else nome  # grep accetta i nomi accorciati
        else:
            nome = next((lettera for lettera in parola[1:] if lettera not in self.opzioni.sole), parola[-1])
            attaccato = parola.index(nome, 1) + 1 < len(parola)
        self.espressione = self.espressione or nome in ("e", "f", "regexp", "file")
        if nome in self.opzioni.testo:
            self.testi.add(i if attaccato else i + 1)
        elif nome not in self.opzioni.valore and nome not in self.opzioni.sole:
            self.dubbio = True
        return 1 if attaccato or nome not in self.opzioni.testo | self.opzioni.valore else 2


def _testi_del_comando(parole, grezze):
    """I numeri delle parole che grep, git o gh ricevono come testo: quello da cercare o quello di un messaggio."""
    nome = " ".join(parole[:2]) if parole[:2] == ["git", "grep"] else (parole or [""])[0]
    if nome in GREP or nome == "git grep":
        lettura = _Lettura(parole, grezze, len(nome.split()), OPZIONI.get(nome, OPZIONI["grep"]))
        testi = lettura.testi | set([] if lettura.espressione else lettura.nude[:1])
    elif nome == "gh" or (nome == "git" and parole[1:2] and parole[1] in GIT_CON_MESSAGGIO):
        if any(APRE_L_EDITOR.fullmatch(p) for p in parole):
            return set()  # il testo finisce in un editor, che può essere una shell
        lettura = _Lettura(parole, grezze, 1, OPZIONI[nome])
        testi = lettura.testi
    else:
        return set()
    return {i for i in testi if i < len(parole) and not (lettura.dubbio and _sembra_un_file(parole[i], nome))}


def _sembra_un_file(parola, programma):
    """Nel dubbio sulle opzioni, un testo che può essere il nome vero di un file non vale come testo. Un messaggio
    incorporato (`$…`) si guarda a parte. grep può leggere i fogli, quindi per lui conta solo la strada per la chiave."""
    if re.search(r"\s", parola) and "/../" not in parola:
        return False
    if programma in ("git", "gh"):
        return "/" in parola or parola[:1] == "$"
    return bool(re.match(r"[~/$]|\.{1,2}/", parola)) or ("/" in parola and "revisore.key" in parola)


# ---------------------------------------------------------------------------------------------------------------
# K95c: le parole protette scritte a pezzi (apici, caratteri jolly, graffe, variabili, `cd`, `//`, maiuscole). Ogni parola del
# comando diventa una fila di atomi, e si guarda se può essere il percorso della chiave o dei fogli. Dove può, nel comando
# si aggiunge lì il nome intero e giudicano le due letture di prima: così un messaggio che ne parla resta un messaggio.
# Un pezzo che non si sa leggere può essere qualunque cosa: conta solo se il resto della parola somiglia abbastanza.
# ---------------------------------------------------------------------------------------------------------------
CHIAVE, FOGLI = "revisore.key", "runs/revisioni"
CASA, PUNTO = "~", [("=", ".")]
GRAFFE_VUOTE = ("{", ((),))  # il `{}` di find
CARTELLA, FORSE_FOGLI = ".config", "runs/*"  # la cartella sopra quella della chiave; un jolly largo
CARTELLA_CHIAVE = ".config/ai-house"
# gli atomi: un segno scritto è la coppia ("=", segno); poi i jolly `*`, `?` e `**`, e un pezzo che non si sa
STELLA, UNO, SCENDE, TUTTO = "*", "?", "**", "?*"
_DENTRO = r"(?:[^{}\n()`]|\{(?:[^{}\n()`]|\{[^{}\n()`]*\})*\})*"  # fra le graffe di `${…}`, anche con altre graffe dentro
PAROLA = re.compile(r"(?:\\.|\$\{" + _DENTRO + r"\}|[^\s;|&<>()`\\])+", re.S)
ATOMO = re.compile(r"\\\n|(?P<codice>\\(?:x[0-9a-fA-F]{1,2}|u[0-9a-fA-F]{1,4}|U[0-9a-fA-F]{1,8}|[0-7]{1,3}))|"
                   r"\$\{(?P<cambia>[#!]?)(?P<graffa>\w+|[@*])(?P<resto>" + _DENTRO + r")\}|"
                   r"\$(?P<nome>[A-Za-z_]\w*|[0-9@*])|(?P<stelle>\\?\*+)|(?P<uno>\\?\?|\[(?:\[:\w+:\]|[^\]/\s])+\])|"
                   r"(?P<ignoto>\$\{" + _DENTRO + r"\}|\$[#?!$-]|%[sbq])|(?P<aperta>\$\{[^/\s]*)|"
                   r"(?P<via>\$?[\"']|\$|(?<=[*?\])])~[^/\s]+)|"
                   r"(?P<qui>^~[+-](?=/))|(?P<nega>(?<![^/])\^[^/\s]+)|\\?(?P<segno>.)", re.S)  # `^x` e `*~x`: jolly di zsh
# `~+` e `~-` sono la cartella di adesso e quella di prima; `${X:-$(…)}` ha la graffa che si chiude più avanti
ALTRI_ATOMI = {"codice": [UNO], "uno": [UNO], "nega": [STELLA], "ignoto": [TUTTO], "qui": PUNTO, "aperta": [("=", "{"), TUTTO]}
VALORE = re.compile(r"[\"']?([A-Za-z_]\w*)(?:\[[^\]]*\])?\+?=(.*)", re.S)
NOME = re.compile(r"\b[A-Za-z_]\w*")
PRIMA_DEL_CICLO = re.compile(r"\b(?:for|select) \Z")
# con queste opzioni un `*` prende anche i nomi che cominciano con un punto
ANCHE_NASCOSTI = re.compile(r"(?i:\bsetopt\b|\bshopt\b|globdots|GLOBIGNORE|\b(?:set|zsh) +[-+]\w*4)|"
                            r"(?<=[^\s$])\([\w.,^]{0,9}D[\w.,^]{0,9}\)")
RISERVA = re.compile(r":?[-=+](.*)", re.S)
# quello che la shell o un programma stacca da un percorso: `--file=…`, `dir:…`, `@…`, `-C…`
DAVANTI = re.compile(r"[\"']?--?[\w-]+=|[^={}/]*=|[^{}/:]*:|[^{}/,]*,|[\"']*@|^[\"']?-[A-Za-z]")
NOMI = f"{CASA}/{CARTELLA_CHIAVE}/{CHIAVE}/{FOGLI}"
NON_LEGGE_DENTRO = {"ls", "cd", "pushd", "mkdir", "stat", "test", "[", "[[", "du", "echo", "for", "="}
SOLO_LETTURA = {"ls", "cat", "head", "tail", "wc", "stat", "file", "du", "diff", "cmp", "jq", "less", "cut", "test", "[",
                "[[", "echo", "for", "=", "git log", "git show", "git diff", "git status", "git ls-files", "git blame",
                "git grep", *GREP}
CERCA_DA_SOLO = {"rg", "grep", "find", "tar"}  # leggono la cartella dove sono anche senza nominarla
PRENDE_CARTELLE = {*CERCA_DA_SOLO, *GREP, "cp", "mv", "ln", "rsync", "zip", "scp", "ditto"}
PAROLE_DAVANTI = {"do", "then", "else", "elif", "if", "while", "until", "!", "{", "time", "command", "builtin", "export", "local"}
PASSA_AD_ALTRI = re.compile(r"\b(?:xargs|parallel|read|mapfile|readarray)\b")
# quello che find trova finisce a un altro comando; e un testo fra apici che una shell esegue
TROVA_E_PASSA = re.compile(PASSA_AD_ALTRI.pattern + r"|-exec|-ok|[$<]\(|`")
MESSAGGI = {"gh", *(f"git {nome}" for nome in GIT_CON_MESSAGGIO)}
LANCIA = re.compile(r"(?<![\w.-])(?:(?:ba|z|k|da)?sh(?![\w.-])|eval\b)")
# i nomi che find, grep e rg cercano da soli: con `strada` contano anche le cartelle
DA_CERCARE = re.compile(r"(?:(?P<nome>-i?name)|--include|(?P<strada>-i?(?:path|wholename|(?P<regola>regex))|-g|--i?glob))[ \t=]+\Z")
PASSI = 1_000_000  # circa due secondi di conti: il guardiano ne ha otto
SEGNI = re.compile(r"\\.|'[^']*'|\"(?:[^\"\\]|\\.)*\"|(?P<taglio>[;|&\n(`])", re.S)


class _TroppoLungo(Exception):
    """Le strade da provare sono troppe: il guardiano non sa dire se il comando è pulito, quindi lo ferma."""


class _Contesto:
    """Quello che il comando dice intorno a una parola: le cartelle dove può essere la shell (`basi`), che cosa può valere
    una variabile (`valori`) e quanti passi si possono ancora fare. `nude` sono i nomi scritti nel comando senza `$` e fuori
    da `X=…` e `for X in`: una variabile con quel nome può riempirla anche un `read X` o una funzione."""

    def __init__(self, cartella, comando=""):
        self.basi, self.valori, self.passi = [_normale(_atomi_fissi(cartella))], {}, PASSI
        self.nude = set(_nomi_nudi(comando))
        self.nascosti = bool(ANCHE_NASCOSTI.search(re.sub(r"[\"'\\_]", "", comando)))

    def paga(self, quanti):
        self.passi -= quanti
        if self.passi < 0:
            raise _TroppoLungo

    def valgono(self, nome, nuovi):
        """La variabile può valere anche uno dei `nuovi`; quelli senza nessun pezzo di un nome protetto non contano."""
        utili = self.valori.setdefault(nome, {})
        utili.update((tuple(v), None) for v in nuovi if any(a[0] != "=" for a in v) or _forza(v, self))

    def scelte(self, atomo, aperte=()):
        """Che cosa può mettere la shell al posto di una graffa o di una variabile. Una variabile che il comando non riempie
        è vuota: ogni comando parte da una shell nuova. `aperte` sono le graffe e le variabili che la contengono: se c'è già
        (`X=$X/a`) il suo valore non si sa."""
        if atomo[1] in aperte:
            return [(TUTTO,)]
        if atomo[0] == "{":
            return atomo[1]
        _, nome, riserva, cambiata = atomo
        ignota = cambiata or nome in self.nude or not (nome[0].isalpha() or nome[0] == "_")
        return [*self.valori.get(nome, ()), riserva, *[(TUTTO,)] * ignota]


def _atomi_fissi(testo):
    """Un testo che nessuna shell allarga (il percorso di Read o Write, la cartella di partenza)."""
    return [("=", c) for c in testo.casefold()]  # sul disco del Mac maiuscole e minuscole sono lo stesso file


def _atomi(grezza):
    """Una parola com'è scritta, in atomi: segni fissi, jolly, variabili (`("$", nome, riserva, cambiata)`) e graffe."""
    return _con_le_graffe(_atomi_in_fila(grezza))


def _atomi_in_fila(grezza):
    return [a for trovato in ATOMO.finditer(grezza) for a in _atomi_di(trovato, grezza)]


def _atomi_di(t, grezza):
    """Gli atomi di un pezzo di parola trovato da ATOMO; nessuno per gli apici, che la shell toglie."""
    if t["segno"]:
        return [("=", c) for c in t["segno"].casefold()]
    if t["stelle"]:
        intero = grezza[t.start() - 1:t.start()] in ("", "/") and grezza[t.end():t.end() + 1] in ("", "/")
        return [SCENDE if intero and t["stelle"].count("*") > 1 else STELLA]  # `**/x` scende in ogni cartella, `**x` no
    nome = t["nome"] or t["graffa"]
    if not nome:
        return ALTRI_ATOMI.get(t.lastgroup, [])
    riserva = RISERVA.match(t["resto"] or "")
    cambiata = bool(t["cambia"] or (t["resto"] and not riserva) or re.search(r"\s", t["resto"] or ""))
    return [("$", nome, tuple(_atomi(riserva.group(1))) if riserva else (), cambiata)]


def _con_le_graffe(atomi):
    """`{a,b}` diventa `("{", scelte)`; una sequenza (`{a..z}`) può essere qualunque cosa; le altre graffe restano segni."""
    pila = [[[]]]
    for atomo in atomi:
        if atomo == ("=", "{"):
            pila.append([[]])
        elif atomo == ("=", ",") and len(pila) > 1:
            pila[-1].append([])
        elif atomo == ("=", "}") and len(pila) > 1:
            scelte = pila.pop()
            sequenza = any(a == b == ("=", ".") for a, b in zip(scelte[0], scelte[0][1:]))
            variabile = scelte[0][:1] == [TUTTO]  # la graffa di una `${…$(…)…}`
            pila[-1][-1].append(TUTTO if sequenza else ("{", (*map(tuple, scelte), *[(TUTTO,)] * variabile)))
        else:
            pila[-1][-1].append(atomo)
    return [a for livello in pila for scelta in livello for a in scelta]


def _normale(atomi):
    """Il percorso senza `//`, `.` e `..`, con la cartella di casa scritta `~`."""
    pezzi = [[]]
    for atomo in atomi:
        if atomo == ("=", "/"):
            pezzi.append([])
        else:
            pezzi[-1].append(atomo)
    puliti = []
    for pezzo in pezzi:
        if pezzo == PUNTO * 2 and puliti and puliti[-1] != PUNTO * 2:
            ultimo = tuple(puliti.pop())
            if any(a[0] in "${?*" for a in ultimo):  # può essere più di una cartella: `..` ne toglie una sola
                puliti.append([("{", (tuple(PUNTO), ultimo))])
        elif pezzo and pezzo not in (PUNTO, [("$", "PWD", (), False)]):
            puliti.append(pezzo)
    di_casa = _pezzi_della_casa(puliti)
    if di_casa:
        puliti[:di_casa] = [[("=", CASA)]]
    return [a for pezzo in puliti for a in (("=", "/"), *pezzo)][1:]


def _pezzi_della_casa(pezzi):
    """Quanti pezzi di un percorso sono la cartella di casa: `/root`, `/Users/nome`, `/home/nome`; 0 se non c'è."""
    primo = "".join(a[1] if a[0] == "=" else "\0" for a in pezzi[0]) if pezzi else ""
    if primo == "root":
        return 1
    return 2 if primo in ("users", "home") else 0


class _Confronto:
    """Confronta una fila di atomi con `meta`, un nome protetto. Uno stato è la coppia (punto di `meta` raggiunto, certo) con
    il numero dei segni di `meta` scritti davvero nel comando; `certo` vuol dire solo segni, e jolly che la shell allarga
    proprio lì. Con `ovunque` si può cominciare dopo ogni barra, con `in_fondo` dopo `meta` non deve venire altro."""

    def __init__(self, meta, contesto, ovunque=False, in_fondo=False):
        self.meta, self.contesto, self.ovunque, self.in_fondo = meta, contesto, ovunque, in_fondo

    def arrivi(self, atomi):
        """Gli arrivi in fondo a `meta`: coppie (certo, segni scritti)."""
        stati = {(0, True): 0}
        for atomo in atomi:
            stati = self.passo(stati, atomo, ())
            if not stati and not self.ovunque:
                break
        return [(certo, scritti) for (punto, certo), scritti in stati.items() if punto >= len(self.meta)]

    def passo(self, stati, atomo, aperte):
        self.contesto.paga(1 + len(stati))
        if atomo[0] in "${":
            return self.scelte(stati, self.contesto.scelte(atomo, aperte), (*aperte, atomo[1]))
        nuovi = {}
        for (punto, certo), scritti in stati.items():
            if punto > len(self.meta):  # già arrivato, e quello che segue sta dentro `meta`
                nuovi[punto, certo] = max(scritti, nuovi.get((punto, certo), 0))
                continue
            for arrivo, sicuro, segni in self.salti(punto, atomo):
                nuovi[arrivo, certo and sicuro] = max(scritti + segni, nuovi.get((arrivo, certo and sicuro), 0))
        if self.ovunque and atomo == ("=", "/"):
            nuovi.setdefault((0, True), 0)
        return nuovi

    def salti(self, punto, atomo):
        """Dove si può arrivare da `punto` con un atomo: (nuovo punto, se è sicuro, segni scritti)."""
        meta = self.meta
        if atomo[0] == "=":
            return self.salti_di_un_segno(punto, atomo[1])
        nascosto = meta[punto:punto + 1] == "." and not self.contesto.nascosti  # `*` e `?` non prendono `.config`
        if atomo == UNO:
            return [(punto + 1, not nascosto, 0)] if meta[punto:punto + 1] not in ("", "/") else []
        limite = (meta + "/").index("/", punto) if atomo == STELLA else len(meta)
        return [(arrivo, atomo != TUTTO and not nascosto, 0) for arrivo in range(punto, limite + 1)]

    def salti_di_un_segno(self, punto, segno):
        meta = self.meta
        if punto == len(meta) and segno in (":," if self.in_fondo else "/:,"):
            return [(punto + 1, True, 0)]  # il nome è finito: `cartella:/altra`, `da=cartella,a=altra`
        avanti = [(punto + 1, True, int(segno not in "/~"))] if meta[punto:punto + 1] == segno else []
        fermo = segno in "./" and self.comincia_un_nome(punto)  # `//` e `/./` sono una barra sola
        return [*avanti, (punto, True, 0)] if fermo else avanti

    def comincia_un_nome(self, punto):
        return self.meta[punto - 1:punto] in ("", "/")

    def scelte(self, stati, scelte, aperte):
        """Una variabile o una graffa: ogni scelta parte dagli stessi stati, e gli arrivi si mettono insieme."""
        nuovi = {}
        for scelta in scelte:
            passo = stati
            for atomo in scelta:
                passo = self.passo(passo, atomo, aperte)
            for stato, scritti in passo.items():
                nuovi[stato] = max(scritti, nuovi.get(stato, 0))
        return nuovi


def _forza(atomi, contesto, aperte=()):
    """Quanti segni della parola possono al massimo far parte di un nome protetto: i pezzi fissi che ci stanno dentro."""
    contesto.paga(1 + len(atomi) // 8)
    fissi = "".join(a[1] if a[0] == "=" else "\0" for a in atomi)
    quanti = sum(len(pezzo) for pezzo in re.split("[/:,\0]", fissi) if pezzo in NOMI)
    for atomo in atomi:
        if atomo[0] in "${":
            quanti += max(_forza(scelta, contesto, (*aperte, atomo[1])) for scelta in contesto.scelte(atomo, aperte))
    return quanti


def _tocca(atomi, contesto):
    """CHIAVE, FOGLI, CARTELLA (la cartella che contiene quella della chiave) o "" secondo dove può portare la parola."""
    forza, esiti = _forza(atomi, contesto), set()
    if not forza and not _assoluta(atomi) and all(a[0] == "=" for a in atomi) and any(a[1] not in "./" for a in atomi):
        return ""
    # una variabile all'inizio può essere un percorso intero
    for base in [[]] if _assoluta(atomi) else [*contesto.basi, *[[]] * (atomi[:1] != [] and atomi[0][0] in "${")]:
        intera = _normale([*base, *[("=", "/")] * bool(base), *atomi])
        # quasi tutte le parole si fermano qui: non hanno nemmeno un pezzo di un nome protetto
        if forza > 1 or intera[:1] == [("=", CASA)] or _forza(base, contesto) > 1:
            esiti.add(_tocca_da(intera, contesto))
    return next((esito for esito in (CHIAVE, CARTELLA, FOGLI, FORSE_FOGLI) if esito in esiti), "")


def _solo_in_su(percorso):
    """Un percorso fatto solo di `..`."""
    return bool(percorso) and all(atomo in PUNTO or atomo == ("=", "/") for atomo in percorso)


def _assoluta(atomi):
    """Il percorso comincia dalla radice o dalla casa: non conta la cartella dov'è la shell."""
    return atomi[:1] in ([("=", "/")], [("=", CASA)]) or atomi[:1] == [("$", "HOME", (), False)]


def _tocca_da(atomi, contesto):
    """Come `_tocca`, da una cartella sola. I numeri dicono quanti segni del nome bastano quando il resto non si sa."""
    def basta(quanti, meta, dove=atomi, **come):
        return any(scritti >= quanti for _, scritti in _Confronto(meta, contesto, **come).arrivi(dove))

    def certo(meta, quanti=0, **come):
        return any(sicuro and scritti >= quanti for sicuro, scritti in _Confronto(meta, contesto, **come).arrivi(atomi))

    nome = atomi[len(atomi) - (atomi[::-1] + [("=", "/")]).index(("=", "/")):]
    if (basta(4, CARTELLA_CHIAVE, ovunque=True) or certo(CARTELLA_CHIAVE, 1, ovunque=True) or certo(f"{CASA}/{CARTELLA_CHIAVE}")
            or (basta(8, CHIAVE, nome) and not basta(0, "revisore.py", nome))
            or (basta(3, CHIAVE, nome) and basta(2, CARTELLA_CHIAVE, ovunque=True))):
        return CHIAVE
    if basta(5, FOGLI, ovunque=True) or (basta(4, FOGLI, ovunque=True) and not basta(4, "runs/\0", ovunque=True)):
        return FOGLI
    if certo(FOGLI, 2, ovunque=True):  # `runs/$ID` invece è una corsa qualunque
        return FORSE_FOGLI  # `runs/*`: un jolly largo, che può prendere anche i fogli
    sopra = f"{CASA}/{CARTELLA}"
    intera = certo(sopra, in_fondo=True) or certo(CARTELLA, 2, ovunque=True, in_fondo=True)
    return CARTELLA if intera else ""


class _Ricompone:
    """Legge le parole di un comando e trova quelle che possono essere un nome protetto scritto a pezzi."""

    def __init__(self, comando, cartella):
        self.comando = comando
        self.contesto = _Contesto(cartella, comando)
        self.parole = list(PAROLA.finditer(comando))
        self.inizi = [t.start() for t in self.parole]
        self.chiude, self.apre = self.coppie()
        self.incollati = _testi_incollati(comando)
        self.esegue, self.passa = LANCIA.search(_senza_messaggi_incorporati(comando)), PASSA_AD_ALTRI.search(comando)
        self.separa = [t.end() for t in re.finditer(r"[;|&\n(`]", comando)]
        self.tagli = [t.start() for t in SEGNI.finditer(comando) if t["taglio"]]
        self.virgolette = [t.span() for t in SEGNI.finditer(comando)]  # fra i segni, contano quelli lunghi: i testi fra apici
        self.viste = {}
        self.valori()
        self.cartelle()

    def coppie(self):
        """Le parentesi e gli apici rovesci del comando a due a due: da dove si aprono a dove si chiudono, e il contrario."""
        aperte, rovescio, chiude = [], None, {}
        for segno in re.finditer(r"(?<!\\)[()`]", self.comando):
            punto = segno.start()
            if segno.group() == "(":
                aperte.append(punto)
            elif segno.group() == ")" and aperte:
                chiude[aperte.pop()] = punto
            elif segno.group() == "`":
                if rovescio is not None:
                    chiude[rovescio] = punto
                rovescio = punto if rovescio is None else None
        return chiude, {chiusa: aperta for aperta, chiusa in chiude.items()}

    def dentro(self, aperta, chiusa):
        """Quello che esce da `$(…)`: una delle parole che ha dentro (`$(echo casa)`), o qualunque cosa. Vale anche per le
        parentesi di zsh (`k(e|x)y`)."""
        parole = self.parole[bisect.bisect_left(self.inizi, aperta):bisect.bisect_left(self.inizi, chiusa)]
        self.contesto.paga(1 + min(len(parole), 8))
        return ("{", (*(tuple(_atomi(p.group())) for p in parole[:8]), (TUTTO,)))

    def atomi(self, parola, da=0):
        """Gli atomi della parola (da un certo segno in poi), con i pezzi attaccati a lei: `$(…)`, apici rovesci, parentesi."""
        davanti, inizio = [], parola.start()
        while da == 0 and inizio - 1 in self.apre:
            davanti.insert(0, self.dentro(self.apre[inizio - 1], inizio - 1))
            inizio = self.apre[inizio - 1]
        return [*davanti, *self.fila(parola.start(), da)]

    def fila(self, punto, da=0):
        """Gli atomi da `punto` fino al primo spazio o segno che separa."""
        atomi = []
        while True:
            numero = bisect.bisect_left(self.inizi, punto)
            if self.inizi[numero:numero + 1] == [punto]:
                parola = self.parole[numero]
                self.contesto.paga(1 + (parola.end() - punto) // 2)
                atomi += _atomi_in_fila(parola.group()[da:])
                punto, da = parola.end(), 0
            if punto not in self.chiude:
                return _con_le_graffe(atomi)
            if atomi and atomi[-1] in (("=", "@"), ("=", "!"), ("=", "+")):
                atomi.pop()  # i jolly con le parentesi: `@(a|b)`, `!(x)`
            atomi.append(self.dentro(punto, self.chiude[punto]))
            punto = self.chiude[punto] + 1

    def valori(self):
        """Le variabili che il comando riempie: `X=…`, `X=(…)`, `for X in …`, `set -- …`."""
        valgono = self.contesto.valgono
        valgono("HOME", [_atomi_fissi(CASA)])
        valgono("XDG_CONFIG_HOME", [_atomi_fissi(f"{CASA}/{CARTELLA}")])
        for i, parola in enumerate(self.parole):
            testo, seguito = parola.group(), self.parole[i + 1:i + 3]
            assegna = VALORE.fullmatch(testo)
            if assegna:
                valgono(assegna[1], [self.atomi(parola, assegna.start(2))])
            elif testo in ("for", "select") and len(seguito) == 2:
                valgono(seguito[0].group(), map(self.atomi, self.fino_a(i + 2, ";\n")))
            elif testo == "set":
                argomenti = [self.atomi(p) for p in self.fino_a(i, ";\n&|")]
                for nome in "123456789@*":
                    valgono(nome, argomenti)

    def cartelle(self):
        """Le cartelle dove il comando entra: `cd …`, `pushd …`, `CDPATH=…`."""
        for i, parola in enumerate(self.parole):
            testo = re.sub(r"\$?[\"']|\\", "", parola.group())
            entra = re.search(r"(?:^|=)(cd|pushd)\Z", testo)  # anche `X='cd …'; eval "$X"`
            if entra and self.comincia(parola.end() - len(entra[1])):
                self.entra(self.destinazione(parola.end()))
            elif testo.startswith("CDPATH="):
                self.entra(self.atomi(parola, len("CDPATH=")))

    def comincia(self, punto):
        """A `punto` può cominciare un comando, anche se è il testo fra apici di `bash -c 'cd …'`."""
        apice = max(self.comando.rfind(c, 0, punto) for c in "\"'") + 1
        return "=" in self.programmi(punto) | {_nome_del_programma(self.comando[apice:punto])}

    def destinazione(self, punto):
        """La cartella scritta dopo `cd`, saltate le opzioni; senza niente è la casa."""
        while spazio := re.compile(r"[ \t]+(?:-[^\s;|&]*|\d*[<>]+&?[ \t]*[^\s;|&<>]+)?").match(self.comando, punto):
            punto = spazio.end()
        return self.fila(punto) or _atomi_fissi(CASA)

    def fino_a(self, i, segni):
        """Le parole dopo la `i`-esima, fino al primo dei `segni`."""
        trovato = re.compile(f"[{re.escape(segni)}]").search(self.comando, self.parole[i].end())
        fine = bisect.bisect_left(self.inizi, trovato.start() if trovato else len(self.comando))
        self.contesto.paga(10 * (fine - i))
        return self.parole[i + 1:fine]

    def entra(self, dove):
        """La shell può entrare in `dove`, o restare dov'era (`cd x || …`, `(cd x)`): si tengono tutte e due le strade. Si
        ricordano solo le cartelle con un pezzo di un nome protetto, la casa, e una sola per quelle che non si sanno."""
        basi = self.contesto.basi
        for base in [[]] if _assoluta(dove) else list(basi):
            nuova = _normale([*base, *[("=", "/")] * bool(base), *dove])
            self.contesto.paga(len(nuova))
            arrivi = [arrivo for meta in (CARTELLA, CARTELLA_CHIAVE, "runs", FOGLI)
                      for arrivo in _Confronto(meta, self.contesto, ovunque=True, in_fondo=True).arrivi(nuova)]
            conta = nuova == [("=", CASA)] or arrivi
            if len(basi) > 15 or (arrivi and max(arrivi) == (False, 0)):
                nuova, conta = [TUTTO], True
            if (conta or not nuova) and nuova not in basi:
                basi.append(nuova)

    def davanti(self, punto):
        """Dove può cominciare il comando che contiene `punto`: letto guardando gli apici, e senza guardarli."""
        numero, vicino = bisect.bisect_left(self.tagli, punto), bisect.bisect_right(self.separa, punto)
        return {self.tagli[numero - 1] + 1 if numero else 0, self.separa[vicino - 1] if vicino else 0}

    def programmi(self, punto):
        """I programmi che possono ricevere la parola che comincia a `punto`, uno per ogni modo di leggere il comando."""
        return {_nome_del_programma(self.comando[inizio:punto]) for inizio in self.davanti(punto)}

    def solo(self, punto, elenco):
        """La parola arriva di sicuro a un programma dell'elenco, e quello che stampa non va a un altro comando."""
        dentro = any(self.comando[inizio - 1:inizio] == "`" or self.comando[max(inizio - 2, 0):inizio] in ("$(", "<(", ">(")
                     for inizio in self.davanti(punto))
        return self.programmi(punto) <= elenco and not dentro and not self.passa

    def esiti(self, parola):
        """Dove può portare la parola, intera o senza quello che ha davanti (`--file=…`, `dir:…`)."""
        inizi, da = [0], 0
        while (davanti := DAVANTI.match(parola.group(), da)) and davanti.end() > da:
            da = davanti.end()
            inizi += [da] * bool(parola.group()[da:].strip("*"))  # `**Modello:** Opus` è una nota, non un jolly
        attaccata = parola.end() in self.chiude or parola.start() - 1 in self.apre
        trovati = set()
        for atomi in (tuple(self.atomi(parola, da)) for da in inizi):
            if not atomi or (len(atomi) == 1 and attaccata):
                continue  # solo un `$(…)`: le parole che ha dentro si giudicano da sole
            if atomi not in self.viste:
                self.viste[atomi] = _tocca(list(atomi), self.contesto)
            trovati.add(self.viste[atomi])
        return trovati - {""}

    def nome_protetto(self, i):
        """Il nome intero da scrivere accanto alla parola `i`, o "" se la parola non può essere un percorso protetto."""
        parola, punto = self.parole[i], self.parole[i].start()
        esiti = self.esiti(parola)
        if CHIAVE in esiti or self.nome_cercato(parola):
            return CHIAVE
        if not esiti:
            return ""
        solo_scritto = self.solo_scritto(parola)
        if CARTELLA in esiti:
            solo_testo = solo_scritto and parola.span() not in self.virgolette  # `"$HOME/.config"` da sola è un percorso
            prende = self.programmi(punto) & PRENDE_CARTELLE if solo_testo else not self.solo(punto, NON_LEGGE_DENTRO)
            return CHIAVE if prende else ""
        if FOGLI not in esiti and solo_scritto:
            return ""
        scrive = re.search(r">[|&]?[ \t]*[\"']?\Z", self.comando[max(punto - 200, 0):punto])
        return FOGLI if scrive or not self.solo(punto, SOLO_LETTURA) else ""

    def nome_cercato(self, parola):
        """`find ~ -name '*.key'`: il nome può essere quello della chiave e si cerca da una cartella che la contiene."""
        attaccato = re.match(r"--[a-z]+=", parola.group())
        da = attaccato.end() if attaccato else 0
        opzione = DA_CERCARE.search(self.comando[max(parola.start() - 40, 0):parola.start() + da])
        if not opzione:
            return False
        fissi = "".join(a[1] if a[0] == "=" else "\0" for a in self.atomi(parola, da))
        pezzi = re.split("[.\0]+" if opzione["regola"] else "\0", fissi)
        dove = [f"/{CARTELLA_CHIAVE}/{CHIAVE}" if opzione["strada"] else CHIAVE]
        if opzione["nome"] and TROVA_E_PASSA.search(self.comando):
            dove += CARTELLA_CHIAVE.split("/")  # `find ~ -name 'ai-h*' -exec grep -r . {} +`
        return sum(map(len, pezzi)) > 2 and any(all(p in nome for p in pezzi) for nome in dove) and self.parte_da_sopra()

    def parte_da_sopra(self):
        """Il comando nomina una cartella che contiene quella della chiave, o una che non si sa (`find $X`), o ci sta dentro."""
        sopra = [_normale(_atomi_fissi(p)) for p in ("/", CASA, "/users", "/home", f"{CASA}/{CARTELLA}")]
        percorsi = [p for p in map(self.atomi, self.parole) if p and p != [GRAFFE_VUOTE]]
        if any(base in sopra[1:] for base in self.contesto.basi):
            return True
        return any(_normale(p) in [*sopra, [("$", "HOME", (), False)]] if _assoluta(p) else p[0][0] in "${" or self.sale(p, sopra)
                   for p in percorsi)

    def sale(self, percorso, sopra):
        """`../..`: da una delle cartelle dove può essere la shell si arriva sopra la chiave, o non si sa dove."""
        if not _solo_in_su(_normale(percorso)):
            return False
        arrivi = [_normale([*base, ("=", "/"), *percorso]) for base in self.contesto.basi]
        return any(arrivo in sopra or _solo_in_su(arrivo) for arrivo in arrivi)

    def solo_scritto(self, parola):
        """In mezzo a un testo fra apici, o incorporato, `runs/*` è quasi sempre solo testo. Non lo è se il testo lo può
        eseguire una shell: il comando ne nomina una, e il testo non è il messaggio di git o di gh."""
        taglio = bisect.bisect_left(self.tagli, parola.start())
        inizio = self.tagli[taglio - 1] + 1 if taglio else 0
        if self.esegue and _nome_del_programma(self.comando[inizio:min(parola.start(), inizio + 300)]) not in MESSAGGI:
            return False
        numero = bisect.bisect_right(self.virgolette, (parola.start(), len(self.comando))) - 1
        if numero >= 0 and parola.end() <= self.virgolette[numero][1]:
            return True
        numero = bisect.bisect_right(self.incollati, (parola.start(), len(self.comando))) - 1
        return numero >= 0 and parola.end() <= self.incollati[numero][1]

    def comando_intero(self):
        """Il comando con i nomi interi accanto alle parole che li scrivono a pezzi."""
        pezzi, da = [], 0
        for i, parola in enumerate(self.parole):
            nome = "" if any(p in parola.group() for p in PROTETTI) else self.nome_protetto(i)
            if not nome and self.cerca_da_qui(i):
                nome = f" --file={CHIAVE}"
            if nome:
                fine = parola.end() - (parola.group()[-1] == "$")
                pezzi += [self.comando[da:fine], nome]
                da = fine
        return "".join([*pezzi, self.comando[da:]])

    def cerca_da_qui(self, i):
        """`cd ~/.config && grep -r x`: il programma guarda nella cartella dov'è, senza nominarla."""
        nome = os.path.basename(self.parole[i].group())
        return nome in CERCA_DA_SOLO and _tocca(PUNTO, self.contesto) == CARTELLA


def _nomi_nudi(comando):
    """I nomi scritti senza `$` davanti e senza `=` dopo; quello di `for x in …` non conta."""
    nomi = list(NOME.finditer(comando))
    for nome, dopo in zip(nomi, [*nomi[1:], None]):
        da, a = nome.span()
        if comando[max(da - 1, 0):da] in ("$", "{", "!", "#") or comando.startswith(("=", "+="), a):
            continue
        prima_di_in = dopo is not None and dopo.group() == "in" and comando[a:dopo.start()].isspace()
        if not (prima_di_in and PRIMA_DEL_CICLO.search(comando[max(da - 8, 0):da])):
            yield nome.group()


def _testi_incollati(comando):
    """Dove cominciano e finiscono i testi di `<<EOF … EOF`. Se la riga di fine manca non è un testo."""
    righe, da, testi = {}, 0, []
    for riga in comando.split("\n"):
        righe.setdefault(riga.strip(), []).append(da)
        da += len(riga) + 1
    inizio = 0  # la riga dopo l'ultimo `<<EOF` letto: di ogni riga conta solo il primo
    for apre in re.finditer(r"<<-?[ \t]*[\"'\\]?(\w+)", comando):
        if apre.start() < inizio:
            continue
        inizio = comando.find("\n", apre.end()) + 1
        if not inizio:
            break
        fini = righe.get(apre[1], [])
        numero = bisect.bisect_left(fini, inizio)
        if numero < len(fini) and not (testi and apre.start() < testi[-1][1]):
            testi.append((inizio, fini[numero]))
    return testi


def _nome_del_programma(davanti):
    """Il programma di un pezzo di comando (`git log` per git); "=" se la parola è ancora al posto del programma."""
    parole = davanti.split()
    while parole and (parole[0] in PAROLE_DAVANTI or VALORE.fullmatch(parole[0])):
        parole.pop(0)
    if not parole:
        return "="
    return " ".join(parole[:2]) if parole[0] == "git" else os.path.basename(parole[0])


def da_evento(evento):
    if not isinstance(evento, dict):
        return None
    strumento = evento.get("tool_name", "")
    tool_input = evento.get("tool_input")
    if not isinstance(tool_input, dict):
        tool_input = {}
    if strumento in ("Grep", "Glob"):
        return _ricerca_vietata(strumento, tool_input, evento.get("cwd") or "")
    percorso = tool_input.get("file_path")
    if percorso is None:
        percorso = tool_input.get("notebook_path")
    comando = tool_input.get("command")
    cartella = evento.get("cwd")
    return decidi(strumento, percorso if isinstance(percorso, str) else (percorso or ""),
                 comando if isinstance(comando, str) else (comando or ""),
                 cartella if isinstance(cartella, str) else "")


if __name__ == "__main__":
    comune.esegui(da_evento, nel_dubbio="blocca")
