# 🌡️ CoolRoute - Heat-Aware Navigation System

**Smart routing that keeps you cool.** CoolRoute is an intelligent navigation system that finds the most thermally comfortable walking routes by analyzing real-time weather, shade coverage, tree canopy, and urban heat island effects.

[![FastAPI](https://img.shields.io/badge/FastAPI-0.104.1-009688?logo=fastapi)](https://fastapi.tiangolo.com/)
[![Python](https://img.shields.io/badge/Python-3.8+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

## 🎯 Features

### 🗺️ Intelligent Routing
- **Thermal Optimization**: Routes prioritize shade, tree cover, and cooling spots
- **Real OSM Data**: Uses OpenStreetMap for accurate street-level navigation
- **Dual Route Comparison**: Compare shortest vs. coolest routes side-by-side
- **Turn-by-Turn Navigation**: Detailed directions with heat warnings

### 🌡️ Environmental Analysis
- **Real-Time Weather**: Live temperature, humidity, UV index via Open-Meteo API
- **ML-Powered Comfort Scoring**: XGBoost model predicts thermal comfort (0-100 scale)
- **Heat Maps**: Visual thermal comfort overlays for any area
- **POI Detection**: Identifies cooling spots (parks, cafes, water fountains) along routes

### 📊 Advanced Features
- **Elevation Profiles**: Track elevation changes and their impact on comfort
- **User Feedback System**: Improve predictions with real-world comfort data
- **Route Recalculation**: Dynamic rerouting based on current conditions
- **Saved Routes**: Store and manage favorite routes
- **Heat Alerts**: Notifications for dangerous heat conditions

## 🏗️ Architecture

```
┌─────────────┐
│ Client App  │
└──────┬──────┘
       │ HTTP/REST
       ▼
┌─────────────────────────────────────────┐
│         FastAPI Backend                 │
├─────────────────────────────────────────┤
│  ┌──────────┐  ┌──────────┐  ┌────────┐│
│  │ Routing  │  │   ML     │  │Weather ││
│  │ Engine   │  │Predictor │  │Service ││
│  └────┬─────┘  └────┬─────┘  └───┬────┘│
│       │             │             │     │
│  ┌────▼─────┐  ┌───▼────┐   ┌───▼────┐│
│  │ OSMnx/   │  │XGBoost │   │Open-   ││
│  │NetworkX  │  │ Model  │   │Meteo   ││
│  └──────────┘  └────────┘   └────────┘│
│                                         │
│  ┌──────────┐  ┌──────────┐  ┌────────┐│
│  │ Heatmap  │  │   POI    │  │  User  ││
│  │ Service  │  │ Service  │  │Service ││
│  └──────────┘  └──────────┘  └────────┘│
└─────────────────────────────────────────┘
```

## 🚀 Quick Start

### Prerequisites
- Python 3.8+
- pip or conda
- 2GB+ RAM (for OSM graph processing)

### Installation

1. **Clone the repository**
```bash
git clone https://github.com/Tuxhar01/CR.git
cd CR
```

2. **Set up Python environment**
```bash
cd backend
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. **Install dependencies**
```bash
pip install -r requirements.txt
```

4. **Run the server**
```bash
python run.py
```

The API will be available at `http://localhost:8000`

### API Documentation
Once running, visit:
- **Interactive Docs**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

## 📡 API Endpoints

### Core Routing
- `POST /api/v1/route` - Calculate optimal route
- `POST /api/v1/route/compare` - Compare shortest vs coolest routes
- `POST /api/v1/route/alternatives` - Get multiple route options
- `POST /api/v1/route/recalculate` - Recalculate from current position

### Environmental Data
- `POST /api/v1/weather/current` - Get current weather
- `POST /api/v1/weather/forecast` - Get weather forecast
- `POST /api/v1/heatmap/grid` - Generate thermal comfort heatmap
- `POST /api/v1/comfort/predict` - Predict comfort score

### Navigation & POIs
- `POST /api/v1/navigation` - Get turn-by-turn directions
- `POST /api/v1/pois/along-route` - Find cooling spots along route
- `POST /api/v1/elevation/profile` - Get elevation profile

### User Features
- `POST /api/v1/users/register` - Create user account
- `POST /api/v1/routes/save` - Save favorite route
- `GET /api/v1/routes/saved` - Get saved routes
- `POST /api/v1/alerts/check` - Check for heat alerts

## 🧪 Example Usage

### Calculate a Cool Route

```python
import requests

response = requests.post('http://localhost:8000/api/v1/route', json={
    "start_lat": 40.7128,
    "start_lon": -74.0060,
    "end_lat": 40.7589,
    "end_lon": -73.9851,
    "route_type": "coolest"
})

route = response.json()
print(f"Distance: {route['routes']['coolest_route']['total_distance']}m")
print(f"Comfort Score: {route['routes']['coolest_route']['avg_comfort_score']}/100")
```

### Get Thermal Comfort Heatmap

```python
response = requests.post('http://localhost:8000/api/v1/heatmap/grid', json={
    "south": 40.7,
    "west": -74.1,
    "north": 40.8,
    "east": -73.9,
    "resolution_meters": 100,
    "include_weather": True
})

heatmap = response.json()
# Returns GeoJSON FeatureCollection for map overlay
```

### Get Current Weather

```python
response = requests.post('http://localhost:8000/api/v1/weather/current', json={
    "lat": 40.7128,
    "lon": -74.0060
})

weather = response.json()
print(f"Temperature: {weather['data']['temperature_2m']}°C")
print(f"Humidity: {weather['data']['relative_humidity_2m']}%")
```

## 🧠 ML Model

The comfort prediction model uses **XGBoost** trained on environmental factors:

**Input Features:**
- Temperature (°C)
- Humidity (%)
- Wind speed (km/h)
- Cloud cover (%)
- Shade percentage
- Tree cover density
- Building density
- Precipitation (mm)
- Weather code (WMO)

**Output:**
- Comfort score (0-100)
- Comfort level (Excellent/Good/Fair/Poor/Dangerous)
- Color-coded visualization
- Cooling/heating bonuses from environmental factors

**Comfort Levels:**
- 🟢 **Excellent** (80-100): Perfect conditions
- 🟡 **Good** (60-80): Comfortable
- 🟠 **Fair** (40-60): Tolerable
- 🔴 **Poor** (20-40): Uncomfortable
- ⚫ **Dangerous** (0-20): Extreme heat risk

## 📦 Tech Stack

### Backend
- **[FastAPI](https://fastapi.tiangolo.com/)** - Modern async web framework
- **[OSMnx](https://osmnx.readthedocs.io/)** - OpenStreetMap network analysis
- **[NetworkX](https://networkx.org/)** - Graph algorithms for routing
- **[XGBoost](https://xgboost.readthedocs.io/)** - ML model for comfort prediction
- **[Shapely](https://shapely.readthedocs.io/)** - Geometric operations
- **[GeoPandas](https://geopandas.org/)** - Geospatial data processing
- **[Pydantic](https://pydantic-docs.helpmanual.io/)** - Data validation
- **[Uvicorn](https://www.uvicorn.org/)** - ASGI server

### External APIs
- **[Open-Meteo](https://open-meteo.com/)** - Weather data (free, no API key required)
- **[Nominatim](https://nominatim.org/)** - Geocoding (OpenStreetMap)
- **[Overpass API](https://overpass-api.de/)** - POI data from OSM

## 🗂️ Project Structure

```
CR/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI application & endpoints
│   │   ├── models/
│   │   │   ├── ml_model.py      # XGBoost comfort predictor
│   │   │   └── schemas.py       # Pydantic data models
│   │   ├── services/
│   │   │   ├── routing.py       # Route calculation engine
│   │   │   ├── weather_service.py    # Weather data fetching
│   │   │   ├── heatmap_service.py    # Heatmap generation
│   │   │   ├── poi_service.py        # POI detection
│   │   │   ├── geocode_service.py    # Address lookup
│   │   │   ├── user_service.py       # User management
│   │   │   ├── notification_service.py  # Heat alerts
│   │   │   ├── heat_score.py         # Comfort scoring
│   │   │   └── enviromental.py       # Environmental data
│   │   └── utils/
│   │       └── gro_utils.py     # Utility functions
│   ├── requirements.txt         # Python dependencies
│   └── run.py                   # Server entry point
├── static/
│   └── heatmap.html            # Heatmap visualization demo
├── .gitignore
└── README.md
```

## 🔧 Configuration

### Environment Variables
Create a `.env` file in the backend directory (optional):

```env
# Optional: Google Elevation API key for elevation data
GOOGLE_ELEVATION_API_KEY=your_key_here

# Server configuration
HOST=0.0.0.0
PORT=8000
```

### Customization

**Adjust routing parameters** in `backend/app/services/routing.py`:
```python
router.load_graph(
    lat=40.7128,
    lon=-74.0060,
    radius=5000,        # Search radius in meters
    network_type='walk' # 'walk', 'bike', 'drive', or 'all'
)
```

**Modify comfort thresholds** in `backend/app/models/ml_model.py`:
```python
# Comfort level thresholds
EXCELLENT: 80-100
GOOD: 60-80
FAIR: 40-60
POOR: 20-40
DANGEROUS: 0-20
```

## 🌐 API Response Examples

### Route Response
```json
{
  "status": "success",
  "routes": {
    "fastest_route": {
      "route_name": "Shortest Path",
      "total_distance": 1250.5,
      "estimated_time": 15.0,
      "avg_comfort_score": 65.3,
      "comfort_level": "Good",
      "avg_temperature": 28.5,
      "shade_percentage": 35.2
    },
    "coolest_route": {
      "route_name": "Coolest Path",
      "total_distance": 1420.8,
      "estimated_time": 17.0,
      "avg_comfort_score": 78.9,
      "comfort_level": "Excellent",
      "avg_temperature": 26.1,
      "shade_percentage": 62.8
    }
  }
}
```

### Heatmap Response
```json
{
  "type": "FeatureCollection",
  "features": [
    {
      "type": "Feature",
      "geometry": {
        "type": "Polygon",
        "coordinates": [[...]]
      },
      "properties": {
        "comfort_score": 72.5,
        "comfort_level": "Good",
        "temperature": 27.3,
        "shade_percentage": 45.0,
        "color": "#90EE90"
      }
    }
  ],
  "metadata": {
    "total_cells": 256,
    "resolution_meters": 100,
    "timestamp": "2026-05-29T12:00:00Z"
  }
}
```

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

### Development Guidelines
- Follow PEP 8 style guide for Python code
- Add docstrings to all functions and classes
- Write unit tests for new features
- Update documentation as needed

## 🐛 Known Issues & Limitations

- OSM graph loading can take 30-60 seconds for large areas
- Weather data updates every 10 minutes (cached)
- Elevation data requires Google API key (optional)
- Route calculation limited to ~10km radius from loaded graph center

## 🔮 Future Enhancements

- [ ] Mobile app (React Native)
- [ ] Real-time traffic integration
- [ ] Multi-modal routing (walk + transit)
- [ ] Social features (share routes)
- [ ] Offline mode with cached maps
- [ ] Wearable device integration
- [ ] Air quality index integration
- [ ] Personalized comfort preferences

## 📊 Performance

- **Route Calculation**: ~1-3 seconds
- **Heatmap Generation**: ~5-10 seconds (256 cells)
- **Weather API**: ~200ms response time
- **Graph Loading**: ~30-60 seconds (one-time)

## 📝 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- **OpenStreetMap** contributors for comprehensive map data
- **Open-Meteo** for providing free weather API
- **OSMnx** team for excellent routing tools
- **FastAPI** community for the amazing framework
- All contributors and testers who helped improve CoolRoute

## 📧 Contact

**GitHub**: [@Tuxhar01](https://github.com/Tuxhar01)

For questions, bug reports, or feature requests, please open an issue on GitHub.

---

**Made with ❤️ for comfortable urban navigation in a warming world**

*Stay cool, walk smart! 🌡️🚶‍♂️*