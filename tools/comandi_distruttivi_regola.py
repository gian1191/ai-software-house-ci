import re

MOTIVO_RESET = "Mai «git reset --hard»: cancella lavoro senza poterlo riavere. Usa un ramo nuovo o chiedi a Titolare."
MOTIVO_PULIZIA = "«git clean» cancella i file non salvati: serve il sì di Titolare."
MOTIVO_FERMA = "I programmi non tuoi (casa, ufficio, fila) li ferma Titolare: serve il suo sì."
INIZIO = r"(?:^|[;&|(]\s*)(?:sudo\s+)?"
RESET = re.compile(INIZIO + r"git\b[^;&|]*\breset\b[^;&|]*--hard")
PULIZIA = re.compile(INIZIO + r"git\b[^;&|]*\bclean\b[^;&|]*\s-[a-zA-Z]*f")
FERMA = re.compile(INIZIO + r"(?:kill|pkill|killall)\b")


def decidi(comando):
    comando = comando or ""
    if RESET.search(comando):
        return ("blocca", MOTIVO_RESET)
    if PULIZIA.search(comando):
        return ("chiedi", MOTIVO_PULIZIA)
    if FERMA.search(comando):
        return ("chiedi", MOTIVO_FERMA)
    return None
