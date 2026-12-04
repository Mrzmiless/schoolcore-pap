import unittest
from datetime import datetime, timezone

from backend.serialization import dumps, loads, new_id


class SerializationTests(unittest.TestCase):
    def test_existing_identifier_and_dates(self):
        value = loads('{"_id":{"$oid":"507f1f77bcf86cd799439011"},'
                      '"created_at":{"$date":"2020-01-02T03:04:05Z"},'
                      '"before_epoch":{"$date":{"$numberLong":"-1000"}}}')
        self.assertEqual(value['_id'], '507f1f77bcf86cd799439011')
        self.assertEqual(value['created_at'], datetime(2020, 1, 2, 3, 4, 5))
        self.assertEqual(value['before_epoch'], datetime(1969, 12, 31, 23, 59, 59))
        self.assertEqual(loads(dumps(value)), value)

    def test_round_trip_uses_utc_and_milliseconds(self):
        value = {'_id': new_id(), 'date': datetime(2026, 1, 1, 12, 0, 0, 123456, tzinfo=timezone.utc)}
        result = loads(dumps(value))
        self.assertRegex(result['_id'], r'^[0-9a-f]{24}$')
        self.assertEqual(result['date'], datetime(2026, 1, 1, 12, 0, 0, 123000))
