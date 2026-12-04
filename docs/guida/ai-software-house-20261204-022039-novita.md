# Novità per chi usa la casa: cartella ordini flessibile

La cartella che contiene la fila degli ordini (`fila.txt`) e il loro stato (`fila-stato.txt`) può ora chiamarsi in due modi:

- **Nuova**: `ordini-casa` (preferita)
- **Vecchia**: `cotti-ordini` (ancora supportata)

Il programma nuovo `tools/fila_lettura_ordini.py` sceglie da solo la cartella giusta: se trova `ordini-casa` la usa, altrimenti ripiega su `cotti-ordini`. Così puoi rinominare la cartella quando vuoi senza rompere nulla.

Per ora nessun altro programma è cambiato: questa è solo la base per i prossimi passaggi.
