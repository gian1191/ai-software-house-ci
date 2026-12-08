#!/usr/bin/env python3
"""Test di regressione per PR 675: verifica che OfficeServer abbia request_queue_size >= 64."""

import unittest
from tools.visual_office import OfficeServer


class TestOfficeCoda(unittest.TestCase):
    """Verifica che la coda d'attesa del server Office sia abbastanza grande."""

    def test_request_queue_size(self):
        """OfficeServer.request_queue_size deve essere almeno 64 (soglia di sicurezza)."""
        self.assertGreaterEqual(OfficeServer.request_queue_size, 64)


if __name__ == "__main__":
    unittest.main()
