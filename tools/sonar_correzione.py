def ambiente_land(testo: str) -> dict[str, str]:
    """
    Restituisce una variabile d'ambiente se il testo indica una correzione Sonar.

    Controlla (case-insensitive) la presenza di "sonar" insieme ad almeno una tra:
    "segnalazioni", "correzione-sonar", "quality gate".
    """
    if not testo:
        return {}

    lower = testo.lower()
    if "sonar" in lower and any(k in lower for k in ("segnalazioni", "correzione-sonar", "quality gate")):
        return {"SONAR_CORREZIONE": "1"}
    return {}
