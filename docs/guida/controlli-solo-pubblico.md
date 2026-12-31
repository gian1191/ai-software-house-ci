# Spegnere le Actions del repo privato (guida semplice)

I controlli veri (test e Sonar) si guardano già nella copia pubblica. La CI del repo privato è rossa solo perché i
minuti gratuiti sono finiti, quindi, con l'interruttore della copia pubblica acceso, si può spegnere senza perdere niente.

- Prima ho provato a far finta che il privato non risponda più: verde, rosso di sviluppo e Sonar si leggono lo stesso.
- Un pezzo di codice vecchio che guarda ancora il privato non lo usava nessuno: è stato tolto il 7/12.
- Le PR restano dove sono: spegnere le Actions non le tocca.
- Per rimettere tutto com'era: riaccendere le Actions in GitHub (Settings, Actions, Enable) e mettere 0 in
  `runs/controlli-pubblici.txt`, così la casa torna a leggere i controlli del repo privato.
