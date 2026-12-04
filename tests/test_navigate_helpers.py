"""Test per la funzione helper _videos_from_result in youtube_tool.navigate."""
import unittest
import sys
import os

# Aggiungi la root del progetto al path per importare youtube_tool
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from youtube_tool.navigate import _videos_from_result


class TestVideosFromResult(unittest.TestCase):
    """Test per _videos_from_result."""

    def test_result_none_returns_empty_list(self):
        """result=None restituisce lista vuota."""
        self.assertEqual(_videos_from_result(None, 5), [])

    def test_result_empty_entries_returns_empty_list(self):
        """result con entries vuoto restituisce lista vuota."""
        self.assertEqual(_videos_from_result({'entries': []}, 5), [])

    def test_max_n_videos_respected(self):
        """Al massimo n video vengono restituiti anche se ci sono più entry."""
        result = {
            'entries': [
                {'id': '1', 'title': 'Video 1'},
                {'id': '2', 'title': 'Video 2'},
                {'id': '3', 'title': 'Video 3'},
            ]
        }
        videos = _videos_from_result(result, 2)
        self.assertEqual(len(videos), 2)
        self.assertEqual(videos[0]['id'], '1')
        self.assertEqual(videos[1]['id'], '2')

    def test_none_entry_is_skipped(self):
        """Entry None vengono saltate."""
        result = {
            'entries': [
                {'id': '1', 'title': 'Video 1'},
                None,
                {'id': '3', 'title': 'Video 3'},
            ]
        }
        videos = _videos_from_result(result, 5)
        self.assertEqual(len(videos), 2)
        self.assertEqual(videos[0]['id'], '1')
        self.assertEqual(videos[1]['id'], '3')

    def test_none_entry_with_n_limit(self):
        """Entry None saltate e limite n rispettato insieme."""
        result = {
            'entries': [
                {'id': '1', 'title': 'Video 1'},
                None,
                {'id': '3', 'title': 'Video 3'},
                {'id': '4', 'title': 'Video 4'},
            ]
        }
        videos = _videos_from_result(result, 2)
        self.assertEqual(len(videos), 2)
        self.assertEqual(videos[0]['id'], '1')
        self.assertEqual(videos[1]['id'], '3')

    def test_all_expected_fields_present(self):
        """Tutti i campi attesi sono presenti nel dizionario restituito."""
        result = {
            'entries': [
                {
                    'id': 'abc123',
                    'title': 'Test Video',
                    'channel': 'Test Channel',
                    'uploader': 'Fallback Uploader',
                    'duration': 120,
                    'view_count': 1000,
                }
            ]
        }
        videos = _videos_from_result(result, 1)
        self.assertEqual(len(videos), 1)
        video = videos[0]
        self.assertIn('id', video)
        self.assertIn('title', video)
        self.assertIn('url', video)
        self.assertIn('channel', video)
        self.assertIn('duration', video)
        self.assertIn('view_count', video)
        self.assertEqual(video['id'], 'abc123')
        self.assertEqual(video['title'], 'Test Video')
        self.assertEqual(video['channel'], 'Test Channel')
        self.assertEqual(video['duration'], 120)
        self.assertEqual(video['view_count'], 1000)

    def test_url_fallback_when_missing(self):
        """url viene costruito da watch?v=<id> quando manca."""
        result = {
            'entries': [
                {'id': 'xyz789', 'title': 'No URL Video'}
            ]
        }
        videos = _videos_from_result(result, 1)
        self.assertEqual(videos[0]['url'], 'https://www.youtube.com/watch?v=xyz789')

    def test_channel_fallback_to_uploader(self):
        """channel usa uploader come fallback quando channel manca."""
        result = {
            'entries': [
                {'id': 'id1', 'title': 'Video', 'uploader': 'Uploader Name'}
            ]
        }
        videos = _videos_from_result(result, 1)
        self.assertEqual(videos[0]['channel'], 'Uploader Name')

    def test_channel_prefers_channel_over_uploader(self):
        """channel preferisce channel su uploader quando entrambi presenti."""
        result = {
            'entries': [
                {'id': 'id1', 'title': 'Video', 'channel': 'Real Channel', 'uploader': 'Uploader Name'}
            ]
        }
        videos = _videos_from_result(result, 1)
        self.assertEqual(videos[0]['channel'], 'Real Channel')


if __name__ == '__main__':
    unittest.main()
