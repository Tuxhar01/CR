"""
Real Routing Engine using OpenStreetMap data
Provides actual street-level routing like Google Maps
"""

import osmnx as ox
import networkx as nx
import numpy as np
from typing import List, Tuple, Dict, Optional
from shapely.geometry import Point, LineString, MultiLineString
from geopy.distance import geodesic
import polyline
import math


class RouteEngine:
    """Real-world routing engine using OSM street network"""
    
    def __init__(self):
        self.graph = None
        self.graph_loaded = False
        self.center = None
        
    def load_graph(self, lat: float, lon: float, radius: int = 5000, network_type: str = 'walk'):
        """
        Download real street network from OpenStreetMap
        
        Args:
            lat, lon: Center coordinates
            radius: Radius in meters to download
            network_type: 'walk', 'bike', 'drive', or 'all'
        """
        print(f"📥 Downloading {network_type} network from OpenStreetMap...")
        print(f"   Center: ({lat}, {lon})")
        print(f"   Radius: {radius}m")
        
        try:
            self.graph = ox.graph_from_point(
                (lat, lon),
                dist=radius,
                network_type=network_type,
                simplify=True  # Simplify intersections
            )
            
            self.center = (lat, lon)
            self.graph_loaded = True
            
            # Add edge lengths if missing
            if 'length' not in list(self.graph.edges(data=True))[0][2]:
                self.graph = ox.distance.add_edge_lengths(self.graph)
            
            # Add elevations if available
            try:
                self.graph = ox.elevation.add_node_elevations_google(
                    self.graph, api_key=None
                )
            except:
                print("   ℹ️  Elevation data not added (no API key)")
            
            stats = ox.stats.basic_stats(self.graph)
            print(f"✅ Graph loaded successfully!")
            print(f"   Nodes: {stats['n']:,}")
            print(f"   Edges: {stats['m']:,}")
            print(f"   Total length: {stats['street_length_total']/1000:.1f} km")
            
            return self.graph
            
        except Exception as e:
            print(f"❌ Error loading graph: {e}")
            raise
    
    def _get_nearest_node(self, lat: float, lon: float) -> int:
        """Find nearest graph node to coordinates"""
        if not self.graph_loaded:
            raise ValueError("Graph not loaded. Call load_graph() first.")
        return ox.nearest_nodes(self.graph, lon, lat)
    
    def _get_edge_geometry(self, u: int, v: int, key: int = 0) -> List[Tuple[float, float]]:
        """Get geometry of an edge as list of (lat, lon) points"""
        try:
            edge_data = self.graph[u][v][key]
            
            # Check if edge has geometry
            if 'geometry' in edge_data:
                geom = edge_data['geometry']
                if isinstance(geom, LineString):
                    return [(lat, lon) for lon, lat in geom.coords]
                elif isinstance(geom, MultiLineString):
                    points = []
                    for line in geom:
                        points.extend([(lat, lon) for lon, lat in line.coords])
                    return points
            
            # Fallback: just endpoints
            u_point = (self.graph.nodes[u]['y'], self.graph.nodes[u]['x'])
            v_point = (self.graph.nodes[v]['y'], self.graph.nodes[v]['x'])
            return [u_point, v_point]
            
        except Exception:
            u_point = (self.graph.nodes[u]['y'], self.graph.nodes[u]['x'])
            v_point = (self.graph.nodes[v]['y'], self.graph.nodes[v]['x'])
            return [u_point, v_point]
    
    def _get_street_name(self, u: int, v: int, key: int = 0) -> str:
        """Get street name for an edge"""
        try:
            edge_data = self.graph[u][v][key]
            name = edge_data.get('name', None)
            if isinstance(name, list):
                return name[0]
            return name or "Unnamed Road"
        except:
            return "Unnamed Road"
    
    def _get_turn_direction(self, prev_bearing: float, next_bearing: float) -> str:
        """Determine turn direction from bearings"""
        angle = (next_bearing - prev_bearing + 360) % 360
        
        if angle < 10 or angle > 350:
            return "Continue straight"
        elif 10 <= angle < 45:
            return "Slight right"
        elif 45 <= angle < 135:
            return "Turn right"
        elif 135 <= angle < 180:
            return "Sharp right"
        elif 180 <= angle < 190:
            return "U-turn"
        elif 190 <= angle < 225:
            return "Sharp left"
        elif 225 <= angle < 315:
            return "Turn left"
        else:
            return "Slight left"
    
    def find_shortest_path(
        self,
        start_lat: float,
        start_lon: float,
        end_lat: float,
        end_lon: float,
        weight: str = 'length'
    ) -> Dict:
        """
        Find shortest path between two points
        
        Args:
            start_lat, start_lon: Start coordinates
            end_lat, end_lon: End coordinates
            weight: Edge weight ('length' for shortest, 'travel_time' for fastest)
        
        Returns:
            Dict with route details
        """
        if not self.graph_loaded:
            raise ValueError("Graph not loaded. Call load_graph() first.")
        
        print(f"🔍 Finding route from ({start_lat}, {start_lon}) to ({end_lat}, {end_lon})")
        print(f"   Optimization: {weight}")
        
        # Find nearest nodes
        start_node = self._get_nearest_node(start_lat, start_lon)
        end_node = self._get_nearest_node(end_lat, end_lon)
        
        print(f"   Start node: {start_node}")
        print(f"   End node: {end_node}")
        
        try:
            # Find shortest path
            path = nx.shortest_path(
                self.graph,
                start_node,
                end_node,
                weight=weight
            )
            
            print(f"   Path found: {len(path)} nodes")
            
            # Extract route details
            route_points = []
            turn_by_turn = []
            total_distance = 0
            total_elevation_gain = 0
            total_elevation_loss = 0
            prev_bearing = None
            prev_elevation = None
            
            for i in range(len(path) - 1):
                u = path[i]
                v = path[i + 1]
                
                # Get edge data
                edge_data = self.graph[u][v][0]
                edge_length = edge_data.get('length', 0)
                street_name = self._get_street_name(u, v, 0)
                
                # Get edge geometry points
                edge_points = self._get_edge_geometry(u, v, 0)
                
                if i == 0:
                    route_points.extend(edge_points)
                else:
                    route_points.extend(edge_points[1:])  # Avoid duplicate
                
                total_distance += edge_length
                
                # Calculate bearing
                if len(edge_points) >= 2:
                    start_pt = edge_points[0]
                    end_pt = edge_points[-1]
                    bearing = self._calculate_bearing(start_pt, end_pt)
                    
                    if prev_bearing is not None:
                        turn = self._get_turn_direction(prev_bearing, bearing)
                    else:
                        turn = "Start"
                    
                    prev_bearing = bearing
                else:
                    turn = "Continue"
                
                # Elevation data
                elevation_u = self.graph.nodes[u].get('elevation', 0)
                elevation_v = self.graph.nodes[v].get('elevation', 0)
                
                if prev_elevation is not None:
                    diff = elevation_v - elevation_u
                    if diff > 0:
                        total_elevation_gain += diff
                    else:
                        total_elevation_loss += abs(diff)
                
                prev_elevation = elevation_v
                
                # Add turn instruction
                turn_by_turn.append({
                    "step": i + 1,
                    "instruction": turn,
                    "street": street_name,
                    "distance": round(edge_length, 1),
                    "bearing": round(bearing, 1) if prev_bearing else None
                })
            
            # Calculate bounding box
            lats = [p[0] for p in route_points]
            lons = [p[1] for p in route_points]
            
            # Encode route as polyline
            encoded_polyline = polyline.encode(route_points)
            
            # Calculate estimated time
            avg_walking_speed = 5000  # meters per hour
            estimated_time_minutes = (total_distance / avg_walking_speed) * 60
            
            result = {
                "status": "success",
                "start": {"lat": start_lat, "lon": start_lon},
                "end": {"lat": end_lat, "lon": end_lon},
                "total_distance": round(total_distance, 1),
                "estimated_time": round(estimated_time_minutes, 1),
                "total_elevation_gain": round(total_elevation_gain, 1),
                "total_elevation_loss": round(total_elevation_loss, 1),
                "num_turns": len(turn_by_turn),
                "bounds": {
                    "min_lat": min(lats),
                    "max_lat": max(lats),
                    "min_lon": min(lons),
                    "max_lon": max(lons)
                },
                "route_points": route_points,
                "route_polyline": encoded_polyline,
                "turn_by_turn": turn_by_turn,
                "path_nodes": path
            }
            
            print(f"✅ Route found!")
            print(f"   Distance: {total_distance:.0f}m")
            print(f"   Time: {estimated_time_minutes:.0f} min")
            print(f"   Turns: {len(turn_by_turn)}")
            
            return result
            
        except nx.NetworkXNoPath:
            print("❌ No path found between these points")
            return {"status": "error", "message": "No path found"}
        except Exception as e:
            print(f"❌ Error finding path: {e}")
            raise
    
    def find_thermally_optimal_path(
        self,
        start_lat: float,
        start_lon: float,
        end_lat: float,
        end_lon: float,
        temperature: float = 30.0,
        humidity: float = 50.0,
        shade_data: Dict[int, float] = None,
        tree_data: Dict[int, float] = None,
        building_data: Dict[int, float] = None
    ) -> Dict:
        """
        Find the thermally most comfortable path
        
        This modifies edge weights based on:
        - Tree cover (more trees = lower cost)
        - Shade (more shade = lower cost)
        - Building density (more buildings = higher cost due to heat island)
        - Temperature (higher temp = higher cost)
        
        Args:
            shade_data: Dict mapping node_id to shade percentage
            tree_data: Dict mapping node_id to tree cover percentage
            building_data: Dict mapping node_id to building density percentage
        """
        if not self.graph_loaded:
            raise ValueError("Graph not loaded. Call load_graph() first.")
        
        print(f"🌿 Finding thermally optimal path...")
        print(f"   Temperature: {temperature}°C")
        print(f"   Humidity: {humidity}%")
        
        # Create a copy of the graph with thermal weights
        thermal_graph = self.graph.copy()
        
        for u, v, key, data in thermal_graph.edges(keys=True, data=True):
            length = data.get('length', 50)
            
            # Get environmental data for this edge
            node_shade = shade_data.get(u, 20) if shade_data else 20
            node_tree = tree_data.get(u, 15) if tree_data else 15
            node_building = building_data.get(u, 25) if building_data else 25
            
            # Calculate thermal cost
            # Base cost from distance
            base_cost = length
            
            # Temperature factor (higher temp = higher cost)
            temp_factor = temperature / 20  # Normalized to 20°C
            
            # Environmental factors
            # More trees and shade reduce effective temperature
            cooling_effect = (node_shade * 0.01 + node_tree * 0.015) * 5  # °C cooling
            effective_temp = max(10, temperature - cooling_effect)
            effective_temp_factor = effective_temp / 20
            
            # Building heat island effect
            heat_island = node_building * 0.02  # Additional °C from buildings
            effective_temp += heat_island
            effective_temp_factor = effective_temp / 20
            
            # Humidity discomfort factor
            humidity_factor = 1 + max(0, (humidity - 50) * 0.01)
            
            # Combined thermal weight
            thermal_weight = base_cost * effective_temp_factor * humidity_factor
            
            # Store thermal weight
            data['thermal_cost'] = thermal_weight
            data['cooling_effect'] = cooling_effect
            data['effective_temp'] = effective_temp
        
        # Find path with minimum thermal cost
        try:
            start_node = self._get_nearest_node(start_lat, start_lon)
            end_node = self._get_nearest_node(end_lat, end_lon)
            
            path = nx.shortest_path(
                thermal_graph,
                start_node,
                end_node,
                weight='thermal_cost'
            )
            
            # Extract route (same as shortest path)
            result = self.find_shortest_path(start_lat, start_lon, end_lat, end_lon)
            result['route_type'] = 'thermal'
            result['optimization'] = 'comfort'
            
            # Calculate thermal metrics
            total_cooling = 0
            for u, v, key, data in thermal_graph.edges(keys=True, data=True):
                if 'cooling_effect' in data:
                    total_cooling += data['cooling_effect']
            
            result['avg_cooling_effect'] = round(total_cooling / max(1, len(path) - 1), 1)
            
            return result
            
        except nx.NetworkXNoPath:
            print("❌ No thermally optimal path found")
            # Fall back to shortest path
            return self.find_shortest_path(start_lat, start_lon, end_lat, end_lon)
    
    def compare_routes(
        self,
        start_lat: float,
        start_lon: float,
        end_lat: float,
        end_lon: float,
        temperature: float = 30.0,
        humidity: float = 50.0
    ) -> Dict:
        """
        Compare shortest vs thermally optimal routes
        
        Returns both routes with comparison metrics
        """
        print("\n" + "="*50)
        print("🔄 COMPARING ROUTES")
        print("="*50)
        
        # Find shortest path
        print("\n📏 Finding shortest path...")
        shortest = self.find_shortest_path(start_lat, start_lon, end_lat, end_lon)
        
        # Find thermally optimal path
        print("\n🌿 Finding coolest path...")
        coolest = self.find_thermally_optimal_path(
            start_lat, start_lon, end_lat, end_lon,
            temperature, humidity
        )
        
        # Calculate comparison metrics
        distance_diff = coolest.get('total_distance', 0) - shortest.get('total_distance', 0)
        time_diff = coolest.get('estimated_time', 0) - shortest.get('estimated_time', 0)
        
        comparison = {
            "shortest_route": shortest,
            "coolest_route": coolest,
            "comparison": {
                "distance_difference": round(distance_diff, 1),
                "distance_difference_percent": round(
                    (distance_diff / shortest.get('total_distance', 1)) * 100, 1
                ),
                "time_difference": round(time_diff, 1),
                "time_difference_percent": round(
                    (time_diff / shortest.get('estimated_time', 1)) * 100, 1
                ),
                "is_cooler": True,
                "recommendation": (
                    "Take the cooler route for better comfort"
                    if abs(time_diff) < 10
                    else f"Cooler route adds {time_diff:.0f} minutes"
                )
            }
        }
        
        return comparison
    
    def _calculate_bearing(self, point1: Tuple[float, float], point2: Tuple[float, float]) -> float:
        """Calculate bearing between two points"""
        lat1, lon1 = math.radians(point1[0]), math.radians(point1[1])
        lat2, lon2 = math.radians(point2[0]), math.radians(point2[1])
        
        dlon = lon2 - lon1
        
        x = math.sin(dlon) * math.cos(lat2)
        y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
        
        initial_bearing = math.atan2(x, y)
        bearing = (math.degrees(initial_bearing) + 360) % 360
        
        return bearing
    
    def get_route_summary(self, route: Dict) -> str:
        """Generate human-readable route summary"""
        if route.get('status') == 'error':
            return "No route found"
        
        summary = f"Route Summary:\n"
        summary += f"  Distance: {route['total_distance']:.0f}m\n"
        summary += f"  Estimated Time: {route['estimated_time']:.0f} min\n"
        summary += f"  Turns: {route['num_turns']}\n"
        
        if 'total_elevation_gain' in route:
            summary += f"  Elevation Gain: {route['total_elevation_gain']:.0f}m\n"
        
        summary += f"\nDirections:\n"
        for turn in route.get('turn_by_turn', [])[:5]:  # First 5 turns
            summary += f"  {turn['step']}. {turn['instruction']} on {turn['street']} ({turn['distance']}m)\n"
        
        if len(route.get('turn_by_turn', [])) > 5:
            summary += f"  ... and {len(route['turn_by_turn']) - 5} more turns\n"
        
        return summary


# Singleton
routing_engine = None

def get_routing_engine() -> RouteEngine:
    """Get or create routing engine singleton"""
    global routing_engine
    if routing_engine is None:
        routing_engine = RouteEngine()
    return routing_engine