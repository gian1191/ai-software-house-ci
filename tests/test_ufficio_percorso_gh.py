import os
import sys
import unittest
from unittest import mock

from tools import visual_office


class AvvioTest(unittest.TestCase):
    def test_main_completa_il_path(self):
        with mock.patch.dict(os.environ, {"PATH": "/usr/bin:/bin"}), \
                mock.patch.object(sys, "argv", ["visual_office", "--demo"]), \
                mock.patch.object(visual_office, "run_demo", lambda: 0):
            visual_office.main()
            self.assertIn("/opt/homebrew/bin", os.environ["PATH"].split(os.pathsep))


if __name__ == "__main__":
    unittest.main()
