import re

_ORDINE = re.compile(r'^(?:[^:]{0,40}:\s*)?SPIEGAZIONE\s+SEMPLICE\s*:', re.IGNORECASE)


def titolo_sbagliato(titolo):
    return bool(_ORDINE.match((titolo or '').strip()))


def non_ammessi(titoli):
    return [t for t in titoli if titolo_sbagliato(t)]
