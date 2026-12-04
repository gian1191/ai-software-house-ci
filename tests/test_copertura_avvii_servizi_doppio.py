"""Le righe di avvio di avvio_servizi e rifacimento_doppio, eseguite con i loro numeri veri."""
import sys
import unittest
from pathlib import Path
from unittest import mock

RADICE = Path(__file__).resolve().parent.parent


def avvia_il_blocco_finale(nome: str, finto: mock.MagicMock) -> object:
    percorso = RADICE / nome
    righe = percorso.read_text(encoding="utf-8").splitlines(keepends=True)
    prima = next(i for i, r in enumerate(righe, 1) if r.startswith('if __name__ == "__main__"'))
    spazio = {"__name__": "__main__", "main": finto, "sys": sys}
    try:
        exec(compile("\n" * (prima - 1) + "".join(righe[prima - 1:]), str(percorso), "exec"), spazio)
    except SystemExit as uscita:
        return uscita.code
    return None


class AvviiTest(unittest.TestCase):
    def test_avvio_servizi_esce_col_codice_di_main(self):
        finto = mock.MagicMock(return_value=1)
        self.assertEqual(avvia_il_blocco_finale("tools/avvio_servizi.py", finto), 1)
        finto.assert_called_once_with()

    def test_rifacimento_doppio_passa_gli_argomenti(self):
        finto = mock.MagicMock(return_value=2)
        self.assertEqual(avvia_il_blocco_finale("tools/rifacimento_doppio.py", finto), 2)
        finto.assert_called_once_with(sys.argv)


if __name__ == "__main__":
    unittest.main()
