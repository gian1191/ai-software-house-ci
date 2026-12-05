"""Collega i testi di una pagina HTML alle chiavi del dizionario."""
import re

PEZZI = re.compile(r"""(<!--.*?-->|<(?:[^<>"']|"[^"]*"|'[^']*')*>)""", re.S)
APERTURA = re.compile(r"<([a-zA-Z][\w-]*)")
ATTRIBUTI = ("placeholder", "aria-label", "alt", "title")


def _segna_attributi(tag: str, chiavi: dict[str, str]) -> str:
    """Aggiunge data-i18n-<attributo> agli attributi con un testo noto."""
    aggiunte = ""
    for nome in ATTRIBUTI:
        trovato = re.search(rf'\s{nome}="([^"]*)"', tag)
        if trovato is not None:
            valore = trovato.group(1)
            if valore in chiavi and f"data-i18n-{nome}=" not in tag:
                aggiunte += f' data-i18n-{nome}="{chiavi[valore]}"'
    if not aggiunte:
        return tag
    fine = -2 if tag.endswith("/>") else -1
    return tag[:fine] + aggiunte + tag[fine:]


def _elemento_semplice(prima: str, dopo: str) -> bool:
    """Vero se il testo è tutto il contenuto di un elemento."""
    apertura = APERTURA.match(prima)
    if apertura is None:
        return False
    tag_name = apertura.group(1)
    return re.fullmatch(rf"</{tag_name}\s*>", dopo) is not None


def aggiungi_chiavi(html: str, italiano: dict[str, str]) -> str:
    """Collega i testi della pagina alle chiavi. Ripetuta due volte non cambia più nulla."""
    chiavi = {testo: chiave for chiave, testo in italiano.items()}
    pezzi = PEZZI.split(html)
    for i in range(1, len(pezzi), 2):
        if APERTURA.match(pezzi[i]):
            pezzi[i] = _segna_attributi(pezzi[i], chiavi)
    for i in range(2, len(pezzi) - 1, 2):
        testo = pezzi[i].strip()
        if testo not in chiavi:
            continue
        prima = pezzi[i - 1]
        if _elemento_semplice(prima, pezzi[i + 1]):
            if " data-i18n=" not in prima:
                pezzi[i - 1] = f'{prima[:-1]} data-i18n="{chiavi[testo]}">'
        else:
            pezzi[i] = pezzi[i].replace(testo, f'<span data-i18n="{chiavi[testo]}">{testo}</span>')
    return "".join(pezzi)
