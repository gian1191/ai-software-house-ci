# Un solo semaforo

La casa guarda un semaforo solo: quello della copia pubblica quando è accesa, altrimenti quello privato.
Se qualcuno scrive un pezzo nuovo che guarda il semaforo sbagliato, la pubblicazione si blocca da sola.

## Autenticazione SonarCloud

Il controllo del semaforo usa `tools/sonar_gate_main.py` che autentica le chiamate a SonarCloud con **Basic Auth** (`auth=(token, "")`) oppure **Bearer token** (`Authorization: Bearer <token>`). Entrambi sono metodi ufficiali.

L'header `X-Sonar-Token` **non** è supportato e non va usato.
