#!/usr/bin/env python3
"""Test di regressione per la coda d'attesa di OfficeServer (PR 675)."""

import unittest
from tools.visual_office import OfficeServer


class TestOfficeCoda(unittest.TestCase):
    """Verifica che OfficeServer abbia una coda di richieste sufficientemente grande."""

    def test_request_queue_size(self):
        """OfficeServer.request_queue_size deve essere >= 64 (valore impostato: 128)."""
        self.assertGreaterEqual(OfficeServer.request_queue_size, 64)


if __name__ == "__main__":
    unittest.main()
