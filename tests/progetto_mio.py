"""Per le prove che guardano altro: il progetto finto è di Titolare, quindi passano tutti i modelli finti (O47).

Si usa con `from tests.progetto_mio import setUpModule, tearDownModule`. Le prove sui modelli ammessi sono in
test_modelli_ammessi.py e non lo usano.
"""
from unittest import mock

from tools import modelli_ammessi

_finto = mock.patch.object(modelli_ammessi, "di_un_cliente", return_value=False)


def setUpModule():
    _finto.start()


def tearDownModule():
    _finto.stop()
