import unittest
from unittest.mock import patch
from tools.research import verify_github_links


class TestResearchLinks(unittest.TestCase):

    @patch("tools.research.github_status")
    def test_verify_github_links_marks_404(self, mock_github_status):
        # Primo link -> 200, secondo link -> 404
        mock_github_status.side_effect = [200, 404]

        text = (
            "Ecco un link buono: https://github.com/user/repo\n"
            "Ecco un link rotto: https://github.com/user/broken"
        )
        result = verify_github_links(text)

        # Il link con status 200 deve restare invariato
        self.assertIn("https://github.com/user/repo", result)
        self.assertNotIn("https://github.com/user/repo [non verificato]", result)

        # Il link con status 404 deve essere marcato
        self.assertIn("https://github.com/user/broken [non verificato]", result)


if __name__ == "__main__":
    unittest.main()
