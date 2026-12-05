# Novità per chi usa la casa — 5 dicembre 2026

L'allineamento automatico del ramo `sviluppo` con `main` dopo una promozione è ora più resistente.

Se qualcosa va storto durante quel passaggio (rete, permessi, un caso imprevisto nel codice), la promozione non si pianta più con un errore tecnico: registra solo un messaggio e prosegue. Al giro successivo ritenterà da solo.

Per te non cambia nulla: le PR `sviluppo → main` continuano a non andare in conflitto, solo che il sistema è meno fragile.
