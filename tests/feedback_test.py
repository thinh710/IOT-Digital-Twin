import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from feedback.app import create_app


class FeedbackTest(unittest.TestCase):
    def test_submission_persists_and_expires_without_exposing_individual_votes(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / 'test.sqlite3'
            app = create_app(database, 'https://example.test/gop-y', 'https://dashboard.test')
            browser = app.test_client()
            self.assertEqual(browser.get('/').status_code, 200)
            self.assertIn(b'<svg', browser.get('/qr.svg').data)
            self.assertEqual(browser.post('/api/feedback', json={'zone': True, 'issue': 'heat'}).status_code, 400)
            self.assertEqual(browser.post('/api/feedback', json={'zone': 4, 'issue': 'other'}).status_code, 400)
            with patch('feedback.app.time.time', return_value=1_790_000_000):
                vote = {'zone': 2, 'issue': 'glare'}
                self.assertFalse(browser.post('/api/feedback', json=vote).json['duplicate'])
                self.assertTrue(browser.post('/api/feedback', json=vote).json['duplicate'])
                other = app.test_client()
                self.assertFalse(other.post('/api/feedback', json=vote).json['duplicate'])
                reopened = create_app(database, dashboard_url='https://dashboard.test').test_client()
                response = reopened.get('/api/summary', headers={'Origin': 'https://dashboard.test'})
                self.assertEqual(response.headers['Access-Control-Allow-Origin'], 'https://dashboard.test')
                self.assertEqual(response.json['zones']['2'], {'dark': 0, 'glare': 2, 'heat': 0})
                self.assertEqual(set(response.json), {'zones'})
            with patch('feedback.app.time.time', return_value=1_790_000_901):
                response = browser.get('/api/summary', headers={'Origin': 'https://other.test'})
                self.assertEqual(response.json['zones']['2']['glare'], 0)
                self.assertNotIn('Access-Control-Allow-Origin', response.headers)

    def test_qr_03_all_zones_and_types_and_invalid_payloads(self):
        with tempfile.TemporaryDirectory() as directory:
            client = create_app(Path(directory) / 'test.sqlite3').test_client()
            for zone in (0, 5, '2', 2.5, None, True):
                with self.subTest(zone=zone):
                    self.assertEqual(client.post('/api/feedback', json={'zone': zone, 'issue': 'glare'}).status_code, 400)
            self.assertEqual(client.post('/api/feedback', json={'zone': 2}).status_code, 400)
            self.assertEqual(client.post('/api/feedback', json=[]).status_code, 400)
            self.assertEqual(client.post('/api/feedback', data='{', content_type='application/json').status_code, 400)
            self.assertEqual(client.post('/api/feedback', data='x' * 1025, content_type='application/json').status_code, 413)
            for zone in range(1, 5):
                for issue in ('glare', 'dark', 'heat'):
                    self.assertEqual(client.post('/api/feedback', json={'zone': zone, 'issue': issue}).status_code, 200)
            self.assertEqual(client.get('/api/summary').json['zones'],
                             {str(zone): {'glare': 1, 'dark': 1, 'heat': 1} for zone in range(1, 5)})

    def test_qr_04_simultaneous_retries_on_same_browser_count_once(self):
        with tempfile.TemporaryDirectory() as directory:
            app = create_app(Path(directory) / 'test.sqlite3')
            browser = app.test_client()
            browser.post('/api/feedback', json={'zone': 1, 'issue': 'heat'})
            session = browser.get_cookie('a302_feedback').value

            def submit(_):
                client = app.test_client()
                client.set_cookie('a302_feedback', session)
                response = client.post('/api/feedback', json={'zone': 1, 'issue': 'dark'})
                self.assertEqual(response.status_code, 200)
                return response.json['duplicate']

            with ThreadPoolExecutor(max_workers=6) as pool:
                replies = list(pool.map(submit, range(6)))
            self.assertEqual(replies.count(False), 1)
            self.assertEqual(browser.get('/api/summary').json['zones']['1']['dark'], 1)

    def test_qr_05_vote_expires_at_exactly_fifteen_minutes_and_can_be_renewed(self):
        with tempfile.TemporaryDirectory() as directory:
            client = create_app(Path(directory) / 'test.sqlite3').test_client()
            vote = {'zone': 4, 'issue': 'heat'}
            with patch('feedback.app.time.time', return_value=1_790_000_000):
                self.assertFalse(client.post('/api/feedback', json=vote).json['duplicate'])
            with patch('feedback.app.time.time', return_value=1_790_000_899):
                self.assertEqual(client.get('/api/summary').json['zones']['4']['heat'], 1)
            with patch('feedback.app.time.time', return_value=1_790_000_900):
                self.assertEqual(client.get('/api/summary').json['zones']['4']['heat'], 0)
                self.assertFalse(client.post('/api/feedback', json=vote).json['duplicate'])
                self.assertEqual(client.get('/api/summary').json['zones']['4']['heat'], 1)


if __name__ == '__main__':
    unittest.main()
