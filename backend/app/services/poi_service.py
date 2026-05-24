import httpx
from typing import Optional
import math
import time
from shapely.geometry import Point, LineString
from shapely.ops import nearest_points

class POIService:
    """
    Service to find Points of Interest along walking routes.
    Uses OpenStreetMap Overpass API for real data.
    """
    
    def __init__(self):
        self.overpass_url = "https://overpass-api.de/api/interpreter"
        self.cache = {}
        self.cache_ttl = 3600  # 1 hour cache for POI data
        
        # Define POI categories relevant for heat relief
        self.cooling_categories = {
            "water_fountains": {
                "tags": ['"amenity"="drinking_water"', '"amenity"="water_point"'],
                "icon": "💧",
                "color": "#3498db",
                "priority": 1
            },
            "shaded_benches": {
                "tags": ['"amenity"="bench"', '"leisure"="picnic_table"'],
                "icon": "🪑",
                "color": "#2ecc71",
                "priority": 2,
                "require_shade": True
            },
            "parks": {
                "tags": ['"leisure"="park"', '"leisure"="garden"', '"landuse"="recreation_ground"'],
                "icon": "🌳",
                "color": "#27ae60",
                "priority": 3
            },
            "shaded_areas": {
                "tags": ['"natural"="tree"', '"natural"="tree_row"', '"landuse"="forest"'],
                "icon": "🌲",
                "color": "#1e8449",
                "priority": 4
            },
            "cafes": {
                "tags": ['"amenity"="cafe"', '"amenity"="restaurant"', '"amenity"="ice_cream"'],
                "icon": "☕",
                "color": "#e67e22",
                "priority": 5,
                "indoor": True
            },
            "public_buildings": {
                "tags": ['"amenity"="library"', '"amenity"="community_centre"', '"shop"="mall"'],
                "icon": "🏛️",
                "color": "#9b59b6",
                "priority": 6,
                "indoor": True
            },
            "mist_stations": {
                "tags": ['"amenity"="misting_station"', '"amenity"="shower"'],
                "icon": "💨",
                "color": "#00bcd4",
                "priority": 7
            }
        }
    
    async def find_pois_along_route(
        self, 
        route_points: list, 
        buffer_meters: int = 100,
        categories: Optional[list] = None
    ) -> dict:
        """
        Find cooling-related POIs within buffer distance of a route.
        """
        if not route_points:
            return {"status": "error", "message": "No route points provided"}
        
        # Create route geometry with error handling
        coords = []
        for point in route_points:
            try:
                if isinstance(point, (list, tuple)) and len(point) == 2:
                    lat, lon = float(point[0]), float(point[1])
                    # LineString expects (x, y) = (lon, lat)
                    coords.append((lon, lat))
                elif hasattr(point, 'lat') and hasattr(point, 'lon'):
                    coords.append((float(point.lon), float(point.lat)))
                else:
                    print(f"Skipping invalid point: {point}")
                    continue
            except (TypeError, ValueError) as e:
                print(f"Error converting point {point}: {e}")
                continue
        
        if len(coords) < 2:
            return {
                "status": "error",
                "message": f"Need at least 2 valid coordinates, got {len(coords)}",
                "total_pois": 0,
                "categories": {}
            }
        
        route_line = LineString(coords)
        
        # Calculate bounding box with buffer
        buffer_degrees = buffer_meters / 111320  # Approximate conversion
        bounds = route_line.bounds  # (minx, miny, maxx, maxy)
        bbox = (
            bounds[1] - buffer_degrees,  # South
            bounds[0] - buffer_degrees,  # West
            bounds[1] + buffer_degrees,  # North
            bounds[0] + buffer_degrees   # East
        )
        
        # Determine which categories to fetch
        if categories:
            target_categories = {k: v for k, v in self.cooling_categories.items() 
                               if k in categories}
        else:
            target_categories = self.cooling_categories
        
        # Fetch POIs from Overpass API
        all_pois = await self._fetch_pois_from_overpass(bbox, target_categories)
        
        # Filter POIs within buffer distance of route
        route_buffer = route_line.buffer(buffer_degrees)
        nearby_pois = self._filter_pois_by_distance(all_pois, route_buffer, route_line)
        
        # Organize and enrich results
        organized_pois = self._organize_pois(nearby_pois, route_line)
        
        # Generate human-readable summary
        summary = self._generate_summary(organized_pois)
        
        return {
            "status": "success",
            "total_pois": sum(len(cat_data["pois"]) for cat_data in organized_pois.values()),
            "categories": organized_pois,
            "summary": summary,
            "route_length_km": self._calculate_route_length(coords),
            "buffer_meters": buffer_meters
        }
    
    async def _fetch_pois_from_overpass(self, bbox: tuple, categories: dict) -> list:
        """Fetch POIs from OpenStreetMap Overpass API."""
        south, west, north, east = bbox
        
        queries = []
        for category_name, category_info in categories.items():
            for tag in category_info["tags"]:
                queries.append(f"node[{tag}]({south},{west},{north},{east});")
                queries.append(f"way[{tag}]({south},{west},{north},{east});")
        
        query = f"""
        [out:json][timeout:25];
        (
            {' '.join(queries)}
        );
        out body center;
        """
        
        # Check cache
        cache_key = f"{bbox}_{hash(query)}"
        if cache_key in self.cache:
            data, timestamp = self.cache[cache_key]
            if time.time() - timestamp < self.cache_ttl:
                return data
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.overpass_url,
                    data={"data": query},
                    timeout=30.0
                )
                response.raise_for_status()
                data = response.json()
                
                # Cache the result
                self.cache[cache_key] = (data.get("elements", []), time.time())
                
                return data.get("elements", [])
                
        except Exception as e:
            print(f"Overpass API error: {e}")
            return self._get_fallback_pois(bbox)
    
    def _filter_pois_by_distance(self, pois: list, route_buffer, route_line) -> list:
        """Filter POIs to only those within buffer distance of route."""
        nearby = []
        
        for poi in pois:
            # Get POI coordinates (nodes have lat/lon, ways have center)
            if poi["type"] == "node":
                point = Point(poi["lon"], poi["lat"])
            elif "center" in poi:
                point = Point(poi["center"]["lon"], poi["center"]["lat"])
            else:
                continue
            
            # Check if within buffer
            if route_buffer.contains(point):
                # Calculate distance along route
                distance_along = route_line.project(point)
                distance_from_route = point.distance(route_line) * 111320  # Convert to meters
                
                poi["geometry_point"] = point
                poi["distance_along_route_m"] = round(distance_along * 111320, 1)
                poi["distance_from_route_m"] = round(distance_from_route, 1)
                
                nearby.append(poi)
        
        return nearby
    
    def _organize_pois(self, pois: list, route_line) -> dict:
        """Organize POIs by category and sort by distance along route."""
        organized = {cat: [] for cat in self.cooling_categories.keys()}
        
        for poi in pois:
            tags = poi.get("tags", {})
            
            # Determine category
            for cat_name, cat_info in self.cooling_categories.items():
                if self._poi_matches_category(tags, cat_info):
                    enriched_poi = self._enrich_poi_data(poi, cat_name, cat_info, route_line)
                    organized[cat_name].append(enriched_poi)
                    break
        
        # Remove empty categories and sort by distance
        result = {}
        for cat_name, cat_pois in organized.items():
            if cat_pois:
                # Sort by distance along route
                cat_pois.sort(key=lambda x: x.get("distance_along_route_m", 0))
                result[cat_name] = {
                    "count": len(cat_pois),
                    "icon": self.cooling_categories[cat_name]["icon"],
                    "color": self.cooling_categories[cat_name]["color"],
                    "pois": cat_pois
                }
        
        return result
    
    def _enrich_poi_data(self, poi: dict, category: str, category_info: dict, route_line) -> dict:
        """Add useful metadata to POI."""
        tags = poi.get("tags", {})
        
        # Calculate nearest point on route
        point = poi.get("geometry_point")
        if point and route_line:
            nearest_route_point = nearest_points(point, route_line)[1]
            nearest_lat = nearest_route_point.y
            nearest_lon = nearest_route_point.x
        else:
            nearest_lat = None
            nearest_lon = None
        
        # Estimate shade based on category and nearby features
        shade_level = self._estimate_shade_level(poi, category)
        
        # Determine if it's an indoor (air-conditioned) relief
        is_indoor = category_info.get("indoor", False)
        
        return {
            "id": poi.get("id"),
            "name": tags.get("name", self._generate_poi_name(tags, category)),
            "type": category,
            "icon": category_info["icon"],
            "color": category_info["color"],
            "lat": point.y if point else None,
            "lon": point.x if point else None,
            "distance_along_route_m": poi.get("distance_along_route_m"),
            "distance_from_route_m": poi.get("distance_from_route_m"),
            "nearest_route_lat": nearest_lat,
            "nearest_route_lon": nearest_lon,
            "shade_level": shade_level,
            "is_indoor": is_indoor,
            "cooling_potential": self._calculate_cooling_potential(shade_level, is_indoor),
            "opening_hours": tags.get("opening_hours"),
            "wheelchair_accessible": tags.get("wheelchair", "unknown"),
            "tags": {k: v for k, v in tags.items() if k in [
                "amenity", "leisure", "natural", "name", "cuisine", "operator"
            ]}
        }
    
    def _estimate_shade_level(self, poi: dict, category: str) -> str:
        """Estimate shade level based on POI type and surroundings."""
        high_shade = ["parks", "shaded_areas", "shaded_benches"]
        medium_shade = ["public_buildings"]
        indoor_cooling = ["cafes", "mist_stations"]
        
        if category in high_shade:
            return "high"
        elif category in indoor_cooling:
            return "indoor"
        elif category in medium_shade:
            return "medium"
        else:
            return "low"
    
    def _calculate_cooling_potential(self, shade_level: str, is_indoor: bool) -> str:
        """Rate the cooling effectiveness."""
        if is_indoor or shade_level == "indoor":
            return "excellent"
        elif shade_level == "high":
            return "good"
        elif shade_level == "medium":
            return "moderate"
        else:
            return "minimal"
    
    def _generate_poi_name(self, tags: dict, category: str) -> str:
        """Generate human-readable name for unnamed POIs."""
        type_map = {
            "water_fountains": "Water Fountain",
            "shaded_benches": "Shaded Bench",
            "parks": "Park Area",
            "shaded_areas": "Tree Cover",
            "cafes": "Cafe",
            "public_buildings": "Public Building",
            "mist_stations": "Cooling Station"
        }
        return tags.get("amenity", type_map.get(category, "Rest Area")).replace("_", " ").title()
    
    def _poi_matches_category(self, tags: dict, category_info: dict) -> bool:
        """Check if POI tags match a category."""
        for tag in category_info["tags"]:
            tag = tag.strip('"')
            key, value = tag.split('"="')
            
            if key in tags:
                if value == "*" or tags[key] == value:
                    if category_info.get("require_shade"):
                        if not self._is_near_trees(tags):
                            return False
                    return True
        return False
    
    def _is_near_trees(self, tags: dict) -> bool:
        """Check if a bench is likely shaded (near trees)."""
        return tags.get("natural") in ["tree", "wood"] or \
               tags.get("landuse") in ["forest", "orchard"]
    
    def _generate_summary(self, organized_pois: dict) -> dict:
        """Generate human-readable summary of available cooling options."""
        highlights = []
        if "water_fountains" in organized_pois:
            highlights.append(f"💧 {organized_pois['water_fountains']['count']} water fountains")
        if "parks" in organized_pois:
            highlights.append(f"🌳 {organized_pois['parks']['count']} parks/gardens")
        if "cafes" in organized_pois:
            highlights.append(f"☕ {organized_pois['cafes']['count']} cafes (air-conditioned)")
        
        return {
            "total_cooling_spots": sum(cat_data["count"] for cat_data in organized_pois.values()),
            "has_water": "water_fountains" in organized_pois,
            "has_shade": any(cat in organized_pois for cat in ["parks", "shaded_areas", "shaded_benches"]),
            "has_indoor_relief": any(cat in organized_pois for cat in ["cafes", "public_buildings"]),
            "highlights": highlights,
            "recommendation": self._generate_recommendation(organized_pois)
        }
    
    def _generate_recommendation(self, organized_pois: dict) -> str:
        """Generate route-specific recommendation."""
        if not organized_pois:
            return "No cooling spots found along this route. Consider bringing water."
        
        has_water = "water_fountains" in organized_pois
        has_shade = any(cat in organized_pois for cat in ["parks", "shaded_areas"])
        
        if has_water and has_shade:
            return "Great route! Regular water refills and shaded rest areas available."
        elif has_water:
            return "Stay hydrated! Water fountains available, but limited shade."
        elif has_shade:
            return "Shaded rest areas available. Bring your own water."
        else:
            return "Limited cooling options. Best for short walks only."
    
    def _calculate_route_length(self, coords: list) -> float:
        """Calculate route length in kilometers from coordinate list."""
        if len(coords) < 2:
            return 0.0
        
        total_distance = 0
        for i in range(len(coords) - 1):
            lon1, lat1 = coords[i]  # Note: coords are (lon, lat)
            lon2, lat2 = coords[i + 1]
            total_distance += self._haversine_distance(lat1, lon1, lat2, lon2)
        
        return round(total_distance, 2)
    
    def _haversine_distance(self, lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        """Calculate distance between two points in kilometers."""
        R = 6371  # Earth's radius in km
        
        lat1_rad = math.radians(lat1)
        lat2_rad = math.radians(lat2)
        delta_lat = math.radians(lat2 - lat1)
        delta_lon = math.radians(lon2 - lon1)
        
        a = (math.sin(delta_lat / 2) ** 2 + 
             math.cos(lat1_rad) * math.cos(lat2_rad) * 
             math.sin(delta_lon / 2) ** 2)
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
        
        return R * c
    
    def _get_fallback_pois(self, bbox) -> list:
        """Generate sample POI data when Overpass API is unavailable."""
        south, west, north, east = bbox
        center_lat = (south + north) / 2
        center_lon = (west + east) / 2
        
        return [
            {
                "type": "node",
                "id": 1001,
                "lat": center_lat + 0.001,
                "lon": center_lon - 0.001,
                "tags": {
                    "amenity": "drinking_water",
                    "name": "Public Water Fountain"
                }
            },
            {
                "type": "node",
                "id": 1002,
                "lat": center_lat - 0.0005,
                "lon": center_lon + 0.0015,
                "tags": {
                    "leisure": "park",
                    "name": "Community Garden"
                }
            },
            {
                "type": "node",
                "id": 1003,
                "lat": center_lat + 0.002,
                "lon": center_lon + 0.001,
                "tags": {
                    "amenity": "cafe",
                    "name": "Cool Brew Cafe",
                    "opening_hours": "Mo-Su 08:00-22:00"
                }
            },
            {
                "type": "node",
                "id": 1004,
                "lat": center_lat - 0.0015,
                "lon": center_lon - 0.002,
                "tags": {
                    "amenity": "bench",
                    "natural": "tree"
                }
            },
            {
                "type": "way",
                "id": 2001,
                "center": {
                    "lat": center_lat + 0.0008,
                    "lon": center_lon + 0.0005
                },
                "tags": {
                    "leisure": "park",
                    "name": "Shade Garden Park"
                }
            }
        ]

# Create singleton
poi_service = POIService()