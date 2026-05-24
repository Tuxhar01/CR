import numpy as np
from typing import Optional
import httpx
import time
from shapely.geometry import Polygon, box
from datetime import datetime
import math


def make_json_safe(obj):
    """Recursively convert numpy types to native Python for JSON serialization."""
    if isinstance(obj, dict):
        return {str(k): make_json_safe(v) for k, v in obj.items()}
    elif isinstance(obj, (list, tuple, set)):
        return [make_json_safe(i) for i in obj]
    elif isinstance(obj, (np.integer, np.int64, np.int32, np.int16, np.int8)):
        return int(obj)
    elif isinstance(obj, (np.floating, np.float64, np.float32, np.float16)):
        return float(obj)
    elif isinstance(obj, (np.bool_,)):
        return bool(obj)
    elif isinstance(obj, np.ndarray):
        return obj.tolist()
    elif hasattr(obj, 'item'):
        return obj.item()
    elif isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return 0.0
        return obj
    return obj


class HeatmapService:
    """Generates thermal comfort heat maps using real OSM data + ML model."""
    
    def __init__(self, predictor, weather_service):
        self.predictor = predictor
        self.weather_service = weather_service
        self.overpass_url = "https://overpass-api.de/api/interpreter"
        self._landuse_cache = {}
        self._cache_ttl = 3600
    
    async def generate_heatmap(
        self,
        south: float,
        west: float,
        north: float,
        east: float,
        resolution_meters: int = 100,
        include_weather: bool = True
    ) -> dict:
        """Generate thermal comfort heatmap."""
        
        # Calculate grid
        lat_resolution = float(resolution_meters) / 111320.0
        center_lat = float((south + north) / 2.0)
        lon_resolution = float(resolution_meters) / (111320.0 * math.cos(math.radians(center_lat)))
        
        lat_steps = max(2, int((north - south) / lat_resolution) + 1)
        lon_steps = max(2, int((east - west) / lon_resolution) + 1)
        
        max_cells = 600
        if lat_steps * lon_steps > max_cells:
            scale = math.sqrt(max_cells / (lat_steps * lon_steps))
            lat_steps = max(2, int(lat_steps * scale))
            lon_steps = max(2, int(lon_steps * scale))
            lat_resolution = float(north - south) / lat_steps
            lon_resolution = float(east - west) / lon_steps
        
        print(f"📐 Grid: {lat_steps}x{lon_steps} = {lat_steps*lon_steps} cells")
        
        # Fetch OSM landuse data
        print(f"🌍 Fetching OSM data...")
        landuse_polygons = await self._fetch_landuse_polygons(south, west, north, east)
        print(f"✅ Got {len(landuse_polygons)} landuse polygons")
        
        # Get weather
        weather = None
        if include_weather:
            weather = await self.weather_service.get_current_weather(center_lat, (west + east) / 2)
        
        # Base weather values - ensure all are native Python floats
        base_temp = float(weather.get("temperature_2m", 30)) if weather else 30.0
        base_humidity = float(weather.get("relative_humidity_2m", 55)) if weather else 55.0
        base_wind = float(weather.get("wind_speed_10m", 10)) if weather else 10.0
        base_wind_dir = float(weather.get("wind_direction_10m", 180)) if weather else 180.0
        base_cloud = float(weather.get("cloud_cover", 30)) if weather else 30.0
        base_apparent = float(weather.get("apparent_temperature", base_temp + 2)) if weather else base_temp + 2.0
        
        # Generate cells
        lats = np.linspace(float(south), float(north), lat_steps)
        lons = np.linspace(float(west), float(east), lon_steps)
        
        features = []
        now = datetime.now()
        
        for i in range(lat_steps - 1):
            for j in range(lon_steps - 1):
                cell_south = float(lats[i])
                cell_north = float(lats[i + 1])
                cell_west = float(lons[j])
                cell_east = float(lons[j + 1])
                
                # Create cell polygon
                cell_polygon = box(cell_west, cell_south, cell_east, cell_north)
                cell_area_deg = float((cell_north - cell_south) * (cell_east - cell_west))
                
                # Calculate environmental features
                env = self._calculate_environmental_features(cell_polygon, cell_area_deg, landuse_polygons)
                
                tree_cover = float(env["tree_cover"])
                building_density = float(env["building_density"])
                shade = float(env["shade"])
                landuse_type = str(env["landuse_type"])
                is_water = bool(env["is_water"])
                
                # Adjust weather based on landuse
                temp_adj = float(base_temp)
                humidity_adj = float(base_humidity)
                
                if landuse_type == "forest":
                    temp_adj -= 2.5
                    humidity_adj += 8.0
                elif landuse_type == "park":
                    temp_adj -= 1.5
                    humidity_adj += 4.0
                elif landuse_type == "water":
                    temp_adj -= 4.0
                    humidity_adj += 12.0
                elif landuse_type == "building":
                    temp_adj += 2.0
                    humidity_adj -= 3.0
                elif landuse_type == "residential":
                    temp_adj += 0.8
                    humidity_adj -= 1.0
                
                humidity_adj = min(100.0, max(0.0, humidity_adj))
                
                # Predict
                try:
                    result = self.predictor.predict(
                        temperature=float(temp_adj),
                        humidity=float(humidity_adj),
                        apparent_temp=float(base_apparent + (temp_adj - base_temp)),
                        wind_speed=float(base_wind),
                        wind_direction=float(base_wind_dir),
                        diffuse_radiation=150.0,
                        direct_radiation=250.0,
                        cloud_cover=float(base_cloud),
                        tree_cover=float(tree_cover),
                        building_density=float(building_density),
                        shade=float(shade),
                        timestamp=now
                    )
                    
                    comfort_score = float(result.get("score", 50))
                    comfort_level = str(result.get("level", "Moderate"))
                    tree_bonus = float(result.get("tree_bonus", 0))
                    building_penalty = float(result.get("building_penalty", 0))
                    shade_bonus = float(result.get("shade_bonus", 0))
                    
                except Exception as e:
                    comfort_score = 50.0
                    comfort_level = "Moderate"
                    tree_bonus = 0.0
                    building_penalty = 0.0
                    shade_bonus = 0.0
                
                # Build feature - all values are native Python types
                feature = {
                    "type": "Feature",
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[
                            [cell_west, cell_south],
                            [cell_east, cell_south],
                            [cell_east, cell_north],
                            [cell_west, cell_north],
                            [cell_west, cell_south]
                        ]]
                    },
                    "properties": {
                        "comfort_score": round(comfort_score, 1),
                        "comfort_level": comfort_level,
                        "temperature": round(temp_adj, 1),
                        "humidity": round(humidity_adj, 1),
                        "tree_cover": round(tree_cover, 1),
                        "building_density": round(building_density, 1),
                        "shade_percentage": round(shade, 1),
                        "tree_bonus": round(tree_bonus, 1),
                        "building_penalty": round(building_penalty, 1),
                        "shade_bonus": round(shade_bonus, 1),
                        "landuse_type": landuse_type,
                        "is_water": is_water,
                        "color": str(self._get_color(comfort_score)),
                        "opacity": 0.8 if is_water else 0.6
                    }
                }
                
                features.append(feature)
        
        # Calculate stats
        scores = [f["properties"]["comfort_score"] for f in features]
        
        landuse_counts = {}
        for f in features:
            lt = f["properties"]["landuse_type"]
            landuse_counts[lt] = landuse_counts.get(lt, 0) + 1
        
        # Build result
        result = {
            "type": "FeatureCollection",
            "features": features,
            "metadata": {
                "bounds": {
                    "south": float(south),
                    "west": float(west),
                    "north": float(north),
                    "east": float(east)
                },
                "resolution_meters": int(resolution_meters),
                "grid_size": f"{lat_steps-1}x{lon_steps-1}",
                "total_cells": int(len(features)),
                "weather_source": "open-meteo" if weather else "default",
                "osm_features_used": int(len(landuse_polygons)),
                "landuse_distribution": {str(k): int(v) for k, v in landuse_counts.items()},
                "timestamp": str(weather.get("timestamp", "")) if weather else "",
                "stats": {
                    "min_score": round(float(min(scores)), 1) if scores else 0.0,
                    "max_score": round(float(max(scores)), 1) if scores else 0.0,
                    "avg_score": round(float(sum(scores) / len(scores)), 1) if scores else 0.0,
                }
            }
        }
        
        # Final safety pass - convert everything to JSON-safe types
        return make_json_safe(result)
    
    def _calculate_environmental_features(self, cell_polygon, cell_area_deg, landuse_polygons) -> dict:
        """Calculate tree_cover, building_density, shade from OSM polygons."""
        
        tree_cover_pct = 0.0
        building_pct = 0.0
        water_pct = 0.0
        
        for lup in landuse_polygons:
            try:
                intersection = cell_polygon.intersection(lup["polygon"])
                if not intersection.is_empty:
                    overlap_area = float(intersection.area)
                    overlap_pct = (overlap_area / cell_area_deg) * 100.0 if cell_area_deg > 0 else 0.0
                    
                    feat_type = lup["feature_type"]
                    
                    if feat_type == "forest":
                        tree_cover_pct += overlap_pct * 0.90
                    elif feat_type == "park":
                        tree_cover_pct += overlap_pct * 0.60
                        building_pct += overlap_pct * 0.02
                    elif feat_type == "water":
                        water_pct += overlap_pct
                    elif feat_type == "building":
                        building_pct += overlap_pct * 0.80
                        tree_cover_pct += overlap_pct * 0.03
                    elif feat_type == "residential":
                        building_pct += overlap_pct * 0.45
                        tree_cover_pct += overlap_pct * 0.18
                    elif feat_type == "commercial":
                        building_pct += overlap_pct * 0.65
                        tree_cover_pct += overlap_pct * 0.05
                    elif feat_type == "farmland":
                        tree_cover_pct += overlap_pct * 0.12
                        building_pct += overlap_pct * 0.05
            except Exception:
                continue
        
        tree_cover_pct = min(100.0, tree_cover_pct)
        building_pct = min(100.0, building_pct)
        water_pct = min(100.0, water_pct)
        
        shade_pct = min(100.0, tree_cover_pct * 0.8 + building_pct * 0.3)
        
        if water_pct > 30:
            landuse_type = "water"
        elif tree_cover_pct > 40:
            landuse_type = "forest"
        elif building_pct > 30:
            landuse_type = "building"
        elif tree_cover_pct > 10:
            landuse_type = "park"
        else:
            landuse_type = "open_land"
        
        return {
            "tree_cover": float(tree_cover_pct),
            "building_density": float(building_pct),
            "shade": float(shade_pct),
            "is_water": bool(water_pct > 30),
            "water_percentage": float(water_pct),
            "landuse_type": str(landuse_type)
        }
    
    async def _fetch_landuse_polygons(self, south, west, north, east) -> list:
        """Fetch OSM landuse polygons."""
        
        cache_key = f"{float(south):.4f}_{float(west):.4f}_{float(north):.4f}_{float(east):.4f}"
        if cache_key in self._landuse_cache:
            data, timestamp = self._landuse_cache[cache_key]
            if time.time() - timestamp < self._cache_ttl:
                print(f"   Using cache ({len(data)} features)")
                return data
        
        query = f"""
[out:json][timeout:30];
(
  way["landuse"="forest"]({south},{west},{north},{east});
  way["natural"="wood"]({south},{west},{north},{east});
  way["leisure"="park"]({south},{west},{north},{east});
  way["leisure"="garden"]({south},{west},{north},{east});
  way["natural"="water"]({south},{west},{north},{east});
  way["waterway"="riverbank"]({south},{west},{north},{east});
  way["landuse"="residential"]({south},{west},{north},{east});
  way["landuse"="commercial"]({south},{west},{north},{east});
  way["landuse"="industrial"]({south},{west},{north},{east});
  way["landuse"="farmland"]({south},{west},{north},{east});
  way["landuse"="grass"]({south},{west},{north},{east});
  relation["natural"="water"]({south},{west},{north},{east});
  relation["landuse"="forest"]({south},{west},{north},{east});
);
out body geom;
"""
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.overpass_url,
                    content=query.encode('utf-8'),
                    headers={"Content-Type": "text/plain; charset=utf-8", "Accept": "application/json"},
                    timeout=35.0
                )
                
                if response.status_code != 200:
                    print(f"   ⚠️ Overpass returned {response.status_code}")
                    return self._get_fallback_polygons(south, west, north, east)
                
                data = response.json()
                elements = data.get("elements", [])
                
                polygons = []
                for elem in elements:
                    geom = elem.get("geometry", [])
                    if not geom or len(geom) < 3:
                        continue
                    
                    tags = elem.get("tags", {})
                    feature_type = self._classify_feature(tags)
                    
                    coords = []
                    for p in geom:
                        if isinstance(p, dict):
                            coords.append((float(p.get("lon", 0)), float(p.get("lat", 0))))
                        elif isinstance(p, (list, tuple)) and len(p) >= 2:
                            coords.append((float(p[0]), float(p[1])))
                    
                    if len(coords) >= 3:
                        try:
                            poly = Polygon(coords)
                            if poly.is_valid and not poly.is_empty:
                                polygons.append({
                                    "polygon": poly,
                                    "feature_type": str(feature_type),
                                    "tags": tags
                                })
                        except Exception:
                            continue
                
                self._landuse_cache[cache_key] = (polygons, time.time())
                
                if len(polygons) == 0:
                    return self._get_fallback_polygons(south, west, north, east)
                
                return polygons
                
        except Exception as e:
            print(f"   ⚠️ Error: {e}")
            return self._get_fallback_polygons(south, west, north, east)
    
    def _classify_feature(self, tags: dict) -> str:
        """Classify OSM feature."""
        natural = str(tags.get("natural", ""))
        landuse = str(tags.get("landuse", ""))
        leisure = str(tags.get("leisure", ""))
        waterway = str(tags.get("waterway", ""))
        
        if natural == "water" or waterway == "riverbank":
            return "water"
        if natural == "wood" or landuse == "forest":
            return "forest"
        if leisure in ["park", "garden"] or landuse == "grass":
            return "park"
        if landuse == "residential":
            return "residential"
        if landuse in ["commercial", "industrial"]:
            return "commercial"
        if landuse == "farmland":
            return "farmland"
        return "unknown"
    
    def _get_fallback_polygons(self, south, west, north, east) -> list:
        """Generate synthetic landuse when OSM unavailable."""
        import random
        random.seed(42)
        
        south = float(south)
        west = float(west)
        north = float(north)
        east = float(east)
        
        center_lat = (south + north) / 2.0
        center_lon = (west + east) / 2.0
        span_lat = north - south
        span_lon = east - west
        
        polygons = []
        
        # Central park
        park_size = min(span_lat, span_lon) * 0.25
        polygons.append({
            "polygon": box(center_lon - park_size, center_lat - park_size,
                          center_lon + park_size, center_lat + park_size),
            "feature_type": "park",
            "tags": {"leisure": "park"}
        })
        
        # Forest patches
        for _ in range(4):
            f_lat = south + random.random() * span_lat
            f_lon = west + random.random() * span_lon
            f_size = span_lat * 0.08
            polygons.append({
                "polygon": box(f_lon - f_size, f_lat - f_size, f_lon + f_size, f_lat + f_size),
                "feature_type": "forest",
                "tags": {"natural": "wood"}
            })
        
        # Residential blocks
        for x in range(3):
            for y in range(3):
                b_lat = south + span_lat * (0.1 + x * 0.3)
                b_lon = west + span_lon * (0.1 + y * 0.3)
                if abs(b_lat - center_lat) < park_size and abs(b_lon - center_lon) < park_size:
                    continue
                polygons.append({
                    "polygon": box(b_lon - span_lon * 0.08, b_lat - span_lat * 0.08,
                                  b_lon + span_lon * 0.08, b_lat + span_lat * 0.08),
                    "feature_type": "residential",
                    "tags": {"landuse": "residential"}
                })
        
        # Water body
        polygons.append({
            "polygon": box(west + span_lon * 0.05, south + span_lat * 0.3,
                          west + span_lon * 0.15, north - span_lat * 0.1),
            "feature_type": "water",
            "tags": {"natural": "water"}
        })
        
        return polygons
    
    def _get_color(self, score: float) -> str:
        """Map score to hex color."""
        s = float(score)
        if s >= 80:
            return "#27ae60"
        elif s >= 65:
            return "#2ecc71"
        elif s >= 50:
            return "#f1c40f"
        elif s >= 35:
            return "#e67e22"
        else:
            return "#e74c3c"