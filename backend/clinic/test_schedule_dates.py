"""Tests for Sydney calendar-day UTC boundary conversion."""

from datetime import datetime, timedelta, timezone

from django.test import SimpleTestCase


class SydneyDayBoundsTests(SimpleTestCase):
    def call_sydney_day_bounds(self, value):
        from clinic.api.schedule_dates import sydney_day_bounds

        return sydney_day_bounds(value)

    def assert_sydney_day_bounds(
        self,
        value,
        expected_start,
        expected_end,
        expected_duration,
    ):
        result = self.call_sydney_day_bounds(value)

        self.assertIsInstance(result, tuple)
        self.assertEqual(len(result), 2)
        start, end = result

        for boundary in (start, end):
            self.assertIsInstance(boundary, datetime)
            self.assertIsNotNone(boundary.tzinfo)
            self.assertIsNotNone(boundary.utcoffset())
            self.assertEqual(boundary.utcoffset(), timedelta(0))

        self.assertEqual(start, expected_start)
        self.assertEqual(end, expected_end)
        self.assertGreater(end, start)
        self.assertEqual(end - start, expected_duration)

    def test_standard_time_day_bounds(self):
        self.assert_sydney_day_bounds(
            "2027-05-05",
            datetime(2027, 5, 4, 14, 0, tzinfo=timezone.utc),
            datetime(2027, 5, 5, 14, 0, tzinfo=timezone.utc),
            timedelta(hours=24),
        )

    def test_daylight_saving_day_bounds(self):
        self.assert_sydney_day_bounds(
            "2027-01-15",
            datetime(2027, 1, 14, 13, 0, tzinfo=timezone.utc),
            datetime(2027, 1, 15, 13, 0, tzinfo=timezone.utc),
            timedelta(hours=24),
        )

    def test_daylight_saving_starts_day_has_23_hours(self):
        self.assert_sydney_day_bounds(
            "2027-10-03",
            datetime(2027, 10, 2, 14, 0, tzinfo=timezone.utc),
            datetime(2027, 10, 3, 13, 0, tzinfo=timezone.utc),
            timedelta(hours=23),
        )

    def test_daylight_saving_ends_day_has_25_hours(self):
        self.assert_sydney_day_bounds(
            "2027-04-04",
            datetime(2027, 4, 3, 13, 0, tzinfo=timezone.utc),
            datetime(2027, 4, 4, 14, 0, tzinfo=timezone.utc),
            timedelta(hours=25),
        )

    def test_leap_day_bounds(self):
        self.assert_sydney_day_bounds(
            "2028-02-29",
            datetime(2028, 2, 28, 13, 0, tzinfo=timezone.utc),
            datetime(2028, 2, 29, 13, 0, tzinfo=timezone.utc),
            timedelta(hours=24),
        )

    def test_year_boundary_bounds(self):
        self.assert_sydney_day_bounds(
            "2027-12-31",
            datetime(2027, 12, 30, 13, 0, tzinfo=timezone.utc),
            datetime(2027, 12, 31, 13, 0, tzinfo=timezone.utc),
            timedelta(hours=24),
        )

    def test_invalid_inputs_raise_value_error(self):
        invalid_values = (
            None,
            "",
            " ",
            "2027-5-5",
            "20270505",
            "05/05/2027",
            "2027/05/05",
            "2027-02-29",
            "2027-13-01",
            "2027-00-01",
            "2027-04-31",
            "2027-05-05T12:00:00",
            " 2027-05-05",
            "2027-05-05 ",
            "2027-05-05\n",
            "9999-12-31",
            20270505,
        )

        for value in invalid_values:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self.call_sydney_day_bounds(value)
