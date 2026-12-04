import unittest
from tools.link_check import mark_unverified


class LinkCheckTest(unittest.TestCase):
    def test_link_200_unchanged(self):
        """Link con status 200 resta invariato."""
        def status_of(url):
            return 200

        text = "Vedi https://github.com/user/repo per dettagli."
        result = mark_unverified(text, status_of)
        self.assertEqual(result, text)

    def test_link_404_marked(self):
        """Link con status 404 viene marcato."""
        def status_of(url):
            return 404

        text = "Vedi https://github.com/user/repo per dettagli."
        expected = "Vedi https://github.com/user/repo [non verificato] per dettagli."
        result = mark_unverified(text, status_of)
        self.assertEqual(result, expected)

    def test_exception_marked(self):
        """Link che solleva eccezione viene marcato."""
        def status_of(url):
            raise ConnectionError("timeout")

        text = "Vedi https://github.com/user/repo per dettagli."
        expected = "Vedi https://github.com/user/repo [non verificato] per dettagli."
        result = mark_unverified(text, status_of)
        self.assertEqual(result, expected)

    def test_punctuation_outside_url(self):
        """Punteggiatura finale resta fuori dall'URL."""
        def status_of(url):
            return 404

        # Test con vari tipi di punteggiatura
        text = "Link: https://github.com/a/b. https://github.com/c/d, https://github.com/e/f; https://github.com/g/h:"
        expected = (
            "Link: https://github.com/a/b [non verificato]. "
            "https://github.com/c/d [non verificato], "
            "https://github.com/e/f [non verificato]; "
            "https://github.com/g/h [non verificato]:"
        )
        result = mark_unverified(text, status_of)
        self.assertEqual(result, expected)

    def test_repeated_url_checked_once(self):
        """URL ripetuto viene controllato una sola volta."""
        calls = []

        def status_of(url):
            calls.append(url)
            return 404

        text = "Vedi https://github.com/user/repo e anche https://github.com/user/repo di nuovo."
        expected = (
            "Vedi https://github.com/user/repo [non verificato] "
            "e anche https://github.com/user/repo [non verificato] di nuovo."
        )
        result = mark_unverified(text, status_of)
        self.assertEqual(result, expected)
        # L'URL deve essere controllato una sola volta
        self.assertEqual(len(calls), 1)

    def test_already_marked_not_marked_again(self):
        """URL già seguito da ' [non verificato]' non viene rimarcato."""
        def status_of(url):
            return 404

        text = "Vedi https://github.com/user/repo [non verificato] per dettagli."
        result = mark_unverified(text, status_of)
        self.assertEqual(result, text)



class TestLinkMarkdown(unittest.TestCase):
    def test_link_tra_apici_inversi_e_grassetto(self):
        from tools.link_check import mark_unverified
        visti = []

        def stato(url):
            visti.append(url)
            return 200

        testo = "- `https://github.com/a/b` e **https://github.com/c/d** e <https://github.com/e/f>"
        self.assertEqual(mark_unverified(testo, stato), testo)
        self.assertEqual(visti, ["https://github.com/a/b", "https://github.com/c/d", "https://github.com/e/f"])


if __name__ == "__main__":
    unittest.main()
