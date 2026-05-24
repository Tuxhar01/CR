import httpx
from typing import Optional
import time
import asyncio

class GeocodeService:
    def __init__(self):
        self.cache = {}
        self.cache_ttl = 3600  # 1 hour
        self.base_url = "https://nominatim.openstreetmap.org"
        self.user_agent = "CoolRouteApp/1.0"
        self._last_request_time = 0
    
    async def reverse_geocode(self, lat: float, lon: float) -> dict:
        """Convert coordinates to human-readable address."""
        cache_key = f"reverse_{lat:.5f}_{lon:.5f}"
        
        if cache_key in self.cache:
            data, timestamp = self.cache[cache_key]
            if time.time() - timestamp < self.cache_ttl:
                return data
        
        params = {
            "lat": lat,
            "lon": lon,
            "format": "json",
            "addressdetails": 1,
            "zoom": 18
        }
        
        headers = {"User-Agent": self.user_agent}
        
        async with httpx.AsyncClient() as client:
            try:
                await self._respect_rate_limit()
                
                response = await client.get(
                    f"{self.base_url}/reverse",
                    params=params,
                    headers=headers,
                    timeout=10.0
                )
                response.raise_for_status()
                data = response.json()
                
                if "error" in data:
                    return self._get_fallback_address(lat, lon)
                
                address = self._parse_address(data)
                self.cache[cache_key] = (address, time.time())
                return address
                
            except Exception as e:
                print(f"Reverse geocode failed: {e}")
                return self._get_fallback_address(lat, lon)
    
    async def search_address(self, query: str) -> list:
        """Forward geocode: address string to coordinates."""
        params = {
            "q": query,
            "format": "json",
            "addressdetails": 1,
            "limit": 5
        }
        
        headers = {"User-Agent": self.user_agent}
        
        async with httpx.AsyncClient() as client:
            try:
                await self._respect_rate_limit()
                
                response = await client.get(
                    f"{self.base_url}/search",
                    params=params,
                    headers=headers,
                    timeout=10.0
                )
                response.raise_for_status()
                results = response.json()
                
                return [
                    {
                        "display_name": r.get("display_name"),
                        "lat": float(r.get("lat")),
                        "lon": float(r.get("lon")),
                        "type": r.get("type"),
                        "importance": r.get("importance")
                    }
                    for r in results
                ]
            except Exception as e:
                print(f"Forward geocode failed: {e}")
                return []
    
    def _parse_address(self, data: dict) -> dict:
        """Extract meaningful address components."""
        address = data.get("address", {})
        return {
            "display_name": data.get("display_name", "Unknown location"),
            "road": address.get("road", ""),
            "suburb": address.get("suburb", ""),
            "city": address.get("city") or address.get("town") or address.get("village", ""),
            "state": address.get("state", ""),
            "country": address.get("country", ""),
            "postcode": address.get("postcode", ""),
            "formatted": f"{address.get('road', '')}, {address.get('city', address.get('town', ''))}".strip(", ")
        }
    
    def _get_fallback_address(self, lat: float, lon: float) -> dict:
        return {
            "display_name": f"Location at {lat:.4f}, {lon:.4f}",
            "formatted": f"{lat:.4f}, {lon:.4f}",
            "city": "",
            "country": ""
        }
    
    async def _respect_rate_limit(self):
        """Nominatim allows 1 request per second."""
        elapsed = time.time() - self._last_request_time
        if elapsed < 1.0:
            await asyncio.sleep(1.0 - elapsed)
        self._last_request_time = time.time()

geocode_service = GeocodeService()