"""Ricerca di dati privati e segreti in un albero di file. Non stampa mai i segreti.

Prima stava fuori dal progetto (~/.house-notify/pubblico-giro/scanner.py, ordine K74 dell'8/12/2026).
Le parole private vere non sono scritte qui: il giro le passa in `personali` (privati.txt e
parole-private.txt, fuori dal progetto). Questo file va anche nella copia pubblica, quindi niente
dati veri e niente scritte che lo scanner troverebbe su se stesso (gli indirizzi si compongono a pezzi).
"""
from __future__ import annotations

import bisect
import gzip
import hashlib
import io
import ipaddress
import os
import re
import struct
import subprocess
import tarfile
import unicodedata
import zipfile
import zlib

PROPRIO_NOREPLY = "302645913+gian1191@users.noreply.github.com"
LIMITE = 20 * 1024 * 1024  # contenuto compresso più grande di così: non ispezionabile

SEGRETI = [
    ("token-github", r"gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}"),
    ("chiave-api", r"\bsk-[A-Za-z0-9_-]{30,}|\b[sr]k_live_[A-Za-z0-9]{20,}|\bAIza[A-Za-z0-9_-]{35}"
                   r"|\bgsk_[A-Za-z0-9]{30,}|\bhf_[A-Za-z0-9]{30,}|\bnvapi-[A-Za-z0-9_-]{30,}|\bcsk-[a-z0-9]{30,}"
                   r"|\bnpm_[A-Za-z0-9]{36}\b|\bglpat-[A-Za-z0-9_-]{20}\b|\btskey-[a-z]+-[A-Za-z0-9-]{10,}"
                   r"|\bSG\.[A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{43}"),
    ("chiave-aws", r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    ("token-sonar", r"\bsq[pua]_[a-f0-9]{40}\b"),
    ("token-slack", r"\bxox[abposr]-[A-Za-z0-9-]{20,}|https://hooks\.slack\.com/services/[A-Za-z0-9/]{20,}"),
    ("webhook", r"https://(?:discord(?:app)?\.com/api/webhooks|[a-z0-9-]+\.app\.n8n\.cloud/webhook)/[A-Za-z0-9_/-]{16,}"),
    ("token-telegram", r"\b\d{8,10}:AA[A-Za-z0-9_-]{33}\b"),
    ("token-jwt", r"\beyJ[A-Za-z0-9_-]{15,}\.eyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}"),
    ("chiave-privata", r"-----BEGIN [A-Z ]*PRIVATE KEY[A-Z ]*-----(?:\\n|\s)*[A-Za-z0-9+/=]{40,}"),
    ("password-in-url", r"\b[a-z][a-z0-9+.-]*://[^/\s:@'\"{}$<>]+:[^/\s:@'\"{}$<>]{4,}@[A-Za-z0-9.-]+"),
    ("password-scritta", r"(?i)(?:password|passwd|pwd|secret|token|api[_-]?key)[\"']?\s*[:=]\s*[\"'][^\"'\s{}$<>()\[\]]{8,}[\"']"),
    ("password-scritta", r"(?m)^(?:export )?[A-Z0-9_]*(?:PASSWORD|SECRET|TOKEN|API_KEY)[A-Z0-9_]*=[^\s\"'$<{(]{8,}"),
]
# Le parentesi quadre non cambiano la regola: servono perché la sostituzione della copia pubblica non la riscriva
# (altrimenti nella copia diventerebbe «titolare» e lo scanner della copia bloccherebbe ogni file). Il resto è fuori.
PAROLE = r"(?i)\btail[0-9a-f]{6}\b|192\.168\.1\.\d+|gianluc[a]|privaterela[y]|Desktop/Progett[i]"
EMAIL_RE = r"[A-Za-z0-9._%+-]+@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}"
IPV4_RE = r"(?<![\w.-])(?:\d{1,3}\.){3}\d{1,3}(?![\w-]|\.\d)"
CASA_RE = r"(?:/Users/|/home/|[A-Z]:\\\\?Users\\\\?)([A-Za-z0-9._-]+)"
CASE_FINTE = {"utente", "user", "username", "you", "me", "runner", "shared", "name", "nome", "tu", "x", "u",
              "test", "example", "esempio", "..."}
ALTRI = [
    ("rete-privata", r"(?i)\b(?!macbook\.esempio\.)[a-z0-9-]+\.[a-z0-9-]+\.ts\.net\b|\bfd7a:115c:a1e0:[0-9a-f:]+"),
    ("nome-computer", r"(?i)\b[a-z0-9-]*(?:macbook|imac|mac-?mini|mbp)[a-z0-9-]*\.local\b"),
    ("indirizzo-mac", r"(?<![\w:])(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}(?![\w:])"),
    ("codice-fiscale", r"\b[A-Z]{6}\d{2}[A-EHLMPRST]\d{2}[A-Z]\d{3}[A-Z]\b"),
    ("partita-iva", r"(?i)(?:p\.?\s?iva|partita iva)\D{0,12}\d{11}\b"),
    ("telefono", r"(?<![\w+])\+39[ .-]?\d{2,4}[ .-]?\d{5,8}(?!\d)|(?<![\d.-])3[2-9]\d[ .-]\d{3}[ .-]?\d{3,4}(?![\d.-])"
                 r"|(?i:telefono|cellulare|whatsapp|\btel\.|\bcell\.)\D{0,15}3\d{8,9}\b"),
    ("indirizzo-di-casa", r"\b(?:[Vv]ia|[Vv]iale|[Pp]iazza|[Cc]orso) (?:[A-Z][a-zà-ù']+ ){1,3},? ?(?:n\.? ?)?\d{1,4}\b"),
]
IBAN_RE = r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?\b"
CARTA_RE = r"(?<![\w.-])(?:4\d{3}|5[1-5]\d{2}|3[47]\d{2})(?:[ -]?\d{4}){2}[ -]?\d{3,4}(?![\w.-])"
UFFICIO_FINTO = ".".join(("192", "168", "0", "20"))  # messo dalla sostituzione del giro; a pezzi, vedi sopra
# Indirizzi pubblici famosi che compaiono in guide e prove (i server dei nomi di Google e di Cloudflare,
# l'indirizzo dei metadati delle macchine in cloud): non sono dati privati. Lo scanner li confronta soltanto,
# non li contatta mai. A pezzi come sopra.
PUBBLICI_NOTI = frozenset(".".join(pezzi) for pezzi in (
    ("8", "8", "8", "8"), ("8", "8", "4", "4"), ("1", "1", "1", "1"), ("169", "254", "169", "254")))
CARTE_DI_PROVA = {"4111111111111111", "4242424242424242", "5555555555554444", "378282246310005"}
NOMI_VIETATI = (r"(?i)(^|/)(\.env(\.(?!example|sample|template|esempio)[^/]*)?|\.netrc|\.npmrc|\.pypirc|id_rsa|id_ed25519"
                r"|credentials(\.json)?|cookies\.txt|[^/]+\.(pem|p12|pfx|key|keychain|mobileprovision|ovpn))$")
OPACHI = r"(?i)\.(db|sqlite3?|7z|rar|dmg|iso|pages|numbers|keynote|doc|xls|ppt|pkl|bin|wallet|kdbx)$"
# Segni che non si vedono ma che Unicode non mette fra quelli «di formato» (Cf): riempitivi e selettori di forma.
INVISIBILI = frozenset("\u115f\u1160\u3164\uffa0\u034f\u17b4\u17b5\u180b\u180c\u180d\u180f") | {
    chr(c) for c in (*range(0xFE00, 0xFE10), *range(0xE0100, 0xE01F0))}
# K89b: segni che non si vedono ma che per una regola separano due parole: quelli di controllo (Cc), quelli che
# circondano una lettera (Me), il braille vuoto e i posti che Unicode tiene riservati (Cn).
CATEGORIE_CHE_SEPARANO = frozenset(("Cc", "Me"))
CHE_SEPARANO = frozenset("\u2800") | {
    c for c in map(chr, (0x2065, *range(0xFFF0, 0xFFF9), *range(0xE0000, 0xE1000))) if unicodedata.category(c) == "Cn"}
A_CAPO_E_TAB = frozenset("\n\t")  # sono segni di controllo, ma separano le parole e contano le righe: restano
MINIMO_PAROLA = 3  # come in pubblico_giro: sotto le tre lettere una parola privata non si cerca
MINIMO_SENZA_ACCENTI = 4  # una parola più corta, senza accenti, somiglia a troppe parole comuni
# K89c: sta al posto di ogni segno che non si vede. Unicode promette che non sarà mai una lettera: per una regola
# separa due parole come uno spazio, e chi cerca lo può anche saltare.
SEGNO = "\uffff"
SENSIBILI = r"KEY|TOKEN|SECRET|PASS|AUTH|EMAIL|CHAT|PHONE|HOST|WEBHOOK|DATABASE_URL"


def impronta(categoria, percorso, valore):
    return hashlib.sha256(f"{categoria}|{percorso}|{valore}".encode()).hexdigest()[:12]


def mascherato(categoria, valore):
    if categoria in ("parola-vietata", "nome-file", "non-ispezionabile", "foto-con-posizione"):
        return valore
    if categoria in ("email", "ip", "cartella-utente", "rete-privata"):
        return valore
    return valore[:3] + "…(nascosto)"


def valori_del_mac(privato):
    """Dati veri di questo Mac, da non far uscire: valori sensibili dei .env, nome del computer, email di git."""
    valori = {}
    for cartella in (privato, os.path.expanduser("~/house-config"), os.path.expanduser("~/.house-config")):
        if not os.path.isdir(cartella):
            continue
        for nome in os.listdir(cartella):
            if not (nome == ".env" or nome.endswith(".env") or nome.startswith(".env.")) or "example" in nome:
                continue
            with open(os.path.join(cartella, nome), encoding="utf-8", errors="replace") as f:
                for riga in f:
                    m = re.match(r"\s*(?:export\s+)?([A-Za-z0-9_]+)\s*=\s*(.*)", riga)
                    if not m or not re.search(SENSIBILI, m.group(1).upper()):
                        continue
                    v = m.group(2).strip().strip("\"'")
                    if len(v) >= 8 and not re.fullmatch(r"(?i)(https?://)?(localhost|127\.0\.0\.1|0\.0\.0\.0|sonarcloud\.io)(:\d+)?/?", v):
                        valori[v] = "valore-del-env"
    for comando in (["scutil", "--get", "LocalHostName"], ["scutil", "--get", "ComputerName"],
                    ["git", "config", "--global", "user.email"]):
        try:
            v = subprocess.run(comando, capture_output=True, text=True, timeout=20).stdout.strip()
        except OSError:
            continue
        if len(v) >= 6 and v != PROPRIO_NOREPLY and v.lower() not in ("macbook", "macbook air", "macbook pro"):
            valori[v] = "dato-del-mac"
    return valori


def email_di_esempio(valore):
    dominio = valore.lower().rsplit("@", 1)[1]
    if dominio.rsplit(".", 1)[-1] in ("png", "jpg", "jpeg", "svg", "webp", "gif"):
        return True  # nomi di immagini come logo@2x.png
    if valore.lower() in (PROPRIO_NOREPLY, "noreply@anthropic.com", "git@github.com"):
        return True
    return bool(re.search(r"(^|\.)(example\.(com|org|net)|esempio\.(it|com)|example|test|invalid|localhost)$", dominio))


def ip_innocuo(valore, percorso):
    try:
        ip = ipaddress.ip_address(valore)
    except ValueError:
        return True  # non è un indirizzo (es. numeri di versione fuori scala)
    if valore == UFFICIO_FINTO and percorso == "tests/test_ufficio_host.py":
        return True  # indirizzo finto messo dalla sostituzione
    if ip.is_loopback or ip.is_unspecified or ip.is_multicast or valore.startswith("255."):
        return True
    documentazione = ("192.0.2.", "198.51.100.", "203.0.113.")
    return valore.startswith(documentazione) or valore in PUBBLICI_NOTI


def iban_valido(valore):
    s = valore.replace(" ", "")
    if not 15 <= len(s) <= 34:
        return False
    return int("".join(str(int(c, 36)) for c in s[4:] + s[:4])) % 97 == 1


def luhn(valore):
    cifre = [int(c) for c in valore if c.isdigit()]
    return sum(c if i % 2 == 0 else (c * 2 - 9 if c > 4 else c * 2) for i, c in enumerate(reversed(cifre))) % 10 == 0


def ha_posizione(dati):
    """Cerca nei metadati EXIF (JPEG, PNG, WebP, HEIC) il riferimento ai dati GPS."""
    for m in re.finditer(rb"(II\*\x00|MM\x00\*)", dati):
        base = m.start()
        ordine = "<" if dati[base:base + 2] == b"II" else ">"
        try:
            inizio = base + struct.unpack(ordine + "I", dati[base + 4:base + 8])[0]
            quanti = struct.unpack(ordine + "H", dati[inizio:inizio + 2])[0]
            for i in range(min(quanti, 200)):
                if struct.unpack(ordine + "H", dati[inizio + 2 + 12 * i:inizio + 4 + 12 * i])[0] == 0x8825:
                    return True
        except struct.error:
            continue
    return False


def contenuti(percorso, dati, livello=0):
    """Dà (nome, byte, problema) per il file e per ciò che contiene di compresso."""
    yield percorso, dati, None
    try:
        if dati[:4] == b"PK\x03\x04":
            with zipfile.ZipFile(io.BytesIO(dati)) as z:
                for info in z.infolist():
                    if info.flag_bits & 1 or info.file_size > LIMITE or livello > 2:
                        yield percorso, b"", "archivio protetto o troppo grande"
                    elif not info.is_dir():
                        yield from contenuti(f"{percorso}!{info.filename}", z.read(info), livello + 1)
        elif dati[:2] == b"\x1f\x8b":
            aperto = gzip.GzipFile(fileobj=io.BytesIO(dati)).read(LIMITE + 1)
            if len(aperto) > LIMITE or livello > 2:
                yield percorso, b"", "archivio troppo grande"
            else:
                yield from contenuti(percorso + "!contenuto", aperto, livello + 1)
        elif dati[257:262] == b"ustar":
            with tarfile.open(fileobj=io.BytesIO(dati)) as t:
                for membro in t.getmembers():
                    if membro.isfile() and membro.size <= LIMITE and livello <= 2:
                        yield from contenuti(f"{percorso}!{membro.name}", t.extractfile(membro).read(), livello + 1)
                    elif membro.isfile():
                        yield percorso, b"", "archivio troppo grande"
        elif dati[:5] == b"%PDF-":
            if b"/Encrypt" in dati:
                yield percorso, b"", "PDF protetto"
            for n, m in enumerate(re.finditer(rb"stream\r?\n(.*?)endstream", dati, re.S)):
                try:
                    yield f"{percorso}!flusso{n}", zlib.decompressobj().decompress(m.group(1), LIMITE), None
                except zlib.error:
                    continue
    except (zipfile.BadZipFile, tarfile.TarError, OSError, EOFError, zlib.error, NotImplementedError, RuntimeError):
        yield percorso, b"", "archivio illeggibile"


def togli(testo, via):
    """Il testo senza i caratteri per cui `via` è vero (ogni carattere diverso si guarda una volta: i file sono grandi)."""
    return testo.translate({ord(c): None for c in set(testo) if via(c)})


def separa(c):
    return c in CHE_SEPARANO or (unicodedata.category(c) in CATEGORIE_CHE_SEPARANO and c not in A_CAPO_E_TAB)


def non_si_vede(c):
    return unicodedata.category(c) == "Cf" or c in INVISIBILI or separa(c)


def come_si_legge(testo):
    """K89: il testo come lo vede una persona. Via i segni invisibili, poi una sola scrittura per ogni lettera (NFKC)."""
    return unicodedata.normalize("NFKC", togli(testo, non_si_vede))


def senza_accenti(testo):
    return togli(unicodedata.normalize("NFD", testo), unicodedata.combining)


def inizi_riga(testo, forma, posizioni):
    """Per ogni posizione di `forma` (in ordine crescente): dove comincia, nel testo vero, la riga che la contiene.

    Ripulire il testo sposta le posizioni ma non tocca mai gli a capo: il numero di riga resta quello vero.
    K89b: ogni posizione riparte da dove era arrivata quella prima, così il testo si percorre una volta sola.
    """
    inizio = arrivato = 0
    for dove in posizioni:
        for _ in range(forma.count("\n", arrivato, dove)):
            inizio = testo.index("\n", inizio) + 1
        arrivato = dove
        yield inizio


def cerca_parola(forma, parola):
    """K89b: dove comincia la parola in `forma`; fra i suoi pezzi vale qualunque fila di spazi, tab e a capo. -1 se manca."""
    pezzi = parola.split()
    if len(pezzi) == 1 or pezzi[0] not in forma:
        return forma.find(pezzi[0])
    m = re.search(r"\s+".join(map(re.escape, pezzi)), forma)
    return m.start() if m else -1


def riletture(testo, quali, al_posto):
    """K89b: un segno che non si vede può spezzare una parola (e allora si toglie) oppure stare fra due parole.

    Il testo si rilegge con `al_posto` dove ci sono i segni per cui `quali` è vero. Con uno spazio, quei segni separano
    e basta. K89c: con SEGNO, chi cerca decide posto per posto se saltarlo o contarlo come spazio.
    Dà la coppia (testo riletto, lo stesso senza accenti), o niente se di quei segni non ce ne sono.
    """
    segni = {ord(c): al_posto for c in set(testo) if quali(c)}
    if segni:
        letto = come_si_legge(testo.translate(segni))
        yield letto, senza_accenti(letto)


def regola_con_segni(regola):
    """K89c: la stessa regola, che però accetta SEGNO dopo ogni carattere. Capisce solo quello che c'è in PAROLE.

    Una fila di cifre senza misura (`+`) invece si ferma al primo SEGNO: quella più lunga la dà il testo ripulito.
    """
    inizio = "(?i)"

    def pezzo_con_segni(m):
        return m[0] if m[0] in (r"\b", "|") or m[2] == "+" else f"(?:{m[1]}{SEGNO}*){m[2] or ''}"

    return inizio + re.sub(r"(\[[^\]]+\]|\\?.)(\{\d+\}|\+)?", pezzo_con_segni, regola.removeprefix(inizio))


PAROLE_CON_SEGNI = regola_con_segni(PAROLE)


def lettera_con_segni(lettera):
    """Una lettera accentata può anche avere l'accento staccato, con dei segni in mezzo."""
    forme = dict.fromkeys((lettera, unicodedata.normalize("NFD", lettera)))  # senza doppioni: la ricerca resta veloce
    return "|".join(f"{SEGNO}*".join(map(re.escape, forma)) for forma in forme)


def cerca_con_segni(forma, parola):
    """K89c: come `cerca_parola`, ma in un testo con SEGNO: dentro un pezzo si salta, fra due pezzi vale uno spazio."""
    pezzi = (f"{SEGNO}*".join(f"(?:{lettera_con_segni(c)})" for c in pezzo) for pezzo in parola.split())
    m = re.search(rf"[\s{SEGNO}]+".join(pezzi), forma)
    return m.start() if m else -1


def parola_nascosta(testo, ripulito, con_segni, valore):
    """K89: la parola privata scritta in un altro modo; -1 se non c'è.

    `ripulito`: la coppia di testi senza i segni che non si vedono. `con_segni`: le coppie date da `riletture`.
    """
    parola = come_si_legge(valore).strip().casefold()
    if len(parola) < MINIMO_PAROLA:  # fatta quasi solo di segni invisibili: la troverebbe dappertutto
        return -1
    nuda = senza_accenti(parola)
    quante = 1 + (sum(c.isalpha() for c in nuda) >= MINIMO_SENZA_ACCENTI)
    letture = [(ripulito, cerca_parola)]
    if all(pezzo in ripulito[1] for pezzo in nuda.split()):  # se manca un pezzo, i segni non c'entrano: si fa prima
        letture += [(coppia, cerca_con_segni) for coppia in con_segni]
    for coppia, cerca in letture:
        for forma, cercata in list(zip(coppia, (parola, nuda)))[:quante]:
            dove = cerca(forma, cercata)
            if dove >= 0:
                return next(inizi_riga(testo, forma, [dove]))
    return -1


def parole_private(testo, ripulito, con_segni, personali):
    """Dà (categoria, posizione, valore) per ogni parola dell'elenco che c'è: prima com'è scritta, poi nascosta."""
    basso = testo.lower()
    for valore, categoria in personali.items():
        dove = basso.find(valore.lower())
        if dove < 0:
            dove = parola_nascosta(testo, ripulito, con_segni, valore)
        if dove >= 0:
            yield categoria, dove, valore


def parole_fisse(testo, forma, regola):
    """Dà (posizione, valore) per ogni parola della regola fissa che c'è in `forma`; il valore è senza SEGNO."""
    trovate = list(re.finditer(regola, forma))
    for m, dove in zip(trovate, inizi_riga(testo, forma, [m.start() for m in trovate])):
        yield dove, m.group().replace(SEGNO, "")


def casi_nel_testo(testo, percorso, personali):
    """Dà (categoria, posizione, valore)."""
    for categoria, regola in [*SEGRETI, ("parola-vietata", PAROLE), *ALTRI]:
        for m in re.finditer(regola, testo):
            yield categoria, m.start(), m.group()
    for m in re.finditer(EMAIL_RE, testo):
        if not email_di_esempio(m.group()):
            yield "email", m.start(), m.group()
    for m in re.finditer(IPV4_RE, testo):
        if not ip_innocuo(m.group(), percorso):
            yield "ip", m.start(), m.group()
    for m in re.finditer(CASA_RE, testo):
        if m.group(1).lower().rstrip(".") not in CASE_FINTE:
            yield "cartella-utente", m.start(), m.group()
    for m in re.finditer(IBAN_RE, testo):
        if iban_valido(m.group()):
            yield "iban", m.start(), m.group()
    for m in re.finditer(CARTA_RE, testo):
        if luhn(m.group()) and re.sub(r"\D", "", m.group()) not in CARTE_DI_PROVA:
            yield "carta", m.start(), m.group()
    letto = come_si_legge(testo)
    ripulito, con_segni = (letto, senza_accenti(letto)), list(riletture(testo, non_si_vede, SEGNO))
    gia_visti = set()
    for regola, coppia in [*((PAROLE, coppia) for coppia in (ripulito, *riletture(testo, separa, " "))),
                           *((PAROLE_CON_SEGNI, coppia) for coppia in con_segni)]:
        trovati = [caso for forma in coppia for caso in parole_fisse(testo, forma, regola)]
        yield from (("parola-vietata", *caso) for caso in trovati if caso not in gia_visti)
        gia_visti.update(trovati)
    if personali:
        ripulito, *con_segni = [(letto.casefold(), nudo.casefold()) for letto, nudo in (ripulito, *con_segni)]
        yield from parole_private(testo, ripulito, con_segni, personali)


def casi_con_riga(testo, percorso, personali):
    """Come `casi_nel_testo`, ma con il numero di riga. K89b: gli a capo si contano una volta sola per testo."""
    casi = list(casi_nel_testo(testo, percorso, personali))
    a_capo = [m.start() for m in re.finditer("\n", testo)] if casi else []
    for categoria, dove, valore in casi:
        yield categoria, bisect.bisect_left(a_capo, dove) + 1, valore


def scansiona(file_trovati, ammessi, personali):
    """file_trovati: coppie (percorso intero, percorso relativo). Dà (categoria, file, riga, mostrato, impronta)."""
    trovati, visti = [], set()

    def segna(categoria, rel, riga, valore):
        chiave = impronta(categoria, rel, valore)
        if chiave not in ammessi and chiave not in visti:
            visti.add(chiave)
            trovati.append((categoria, rel, riga, mascherato(categoria, valore), chiave))

    for intero, rel in file_trovati:
        if re.search(NOMI_VIETATI, rel):
            segna("nome-file", rel, 0, rel)
        if re.search(OPACHI, rel):
            segna("non-ispezionabile", rel, 0, "tipo di file che non so leggere")
        for categoria, _, valore in casi_nel_testo(rel, rel, personali):
            segna(categoria, rel, 0, valore)
        if os.path.islink(intero):
            dati = os.readlink(intero).encode()
        else:
            with open(intero, "rb") as f:
                dati = f.read()
        for nome, pezzo, problema in contenuti(rel, dati):
            if problema:
                segna("non-ispezionabile", nome, 0, problema)
            if ha_posizione(pezzo):
                segna("foto-con-posizione", nome, 0, "coordinate GPS nei metadati")
            testi = [pezzo.decode("utf-8", errors="replace")]
            if pezzo[:2] in (b"\xff\xfe", b"\xfe\xff"):
                testi.append(pezzo.decode("utf-16", errors="replace"))
            for testo in testi:
                for categoria, riga, valore in casi_con_riga(testo, rel, personali):
                    segna(categoria, nome, riga, valore)
    return trovati
