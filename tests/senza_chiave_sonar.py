"""Per le prove che fanno girare la promozione: la chiave di Sonar di chi le lancia non deve far partire letture vere (S28).

Si usa importando `setUpModule` nel foglio delle prove: unittest lo chiama prima della prima prova e alla fine rimette
l'ambiente com'era."""
import os
import unittest
from unittest import mock


def setUpModule() -> None:
    ambiente = mock.patch.dict(os.environ)
    ambiente.start()
    unittest.addModuleCleanup(ambiente.stop)
    os.environ.pop("SONAR_TOKEN", None)
