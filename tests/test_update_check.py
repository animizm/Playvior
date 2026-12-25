"""Tests for update_check.py. No request leaves the machine."""

import unittest
from unittest import mock

import requests

import update_check


def reply(payload=None, error=None):
    """A stand-in for requests.get returning `payload`, or raising `error`."""
    response = mock.Mock()
    response.json.return_value = payload
    return mock.patch.object(update_check.requests, "get", return_value=response, side_effect=error)


class NewerReleaseTests(unittest.TestCase):
    def test_reports_a_newer_release(self):
        with reply({"tag_name": "v0.2.0"}):
            self.assertEqual(update_check.newer_release("0.1.4"), "0.2.0")

    def test_compares_numbers_rather_than_text(self):
        with reply({"tag_name": "v0.1.10"}):
            self.assertEqual(update_check.newer_release("0.1.9"), "0.1.10")

    def test_says_nothing_when_up_to_date_or_ahead(self):
        with reply({"tag_name": "v0.1.3"}):
            self.assertIsNone(update_check.newer_release("0.1.3"))
            self.assertIsNone(update_check.newer_release("0.1.4"))

    def test_says_nothing_when_offline(self):
        with reply(error=requests.ConnectionError("offline")):
            self.assertIsNone(update_check.newer_release("0.1.4"))

    def test_says_nothing_when_github_refuses(self):
        response = mock.Mock()
        response.raise_for_status.side_effect = requests.HTTPError("rate limit")
        with mock.patch.object(update_check.requests, "get", return_value=response):
            self.assertIsNone(update_check.newer_release("0.1.4"))

    def test_says_nothing_about_an_unexpected_reply(self):
        for payload in ({}, [], None, {"tag_name": "nightly"}, {"tag_name": "v1.0.0-rc1"}):
            with self.subTest(payload=payload), reply(payload):
                self.assertIsNone(update_check.newer_release("0.1.4"))


if __name__ == "__main__":
    unittest.main()
