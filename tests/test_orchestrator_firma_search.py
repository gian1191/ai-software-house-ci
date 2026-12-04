import unittest

import orchestrator


class FirmaSearchTest(unittest.TestCase):
    def test_a_sei_errori_search_la_sessione_finisce(self):
        self.assertFalse(orchestrator.out_of_cycles({"search_errors": 5, "stalled": 0, "cycle": 1}, 3))
        self.assertTrue(orchestrator.out_of_cycles({"search_errors": 6, "stalled": 0, "cycle": 1}, 3))

    def test_senza_errori_search_come_prima(self):
        self.assertFalse(orchestrator.out_of_cycles({"stalled": 1, "cycle": 2}, 3))
        self.assertTrue(orchestrator.out_of_cycles({"stalled": 3, "cycle": 3}, 3))


if __name__ == "__main__":
    unittest.main()
