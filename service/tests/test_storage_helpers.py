import unittest
from datetime import datetime, timedelta, timezone

from backend.auth import account_allowed
from backend.storage_helpers import Result, matches, utc_naive


class StorageHelpersTests(unittest.TestCase):
    def test_utc_naive_accepts_dates_and_text(self):
        aware = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone(timedelta(hours=1)))
        self.assertEqual(utc_naive(aware), datetime(2026, 1, 2, 2, 4, 5))
        self.assertEqual(utc_naive('2026-01-02T03:04:05Z'), datetime(2026, 1, 2, 3, 4, 5))
        self.assertEqual(utc_naive(datetime(2026, 1, 2)), datetime(2026, 1, 2))

    def test_matches_supports_the_storage_operators(self):
        document = {'_id': 'a', 'count': 2, 'date': datetime(2026, 1, 2)}
        self.assertTrue(matches(document, {'_id': 'a'}))
        self.assertFalse(matches(document, {'_id': 'b'}))
        self.assertTrue(matches(document, {'count': {'$gt': 1}}))
        self.assertFalse(matches(document, {'count': {'$ne': 2}}))
        self.assertTrue(matches(document, {'date': {'$gt': datetime(2026, 1, 1)}}))
        with self.assertRaises(ValueError):
            matches(document, {'count': {'$lt': 3}})

    def test_result_exposes_inserted_values(self):
        self.assertEqual(Result(inserted_id='x').inserted_id, 'x')


class AccountAllowedTests(unittest.TestCase):
    def test_legacy_integer_flags_are_normalized(self):
        # Instalações MySQL antigas podem guardar 0/1 em vez de booleanos.
        self.assertTrue(account_allowed({'is_active': 1, 'role': 'aluno'}))
        self.assertFalse(account_allowed({'is_active': 0, 'role': 'aluno'}))

    def test_missing_legacy_fields_keep_student_access(self):
        self.assertTrue(account_allowed({'username': 'old'}))
        self.assertFalse(account_allowed({'role': 'desconhecido'}))
        self.assertFalse(account_allowed(None))
