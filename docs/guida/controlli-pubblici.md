# Novità: la casa può leggere prove e Sonar dal repository copia pubblico

I minuti gratuiti dei controlli sul repository privato sono finiti. C'è un interruttore, spento di suo. Da acceso, prima di chiudere un lavoro e prima di unirlo in `sviluppo` la casa manda il codice (ripulito dai dati personali e ricontrollato) al repository copia pubblico e aspetta che lì prove e Sonar siano verdi. Se sono rossi non unisce. È rosso anche un lavoro che cambia il codice senza aggiornare le due guide: la frase dice quale manca. Se non si riesce a leggerli aspetta o si ferma.

Per accenderlo: scrivere `1` in `runs/controlli-pubblici.txt`. Per spegnerlo: scrivere `0`.

Attenzione: finisce in pubblico anche il codice non ancora approvato, e chiunque può leggerlo, anche dopo. Il controllo dei dati personali riconosce solo ciò che conosce. Vale solo per il progetto della casa, non per gli altri progetti.

Se il lavoro si scontra con modifiche già entrate nel ramo base (un conflitto), la sessione non viene più interrotta come per un guasto: il controllo risulta non superato, con l’elenco dei file in conflitto, e il messaggio torna a chi sviluppa come un normale giro di correzione. La casa poi unisce lei il ramo base (vedi casa-unisce-base.md).

## Il 100% anche per i lavori di sole prove

Sonar controlla quanta parte del codice nuovo è stata provata. Però non conta mai i file delle prove: per un lavoro che cambia solo quelli scrive 0%, anche se è tutto a posto.

Adesso quelle righe le conta la casa, nello stesso giro su GitHub. Ogni riga nuova deve essere partita davvero. Se ne manca anche una sola, il giro è rosso e dice quale riga è. Una prova saltata conta come riga mancante.

## Le password non finiscono nei registri

Quando una prova cade, scrive che cosa ha trovato. Se ha trovato una password vera, la password finirebbe scritta nel registro.

Adesso ci sono due difese:

1. Le prove partono senza le password vere: non le possono vedere.
2. Prima di scrivere un registro, un avviso o una richiesta, la casa copre le password. Al loro posto vedi `********`. Il resto della riga resta, così l'errore si capisce ancora.
