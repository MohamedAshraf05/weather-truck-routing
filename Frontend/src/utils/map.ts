import type { LatLngBoundsExpression, LatLngTuple } from "leaflet";
import type { HeatmapCell, Route } from "@/types/api";

/** Convert GeoJSON [lon, lat] coordinates into Leaflet [lat, lon] pairs. */
export function routeLatLngs(route: Route): LatLngTuple[] {
  return route.geometry.coordinates.map(([lon, lat]) => [lat, lon] as LatLngTuple);
}

export function checkpointLatLng(point: { latitude: number; longitude: number }): LatLngTuple {
  return [point.latitude, point.longitude];
}

export function routeBoundsExpression(route: Route): LatLngBoundsExpression {
  return [
    [route.bounds.min_latitude, route.bounds.min_longitude],
    [route.bounds.max_latitude, route.bounds.max_longitude],
  ];
}

export function tripBoundsExpression(routes: Route[]): LatLngBoundsExpression | null {
  if (routes.length === 0) return null;
  const latitudes: number[] = [];
  const longitudes: number[] = [];
  for (const route of routes) {
    for (const [lat, lon] of routeLatLngs(route)) {
      latitudes.push(lat);
      longitudes.push(lon);
    }
  }
  if (latitudes.length === 0) return null;
  return [
    [Math.min(...latitudes), Math.min(...longitudes)],
    [Math.max(...latitudes), Math.max(...longitudes)],
  ];
}

/** Only positive-offset cells are distinct spatial samples; keep zoom from exploding. */
export function cellRadiusForZoom(zoom: number, cellCount: number): number {
  if (cellCount > 120) return Math.max(10, zoom * 1.6);
  if (cellCount > 40) return Math.max(12, zoom * 1.9);
  return Math.max(14, zoom * 2.2);
}

/** Derive simple corridor origin/destination labels from route checkpoints. */
export function cellIsOnRoute(route: Route, cell: HeatmapCell, toleranceMiles = 22): boolean {
  // Quick degree-based distance check against checkpoints of the route.
  const degLat = toleranceMiles / 69;
  for (const cp of route.checkpoints) {
    const degLon = toleranceMiles / (69 * Math.max(0.2, Math.cos((cp.latitude * Math.PI) / 180)));
    if (Math.abs(cp.latitude - cell.latitude) <= degLat && Math.abs(cp.longitude - cell.longitude) <= degLon) {
      return true;
    }
  }
  return false;
}

const ROUTE_ALTERNATIVE_COLORS = ["#3b6fe0", "#8b5cf6", "#c2703a", "#64748b"];

/** Stable colour per route: recommended is brand teal, alternatives get distinct hues. */
export function routePalette(routes: Route[]): Record<string, string> {
  const palette: Record<string, string> = {};
  const sorted = [...routes].sort((a, b) => a.alternative_index - b.alternative_index);
  const recommended = sorted.find((route) => route.is_recommended);
  if (recommended) palette[recommended.id] = "#0e857b";
  let altIndex = 0;
  for (const route of sorted) {
    if (route.id in palette) continue;
    palette[route.id] = ROUTE_ALTERNATIVE_COLORS[altIndex % ROUTE_ALTERNATIVE_COLORS.length];
    altIndex += 1;
  }
  return palette;
}

export function routeBadgeLetter(index: number): string {
  return String.fromCharCode(65 + (index % 26));
}
