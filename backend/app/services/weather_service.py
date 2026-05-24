import httpx
from typing import Optional
import time

class WeatherService:
    def __init__(self):
        self.cache = {}
        self.cache_ttl = 600  # 10 minutes
        self.base_url = "https://api.open-meteo.com/v1/forecast"
    
    async def get_current_weather(self, lat: float, lon: float) -> dict:
        """Fetch current weather from Open-Meteo with caching."""
        cache_key = f"{lat:.4f}_{lon:.4f}"
        
        if cache_key in self.cache:
            data, timestamp = self.cache[cache_key]
            if time.time() - timestamp < self.cache_ttl:
                return data
        
        params = {
            "latitude": lat,
            "longitude": lon,
            "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m,cloud_cover,precipitation,weather_code,uv_index,apparent_temperature"
        }
        
        async with httpx.AsyncClient() as client:
            try:
                response = await client.get(self.base_url, params=params, timeout=10.0)
                response.raise_for_status()
                data = response.json()
                
                if "current" not in data:
                    return self._get_fallback_weather()
                
                current = data["current"]
                weather_data = {
                    "temperature_2m": current.get("temperature_2m"),
                    "relative_humidity_2m": current.get("relative_humidity_2m"),
                    "apparent_temperature": current.get("apparent_temperature"),
                    "wind_speed_10m": current.get("wind_speed_10m"),
                    "wind_direction_10m": current.get("wind_direction_10m"),
                    "cloud_cover": current.get("cloud_cover"),
                    "precipitation": current.get("precipitation"),
                    "weather_code": current.get("weather_code"),
                    "uv_index": current.get("uv_index"),
                    "timestamp": current.get("time"),
                    "source": "open-meteo"
                }
                
                self.cache[cache_key] = (weather_data, time.time())
                return weather_data
                
            except Exception as e:
                print(f"Weather fetch failed: {e}")
                return self._get_fallback_weather()
    
    def _get_fallback_weather(self) -> dict:
        """Return default weather if API fails."""
        return {
            "temperature_2m": 30.0,
            "relative_humidity_2m": 55.0,
            "apparent_temperature": 32.0,
            "wind_speed_10m": 8.0,
            "wind_direction_10m": 180.0,
            "cloud_cover": 40.0,
            "precipitation": 0.0,
            "weather_code": 1,
            "uv_index": 5.0,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M"),
            "source": "fallback"
        }
    
    async def get_forecast(self, lat: float, lon: float, hours: int = 24) -> dict:
        """Get hourly forecast for route planning."""
        params = {
            "latitude": lat,
            "longitude": lon,
            "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m,cloud_cover,uv_index",
            "forecast_hours": hours
        }
        
        async with httpx.AsyncClient() as client:
            try:
                response = await client.get(self.base_url, params=params, timeout=10.0)
                response.raise_for_status()
                return response.json()
            except Exception as e:
                print(f"Forecast fetch failed: {e}")
                return {"error": str(e)}

weather_service = WeatherService()