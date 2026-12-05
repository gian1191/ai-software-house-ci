# Test per la promozione: cosa è cambiato

Prima i test per `porta_main_in_sviluppo` erano nascosti dentro un altro test, quindi il runner non li trovava. Ora sono tre metodi separati che puoi lanciare uno a uno:

- `test_porta_main_in_sviluppo_senza_cambiare_i_file` – primo allineamento dopo una promozione
- `test_porta_main_in_sviluppo_con_commit_di_unione` – verifica che venga creato il commit di unione e che i file del ramo sviluppo restino intatti
- `test_porta_main_in_sviluppo_con_sviluppo_gia_allineato` – conferma che non si fa nulla se sviluppo è già aggiornato

Per eseguirli:
```bash
python -m unittest tests.test_promozione_allinea.PromozioneAllineaTest.test_porta_main_in_sviluppo_con_commit_di_unione -v
```

Tutti i test passano e la copertura non cala.
