# Hook di controllo e consegne di sessione, in parole semplici

La casa ha alcuni «guardiani» che fermano le azioni rischiose prima che partano.

- **Verde pubblico**: non si apre una PR se nel testo non c'è la riga «Verde pubblico: True». Il verde vero si legge sulla copia pubblica del repo, non sulla CI privata.
- **Rete del Mac**: da una macchina nel cloud non si usano git e gh. Si passa dalla sessione sul Mac.
- **Pubblicazione (land)**: non si pubblica su sviluppo senza una prova mirata e senza il verde pubblico per lo stesso identico commit.
- **Script di pubblicazione**: devono controllare il verde, usare prove mirate e mandare una notifica sul Mac.
- **Consegne di sessione**: quando una sessione si ferma, lascia scritti l'esito, gli errori, il parere del Revisore e da dove ripartire.
