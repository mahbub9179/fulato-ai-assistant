"""The weather tool knows the next days too, so "what is the weather tomorrow?" has an answer."""
import io
import json
import unittest
from unittest import mock

from assistant import tools


class WeatherDays(unittest.TestCase):
    def test_tomorrow_is_in_the_answer(self):
        asked = []

        def get(url, timeout=0):
            asked.append(url)
            days = int(url.split("forecast_days=")[1]) if "forecast_days=" in url else 0
            d = {"results": [{"name": "Lisbon", "country": "Portugal", "latitude": 38.7, "longitude": -9.1}]} if "geocoding" in url else {
                "current": {"time": "2027-01-02T12:00", "temperature_2m": 14, "apparent_temperature": 12, "relative_humidity_2m": 70,
                            "precipitation": 0, "weather_code": 3, "wind_speed_10m": 9},
                "daily": {"time": [f"2027-01-0{2 + i}" for i in range(days)], "weather_code": [3, 61, 0, 0][:days],
                          "temperature_2m_max": [16, 17, 18, 19][:days], "temperature_2m_min": [9, 10, 11, 12][:days],
                          "precipitation_probability_max": [5, 80, 0, 0][:days]}}
            return io.BytesIO(json.dumps(d).encode())
        with mock.patch("urllib.request.urlopen", get):
            said = tools.get_weather("Lisbon")
        self.assertIn("Today: 9–16°C, chance of rain 5%.", said)
        self.assertIn("Tomorrow (2027-01-03):", said)
        self.assertIn("10–17°C, chance of rain 80%.", said)
        self.assertEqual(len(asked), 2)


if __name__ == "__main__":
    unittest.main()
