# Hook di controllo e consegne di sessione, in parole semplici

La casa ha alcuni «guardiani» che fermano le azioni rischiose prima che partano.

I guardiani che proteggono hanno un orologio: se dopo 8 secondi non hanno ancora deciso, fermano il comando e lo dicono con una frase chiara. Di solito rispondono in meno di un decimo di secondo. Se succede, accorcia il comando o spezzalo in due.

- **Verde pubblico**: non si apre una PR se nel testo non c'è la riga «Verde pubblico: True». Il verde vero si legge sulla copia pubblica del repo, non sulla CI privata.
- **Guide aggiornate** (`tools/hooks/documentazione.py`): quando Claude apre una richiesta di unione, o la segna pronta, il guardiano guarda se il lavoro cambia il codice. Se manca la guida tecnica o quella semplice ferma il comando e dice quale. Cosa fare: aggiorna la pagina che parla già di quel pezzo, salva e riprova. Un lavoro di sole prove o di soli documenti passa. Se il guardiano non capisce, lascia passare: poi decide il controllo sulla copia pubblica.
- **Lucchetto dei rami** (`tools/hooks/main_protetto.py`): un piccolo file impedisce di cancellare o forzare i due rami principali. Il guardiano ferma i comandi che provano a cambiarlo, toglierlo o rimetterne una versione vecchia. Leggerlo si può. Se il guardiano ti ferma mentre riprendi un altro file da un salvataggio vecchio, scrivi il nome di quel file e non tutta la cartella. Le modifiche vere al lucchetto passano da una richiesta di unione.
- **Lucchetto fuori dal progetto** (`tools/install_git_hooks.sh fuori`): è come tenere la chiave dal vicino e non dentro casa. Git usa una copia del lucchetto che non sta fra i file del progetto. Così il lucchetto resta acceso anche se il progetto torna a una versione vecchia o perde una cartella. La copia è sempre uguale a quella di `main`.
  - **Chi la mette**: solo tu, dal Terminale, con `sh tools/install_git_hooks.sh fuori`. Una sessione di Claude non può. Prima di cambiare qualcosa il programma fa una copia di scorta. Dice «acceso» solo dopo aver controllato che la copia c'è ed è giusta. Se qualcosa va storto, per esempio il disco è pieno, rimette tutto com'era e te lo dice.
  - **Chi la aggiorna**: tu, con la stessa riga. Se invece vuoi che lo faccia la casa dopo ogni pubblicazione, scrivi `fuori da-sola`. Per tornare a decidere tu ogni volta, scrivi `fuori chiedi`.
  - **Se manca o non è quella giusta**: da quel computer le sessioni non inviano più niente (si ferma ogni comando con la parola «push») e una frase ti dice la riga da lanciare. Il resto del lavoro va avanti.
  - **Se non l'hai mai messa** (per esempio nel cloud): tutto funziona come prima.
  - **Per tornare indietro**: `sh tools/install_git_hooks.sh dentro`, scritto da te nel Terminale.
- **Rete del Mac**: da una macchina nel cloud non si usano git e gh. Si passa dalla sessione sul Mac.
- **Pubblicazione (land)**: non si pubblica su sviluppo senza una prova mirata e senza il verde pubblico per lo stesso identico commit.
- **Script di pubblicazione**: devono controllare il verde, usare prove mirate e mandare una notifica sul Mac.
- **Consegne di sessione**: quando una sessione si ferma, lascia scritti l'esito, gli errori, il parere del Revisore e da dove ripartire.
- **Dati privati nei file** (`tools/hooks/dati_privati.py`): prima di scrivere o modificare un file, l'hook cerca cartelle di utente vere (sotto `/Users/` o `/home/` con un nome vero), e anche email, IP e nomi di rete privati se sul Mac c'è lo scanner del repo pubblico. Se li trova blocca e dice la riga. Cosa fare: nei test e nei documenti usa percorsi neutri, per esempio `/home/u/` al posto del percorso con il nome vero. Se il valore è voluto, scrivi il commento `privato-ok` sulla riga. Lo stesso controllo gira in `land` sulle righe nuove, e nella promozione, se lo scanner pubblico ferma, il messaggio dice subito file, riga e categoria del caso invece del solo conteggio.
