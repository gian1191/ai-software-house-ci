import json


def leggi_json(testo):
    try:
        dati = json.loads(testo)
    except (TypeError, ValueError):
        return {}
    return dati if isinstance(dati, dict) else {}
