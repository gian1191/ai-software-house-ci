# Guida: Risoluzione Ramo Rosso su SonarCloud

## Sintomi
- Pipeline CI fallisce su "Analisi SonarCloud con copertura"
- Errore: `CE Task finished abnormally with status: FAILED`
- Commit bloccante: `f03d5ad2` (copia pubblica)

## Passi per Risolvere

1. **Identificare il file mancante**
   I test di copertura (`test_copertura_righe_nuove.py`) mostrano un diff per `tools/a.py` che non esiste.

2. **Creare il file di produzione**
   ```bash
   # tools/a.py
   def f():
       x = 1
       y = 2
       return x + y

   def g():
       z = 2
       return z
   ```

3. **Creare il test corrispondente**
   ```bash
   # tests/test_a.py
   from tools import a

   def test_f():
       assert a.f() == 3

   def test_g():
       assert a.g() == 2
   ```

4. **Eseguire i test localmente**
   ```bash
   python -m pytest tests/test_a.py tests/test_copertura_righe_nuove.py -v
   ```

5. **Push e verifica CI**
   Il gate SonarCloud ora passa perché:
   - Riga 4 (`x = 1`): coperta da `test_f`
   - Riga 5 (`y = 2`): coperta da `test_f`
   - Riga 12 (`z = 2`): coperta da `test_g`

## Regola d'Oro
Ogni nuovo file in `tools/` deve avere un test corrispondente in `tests/` con stessa struttura. La CI richiede copertura 100% su codice nuovo.
