"""Contract tests for daily appointment query parameter validation."""

from urllib.parse import urlencode

from django.urls import reverse

from .test_auth_api import AuthApiTestBase

UNSUPPORTED_PARAMETER_ERROR = "Unsupported query parameter."
DATE_PARAMETER_COUNT_ERROR = "Provide exactly one date parameter."
INVALID_DATE_ERROR = "Provide a valid Sydney date in YYYY-MM-DD format."


class DailyAppointmentQueryValidationTests(AuthApiTestBase):
    """Verify invalid query parameters return the contracted 400 errors."""

    def setUp(self):
        super().setUp()
        self.login_ok(self.client, self.owner.username)

    def get_appointments(self, params=()):
        url = reverse("clinic_api:appointment-list")
        if params:
            url = f"{url}?{urlencode(list(params))}"
        return self.client.get(url, HTTP_ACCEPT="application/json")

    def assert_bad_request(self, response, expected_detail):
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertEqual(response.json(), {"detail": expected_detail})

    def test_missing_date_returns_error(self):
        response = self.get_appointments()

        self.assert_bad_request(response, DATE_PARAMETER_COUNT_ERROR)

    def test_empty_date_returns_invalid_date_error(self):
        response = self.get_appointments([("date", "")])

        self.assert_bad_request(response, INVALID_DATE_ERROR)

    def test_incorrect_date_formats_return_invalid_date_error(self):
        invalid_values = (
            "2027-5-5",
            "2027-05-5",
            "2027-5-05",
            "20270505",
            "05/05/2027",
            "2027/05/05",
            "2027-W18-3",
        )
        for value in invalid_values:
            with self.subTest(value=value):
                response = self.get_appointments([("date", value)])

                self.assert_bad_request(response, INVALID_DATE_ERROR)

    def test_invalid_calendar_dates_return_invalid_date_error(self):
        invalid_values = (
            "2027-02-29",
            "2027-02-30",
            "2027-04-31",
            "2027-13-01",
            "2027-00-01",
            "2027-05-00",
            "0000-01-01",
        )
        for value in invalid_values:
            with self.subTest(value=value):
                response = self.get_appointments([("date", value)])

                self.assert_bad_request(response, INVALID_DATE_ERROR)

    def test_datetime_and_timestamp_strings_return_invalid_date_error(self):
        invalid_values = (
            "2027-05-05T12:00:00",
            "2027-05-05T12:00:00+10:00",
            "2027-05-05T12:00:00Z",
            "2027-05-05 12:00:00",
        )
        for value in invalid_values:
            with self.subTest(value=value):
                response = self.get_appointments([("date", value)])

                self.assert_bad_request(response, INVALID_DATE_ERROR)

    def test_whitespace_in_date_returns_invalid_date_error(self):
        invalid_values = (
            " ",
            " 2027-05-05",
            "2027-05-05 ",
            "2027-05-05\n",
            "\t2027-05-05",
            "2027-05-05\r\n",
        )
        for value in invalid_values:
            with self.subTest(value=value):
                response = self.get_appointments([("date", value)])

                self.assert_bad_request(response, INVALID_DATE_ERROR)

    def test_non_ascii_digits_in_date_return_invalid_date_error(self):
        invalid_values = (
            "２０２７-０５-０５",
            "٢٠٢٧-٠٥-٠٥",
        )
        for value in invalid_values:
            with self.subTest(value=value):
                response = self.get_appointments([("date", value)])

                self.assert_bad_request(response, INVALID_DATE_ERROR)

    def test_repeated_identical_dates_return_date_parameter_error(self):
        response = self.get_appointments(
            [("date", "2027-05-05"), ("date", "2027-05-05")]
        )

        self.assert_bad_request(response, DATE_PARAMETER_COUNT_ERROR)

    def test_repeated_different_dates_return_date_parameter_error(self):
        response = self.get_appointments(
            [("date", "2027-05-05"), ("date", "2027-05-06")]
        )

        self.assert_bad_request(response, DATE_PARAMETER_COUNT_ERROR)

    def test_unsupported_query_parameters_return_unsupported_error(self):
        unsupported_params = (
            ("page", "2"),
            ("page_size", "100"),
            ("status", "Confirmed"),
            ("therapist", "OT2"),
            ("therapist_code", "OT2"),
            ("client", "C01"),
            ("room", "R1"),
            ("site", "S1"),
            ("ordering", "start"),
            ("search", "demo"),
            ("format", "json"),
            ("format", "xml"),
            ("Date", "2027-05-05"),
            ("as_of", "2027-05-05T12:00:00"),
        )
        for name, value in unsupported_params:
            with self.subTest(parameter=name, value=value):
                response = self.get_appointments(
                    [("date", "2027-05-05"), (name, value)]
                )

                self.assert_bad_request(
                    response, UNSUPPORTED_PARAMETER_ERROR
                )

    def test_unsupported_parameter_without_date_returns_unsupported_error(self):
        response = self.get_appointments([("page", "2")])

        self.assert_bad_request(response, UNSUPPORTED_PARAMETER_ERROR)

    def test_validation_error_precedence(self):
        scenarios = (
            (
                "unsupported_before_count",
                [("date", "invalid"), ("page", "2")],
                UNSUPPORTED_PARAMETER_ERROR,
            ),
            (
                "count_before_value",
                [("date", "invalid"), ("date", "2027-05-05")],
                DATE_PARAMETER_COUNT_ERROR,
            ),
            (
                "unsupported_before_count_and_value",
                [
                    ("date", "invalid"),
                    ("date", "2027-05-05"),
                    ("status", "Confirmed"),
                ],
                UNSUPPORTED_PARAMETER_ERROR,
            ),
        )
        for scenario, params, expected_detail in scenarios:
            with self.subTest(scenario=scenario):
                response = self.get_appointments(params)

                self.assert_bad_request(response, expected_detail)
