"""
Heat Score Card Calculator
Generates comparison between fastest and coolest routes
"""

import numpy as np
from typing import Dict, List, Tuple
from ..models.ml_model import get_predictor


class HeatScoreCalculator:
    """Calculates heat scores and compares routes"""
    
    def __init__(self):
        self.predictor = get_predictor()
    
    def calculate_route_comfort(
        self,
        route_points: List[Tuple[float, float]],
        temperatures: List[float],
        humidities: List[float],
        wind_speeds: List[float],
        tree_covers: List[float],
        building_densities: List[float],
        shades: List[float]
    ) -> Dict:
        """
        Calculate overall comfort for a route
        
        Args:
            route_points: List of (lat, lon) tuples
            temperatures: Temperature at each point
            humidities: Humidity at each point
            wind_speeds: Wind speed at each point
            tree_covers: Tree cover percentage at each point
            building_densities: Building density at each point
            shades: Shade percentage at each point
        
        Returns:
            Dict with aggregated comfort metrics
        """
        scores = []
        
        for i, (lat, lon) in enumerate(route_points):
            result = self.predictor.predict(
                temperature=temperatures[i],
                humidity=humidities[i],
                apparent_temp=temperatures[i] + 2,  # Simplified
                wind_speed=wind_speeds[i],
                wind_direction=180,  # Default
                diffuse_radiation=100,
                direct_radiation=200,
                tree_cover=tree_covers[i],
                building_density=building_densities[i],
                shade=shades[i]
            )
            scores.append(result['score'])
        
        avg_score = np.mean(scores)
        min_score = np.min(scores)
        max_score = np.max(scores)
        
        # Determine level
        if avg_score >= 80:
            level = "Excellent"
            color = "#2ecc71"
        elif avg_score >= 60:
            level = "Good"
            color = "#f1c40f"
        elif avg_score >= 40:
            level = "Fair"
            color = "#e67e22"
        elif avg_score >= 20:
            level = "Poor"
            color = "#e74c3c"
        else:
            level = "Very Poor"
            color = "#c0392b"
        
        return {
            "avg_score": round(avg_score, 1),
            "min_score": round(min_score, 1),
            "max_score": round(max_score, 1),
            "level": level,
            "color": color,
            "scores": [round(s, 1) for s in scores]
        }
    
    def generate_score_card(
        self,
        route_name: str,
        route_type: str,
        total_distance: float,
        route_points: List[Tuple[float, float]],
        temperatures: List[float],
        humidities: List[float],
        wind_speeds: List[float],
        tree_covers: List[float],
        building_densities: List[float],
        shades: List[float],
        reference_comfort: float = None
    ) -> Dict:
        """
        Generate a complete heat score card
        
        Args:
            reference_comfort: Average comfort of the other route (for delta)
        """
        comfort = self.calculate_route_comfort(
            route_points, temperatures, humidities,
            wind_speeds, tree_covers, building_densities, shades
        )
        
        avg_temp = np.mean(temperatures)
        avg_shade = np.mean(shades)
        avg_tree = np.mean(tree_covers)
        
        # Estimate time (assuming 5 km/h walking speed)
        estimated_time = (total_distance / 1000) / 5 * 60  # minutes
        
        # Temperature delta
        temp_delta = 0
        if reference_comfort:
            temp_delta = comfort['avg_score'] - reference_comfort
        
        # UV Risk
        if avg_temp > 35:
            uv_risk = "Extreme"
        elif avg_temp > 30:
            uv_risk = "Very High"
        elif avg_temp > 25:
            uv_risk = "High"
        elif avg_temp > 20:
            uv_risk = "Moderate"
        else:
            uv_risk = "Low"
        
        # Risk Level
        if comfort['avg_score'] < 30:
            risk = "Dangerous - Avoid travel"
        elif comfort['avg_score'] < 50:
            risk = "High Risk - Take precautions"
        elif comfort['avg_score'] < 70:
            risk = "Moderate - Stay hydrated"
        else:
            risk = "Low - Safe for travel"
        
        # Calories saved (cooler route = less heat stress)
        calories_saved = abs(temp_delta) * 10 if temp_delta > 0 else 0
        
        return {
            "route_name": route_name,
            "route_type": route_type,
            "total_distance": round(total_distance, 1),
            "estimated_time": round(estimated_time, 1),
            "avg_comfort_score": comfort['avg_score'],
            "comfort_level": comfort['level'],
            "avg_temperature": round(avg_temp, 1),
            "temperature_delta": round(temp_delta, 1),
            "shade_percentage": round(avg_shade, 1),
            "tree_cover_percentage": round(avg_tree, 1),
            "uv_risk": uv_risk,
            "risk_level": risk,
            "calories_saved": round(calories_saved, 1),
            "color": comfort['color']
        }
    
    def compare_routes(
        self,
        fastest_route_data: Dict,
        coolest_route_data: Dict
    ) -> Dict:
        """
        Generate comparison between two routes
        
        Returns:
            Dict with comparison summary and recommendation
        """
        fastest = self.generate_score_card(**fastest_route_data)
        coolest = self.generate_score_card(**coolest_route_data)
        
        comfort_diff = coolest['avg_comfort_score'] - fastest['avg_comfort_score']
        
        # Comparison summary
        if comfort_diff > 10:
            summary = f"The cool route is significantly more comfortable ({comfort_diff:.1f} points better)"
            recommendation = "Strongly recommend the cool route"
        elif comfort_diff > 5:
            summary = f"The cool route is noticeably more comfortable ({comfort_diff:.1f} points better)"
            recommendation = "Recommend the cool route"
        elif comfort_diff > 0:
            summary = f"The cool route is slightly more comfortable ({comfort_diff:.1f} points better)"
            recommendation = "Consider the cool route for comfort"
        else:
            summary = "Both routes have similar comfort levels"
            recommendation = "Either route is acceptable"
        
        time_diff = coolest['estimated_time'] - fastest['estimated_time']
        if time_diff > 5:
            summary += f", but takes {time_diff:.0f} min longer"
        
        return {
            "fastest_route": fastest,
            "coolest_route": coolest,
            "comparison_summary": summary,
            "recommendation": recommendation,
            "comfort_difference": round(comfort_diff, 1)
        }


# Singleton
heat_calculator = None

def get_heat_calculator() -> HeatScoreCalculator:
    global heat_calculator
    if heat_calculator is None:
        heat_calculator = HeatScoreCalculator()
    return heat_calculator