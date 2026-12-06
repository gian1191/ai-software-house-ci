# Novità per chi usa la casa (2026-12-06)

Ora la casa sa confrontare due analisi SonarQube e dirti **solo le segnalazioni davvero nuove** su cui lavorare.

Cosa cambia in pratica:
- Se aggiungi righe sopra a un problema noto, Sonar lo segnala su una riga diversa. La casa lo riconosce come lo stesso problema e non te lo ripresenta.
- Se lo stesso tipo di errore compare due volte nel codice nuovo e una volta in quello vecchio, te ne segnala solo una in più (conta i duplicati).
- Hai a disposizione un modulo pulito (`tools/segnalazioni_voci.py`) che puoi usare nei tuoi script o step CI per bloccare il merge quando appaiono problemi nuovi sui file che hai toccato.
