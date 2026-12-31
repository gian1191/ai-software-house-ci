# Più lavori insieme, senza pestarsi i piedi

Quando due lavori toccano gli stessi file, il secondo deve rifare tutto. Ora la casa lo evita da sola:

- **Si pubblica uno alla volta.** Se un altro sta pubblicando, la pubblicazione aspetta, ti avvisa una volta sola e poi riparte da solo con la versione più nuova.
- **Si avvisa all'inizio.** Quando apri un lavoro con `tools/session_sync.sh start <tema> file1 file2`, se un altro thread tocca gli stessi file la casa dice quale thread è e cosa fare: aspettare che pubblichi lui, oppure usare file nuovi.
- **Un solo invio alla volta sul repo pubblico.** Se i controlli di un ramo sono ancora in corso, il nuovo invio aspetta la fine invece di cancellarli (un giro fermo da più di 40 minuti non lo aspetta più).
- **Avvisi corti.** Tre righe su Mac e Telegram: chi aspetta, chi sta aspettando, cosa succede dopo. Non serve fare niente.

Anche i lavori pesanti (tutte le prove, le ricerche, i video) aspettano il loro turno:

- **La fila è una sola per tutto il computer.** Anche se il progetto è copiato in due cartelle, le due copie si vedono e una aspetta l'altra. Unica eccezione: se un programma non può scrivere nella cartella della fila, conta solo i suoi lavori e lo dice.
- **Ti dice tra quanto parte,** quando lo sa, anche con il Python vecchio del Mac.
- **L'avviso «In attesa» non si mescola** con quello che scrive il lavoro.
- **Chi è già in fila non si aspetta da solo,** La fila dei lavori pesanti non si arrende: dopo 3 ore ti avvisa e continua ad aspettare. Invece l'attesa di un'altra pubblicazione, dopo circa un'ora, si ferma e chiede di riprovare.

Non c'è nessuno da svegliare: l'attesa la fanno i programmi, non Claude.
