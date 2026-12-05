# Novità per chi usa la casa (2026-12-05)

**Cosa cambia**: la promozione da *sviluppo* a *main* non si blocca più sui runner automatici (GitHub Actions) per colpa di un'identità Git mancante.

**Perché succedeva**: quando la promozione finisce, lo script porta *main* dentro *sviluppo* creando un commit tecnico (`commit-tree`). Quel comando ha bisogno di sapere "chi sono" (nome ed email), ma sui runner puliti non c'è nessuna configurazione Git globale e lo script falliva.

**Ora**: lo script legge le variabili d'ambiente `GIT_AUTHOR_NAME`, `GIT_AUTHOR_EMAIL`, `GIT_COMMITTER_NAME`, `GIT_COMMITTER_EMAIL` (che il workflow imposta automaticamente) e le passa solo al comando `commit-tree`. Tutto il resto funziona come prima.

**Per te**: nessuna azione richiesta. Le promozioni continuano a succedere da sole; se prima qualcuno restava "rosso" per questo motivo, ora passa verde.
