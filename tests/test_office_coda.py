"""Test di regressione per la coda d'attesa di OfficeServer (PR 675)."""
import unittest
from tools.visual_office import OfficeServer


class TestOfficeCoda(unittest.TestCase):
    def test_request_queue_size(self):
        """La coda deve essere >= 64 per gestire richieste concorrenti su iPhone via Tailscale."""
        self.assertGreaterEqual(OfficeServer.request_queue_size, 64)


if __name__ == "__main__":
    unittest.main()
