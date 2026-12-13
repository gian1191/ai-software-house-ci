# Le modifiche di Claude, scritte come regole per il cloud

Scritto il 13 dicembre 2026 su richiesta di Titolare («voglio le regole anche in cloud e nel momento in cui installerò altre mod voglio che vengano portate anche come regole in cloud»).

## Perché esiste questo foglio

Le modifiche di Claude («mod») girano dove c'è Claude Code sul computer. Non girano dappertutto, e dove girano non sempre possono mostrare il loro pannello (i dettagli sono in `mods/README.md`).

Per avere lo stesso comportamento anche dove la modifica non gira, non si vede o si fa da parte, ogni modifica ha qui la sua **regola scritta a parole**. La sessione la legge e si comporta allo stesso modo, per quanto è possibile senza pannelli e senza bottoni.

**Regola per il futuro:** ogni modifica nuova nella cartella `mods/` deve avere qui sotto la sua parte, con lo stesso nome della sua cartella. Senza quella parte il lavoro non è finito: la prova `tests/test_mods_regole_cloud.py` diventa rossa.

## A chi valgono queste regole

- Valgono solo per i messaggi scritti da Titolare, a mano, in una conversazione.
- Non valgono per le istruzioni che arrivano da un'altra sessione di Claude, dal coordinatore, da un foglio d'ordine, da un controllore o da un comando automatico. Lì nessuno può rispondere alle domande e il lavoro resterebbe fermo.
- Dove la modifica vera è installata e gira (sul Mac, o in una sessione cloud con le mod installate sull'account) e ha già fatto il suo lavoro, la regola non si ripete: per esempio, un messaggio che arriva già con i quattro titoli parte subito.

---

## prompt-brief

**Cosa fa la modifica sul computer:** sui messaggi lunghi scritti alla tastiera nel Terminale fa fino a tre domande e riscrive la richiesta in quattro parti. Niente parte senza il clic su «Invia».

**La stessa cosa nel cloud, a parole:**

1. Vale per i messaggi di Titolare con più di 120 parole che chiedono un lavoro.
2. Prima di cominciare, cerca cosa manca per fare bene il lavoro: l'obiettivo, il perché, i paletti (cosa non toccare, vincoli, stile), cosa vuol dire «finito».
3. Fai al massimo tre domande, solo su quello che il messaggio non dice e che cambierebbe il risultato. Mai una domanda a cui il messaggio risponde già. Ogni domanda: italiano semplice, una cosa sola, una riga, risposta possibile in poche parole (meglio un sì o un no, o una scelta fra due). Se non manca niente di importante, nessuna domanda.
4. Poi riscrivi la richiesta in quattro parti, con questi titoli esatti:
   - `## Il lavoro`
   - `## Il perché`
   - `## I paletti`
   - `## Cosa vuol dire finito`
5. Nella riscrittura usa la voce di Titolare e tieni identico ogni dettaglio concreto: nomi di file, comandi, numeri, codice, testi citati, errori incollati. Se lui non ha detto come si capisce che è finito, scrivi «Non indicato.»
6. Mostra la riscrittura e **aspetta il suo sì** prima di cominciare. Se la corregge, vale la sua versione.

**Quando si salta e si parte subito:**

- Il messaggio ha già i quattro titoli.
- Titolare scrive «salta le domande», «parti» o simili.
- Il messaggio è lungo solo perché contiene un testo incollato (un errore, un registro, un file) e la richiesta è chiara in poche parole.

**Cosa nel cloud non si può avere:** il pannello e il bottone «Invia». Al loro posto c'è la riscrittura in chat e il «sì» scritto da Titolare.

---

## effort-auto

**Cosa fa la modifica sul computer:** per i messaggi che scrive Titolare sceglie quanto deve ragionare Claude (low, medium, high, xhigh) e dice quale ha scelto e perché. Nel Terminale cambia lo sforzo liberamente. Nell'app (scheda Code) e nei thread del progetto che girano sul Mac può solo alzarlo, per quel messaggio soltanto: lo sforzo della sessione è il minimo e non scende mai. Non fa niente per i comandi automatici, per i messaggi del coordinatore e per le sessioni aperte con lo sforzo fissato.

**La stessa cosa nel cloud, a parole:**

1. Quando Titolare chiede un lavoro nuovo, valuta quanto sforzo merita:
   - **low**: domanda veloce o richiesta semplice, senza modificare file o dati.
   - **medium**: lavoro che modifica file o dati ma piccolo e ben delimitato; spiegazioni di media difficoltà.
   - **high**: lavoro che tocca più parti, o che chiede un'indagine, la ricerca di un errore non banale, un progetto.
   - **xhigh**: lavoro lungo e delicato: modifiche grandi su molti file, sicurezza, dati, cose difficili da annullare.
   - Regola ferma: se il lavoro modifica file o dati, mai sotto medium.
2. Un messaggio corto come «ok», «vai», «fallo» prende lo sforzo del lavoro proposto subito prima: non si rivaluta.
3. Se lo sforzo giusto è **high** o **xhigh**, dillo in una riga in cima alla risposta, con il perché in sei parole al massimo. Esempio: «Sforzo consigliato: xhigh, perché tocca la sicurezza.» Per low e medium non scrivere niente.
4. **Non cambiare lo sforzo da solo.** Nel cloud lo sforzo della sessione si cambia solo quando Titolare lo chiede con parole sue. Se risponde «sì, cambialo» o nomina un livello, allora si cambia.
5. **Mai consigliare di abbassare lo sforzo.** Una sessione aperta con uno sforzo già scelto lo tiene: i thread del progetto chiedono «alto». Se la sessione ha già lo sforzo giusto o uno più alto, non scrivere la riga.

**Cosa nel cloud non si può avere:** il cambio automatico e l'avviso che compare da solo. Al loro posto c'è la riga di consiglio, e il cambio lo decide Titolare.
