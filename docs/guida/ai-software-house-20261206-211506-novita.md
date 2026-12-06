# Novità per chi usa la casa — 6 dicembre 2026

Ora la casa controlla **prima di partire** se l'ordine cita file come «già esistenti» che in realtà non ci sono ancora sul ramo di lavoro.

Se l'ordine dice ad esempio «modifica tools/grande.py che esiste già» ma quel file non è presente, la casa si ferma subito e scrive:

> Prima di cominciare: l'ordine dice che questi file esistono già, ma nella versione di partenza non ci sono: tools/grande.py. Unisci prima il lavoro che li crea, poi rilancia l'ordine.

Così eviti di perdere cicli su un ordine che non può partire. Basta unire il branch che crea quei file e rilanciare lo stesso comando.
