# Il registro della pulizia

Ogni dieci minuti la pulizia scrive nel suo registro (`runs/pulizia-automatica.log`) una riga che dice che il giro è passato, per esempio «giro pulizia: 15 fasi, 2 con novità, 0 non riuscite». Se una parte si rompe, trovi anche la riga con il motivo. Così, se non vedi righe, vuol dire che la pulizia non gira.

La pulizia ora controlla di nuovo anche se la verifica automatica di sviluppo è rossa e se la copertura delle prove peggiora, e toglie i rami locali che sono già in sviluppo.
