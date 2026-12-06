# Lavori archiviati che aspettavano in fila

Prima, un lavoro archiviato mentre il suo ordine era ancora in fila restava fermo anche dopo che l'ordine era uscito dalla fila, e spariva alla scadenza. Ora la pulizia lo riprende da sola: se è già fatto lo chiude, se è piccolo lo rimette in fila, se è grande lo spezza.
