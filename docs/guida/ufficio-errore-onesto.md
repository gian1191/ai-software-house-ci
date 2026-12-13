# Ufficio: niente frasi false quando il server sbaglia

Se il server dell'ufficio sbaglia, la pagina non sa quante sessioni Claude lavorano né chi sta pubblicando.

Prima, in quel caso, scriveva lo stesso «Nessuna sessione Claude attiva adesso» e «Nessuno sta pubblicando in questo momento». Non era vero: semplicemente non lo sapeva.

Ora, se il dato non arriva:

- all'apertura della pagina quei due punti restano vuoti;
- se prima il dato era arrivato, resta scritta l'ultima cosa vera;
- appena il server torna a rispondere bene, la pagina si aggiorna da sola.
