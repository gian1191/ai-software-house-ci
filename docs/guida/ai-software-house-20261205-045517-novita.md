# Novità per chi usa la casa (2026-12-05)

La promozione automatica da **sviluppo** a **main** ora funziona anche su GitHub Actions senza configurazione manuale.

Prima, se il ramo `sviluppo` non aveva l'autore Git impostato, l'allineamento falliva e la pull request rimaneva "in conflitto". Adesso la casa scrive da sola l'autore necessario (ci-bot) quando serve, così il passaggio a main non si blocca più.

Per te non cambia nulla: le promozioni continuano ad avvenire da sole, i file di sviluppo non vengono toccati e la cronologia resta pulita.
