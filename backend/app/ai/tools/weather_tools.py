from datetime import datetime, timezone

import requests
from langchain_core.tools import tool

from app.config import Config
from app.logger import logger

# Current weather at an airport from official aviation reports (METAR = observation, TAF = forecast),
# published by the Aviation Weather Center of NOAA / US National Weather Service for airports worldwide.
# Open data, no API key. The result has the same Source/URL/Updated/Authority header as the other tools,
# so the receipt check (app/ai/verifier.py) treats it as a retrieved source.

WEATHER_TOOL_NAME = "airport_weather"

def weather_page_url(icao: str) -> str:
    """Human-readable page with the same report: this is the URL the passenger sees as the source."""
    return f"https://aviationweather.gov/data/metar/?id={icao}&decoded=yes&taf=yes"

def describe_wind(report: dict) -> str:
    direction, speed, gust = report.get("wdir"), report.get("wspd"), report.get("wgst")

    if speed in (None, 0):
        return "calm"

    text = f"from {direction}° at {speed} kt" if isinstance(direction, int) else f"variable at {speed} kt"

    return text + (f", gusts {gust} kt" if gust else "")

def describe_clouds(report: dict) -> str:
    layers = report.get("clouds") or []

    if not layers:
        return report.get("cover") or "not reported"

    return ", ".join(f"{layer.get('cover')} at {layer.get('base')} ft" for layer in layers)

def format_report(report: dict, now: datetime) -> list[str]:
    observed = datetime.fromtimestamp(report["obsTime"], tz=timezone.utc)
    age = int((now - observed).total_seconds() // 60)

    return [
        f"Latest observation (METAR), observed {observed:%Y-%m-%d %H:%M} UTC, {age} min ago:",
        f"Raw: {report.get('rawOb', '')}",
        f"Temperature: {report.get('temp')} °C, dew point: {report.get('dewp')} °C",
        f"Wind: {describe_wind(report)}",
        f"Visibility: {report.get('visib')} statute miles (6+ means 10 km or more)",
        f"Clouds: {describe_clouds(report)}",
        f"Weather: {report.get('wxString') or 'no significant weather reported'}",
        f"Pressure (QNH): {report.get('altim')} hPa",
        f"Flight category: {report.get('fltCat', 'unknown')}",
        "",
        f"Forecast (TAF): {report.get('rawTaf') or 'not available'}",
    ]

@tool(WEATHER_TOOL_NAME)
def airport_weather(icao: str) -> str:
    """Current official weather at an airport: the latest METAR observation (temperature, wind, visibility,
    clouds, weather, with its observation time) and the TAF forecast.

    Use it for any question about the weather at an airport now or in the next hours
    ("What is the temperature in Košice right now?", "Is it foggy at the airport?").
    Prefer it to a web search for current weather.

    Input: the airport's 4-letter ICAO code, for example "LZKZ" for Košice, "LZIB" for Bratislava,
    "LOWW" for Vienna. If you are not sure of the ICAO code, find it first.
    The result starts with Source, URL, Updated and Authority lines: cite exactly that URL."""
    code = icao.strip().upper()

    try:
        response = requests.get(Config.AVIATION_WEATHER_API_URL,
                                params={"ids": code, "format": "json", "taf": "true", "hours": 2},
                                timeout=10)
        response.raise_for_status()
        reports = response.json() if response.content else []
    except (requests.RequestException, ValueError) as e:
        logger.error(f"Aviation weather request for {code} failed: {e!r}")
        return f"Weather service unavailable for {code}. Do not answer about the current weather from memory."

    reports = [r for r in reports if r.get("icaoId") == code and r.get("obsTime")]

    if not reports:
        return (f"No weather report for {code}. Check that it is the airport's 4-letter ICAO code; "
                "small airports may not publish METAR reports.")

    latest = max(reports, key=lambda r: r["obsTime"])
    now = datetime.now(timezone.utc)
    observed = datetime.fromtimestamp(latest["obsTime"], tz=timezone.utc)

    return "\n".join([
        f"Source: Aviation Weather Center (NOAA/NWS) — METAR and TAF for {code} ({latest.get('name', code)})",
        f"URL: {weather_page_url(code)}",
        f"Updated: {observed:%Y-%m-%d}",
        "Authority: official",
        "",
        *format_report(latest, now),
    ])
