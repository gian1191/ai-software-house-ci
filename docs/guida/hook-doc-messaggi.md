# Documentazione prima del «land» da incollare

Quando Claude ti dà un comando `land` da incollare nel Terminale, prima controlla che nel lavoro ci siano anche i due documenti: la guida in parole semplici (`docs/guida/`) e quella tecnica (`docs/architettura/`).

Se ne manca uno, il messaggio non parte: Claude vede quali file scrivere, li scrive, fa commit e poi ti rimanda il comando. Così il land non si ferma più alla fine con «manca la documentazione».

Il controllo sul commit e sul land lanciati da Claude è lo stesso di prima, ma ora usa le regole del land (un solo posto).
