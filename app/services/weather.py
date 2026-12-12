from __future__ import annotations

from dataclasses import dataclass

import aiohttp

WMO_CODES: dict[int, tuple[str, str]] = {
    0: ("☀️", "Ясно"),
    1: ("🌤", "Преимущественно ясно"),
    2: ("⛅", "Переменная облачность"),
    3: ("☁️", "Пасмурно"),
    45: ("🌫", "Туман"),
    48: ("🌫", "Изморозь"),
    51: ("🌦", "Лёгкая морось"),
    53: ("🌦", "Морось"),
    55: ("🌧", "Сильная морось"),
    61: ("🌦", "Небольшой дождь"),
    63: ("🌧", "Дождь"),
    65: ("🌧", "Сильный дождь"),
    71: ("🌨", "Небольшой снег"),
    73: ("🌨", "Снег"),
    75: ("❄️", "Сильный снег"),
    80: ("🌦", "Ливневый дождь"),
    81: ("🌧", "Сильный ливень"),
    82: ("⛈", "Очень сильный ливень"),
    95: ("⛈", "Гроза"),
    96: ("⛈", "Гроза с градом"),
    99: ("⛈", "Сильная гроза с градом"),
}


@dataclass(frozen=True, slots=True)
class WeatherReport:
    city: str
    country: str
    temperature: float
    feels_like: float
    humidity: int
    wind_speed: float
    icon: str
    description: str


async def fetch_weather(city_query: str) -> WeatherReport:
    """Получает текущую погоду через бесплатный Open-Meteo API (без ключа)."""
    query = city_query.strip()
    if not query:
        raise ValueError("Укажи название города.")

    timeout = aiohttp.ClientTimeout(total=15)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": query, "count": 1, "language": "ru", "format": "json"},
        ) as geo_resp:
            geo_resp.raise_for_status()
            geo_data = await geo_resp.json()

        results = geo_data.get("results") or []
        if not results:
            raise LookupError(f"Город «{query}» не найден. Попробуй другое написание.")

        place = results[0]
        lat = place["latitude"]
        lon = place["longitude"]
        city_name = place.get("name", query)
        country = place.get("country", "")

        async with session.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m",
                "wind_speed_unit": "ms",
                "timezone": "auto",
            },
        ) as weather_resp:
            weather_resp.raise_for_status()
            weather_data = await weather_resp.json()

    current = weather_data.get("current", {})
    code = int(current.get("weather_code", 0))
    icon, description = WMO_CODES.get(code, ("🌡", "Без описания"))

    return WeatherReport(
        city=city_name,
        country=country,
        temperature=float(current.get("temperature_2m", 0.0)),
        feels_like=float(current.get("apparent_temperature", 0.0)),
        humidity=int(current.get("relative_humidity_2m", 0)),
        wind_speed=float(current.get("wind_speed_10m", 0.0)),
        icon=icon,
        description=description,
    )
