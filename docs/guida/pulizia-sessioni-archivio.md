# Pulizia delle sessioni rimaste appese

Quando un lavoro della casa non viene approvato e resta lì, la pulizia lo mette da parte in sicurezza.

- Se il lavoro è già stato rifatto da un'altra parte, la vecchia prova viene archiviata (dopo tre giorni; per un rifacimento basta un giorno).
- Se è fermo da più di tre giorni, viene archiviato e, se l'ordine si può ancora rifare, torna in fila diviso in pezzi più piccoli (al massimo due per giro, e solo con meno di 5 richieste aperte).
- Se era già stato rifatto una volta, finisce nell'elenco degli scartati con il motivo.
- Se si è interrotto da poco, resta dov'è e viene segnato «da rilanciare».

Prima di togliere qualcosa viene sempre salvata una copia, controllata. La copia resta al massimo 30 giorni (se ne va prima se il suo ordine arriva in `main`, o se le copie sono troppe). Se nella cartella c'è del lavoro non salvato, la pulizia prima lo salva tutto e mette da parte la cartella senza cancellarla, poi decide come per le altre: non ti chiede più di guardare niente. Se il salvataggio non riesce, non tocca niente. Nulla viene toccato se c'è una richiesta di unione ancora aperta.

## La pulizia fa tutto in un giro

Ogni dieci minuti la pulizia prova prima la promozione da sviluppo a main (si ferma da sola se è troppo presto), poi toglie rami, richieste e cartelle che non servono più, gli ordini non pronti e le sessioni appese, e tiene `runs/` sotto il tetto. Se una parte non riesce, le altre vanno avanti.
