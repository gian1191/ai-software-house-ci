"""La fase dell'archivio dà anche un destino al lavoro archiviato."""
import unittest
from pathlib import Path
from unittest import mock

from tools import archivio_destino
from tools import pulizia_sessioni_archivia as pa


class AggancioTest(unittest.TestCase):
    def test_la_fase_chiama_il_destino(self):
        with mock.patch.object(pa, "passo", return_value=["a"]) as giro, \
                mock.patch.object(archivio_destino, "passo", return_value=["b"]):
            self.assertEqual(pa.fase(Path("."), "oggi", False, None), ["a", "b"])
        self.assertTrue(callable(giro.call_args.kwargs["spezza"]))


if __name__ == "__main__":
    unittest.main()
