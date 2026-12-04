# Il ramo sviluppo non si cancella più

Prima di cancellare un ramo, i programmi di pulizia ora controllano il nome. Se è `sviluppo`, `main` o `HEAD`, si fermano e non cancellano niente, anche se la PR di quel ramo è appena stata chiusa. Così `sviluppo` non può sparire per sbaglio.
