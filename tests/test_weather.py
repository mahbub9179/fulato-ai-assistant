"""Tests for automatic location detection and enriched live weather payloads."""
from __future__ import annotations

import unittest
from urllib.parse import urlparse
from unittest.mock import patch

from assistant import tools


class TestWeatherAutoLocation(unittest.TestCase):
    def setUp(self):
        tools._WX_CACHE.clear()
        tools._LOC_CACHE["t"] = 0.0
        tools._LOC_CACHE["data"] = None

    def test_weather_condition_mapping(self):
        self.assertEqual(tools._weather_condition(None), "clear")
        self.assertEqual(tools._weather_condition(0), "clear")
        self.assertEqual(tools._weather_condition(1), "clear")
        self.assertEqual(tools._weather_condition(2), "partly-cloudy")
        self.assertEqual(tools._weather_condition(3), "cloudy")
        self.assertEqual(tools._weather_condition(45), "fog")
        self.assertEqual(tools._weather_condition(48), "fog")
        for c in (51, 56, 61, 63, 66, 80, 82):
            self.assertEqual(tools._weather_condition(c), "rain")
        for c in (71, 75, 77, 85, 86):
            self.assertEqual(tools._weather_condition(c), "snow")
        for c in (95, 96, 99):
            self.assertEqual(tools._weather_condition(c), "storm")

    def test_detect_location_primary_and_fallback(self):
        def fake_get(url, timeout=4.0):
            host = (urlparse(url).hostname or "").lower()
            if host == "ipwho.is":
                raise RuntimeError("blocked")
            if host == "get.geojs.io":
                return {"city": "Dhaka", "country_code": "BD", "latitude": "23.8103", "longitude": "90.4125"}
            raise RuntimeError("unexpected")

        with patch.object(tools, "_http_get_json", side_effect=fake_get):
            loc = tools.detect_location()
        self.assertEqual(loc["city"], "Dhaka")
        self.assertEqual(loc["country_code"], "BD")
        self.assertAlmostEqual(loc["lat"], 23.8103)
        self.assertAlmostEqual(loc["lon"], 90.4125)

    def test_weather_now_auto_city_coords_and_cache(self):
        calls = []

        def fake_get(url, timeout=4.0):
            calls.append(url)
            host = (urlparse(url).hostname or "").lower()
            if host == "ipwho.is":
                return {"success": True, "city": "Dhaka", "country_code": "BD", "latitude": 23.81, "longitude": 90.41}
            if host == "api.bigdatacloud.net":
                return {"city": "Chattogram", "countryCode": "BD"}
            if host == "geocoding-api.open-meteo.com":
                return {"results": [{"name": "London", "country_code": "GB", "latitude": 51.5, "longitude": -0.12}]}
            if host == "api.open-meteo.com":
                return {
                    "current": {
                        "temperature_2m": 18.4,
                        "apparent_temperature": 17.6,
                        "relative_humidity_2m": 74,
                        "weather_code": 63,
                        "wind_speed_10m": 12.2,
                        "is_day": 0,
                    }
                }
            raise RuntimeError(f"unexpected url: {url}")

        with patch.object(tools, "_http_get_json", side_effect=fake_get):
            auto = tools.weather_now()
            self.assertTrue(auto["auto"])
            self.assertEqual(auto["place"], "Dhaka, BD")
            self.assertEqual(auto["temp"], 18)
            self.assertEqual(auto["condition"], "rain")
            self.assertFalse(auto["is_day"])

            # Cached call should not hit network again
            count_before = len(calls)
            auto2 = tools.weather_now()
            self.assertEqual(len(calls), count_before)
            self.assertEqual(auto2["place"], "Dhaka, BD")

            # Explicit city
            london = tools.weather_now(city="London")
            self.assertFalse(london["auto"])
            self.assertEqual(london["place"], "London, GB")

            # Explicit GPS coords with reverse geocode
            gps = tools.weather_now(lat=22.3569, lon=91.7832)
            self.assertEqual(gps["place"], "Chattogram, BD")
            self.assertEqual(gps["condition"], "rain")


if __name__ == "__main__":
    unittest.main()
