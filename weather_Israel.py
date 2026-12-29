import re
from mcp.server.fastmcp import FastMCP
from playwright.async_api import TimeoutError as PlaywrightTimeout
from playwright.async_api import async_playwright


mcp = FastMCP("weather-Israel")

FORECAST_URL = "https://www.weather2day.co.il/forecast"

_playwright = None
_browser = None
_page = None

@mcp.tool()
async def open_weather_forecast_israel() -> str:
    """Open the weather forecast page for Israel.Call this first."""
    global _playwright, _browser, _page
    if _browser is not None:
        await _browser.close()
        await _playwright.stop()

    _playwright = await async_playwright().start()
    _browser = await _playwright.chromium.launch(headless=False)
    _page = await _browser.new_page()
    await _page.goto(FORECAST_URL, wait_until="domcontentloaded")

    return "Weather forecast page for Israel is open."

@mcp.tool()
async def enter_weather_forecast_city_israel(city: str) -> str:
    """Enter a city name into the weather forecast search box for Israel.Call this after opening the forecast page.
       For Tel Aviv use 'תל אביב - יפו'.
    Args:
        city: The name of the city in Hebrew to search for.
    """
    if _page is None:
        return "Weather forecast page for Israel is not open . Open it first."

    search = _page.locator("#city_search_forecast")
    await search.click()
    await search.fill("")
    await search.press_sequentially(city, delay=100)

    return f"City '{city}' entered into the weather forecast search box for Israel.Next, select the city from the list."

@mcp.tool()
async def select_weather_forecast_city_israel() -> str:
    """Select a city from the autocomplete list for the weather forecast in Israel."""
    if _page is None:
        return "Weather forecast page for Israel is not open . Open it first."

    items = _page.locator("#city_search_forecastautocomplete-list > div")
    try:
        await items.first.wait_for(timeout=10000)
    except PlaywrightTimeout:
        return "No cities found. Please enter a valid city name in Hebrew."

    city = await _page.locator("#city_search_forecast").input_value()
    exact = items.filter(has_text=re.compile(rf"^\s*{re.escape(city)}\s*$"))

    if await exact.count() > 0:
        await exact.first.click()
    else:
        await items.first.click()

    await _page.wait_for_url(lambda url: url != FORECAST_URL, wait_until="domcontentloaded")

    return f"City selected: {_page.url}"

@mcp.tool()
async def get_weather_forecast_content_israel() -> str:
    """Get the weather forecast content for Israel.
      Rely on the current conditions and the hourly forecast. The chart numbers are unlabeled, so do not guess daily values from them.
    """
    if _page is None:
        return "Weather forecast page for Israel is not open . Open it first."

    forecast = _page.locator("#ecmwf")
    try:
        await forecast.wait_for(timeout=10000)
    except PlaywrightTimeout:
        return "Failed to load weather forecast content."
    text = await forecast.inner_text()
    lines = [line.strip() for line in text.splitlines() if line.strip()]

    return "\n".join(lines)

def main():
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
