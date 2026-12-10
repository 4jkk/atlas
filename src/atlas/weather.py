import json
from urllib.parse import urlencode
from urllib.request import urlopen

from atlas.config import WeatherLocation


CONDITIONS = {
    0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Fog",
    51: "Drizzle", 53: "Drizzle", 55: "Drizzle", 56: "Freezing drizzle", 57: "Freezing drizzle",
    61: "Rain", 63: "Rain", 65: "Heavy rain", 66: "Freezing rain", 67: "Freezing rain",
    71: "Snow", 73: "Snow", 75: "Heavy snow", 77: "Snow grains",
    80: "Rain showers", 81: "Rain showers", 82: "Heavy showers",
    85: "Snow showers", 86: "Snow showers", 95: "Thunderstorm",
    96: "Thunderstorm with hail", 99: "Thunderstorm with hail",
}


def current_weather(location: WeatherLocation) -> str:
    query = urlencode({
        "latitude": location.latitude,
        "longitude": location.longitude,
        "current": "temperature_2m,weather_code",
    })
    with urlopen(f"https://api.open-meteo.com/v1/forecast?{query}", timeout=8) as response:
        current = json.load(response)["current"]
    temperature = float(current["temperature_2m"])
    condition = CONDITIONS.get(current["weather_code"], "Conditions unknown")
    return f"{temperature:g} °C · {condition}"
