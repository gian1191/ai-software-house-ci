# Pulizia dei controlli del repo privato (7/12)

Con le Actions private spente, il verde arriva solo dalla copia pubblica. Abbiamo tolto un pezzo di codice
inutile che leggeva ancora i controlli del repo privato: nessuno lo usava. Il controllo «non rompere» ora
non scambia più una parola comune (per esempio «pronta») per l'uso di una funzione tolta.
