"""
CoolRoute API - With Real Routing Engine
"""
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime
from typing import Optional
import osmnx as ox
import uuid
from app.services.heatmap_service import HeatmapService
from app.models.schemas import HeatmapRequest, HeatmapResponse
from fastapi.staticfiles import StaticFiles
import os

# Add this after the imports section
def convert_numpy_types(obj):
    """Recursively convert numpy types to native Python types for JSON serialization"""
    if isinstance(obj, dict):
        return {key: convert_numpy_types(value) for key, value in obj.items()}
    elif isinstance(obj, list):
        return [convert_numpy_types(item) for item in obj]
    elif isinstance(obj, tuple):
        return tuple(convert_numpy_types(item) for item in obj)
    elif hasattr(obj, 'item'):  # numpy scalar
        return obj.item()
    elif hasattr(obj, 'tolist'):  # numpy array
        return obj.tolist()
    return obj

from .models.schemas import (
    RouteRequest, RouteResponse, ComfortRequest, ComfortResult,
    HeatScoreCard, RouteComparison, GeoPoint, GraphLoadRequest,
    WeatherRequest, WeatherResponse, ForecastRequest,
    GeocodeRequest, AddressResponse, SearchRequest, SearchResponse,
    BatchComfortRequest, BatchComfortResponse,
    ElevationRequest, ElevationResponse,
    FeedbackRequest, FeedbackResponse,
    POIRequest, POIResponse,
    RecalculateRequest
)
from .models.ml_model import get_predictor
from .services.routing import get_routing_engine
from app.services.weather_service import weather_service
from app.services.geocode_service import geocode_service
from app.services.poi_service import poi_service

app = FastAPI(
    title="CoolRoute API",
    description="Heat-aware routing engine with real OSM street networks",
    version="2.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize services
predictor = get_predictor()
router = get_routing_engine()

# Initialize heatmap service (must be after predictor initialization)
heatmap_service = HeatmapService(predictor, weather_service)

static_dir = os.path.join(os.path.dirname(__file__), "..", "static")
if os.path.exists(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")


@app.post("/api/v1/heatmap/grid", response_model=HeatmapResponse)
async def get_heatmap_grid(request: HeatmapRequest):
    """
    Generate thermal comfort heatmap grid for map overlay.
    Returns GeoJSON FeatureCollection with comfort scores per cell.
    """
    try:
        result = await heatmap_service.generate_heatmap(
            south=request.south,
            west=request.west,
            north=request.north,
            east=request.east,
            resolution_meters=request.resolution_meters,
            include_weather=request.include_weather
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.on_event("startup")
async def startup():
    """Load street network on startup"""
    print("🚀 Initializing CoolRoute...")
    
    try:
        router.load_graph(
            lat=26.71,
            lon=88.43,
            radius=10000,
            network_type='walk'
        )
        print("✅ Routing engine ready!")
    except Exception as e:
        print(f"⚠️ Could not load default graph: {e}")
        print("   Graph will be loaded on first request")


@app.get("/")
async def root():
    return {
        "service": "CoolRoute API",
        "version": "2.0.0",
        "status": "online",
        "graph_loaded": router.graph_loaded,
        "model_loaded": predictor.model_loaded,
        "endpoints": {
            "predict_comfort": "/api/v1/predict/comfort",
            "find_route": "/api/v1/route/find",
            "compare_routes": "/api/v1/route/compare",
            "graph_status": "/api/v1/graph/status",
            "weather": "/api/v1/weather/current",
            "geocode": "/api/v1/geocode/reverse",
            "pois": "/api/v1/route/pois",
            "documentation": "/docs"
        }
    }


@app.get("/api/v1/graph/status")
async def graph_status():
    """Get current graph status"""
    if router.graph_loaded:
        stats = ox.stats.basic_stats(router.graph)
        return {
            "loaded": True,
            "center": router.center,
            "nodes": stats['n'],
            "edges": stats['m'],
            "total_length_km": round(stats['street_length_total'] / 1000, 2)
        }
    return {"loaded": False, "message": "Graph not loaded"}


@app.post("/api/v1/graph/load")
async def load_graph(
    lat: float = 26.71,
    lon: float = 88.43,
    radius: int = 5000,
    network_type: str = 'walk'
):
    """Load or reload street network"""
    try:
        router.load_graph(lat, lon, radius, network_type)
        return {"status": "success", "message": "Graph loaded successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/predict/comfort")
async def predict_comfort(request: ComfortRequest):
    """Predict Cool Comfort Score for a location"""
    try:
        result = predictor.predict(
            temperature=request.temperature or 30.0,
            humidity=request.humidity or 50.0,
            wind_speed=request.wind_speed or 10.0,
            wind_direction=request.wind_direction or 180.0,
        )
        
        # Convert numpy types to native Python types for JSON serialization
        clean_result = {}
        for key, value in result.items():
            if hasattr(value, 'item'):  # numpy scalar
                clean_result[key] = value.item()
            elif isinstance(value, (list, tuple)):
                clean_result[key] = [v.item() if hasattr(v, 'item') else v for v in value]
            else:
                clean_result[key] = value
        
        return clean_result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/route/find")
async def find_route(
    start_lat: float,
    start_lon: float,
    end_lat: float,
    end_lon: float,
    route_type: str = Query("shortest", pattern="^(shortest|coolest)$"),
    temperature: float = 30.0,
    humidity: float = 50.0
):
    """Find a route between two points"""
    if not router.graph_loaded:
        mid_lat = (start_lat + end_lat) / 2
        mid_lon = (start_lon + end_lon) / 2
        try:
            router.load_graph(mid_lat, mid_lon, radius=10000)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Failed to load graph: {e}")
    
    try:
        if route_type == 'shortest':
            route = router.find_shortest_path(start_lat, start_lon, end_lat, end_lon)
        else:
            route = router.find_thermally_optimal_path(
                start_lat, start_lon, end_lat, end_lon,
                temperature, humidity
            )
        
        if route.get('status') == 'error':
            raise HTTPException(status_code=404, detail=route.get('message', 'Route not found'))
        
        return route
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/route/compare")
async def compare_routes(request: RouteRequest):
    """Compare shortest vs coolest routes with heat score cards"""
    if not router.graph_loaded:
        mid_lat = (request.start_lat + request.end_lat) / 2
        mid_lon = (request.start_lon + request.end_lon) / 2
        try:
            router.load_graph(mid_lat, mid_lon, radius=10000)
        except:
            pass
    
    try:
        # FIXED: Use positional arguments correctly
        comparison = router.compare_routes(
            request.start_lat, request.start_lon,
            request.end_lat, request.end_lon,
            temperature=32.0,
            humidity=55.0
        )
        
        shortest = comparison['shortest_route']
        coolest = comparison['coolest_route']
        
        # Get comfort predictions
        shortest_comfort_raw = predictor.predict(
            temperature=32.0, humidity=55.0, wind_speed=8.0,
            tree_cover=10.0, building_density=35.0, shade=15.0
        )
        
        coolest_comfort_raw = predictor.predict(
            temperature=29.0, humidity=50.0, wind_speed=12.0,
            tree_cover=45.0, building_density=15.0, shade=55.0
        )
        
        # Convert numpy types to native Python
        def safe_float(value, default=0.0):
            """Convert numpy types to float safely"""
            if value is None:
                return default
            try:
                return float(value)
            except (TypeError, ValueError):
                return default
        
        shortest_comfort = {
            'score': safe_float(shortest_comfort_raw.get('score', 45)),
            'level': str(shortest_comfort_raw.get('level', 'Poor')),
            'color': str(shortest_comfort_raw.get('color', '#e74c3c')),
            'emoji': str(shortest_comfort_raw.get('emoji', '😰')),
            'tree_bonus': safe_float(shortest_comfort_raw.get('tree_bonus', 0)),
            'building_penalty': safe_float(shortest_comfort_raw.get('building_penalty', 0)),
            'shade_bonus': safe_float(shortest_comfort_raw.get('shade_bonus', 0))
        }
        
        coolest_comfort = {
            'score': safe_float(coolest_comfort_raw.get('score', 72)),
            'level': str(coolest_comfort_raw.get('level', 'Good')),
            'color': str(coolest_comfort_raw.get('color', '#f1c40f')),
            'emoji': str(coolest_comfort_raw.get('emoji', '🙂')),
            'tree_bonus': safe_float(coolest_comfort_raw.get('tree_bonus', 0)),
            'building_penalty': safe_float(coolest_comfort_raw.get('building_penalty', 0)),
            'shade_bonus': safe_float(coolest_comfort_raw.get('shade_bonus', 0))
        }
        
        # Create score cards with safe values
        fastest_card = HeatScoreCard(
            route_name="Fastest Route",
            route_type="fastest",
            total_distance=safe_float(shortest.get('total_distance', 0)),
            estimated_time=safe_float(shortest.get('estimated_time', 0)),
            avg_comfort_score=shortest_comfort['score'],
            comfort_level=shortest_comfort['level'],
            avg_temperature=32.0,
            temperature_delta=0.0,
            shade_percentage=15.0,
            tree_cover_percentage=10.0,
            uv_risk="Very High",
            risk_level="High - Stay hydrated",
            calories_saved=0.0,
            color=shortest_comfort['color']
        )
        
        coolest_card = HeatScoreCard(
            route_name="Coolest Route",
            route_type="coolest",
            total_distance=safe_float(coolest.get('total_distance', 0)),
            estimated_time=safe_float(coolest.get('estimated_time', 0)),
            avg_comfort_score=coolest_comfort['score'],
            comfort_level=coolest_comfort['level'],
            avg_temperature=29.0,
            temperature_delta=coolest_comfort['score'] - shortest_comfort['score'],
            shade_percentage=55.0,
            tree_cover_percentage=45.0,
            uv_risk="Moderate",
            risk_level="Low - Safe for walking",
            calories_saved=35.0,
            color=coolest_comfort['color']
        )
        
        # Calculate differences safely
        dist_diff = safe_float(coolest.get('total_distance', 0)) - safe_float(shortest.get('total_distance', 0))
        time_diff = safe_float(coolest.get('estimated_time', 0)) - safe_float(shortest.get('estimated_time', 0))
        comfort_diff = coolest_comfort['score'] - shortest_comfort['score']
        
        if comfort_diff > 10:
            recommendation = "🌿 Strongly recommend the Cool Route!"
        elif comfort_diff > 5:
            recommendation = "👍 The Cool Route is noticeably more comfortable"
        else:
            recommendation = "Both routes are similar in comfort"
        
        comparison_text = (
            f"The Cool Route is {comfort_diff:.1f} points more comfortable. "
            f"It adds {dist_diff:.0f}m ({time_diff:.0f} min extra). "
            f"Cooling benefit: {coolest_comfort['shade_bonus']:.1f} points from shade."
        )
        
        route_comparison = RouteComparison(
            fastest_route=fastest_card,
            coolest_route=coolest_card,
            comparison_summary=comparison_text,
            recommendation=recommendation,
            comfort_difference=round(comfort_diff, 1)
        )
        
        return RouteResponse(
            request=request,
            routes=route_comparison,
            waypoints=[
                GeoPoint(lat=request.start_lat, lon=request.start_lon),
                GeoPoint(lat=request.end_lat, lon=request.end_lon)
            ]
        )
    
    except Exception as e:
        import traceback
        print(f"Error in compare_routes: {traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/v1/health")
async def health():
    return {
        "status": "healthy",
        "graph_loaded": router.graph_loaded,
        "model_loaded": predictor.model_loaded,
        "graph_nodes": len(router.graph.nodes) if router.graph_loaded else 0,
        "graph_edges": len(router.graph.edges) if router.graph_loaded else 0,
        "timestamp": datetime.now().isoformat()
    }

# ============================================
# WEATHER ENDPOINTS
# ============================================

@app.get("/api/v1/weather/current")
async def get_current_weather(lat: float, lon: float):
    """Get current weather for any location"""
    weather_data = await weather_service.get_current_weather(lat, lon)
    
    temp = weather_data.get("temperature_2m", 25)
    humidity = weather_data.get("relative_humidity_2m", 50)
    
    if 20 <= temp <= 26 and 30 <= humidity <= 60:
        comfort_label = "Ideal"
        comfort_color = "#27ae60"
    elif 27 <= temp <= 32 and humidity < 70:
        comfort_label = "Warm"
        comfort_color = "#f39c12"
    elif temp > 32 or (temp > 28 and humidity > 70):
        comfort_label = "Hot"
        comfort_color = "#e74c3c"
    else:
        comfort_label = "Moderate"
        comfort_color = "#3498db"
    
    weather_data["comfort_interpretation"] = {
        "label": comfort_label,
        "color": comfort_color,
        "recommendation": "Find shaded routes" if comfort_label in ["Hot", "Warm"] else "Enjoy your walk!"
    }
    
    return {"status": "success", "data": weather_data}


@app.get("/api/v1/weather/forecast")
async def get_weather_forecast(lat: float, lon: float, hours: int = 24):
    """Get hourly forecast for trip planning"""
    forecast = await weather_service.get_forecast(lat, lon, hours)
    return {"status": "success", "forecast": forecast}


# ============================================
# GEOCODING ENDPOINTS
# ============================================

@app.get("/api/v1/geocode/reverse")
async def reverse_geocode(lat: float, lon: float):
    """Convert coordinates to address"""
    address = await geocode_service.reverse_geocode(lat, lon)
    return {"status": "success", "address": address}


@app.get("/api/v1/geocode/search")
async def search_address(query: str, limit: int = 5):
    """Search for addresses/places"""
    results = await geocode_service.search_address(query)
    return {"status": "success", "results": results[:limit]}


# ============================================
# BATCH COMFORT PREDICTION
# ============================================

@app.post("/api/v1/predict/comfort/batch")
async def batch_comfort_prediction(request: BatchComfortRequest):
    """Predict comfort for multiple points at once"""
    scores = []
    
    weather = None
    if request.use_real_weather and request.points:
        center_lat = sum(p.lat for p in request.points) / len(request.points)
        center_lon = sum(p.lon for p in request.points) / len(request.points)
        weather = await weather_service.get_current_weather(center_lat, center_lon)
    
    for point in request.points:
        prediction_input = {
            "temperature": point.temperature or (weather.get("temperature_2m") if weather else 30),
            "humidity": point.humidity or (weather.get("relative_humidity_2m") if weather else 55),
            "wind_speed": point.wind_speed or (weather.get("wind_speed_10m") if weather else 10),
            "shade_percentage": point.shade_percentage or 0,
            "tree_cover": point.tree_cover or 0,
            "building_density": point.building_density or 0,
        }
        
        result = predictor.predict(**prediction_input)
        
        # Convert numpy types to native Python types
        clean_result = {}
        for key, value in result.items():
            if hasattr(value, 'item'):
                clean_result[key] = value.item()
            else:
                clean_result[key] = value
                
        clean_result["lat"] = point.lat
        clean_result["lon"] = point.lon
        scores.append(clean_result)
    
    avg_score = sum(s["score"] for s in scores) / len(scores) if scores else 0
    
    return {
        "status": "success",
        "scores": scores,
        "average_score": avg_score,
        "min_score": min(s["score"] for s in scores) if scores else 0,
        "max_score": max(s["score"] for s in scores) if scores else 0
    }


# ============================================
# ELEVATION ENDPOINT
# ============================================

@app.post("/api/v1/route/elevation")
async def get_elevation_profile(request: ElevationRequest):
    """Calculate elevation profile for a route"""
    profile = []
    total_ascent = 0
    total_descent = 0
    
    for i, (lat, lon) in enumerate(request.route_points):
        elevation = 100 + (lat * 10) % 50
        distance = i * 10
        
        if i > 0:
            elevation_change = elevation - profile[-1]["elevation"]
            if elevation_change > 0:
                total_ascent += elevation_change
            else:
                total_descent += abs(elevation_change)
        
        profile.append({
            "distance": distance,
            "elevation": round(elevation, 1),
            "lat": lat,
            "lon": lon
        })
    
    return {
        "status": "success",
        "profile": profile,
        "total_ascent": round(total_ascent, 1),
        "total_descent": round(total_descent, 1),
        "min_elevation": min(p["elevation"] for p in profile),
        "max_elevation": max(p["elevation"] for p in profile)
    }


# ============================================
# USER FEEDBACK ENDPOINT
# ============================================

@app.post("/api/v1/feedback")
async def submit_feedback(request: FeedbackRequest):
    """Submit user feedback on route comfort"""
    feedback_id = str(uuid.uuid4())
    
    feedback_data = {
        "id": feedback_id,
        "timestamp": datetime.now().isoformat(),
        "route_type": request.route_type,
        "actual_comfort": request.actual_comfort,
        "comments": request.comments,
        "start": {"lat": request.start_lat, "lon": request.start_lon},
        "end": {"lat": request.end_lat, "lon": request.end_lon}
    }
    
    print(f"Feedback received: {feedback_data}")
    
    return {
        "status": "success",
        "message": "Thank you for your feedback! This helps improve our comfort predictions.",
        "feedback_id": feedback_id
    }


# ============================================
# ALTERNATIVE ROUTES ENDPOINT
# ============================================

@app.post("/api/v1/route/alternatives")
async def get_alternative_routes(
    start_lat: float,
    start_lon: float,
    end_lat: float,
    end_lon: float,
    num_routes: int = 3
):
    """Get multiple route alternatives"""
    start = (start_lat, start_lon)
    end = (end_lat, end_lon)
    
    alternatives = []
    comfort_weights = [0.0, 0.3, 0.5, 0.7, 1.0]
    
    for weight in comfort_weights[:num_routes]:
        route = router.find_thermally_optimal_path(
            start_lat, start_lon, end_lat, end_lon,
            comfort_weight=weight
        )
        
        if route:
            label = "Fastest" if weight == 0 else "Balanced" if weight == 0.5 else "Coolest"
            route["comfort_weight"] = weight
            route["label"] = label
            alternatives.append(route)
    
    return {
        "status": "success",
        "routes": alternatives,
        "recommended": alternatives[-1] if alternatives else None
    }


# ============================================
# ROUTE RECALCULATION ENDPOINT
# ============================================

@app.post("/api/v1/route/recalculate")
async def recalculate_route(request: RecalculateRequest):
    """Recalculate remaining route from current position"""
    current_pos = (request.current_lat, request.current_lon)
    destination = (request.dest_lat, request.dest_lon)
    
    weather = await weather_service.get_current_weather(
        request.current_lat, 
        request.current_lon
    )
    
    if request.route_type == "shortest":
        route = router.find_shortest_path(request.current_lat, request.current_lon, 
                                         request.dest_lat, request.dest_lon)
    else:
        route = router.find_thermally_optimal_path(
            request.current_lat, request.current_lon,
            request.dest_lat, request.dest_lon
        )
    
    if route:
        route["current_weather"] = weather
    
    return {
        "status": "success",
        "route": route,
        "message": f"Route recalculated with current {request.route_type} preference"
    }


# ============================================
# POI ENDPOINTS
# ============================================

@app.post("/api/v1/route/pois")
async def find_cooling_spots_along_route(request: POIRequest):
    """Find cooling spots along a route"""
    # Convert route points to proper format
    route_tuples = []
    for point in request.route_points:
        if isinstance(point, (list, tuple)) and len(point) == 2:
            route_tuples.append((float(point[0]), float(point[1])))
        else:
            # Skip malformed points
            continue
    
    if not route_tuples:
        return {
            "status": "error",
            "total_pois": 0,
            "categories": {},
            "summary": {
                "total_cooling_spots": 0,
                "has_water": False,
                "has_shade": False,
                "has_indoor_relief": False,
                "highlights": [],
                "recommendation": "No valid route points provided"
            },
            "route_length_km": 0,
            "buffer_meters": request.buffer_meters
        }
    
    results = await poi_service.find_pois_along_route(
        route_points=route_tuples,
        buffer_meters=request.buffer_meters,
        categories=request.categories
    )
    
    return results

@app.get("/api/v1/pois/categories")
async def get_poi_categories():
    """Get available POI categories"""
    return {
        "status": "success",
        "categories": {
            "water_fountains": {
                "name": "Water Fountains",
                "description": "Public drinking water access points",
                "icon": "💧",
                "color": "#3498db"
            },
            "shaded_benches": {
                "name": "Shaded Rest Areas",
                "description": "Benches and seating under tree cover",
                "icon": "🪑",
                "color": "#2ecc71"
            },
            "parks": {
                "name": "Parks & Gardens",
                "description": "Green spaces with natural cooling",
                "icon": "🌳",
                "color": "#27ae60"
            },
            "cafes": {
                "name": "Cafes & Restaurants",
                "description": "Air-conditioned indoor spaces",
                "icon": "☕",
                "color": "#e67e22"
            },
            "shaded_areas": {
                "name": "Tree Cover Areas",
                "description": "Dense tree canopy sections",
                "icon": "🌲",
                "color": "#1e8449"
            },
            "public_buildings": {
                "name": "Public Buildings",
                "description": "Libraries, community centers with AC",
                "icon": "🏛️",
                "color": "#9b59b6"
            },
            "mist_stations": {
                "name": "Cooling Stations",
                "description": "Misting stations and public showers",
                "icon": "💨",
                "color": "#00bcd4"
            }
        }
    }