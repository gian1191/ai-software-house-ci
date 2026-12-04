# Far ripartire tutto da solo dopo un riavvio del Mac

Database, ChromaDB e FreeLLMAPI vivono dentro OrbStack: se OrbStack è spento, sono spenti anche loro.

## Via semplice
1. Incolla nel Terminale:
   `/Applications/OrbStack.app/Contents/MacOS/bin/orb config set app.start_at_login true`
2. Fatto: al prossimo accesso OrbStack parte da solo e riaccende i tre servizi.

## Rinforzo facoltativo (riaccende anche un contenitore fermato a mano)
1. `cp ~/Ai-Software-House/docs/avvio-servizi.plist.esempio ~/Library/LaunchAgents/com.ai-software-house.avvio-servizi.plist`
2. `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.ai-software-house.avvio-servizi.plist`
3. L'esito si legge in `runs/avvio-servizi.log`.
4. Per toglierlo: `launchctl bootout gui/$(id -u)/com.ai-software-house.avvio-servizi`

## Aprire FreeLLMAPI come un'app
1. Apri Safari su `http://localhost:3001`.
2. Menu File, poi «Aggiungi al Dock».
3. Da quel momento ha la sua icona nel Dock, come un'app.
