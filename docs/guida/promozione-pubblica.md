# Novità: la pubblicazione può farsi controllare dal repo copia pubblico

I minuti gratuiti dei controlli sul repository privato sono finiti. C'è un interruttore, spento di suo: da acceso, prima di scrivere in `main` la casa manda il codice nuovo (ripulito dai dati personali e ricontrollato) al repository copia pubblico, aspetta che lì prove e Sonar siano verdi, e solo allora pubblica. Se qualcosa non torna, `main` resta com'è.

Per usarlo una volta: `python -m tools.promuovi --pubblica --verifica-pubblica`. Per lasciarlo acceso: scrivere `1` in `runs/promozione-pubblica.txt`.

Quello che finisce nel repository pubblico lo può leggere chiunque: il controllo dei dati personali riconosce solo ciò che conosce.
