import unittest

from tools.sovrascrivibile import si_puo_riscrivere

LUNGO_OK = "\n".join(f"x{i} = {i}" for i in range(20)) + "\n"
LUNGO_ROTTO = "\n".join(f"x{i} = {i}" for i in range(20)) + "\ndef (:\n"


class SovrascrivibileTest(unittest.TestCase):
    def test_segnaposto_corto(self):
        self.assertTrue(si_puo_riscrivere("tools/a.py", "... content ...\n"))

    def test_file_vero_non_si_riscrive(self):
        self.assertFalse(si_puo_riscrivere("tools/a.py", LUNGO_OK))

    def test_python_rotto_si_riscrive(self):
        self.assertTrue(si_puo_riscrivere("tools/a.py", LUNGO_ROTTO))

    def test_file_lungo_non_python_non_si_riscrive(self):
        self.assertFalse(si_puo_riscrivere("README.md", LUNGO_ROTTO))


if __name__ == "__main__":
    unittest.main()
