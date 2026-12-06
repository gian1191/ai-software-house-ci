def trova_analisi_per_commit(dati, commit):
    if not isinstance(dati, dict) or not commit:
        return None
    analisi = dati.get('analyses')
    if not isinstance(analisi, list):
        return None
    for voce in analisi:
        if isinstance(voce, dict) and voce.get('revision') == commit:
            return voce
    return None
