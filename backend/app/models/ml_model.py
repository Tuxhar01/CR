"""
CoolRoute ML Model - Simplified version that works without the full model
"""
import numpy as np
from pathlib import Path
from typing import Dict, Optional
from datetime import datetime


class CoolComfortPredictor:
    """ML model predictor for Cool Comfort Score"""
    
    def __init__(self, model_path: str = None):
        self.model = None
        self.scaler = None
        self.feature_columns = None
        self.model_loaded = False
        
        if model_path:
            self.model_path = Path(model_path)
            self._load_model()
        else:
            # Try default path
            default_path = Path(__file__).parent.parent.parent / "model_files"
            if default_path.exists():
                self.model_path = default_path
                try:
                    self._load_model()
                except:
                    print("⚠️ Model not found, using fallback formula")
            else:
                print("⚠️ Model not found, using fallback formula")
    
    def _load_model(self):
        """Try to load the trained model"""
        try:
            import joblib
            model_file = self.model_path / "cool_comfort_xgboost.pkl"
            scaler_file = self.model_path / "scaler.pkl"
            features_file = self.model_path / "weather_features.pkl"
            
            if model_file.exists() and scaler_file.exists():
                self.model = joblib.load(model_file)
                self.scaler = joblib.load(scaler_file)
                if features_file.exists():
                    self.feature_columns = joblib.load(features_file)
                self.model_loaded = True
                print("✅ ML Model loaded successfully!")
            else:
                print("⚠️ Model files not found, using fallback formula")
        except Exception as e:
            print(f"⚠️ Could not load model: {e}")
            print("   Using fallback comfort formula")
    
    def predict(
        self,
        temperature: float,
        humidity: float,
        apparent_temp: float = None,
        wind_speed: float = 10.0,
        wind_direction: float = 180.0,
        diffuse_radiation: float = 100.0,
        direct_radiation: float = 200.0,
        cloud_cover: float = 0.0,
        tree_cover: float = 0.0,
        building_density: float = 0.0,
        shade: float = 0.0,
        timestamp: Optional[datetime] = None
    ) -> Dict:
        """
        Predict Cool Comfort Score
        
        Uses ML model if available, otherwise falls back to formula
        """
        if apparent_temp is None:
            apparent_temp = temperature + 2
        
        # If model is loaded, use it
        if self.model_loaded and self.model is not None:
            return self._predict_with_model(
                temperature, humidity, apparent_temp,
                wind_speed, wind_direction,
                diffuse_radiation, direct_radiation,
                cloud_cover, tree_cover, building_density, shade,
                timestamp
            )
        
        # Fallback: Use comfort formula
        return self._predict_with_formula(
            temperature, humidity, apparent_temp,
            wind_speed, tree_cover, building_density, shade
        )
    
    def _predict_with_model(self, *args, **kwargs):
        """Predict using the trained XGBoost model"""
        try:
            import pandas as pd
            
            temperature = args[0]
            humidity = args[1]
            apparent_temp = args[2]
            wind_speed = args[3]
            wind_direction = args[4]
            diffuse_radiation = args[5]
            direct_radiation = args[6]
            cloud_cover = args[7]
            tree_cover = args[8]
            building_density = args[9]
            shade = args[10]
            timestamp = args[11] if len(args) > 11 else datetime.now()
            
            if timestamp is None:
                timestamp = datetime.now()
            
            features = {
                'temperature_2m': temperature,
                'relative_humidity_2m': humidity,
                'apparent_temperature': apparent_temp,
                'wind_speed_10m': wind_speed,
                'wind_sin': np.sin(np.radians(wind_direction)),
                'wind_cos': np.cos(np.radians(wind_direction)),
                'diffuse_radiation': diffuse_radiation,
                'direct_radiation': direct_radiation,
                'total_radiation': diffuse_radiation + direct_radiation,
                'avg_cloud_cover': cloud_cover,
                'temp_humidity_interaction': temperature * humidity / 100,
                'temp_apparent_diff': apparent_temp - temperature,
                'wind_chill_factor': wind_speed * (temperature - apparent_temp),
                'hour': timestamp.hour,
                'month': timestamp.month,
                'sin_month': np.sin(2 * np.pi * timestamp.month / 12),
                'cos_month': np.cos(2 * np.pi * timestamp.month / 12),
                'sin_hour': np.sin(2 * np.pi * timestamp.hour / 24),
                'cos_hour': np.cos(2 * np.pi * timestamp.hour / 24),
            }
            
            if self.feature_columns:
                df = pd.DataFrame([features])
                df = df.reindex(columns=self.feature_columns, fill_value=0)
            else:
                df = pd.DataFrame([features])
            
            X_scaled = self.scaler.transform(df)
            raw_score = self.model.predict(X_scaled)[0]
            
        except Exception as e:
            print(f"Model prediction failed: {e}")
            return self._predict_with_formula(
                temperature, humidity, apparent_temp,
                wind_speed, tree_cover, building_density, shade
            )
        
        # Environmental adjustments
        tree_bonus = tree_cover * 0.15
        building_penalty = building_density * 0.10
        shade_bonus = shade * 0.20
        
        adjusted_score = raw_score + tree_bonus - building_penalty + shade_bonus
        final_score = max(0, min(100, adjusted_score))
        
        return self._format_result(final_score, raw_score, tree_bonus, building_penalty, shade_bonus)
    
    def _predict_with_formula(
        self, temperature, humidity, apparent_temp,
        wind_speed, tree_cover, building_density, shade
    ):
        """Fallback comfort formula"""
        # Temperature comfort (optimal: 22°C)
        temp_score = max(0, min(100, 100 - abs(temperature - 22) * 5))
        
        # Humidity comfort (optimal: 45%)
        humidity_score = max(0, min(100, 100 - abs(humidity - 45) * 2))
        
        # Wind comfort (optimal: 5-15 km/h)
        if 5 <= wind_speed <= 15:
            wind_score = 100
        else:
            wind_score = max(0, min(100, 100 - abs(wind_speed - 10) * 3))
        
        # Weighted score
        raw_score = (temp_score * 0.35 + humidity_score * 0.25 + 
                     wind_score * 0.20 + 60 * 0.20)  # 60 = default radiation score
        
        # Environmental adjustments
        tree_bonus = tree_cover * 0.15
        building_penalty = building_density * 0.10
        shade_bonus = shade * 0.20
        
        final_score = max(0, min(100, raw_score + tree_bonus - building_penalty + shade_bonus))
        
        return self._format_result(final_score, raw_score, tree_bonus, building_penalty, shade_bonus)
    
    def _format_result(self, final_score, raw_score, tree_bonus, building_penalty, shade_bonus):
        """Format the prediction result"""
        if final_score >= 80:
            level, color, emoji = "Excellent", "#2ecc71", "😊"
        elif final_score >= 60:
            level, color, emoji = "Good", "#f1c40f", "🙂"
        elif final_score >= 40:
            level, color, emoji = "Fair", "#e67e22", "😐"
        elif final_score >= 20:
            level, color, emoji = "Poor", "#e74c3c", "😓"
        else:
            level, color, emoji = "Very Poor", "#c0392b", "😰"
        
        return {
            "score": round(final_score, 1),
            "raw_score": round(raw_score, 1),
            "level": level,
            "color": color,
            "emoji": emoji,
            "tree_bonus": round(tree_bonus, 1),
            "building_penalty": round(building_penalty, 1),
            "shade_bonus": round(shade_bonus, 1)
        }


# Singleton
predictor = None

def get_predictor() -> CoolComfortPredictor:
    global predictor
    if predictor is None:
        predictor = CoolComfortPredictor()
    return predictor