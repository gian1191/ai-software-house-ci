"""Riga di avviso sull'errore del tentativo precedente, letta dall'ambiente della casa."""

VARIABILE = "HOUSE_NOTA_ERRORE"
MASSIMO = 400


def riga_nota(ambiente):
    """Ritorna la riga da mettere tra le lezioni, oppure '' se la nota non c'è."""
    nota = " ".join(str((ambiente or {}).get(VARIABILE, "")).split())[:MASSIMO]
    if not nota:
        return ""
    return f"\n- ATTENZIONE, il tentativo precedente è andato storto: {nota}"
