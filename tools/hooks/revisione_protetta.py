#!/usr/bin/env python3
"""Hook PreToolUse (Bash, Read, Edit, Write, NotebookEdit): protegge runs/revisioni, revisore.key e .config/ai-house."""
import os
import re
import shlex
import sys

_QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _QUI)
sys.path.insert(0, os.path.dirname(os.path.dirname(_QUI)))
import comune
from tools.comandi_distruttivi_regola import righe_unite

PROTETTI = ("runs/revisioni", "revisore.key", ".config/ai-house")
SEGRETI = ("revisore.key", ".config/ai-house")  # non si leggono neppure: con la chiave si firma da soli

COMANDO_REVISORE = re.compile(r"^\s{0,5}(?:\S{0,200}python\S{0,50})\s{1,5}(?:-m\s{1,5}tools\.revisore|\S{0,200}tools/revisore\.py)\s{1,5}[A-Za-z0-9][A-Za-z0-9._-]{0,100}\s{0,5}$")

LETTURA_SEMPLICE = re.compile(r"(?:ls|cat|head|tail|stat)(?: +-[A-Za-z0-9]+){0,5} +runs/revisioni(?:/[A-Za-z0-9._/-]*)? *")

MOTIVO = "Le revisioni e la chiave del Revisore non si toccano: le scrive solo python -m tools.revisore <tema>."
MOTIVO_BASH = (MOTIVO + " Cercare o citare queste parole si può: grep 'revisore.key' cartella, git log -- runs/revisioni, "
               "il testo di -m, --body o --title, cat runs/revisioni/tema.json | head. Leggere la chiave o scrivere i fogli no. "
               "Per un messaggio lungo: git commit -F - <<'EOF', con gli apici su EOF.")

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


def decidi(strumento, percorso, comando):
    strumento = strumento or ""
    percorso = percorso or ""
    comando = comando or ""
    if strumento in ("Edit", "Write", "NotebookEdit"):
        if any(p in percorso for p in PROTETTI):
            return ("blocca", MOTIVO)
    if strumento == "Read" and any(p in percorso for p in SEGRETI):
        return ("blocca", MOTIVO)
    if strumento == "Bash":
        if not isinstance(comando, str):
            raise TypeError("il comando non è un testo")  # nel dubbio il guardiano ferma
        return None if _comando_libero(comando) else ("blocca", MOTIVO_BASH)
    return None


def _comando_libero(comando):
    if not any(p in comando for p in PROTETTI) or COMANDO_REVISORE.match(comando) or _lettura_dei_fogli(comando):
        return True
    return _solo_come_testo(comando) and _solo_testo_per_la_shell(comando)  # K95b: due letture, vale la più severa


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
OPZIONE_CORTA = {"git": re.compile(r"-[aeinqsv]*m"), "gh": re.compile(r"-[btn]")}
SPARISCE = re.compile(r"\$[^\"'\\]*")  # un valore senza virgolette: se è vuoto, la shell toglie la parola
SEGNI_SENZA_COMMENTI = re.compile(r"\\.|'[^']*(?:'|$)|\"(?:[^\"\\]|\\.)*(?:\"|$)|`(?:[^`\\]|\\.)*(?:`|$)|[()]", re.S)
SEGNI_DEL_BASH_VECCHIO = re.compile(r"(?<!\S)#[^\n]*|" + SEGNI_SENZA_COMMENTI.pattern, re.S)
_NOMI = r"(?:git|gh|cat|rg|[ef]?grep)"
RIDEFINITO = re.compile(rf"(?<![\w./-]){_NOMI}[ \t]*\([ \t]*\)|\bfunction[ \t]+{_NOMI}\b|\balias\b[^\n;|&]{{0,200}}\b{_NOMI}=")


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
    if RIDEFINITO.search(testo) or ("$'" in testo and "\\'" in testo):
        return False  # `git() { sh; }`: il testo non lo legge più git; `$'\''`: l'apice si chiude o no secondo la shell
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
    if not all(_porta_sicura(n, porte, len(grezze), con_messaggio, pericolosi, messaggi) for n in range(len(porte))):
        return False
    valori = [i for i, grezza in enumerate(grezze) if any(m in grezza for m in messaggi)]
    if not all(con_messaggio and _valore_di_un_messaggio(grezze, parole, i) for i in valori):
        return False
    sparite = [i for i in range(1, len(grezze) - 1) if SPARISCE.fullmatch(grezze[i]) and parole[i - 1][:1] == "-"]
    if any(map(_nomina, parole)) and any(parole[i + 1][:1] == "-" for i in sparite):
        return False  # `--body $X --title testo`: con X vuota il valore di --body è `--title`, e il testo resta da solo
    return not any(map(_nomina, _senza_i_testi(parole)))


def _porta_sicura(n, porte, quante, con_messaggio, pericolosi, messaggi):
    """La `n`-esima porta (`>`, `<`, `<<`) non tocca le parole protette e non dà un testo che le nomina a chi lo esegue."""
    segno, file, davanti = porte[n]
    if segno[0] == "{" or (segno[0] == "&" and (davanti, n + 1) != (quante, len(porte))):
        return False  # per dash `a &> b c` sono due comandi, e `{x}>` è una parola
    if segno.endswith("<<") and not SEGNO_DI_BLOCCO.fullmatch(file):
        return False  # un `<<` che il lettore non ha visto
    return not (_nomina(file) or any(m in file for m in messaggi) or (_blocchi_in(file, pericolosi) and not con_messaggio))


def _senza_i_testi(parole):
    """Le parole del comando senza il testo cercato da grep e senza il testo di -m, --body e simili."""
    resto, i = [], 0
    if parole[:1] and (parole[0] in GREP or parole[:2] == ["git", "grep"]):
        i = _dopo_grep(parole, 2 if parole[0] == "git" else 1, resto)
    elif parole[:1] == ["gh"] or (parole[:1] == ["git"] and parole[1:2] and parole[1] in GIT_CON_MESSAGGIO):
        i = _dopo_messaggio(parole, 0, resto)
    return [*resto, *parole[i:]]


def _valore_di_un_messaggio(grezze, parole, i):
    """La parola è tutta fra virgolette (senza, la shell la spezza in più parole) ed è il testo di -m, --body o simili."""
    trovato = FRA_VIRGOLETTE.fullmatch(grezze[i])
    if not trovato:
        return False
    prima = parole[i - 1]
    return bool(trovato["opzione"] or prima in TESTO_MESSAGGIO or OPZIONE_CORTA[parole[0]].fullmatch(prima))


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
    return decidi(strumento, percorso if isinstance(percorso, str) else (percorso or ""),
                 comando if isinstance(comando, str) else (comando or ""))


if __name__ == "__main__":
    comune.esegui(da_evento, nel_dubbio="blocca")
