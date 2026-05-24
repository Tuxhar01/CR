from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime

# ============================================
# BASIC SCHEMAS
# ============================================

class GeoPoint(BaseModel):
    """Simple geographic point"""
    lat: float
    lon: float

class ComfortRequest(BaseModel):
    """Request for comfort prediction"""
    temperature: float = Field(..., description="Temperature in Celsius")
    humidity: float = Field(..., description="Relative humidity percentage")
    wind_speed: float = Field(0, description="Wind speed in km/h")
    wind_direction: float = Field(0, description="Wind direction in degrees")
    cloud_cover: float = Field(0, description="Cloud cover percentage")
    shade_percentage: float = Field(0, description="Shade coverage percentage")
    tree_cover: float = Field(0, description="Tree cover percentage")
    building_density: float = Field(0, description="Building density percentage")
    precipitation: float = Field(0, description="Precipitation in mm")
    weather_code: int = Field(0, description="WMO weather code")

class ComfortResult(BaseModel):
    """Comfort prediction result"""
    score: float = Field(..., description="Comfort score 0-100")
    level: str = Field(..., description="Comfort level category")
    color: str = Field(..., description="Display color hex code")
    emoji: str = Field(..., description="Comfort emoji")
    tree_bonus: float = Field(0, description="Cooling bonus from trees")
    building_penalty: float = Field(0, description="Heat penalty from buildings")
    shade_bonus: float = Field(0, description="Cooling bonus from shade")

class RouteRequest(BaseModel):
    """Request for route calculation"""
    start_lat: float = Field(..., description="Start latitude")
    start_lon: float = Field(..., description="Start longitude")
    end_lat: float = Field(..., description="End latitude")
    end_lon: float = Field(..., description="End longitude")
    route_type: str = Field("coolest", description="Route type: 'shortest' or 'coolest'")
    network_type: str = Field("walk", description="OSM network type")

class TurnByTurn(BaseModel):
    """Turn-by-turn navigation instruction"""
    step: int
    instruction: str
    street: str = ""
    distance: float
    bearing: float = 0

class RouteGeometry(BaseModel):
    """Route geometry data"""
    route_points: list[list[float]] = []  # [[lat, lon], ...]
    route_polyline: str = ""  # Encoded polyline
    turn_by_turn: list[TurnByTurn] = []
    bounds: dict[str, float] = {}
    total_distance: float = 0
    estimated_time: float = 0

class HeatScoreCard(BaseModel):
    """Detailed route comfort analysis"""
    route_name: str = ""
    route_type: str = ""
    total_distance: float = 0
    estimated_time: float = 0
    avg_comfort_score: float = 0
    comfort_level: str = ""
    comfort_color: str = ""
    comfort_emoji: str = ""
    avg_temperature: float = 0
    temperature_delta: float = 0
    shade_percentage: float = 0
    tree_cover_percentage: float = 0
    building_density: float = 0
    uv_risk: str = ""
    uv_risk_color: str = ""
    risk_level: str = ""
    risk_color: str = ""
    calories_saved: float = 0
    color: str = ""

class RouteComparison(BaseModel):
    """Side-by-side route comparison"""
    fastest_route: HeatScoreCard
    coolest_route: HeatScoreCard
    comparison_summary: str = ""
    recommendation: str = ""
    comfort_difference: float = 0

class RouteResponse(BaseModel):
    """Complete route API response"""
    status: str = "success"
    request: Optional[RouteRequest] = None
    routes: Optional[RouteComparison] = None
    waypoints: list[GeoPoint] = []
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())

class GraphLoadRequest(BaseModel):
    """Request to load street network"""
    lat: float
    lon: float
    radius: int = 5000
    network_type: str = "walk"

# ============================================
# WEATHER SCHEMAS
# ============================================

class WeatherRequest(BaseModel):
    lat: float
    lon: float

class WeatherResponse(BaseModel):
    status: str = "success"
    data: dict

class ForecastRequest(BaseModel):
    lat: float
    lon: float
    hours: int = 24

# ============================================
# GEOCODING SCHEMAS
# ============================================

class GeocodeRequest(BaseModel):
    lat: float
    lon: float

class SearchRequest(BaseModel):
    query: str
    limit: int = 5

class AddressResponse(BaseModel):
    status: str = "success"
    address: dict

class SearchResponse(BaseModel):
    status: str = "success"
    results: list

# ============================================
# BATCH PREDICTION SCHEMAS
# ============================================

class BatchPoint(BaseModel):
    lat: float
    lon: float
    temperature: Optional[float] = None
    humidity: Optional[float] = None
    wind_speed: Optional[float] = None
    shade_percentage: Optional[float] = 0
    tree_cover: Optional[float] = 0
    building_density: Optional[float] = 0

class BatchComfortRequest(BaseModel):
    points: list[BatchPoint]
    use_real_weather: bool = True

class BatchComfortResponse(BaseModel):
    status: str = "success"
    scores: list[dict]
    average_score: float
    min_score: float
    max_score: float

# ============================================
# ELEVATION SCHEMAS
# ============================================

class ElevationPoint(BaseModel):
    distance: float
    elevation: float
    lat: float
    lon: float

class ElevationRequest(BaseModel):
    route_points: list[list[float]]  # [[lat, lon], ...]

class ElevationResponse(BaseModel):
    status: str = "success"
    profile: list[dict]
    total_ascent: float
    total_descent: float
    min_elevation: float
    max_elevation: float

# ============================================
# POI SCHEMAS
# ============================================

class POIRequest(BaseModel):
    route_points: list[list[float]]  # [[lat, lon], ...]
    buffer_meters: int = 100
    categories: Optional[list[str]] = None
    include_summary: bool = True

class POIDetail(BaseModel):
    id: int
    name: str
    type: str
    icon: str
    color: str
    lat: float
    lon: float
    distance_along_route_m: float
    distance_from_route_m: float
    nearest_route_lat: float
    nearest_route_lon: float
    shade_level: str
    is_indoor: bool
    cooling_potential: str
    opening_hours: Optional[str] = None
    wheelchair_accessible: str = "unknown"
    tags: dict = {}

class POICategory(BaseModel):
    count: int
    icon: str
    color: str
    pois: list[POIDetail]

class POISummary(BaseModel):
    total_cooling_spots: int
    has_water: bool
    has_shade: bool
    has_indoor_relief: bool
    highlights: list[str]
    recommendation: str

class POIResponse(BaseModel):
    status: str
    total_pois: int
    categories: dict[str, POICategory]
    summary: POISummary
    route_length_km: float
    buffer_meters: int

# ============================================
# FEEDBACK SCHEMAS
# ============================================

class HotSegment(BaseModel):
    lat: float
    lon: float
    discomfort_level: int  # 1-5

class FeedbackRequest(BaseModel):
    route_id: Optional[str] = None
    start_lat: float
    start_lon: float
    end_lat: float
    end_lon: float
    actual_comfort: int  # 0-100
    route_type: str  # "shortest" or "coolest"
    comments: Optional[str] = None
    hot_segments: Optional[list[HotSegment]] = None

class FeedbackResponse(BaseModel):
    status: str = "success"
    message: str
    feedback_id: str

# ============================================
# ALTERNATIVE ROUTES SCHEMAS
# ============================================

class AlternativeRouteRequest(BaseModel):
    start_lat: float
    start_lon: float
    end_lat: float
    end_lon: float
    num_routes: int = 3

class AlternativeRoute(BaseModel):
    route: dict = {}
    comfort_score: float = 0
    comfort_weight: float = 0
    label: str = ""

class AlternativeRoutesResponse(BaseModel):
    status: str = "success"
    routes: list[dict] = []
    recommended: Optional[dict] = None

# ============================================
# RECALCULATION SCHEMAS
# ============================================

class RecalculateRequest(BaseModel):
    current_lat: float
    current_lon: float
    dest_lat: float
    dest_lon: float
    route_type: str = "coolest"
    route_id: Optional[str] = None

class RecalculateResponse(BaseModel):
    status: str = "success"
    route: dict = {}
    message: str = ""

# ============================================
# HEATMAP SCHEMAS
# ============================================

class HeatmapRequest(BaseModel):
    south: float
    west: float
    north: float
    east: float
    resolution_meters: int = 100
    include_weather: bool = True

class HeatmapResponse(BaseModel):
    type: str = "FeatureCollection"
    features: list[dict]
    metadata: dict