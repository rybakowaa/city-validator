"use client";

import { useEffect, useRef, useState } from "react";
import type { FeatureCollection } from "geojson";
import type { Incident, RiskZone, ScanPreview } from "@/lib/types";

const osmStyle: import("maplibre-gl").StyleSpecification = {
  version: 8,
  glyphs: "https://demotiles.maplibre.org/font/{fontstack}/{range}.pbf",
  sources: {
    osm: {
      type: "raster",
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
      tileSize: 256,
      minzoom: 0,
      maxzoom: 19,
      attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
    },
  },
  layers: [{ id: "osm", type: "raster", source: "osm", paint: { "raster-saturation": -0.65, "raster-opacity": 0.92 } }],
};

function distinctMapIncidents(incidents: Incident[]): Incident[] {
  const seen = new Set<string>();
  const evidenceQuality = (item: Incident) =>
    (item.ai_provider === "ollama" ? 100 : 0)
    + (["public_live_camera", "tfl_public_camera", "simulation"].includes(item.camera_source) ? 30 : 0)
    + (item.evidence_image_url.includes(":9000/") ? 10 : 0);
  return [...incidents].sort((a, b) => evidenceQuality(b) - evidenceQuality(a) || b.id - a.id).filter((item) => {
    // Collapse near-identical detections from the same category into one map
    // marker. The list is already quality-sorted, so Gemma-backed evidence wins
    // over stale demo duplicates at locations such as Trafalgar Square.
    const key = `${item.latitude.toFixed(4)}:${item.longitude.toFixed(4)}:${item.category}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

function areaCollection(incidents: Incident[]): FeatureCollection {
  return { type: "FeatureCollection", features: distinctMapIncidents(incidents).map((item) => ({ type: "Feature", geometry: item.area, properties: { id: item.id, status: item.status } })) };
}

function pointCollection(incidents: Incident[]): FeatureCollection {
  return { type: "FeatureCollection", features: distinctMapIncidents(incidents).map((item) => ({ type: "Feature", geometry: { type: "Point", coordinates: [item.longitude, item.latitude] }, properties: { id: item.id, status: item.status } })) };
}

function selectedIncidentAreaCollection(selected: Incident | null): FeatureCollection {
  return { type: "FeatureCollection", features: selected ? [{
    type: "Feature",
    geometry: selected.area,
    properties: { id: selected.id },
  }] : [] };
}

function selectedIncidentCollection(selected: Incident | null): FeatureCollection {
  return { type: "FeatureCollection", features: selected ? [{
    type: "Feature",
    geometry: { type: "Point", coordinates: [selected.longitude, selected.latitude] },
    properties: { id: selected.id },
  }] : [] };
}

function previewCollection(preview: ScanPreview | null): FeatureCollection {
  return { type: "FeatureCollection", features: preview ? [{ type: "Feature", geometry: preview.geometry, properties: {} }] : [] };
}

function riskCollection(zones: RiskZone[], selected: RiskZone | null): FeatureCollection {
  return { type: "FeatureCollection", features: zones.map((item) => ({
    type: "Feature",
    geometry: item.area,
    properties: {
      id: item.id,
      risk: item.risk_level,
      probability: `${Math.round(item.probability * 100)}%`,
      selected: selected?.id === item.id,
      roadPath: item.shape === "ROAD_PATH",
      analogue: item.inference_type === "ANALOGUE",
    },
  })) };
}

function riskPointCollection(zones: RiskZone[], selected: RiskZone | null): FeatureCollection {
  return { type: "FeatureCollection", features: zones.map((item) => ({
    type: "Feature",
    geometry: { type: "Point", coordinates: [item.longitude, item.latitude] },
    properties: {
      id: item.id,
      risk: item.risk_level,
      probability: `${Math.round(item.probability * 100)}%`,
      name: item.name,
      selected: selected?.id === item.id,
      roadPath: item.shape === "ROAD_PATH",
      analogue: item.inference_type === "ANALOGUE",
    },
  })) };
}

function validatorCollection(position: { latitude: number; longitude: number } | null): FeatureCollection {
  return { type: "FeatureCollection", features: position ? [{
    type: "Feature",
    geometry: { type: "Point", coordinates: [position.longitude, position.latitude] },
    properties: {},
  }] : [] };
}

function showAllRiskZones(map: import("maplibre-gl").Map, zones: RiskZone[], duration = 700) {
  if (!zones.length) return;
  const longitudes = zones.flatMap((zone) => zone.area.coordinates[0].map(([longitude]) => longitude));
  const latitudes = zones.flatMap((zone) => zone.area.coordinates[0].map(([, latitude]) => latitude));
  map.fitBounds(
    [[Math.min(...longitudes), Math.min(...latitudes)], [Math.max(...longitudes), Math.max(...latitudes)]],
    {
      padding: window.innerWidth > 900
        ? { top: 125, right: 430, bottom: 105, left: 70 }
        : { top: 105, right: 35, bottom: 250, left: 35 },
      maxZoom: 13.2,
      duration,
    },
  );
}

export function CityMap({ incidents, selected, preview, onSelect, mode = "LIVE", riskZones = [], selectedRisk = null, onSelectRisk, validatorPosition = null }: {
  incidents: Incident[];
  selected: Incident | null;
  preview?: ScanPreview | null;
  onSelect: (item: Incident) => void;
  mode?: "LIVE" | "PREDICTION";
  riskZones?: RiskZone[];
  selectedRisk?: RiskZone | null;
  onSelectRisk?: (item: RiskZone) => void;
  validatorPosition?: { latitude: number; longitude: number } | null;
}) {
  const container = useRef<HTMLDivElement>(null);
  const mapRef = useRef<import("maplibre-gl").Map | null>(null);
  const selectedMarkerRef = useRef<import("maplibre-gl").Marker | null>(null);
  const [mapReady, setMapReady] = useState(false);
  const incidentsRef = useRef(incidents);
  const selectedRef = useRef(selected);
  const previewRef = useRef(preview ?? null);
  const modeRef = useRef(mode);
  const riskZonesRef = useRef(riskZones);
  const selectedRiskRef = useRef(selectedRisk);
  const validatorPositionRef = useRef(validatorPosition);
  const focusedIncidentRef = useRef<number | null>(null);
  const onSelectRef = useRef(onSelect);
  const onSelectRiskRef = useRef(onSelectRisk);
  incidentsRef.current = incidents;
  selectedRef.current = selected;
  previewRef.current = preview ?? null;
  modeRef.current = mode;
  riskZonesRef.current = riskZones;
  selectedRiskRef.current = selectedRisk;
  validatorPositionRef.current = validatorPosition;
  onSelectRef.current = onSelect;
  onSelectRiskRef.current = onSelectRisk;

  useEffect(() => {
    if (!container.current || mapRef.current) return;
    let cancelled = false;
    import("maplibre-gl").then(({ default: maplibregl }) => {
      if (cancelled || !container.current) return;
      const map = new maplibregl.Map({
        container: container.current,
        style: osmStyle,
        center: [-0.1278, 51.5074],
        zoom: 12.6,
      });
      map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "bottom-left");
      mapRef.current = map;
      map.on("load", () => {
        map.addSource("incident-areas", { type: "geojson", data: areaCollection(incidentsRef.current) });
        map.addSource("incident-points", { type: "geojson", data: pointCollection(incidentsRef.current), cluster: true, clusterMaxZoom: 12, clusterRadius: 55 });
        map.addSource("selected-incident-area", { type: "geojson", data: selectedIncidentAreaCollection(selectedRef.current) });
        map.addSource("selected-incident", { type: "geojson", data: selectedIncidentCollection(selectedRef.current) });
        map.addSource("scan-preview", { type: "geojson", data: previewCollection(previewRef.current) });
        map.addSource("risk-zones", { type: "geojson", data: riskCollection(riskZonesRef.current, selectedRiskRef.current) });
        map.addSource("risk-points", { type: "geojson", data: riskPointCollection(riskZonesRef.current, selectedRiskRef.current) });
        map.addSource("validator-position", { type: "geojson", data: validatorCollection(validatorPositionRef.current) });
        map.addLayer({ id: "risk-fill", type: "fill", source: "risk-zones", paint: {
          "fill-color": ["case", ["boolean", ["get", "analogue"], false], "#7c3aed", ["match", ["get", "risk"], "RED", "#e43e45", "YELLOW", "#f1b640", "#4fa66b"]],
          "fill-opacity": ["case", ["boolean", ["get", "analogue"], false], ["case", ["boolean", ["get", "selected"], false], 0.16, 0.08], ["case", ["boolean", ["get", "selected"], false], 0.58, 0.3]],
        } });
        map.addLayer({ id: "risk-outline", type: "line", source: "risk-zones", paint: {
          "line-color": ["match", ["get", "risk"], "RED", "#bd202b", "YELLOW", "#b9780d", "#247a45"],
          "line-width": ["case", ["boolean", ["get", "analogue"], false], 0, ["case", ["boolean", ["get", "selected"], false], 4, 2]],
          "line-blur": 0.3,
        } });
        map.addLayer({ id: "analogue-outline", type: "line", source: "risk-zones", filter: ["==", ["get", "analogue"], true], paint: {
          "line-color": "#7c3aed",
          "line-width": ["case", ["boolean", ["get", "selected"], false], 4, 3],
          "line-opacity": 0.95,
          "line-dasharray": [2, 2],
        } });
        map.addLayer({ id: "risk-center-glow", type: "circle", source: "risk-points", paint: {
          "circle-color": ["case", ["boolean", ["get", "analogue"], false], "#7c3aed", ["match", ["get", "risk"], "RED", "#e43e45", "YELLOW", "#f1b640", "#4fa66b"]],
          "circle-radius": ["interpolate", ["linear"], ["zoom"],
            11, ["case", ["boolean", ["get", "selected"], false], 50, 38],
            13.35, ["case", ["boolean", ["get", "selected"], false], 38, 28],
            14.15, 0],
          "circle-opacity": ["interpolate", ["linear"], ["zoom"],
            11, ["case", ["boolean", ["get", "selected"], false], 0.26, 0.17],
            13.35, ["case", ["boolean", ["get", "selected"], false], 0.2, 0.12],
            14.15, 0],
          "circle-blur": 0.55,
        } });
        map.addLayer({ id: "risk-center", type: "circle", source: "risk-points", paint: {
          "circle-color": ["case", ["boolean", ["get", "analogue"], false], "#7c3aed", ["match", ["get", "risk"], "RED", "#e43e45", "YELLOW", "#f1b640", "#4fa66b"]],
          "circle-radius": ["interpolate", ["linear"], ["zoom"],
            11, ["case", ["boolean", ["get", "selected"], false], 25, 20],
            13.35, ["case", ["boolean", ["get", "selected"], false], 19, 15],
            14.15, 0],
          "circle-stroke-width": ["interpolate", ["linear"], ["zoom"],
            11, ["case", ["boolean", ["get", "selected"], false], 5, 4],
            13.35, 3,
            14.15, 0],
          "circle-stroke-color": "#ffffff",
          "circle-stroke-opacity": 0.95,
        } });
        map.addLayer({ id: "risk-percent", type: "symbol", source: "risk-points", layout: {
          "text-field": ["get", "probability"],
          "text-size": ["case", ["boolean", ["get", "selected"], false], 12, 10],
          "text-font": ["Open Sans Bold"],
          "text-allow-overlap": true,
        }, paint: {
          "text-color": "#ffffff",
          "text-opacity": ["interpolate", ["linear"], ["zoom"], 13.35, 1, 14.15, 0],
        } });
        map.addLayer({ id: "risk-name", type: "symbol", source: "risk-points", minzoom: 13, layout: {
          "text-field": ["get", "name"],
          "text-size": 11,
          "text-offset": [0, 2.8],
          "text-anchor": "top",
          "text-max-width": 16,
          "text-font": ["Open Sans Semibold"],
        }, paint: {
          "text-color": "#26322d",
          "text-halo-color": "rgba(255,255,255,.96)",
          "text-halo-width": 2,
          "text-halo-blur": 0.5,
        } });
        map.addLayer({ id: "incident-halo", type: "circle", source: "incident-points", filter: ["!", ["has", "point_count"]], minzoom: 13, paint: { "circle-color": "#ed3d45", "circle-radius": 20, "circle-opacity": 0.16, "circle-stroke-width": 2, "circle-stroke-color": "#d92f38", "circle-stroke-opacity": 0.8, "circle-blur": 0.18 } });
        map.addLayer({ id: "incident-blur", type: "fill", source: "incident-areas", minzoom: 12.5, paint: { "fill-color": ["match", ["get", "status"], "AWAITING_RESOLUTION_VALIDATION", "#f2a53b", "VERIFIED", "#d92732", "#ed3d45"], "fill-opacity": 0.28, "fill-outline-color": "#c92731" } });
        map.addLayer({ id: "incident-line", type: "line", source: "incident-areas", minzoom: 12.5, paint: { "line-color": "#d92f38", "line-width": 2, "line-blur": 0.4 } });
        map.addLayer({ id: "selected-incident-area-fill", type: "fill", source: "selected-incident-area", paint: {
          "fill-color": "#ed3d45",
          "fill-opacity": 0.5,
        } });
        map.addLayer({ id: "selected-incident-area-line", type: "line", source: "selected-incident-area", paint: {
          "line-color": "#b81724",
          "line-width": 4,
          "line-blur": 0.25,
        } });
        map.addLayer({ id: "scan-preview-fill", type: "fill", source: "scan-preview", paint: { "fill-color": "#ff4d55", "fill-opacity": 0.42 } });
        map.addLayer({ id: "scan-preview-line", type: "line", source: "scan-preview", paint: { "line-color": "#a91520", "line-width": 3, "line-dasharray": [1.5, 1.2] } });
        map.addLayer({ id: "clusters", type: "circle", source: "incident-points", filter: ["has", "point_count"], paint: { "circle-color": "#ed3d45", "circle-radius": ["step", ["get", "point_count"], 19, 20, 24, 80, 30], "circle-stroke-width": 4, "circle-stroke-color": "rgba(237,61,69,.2)" } });
        map.addLayer({ id: "cluster-count", type: "symbol", source: "incident-points", filter: ["has", "point_count"], layout: { "text-field": ["get", "point_count_abbreviated"], "text-size": 12 }, paint: { "text-color": "#fff" } });
        map.addLayer({ id: "incident-dot", type: "circle", source: "incident-points", filter: ["!", ["has", "point_count"]], maxzoom: 13, paint: { "circle-color": "#ed3d45", "circle-radius": 9, "circle-stroke-width": 5, "circle-stroke-color": "rgba(237,61,69,.25)" } });
        map.addLayer({ id: "selected-incident-ring", type: "circle", source: "selected-incident", paint: { "circle-color": "rgba(237,61,69,.15)", "circle-radius": 28, "circle-stroke-width": 3, "circle-stroke-color": "#d92f38", "circle-stroke-opacity": 0.9 } });
        map.addLayer({ id: "selected-incident-dot", type: "circle", source: "selected-incident", paint: { "circle-color": "#d92f38", "circle-radius": 8, "circle-stroke-width": 4, "circle-stroke-color": "#ffffff" } });
        map.addLayer({ id: "validator-halo", type: "circle", source: "validator-position", paint: { "circle-radius": 14, "circle-color": "#2176ff", "circle-opacity": 0.18 } });
        map.addLayer({ id: "validator-dot", type: "circle", source: "validator-position", paint: { "circle-radius": 7, "circle-color": "#2176ff", "circle-stroke-width": 3, "circle-stroke-color": "#fff" } });
        const choose = (event: import("maplibre-gl").MapLayerMouseEvent) => {
          const feature = event.features?.[0] as { properties?: { id?: number } } | undefined;
          const item = incidentsRef.current.find((candidate) => candidate.id === Number(feature?.properties?.id));
          if (item) onSelectRef.current(item);
        };
        map.on("click", "incident-halo", choose);
        map.on("click", "incident-blur", choose);
        map.on("click", "incident-dot", choose);
        map.on("click", "clusters", async (event) => {
          const feature = event.features?.[0] as { properties?: { cluster_id?: number }; geometry?: { coordinates?: [number, number] } } | undefined;
          const source = map.getSource("incident-points") as import("maplibre-gl").GeoJSONSource;
          if (feature?.properties?.cluster_id === undefined || !feature.geometry?.coordinates) return;
          const zoom = await source.getClusterExpansionZoom(feature.properties.cluster_id);
          map.easeTo({ center: feature.geometry.coordinates, zoom });
        });
        const chooseRisk = (event: import("maplibre-gl").MapLayerMouseEvent) => {
          const feature = event.features?.[0] as { properties?: { id?: string } } | undefined;
          const item = riskZonesRef.current.find((candidate) => candidate.id === feature?.properties?.id);
          if (item) {
            onSelectRiskRef.current?.(item);
            const offset: [number, number] = window.innerWidth > 900 ? [-130, 0] : [0, -120];
            map.easeTo({ center: [item.longitude, item.latitude], zoom: 14.2, offset, duration: 650 });
          }
        };
        for (const layer of ["risk-fill", "risk-center", "risk-percent", "risk-name"]) map.on("click", layer, chooseRisk);
        for (const layer of ["incident-halo", "incident-blur", "incident-dot", "clusters"]) {
          map.on("mouseenter", layer, () => { map.getCanvas().style.cursor = "pointer"; });
          map.on("mouseleave", layer, () => { map.getCanvas().style.cursor = ""; });
        }
        for (const layer of ["risk-fill", "risk-center", "risk-percent", "risk-name"]) {
          map.on("mouseenter", layer, () => { map.getCanvas().style.cursor = "pointer"; });
          map.on("mouseleave", layer, () => { map.getCanvas().style.cursor = ""; });
        }
        const liveLayers = ["incident-halo", "incident-blur", "incident-line", "selected-incident-area-fill", "selected-incident-area-line", "scan-preview-fill", "scan-preview-line", "clusters", "cluster-count", "incident-dot", "selected-incident-ring", "selected-incident-dot"];
        const predictionLayers = ["risk-fill", "risk-outline", "analogue-outline", "risk-center-glow", "risk-center", "risk-percent", "risk-name"];
        for (const layer of liveLayers) map.setLayoutProperty(layer, "visibility", modeRef.current === "LIVE" ? "visible" : "none");
        for (const layer of predictionLayers) map.setLayoutProperty(layer, "visibility", modeRef.current === "PREDICTION" ? "visible" : "none");
        const initialSelection = selectedRef.current;
        const initialRisk = selectedRiskRef.current;
        if (modeRef.current === "LIVE" && initialSelection) {
          const offset: [number, number] = window.innerWidth > 900 ? [-170, 0] : [0, -120];
          map.easeTo({ center: [initialSelection.longitude, initialSelection.latitude], zoom: 15.5, offset, duration: 0 });
          focusedIncidentRef.current = initialSelection.id;
        } else if (modeRef.current === "PREDICTION" && initialRisk) {
          showAllRiskZones(map, riskZonesRef.current, 0);
        }
        setMapReady(true);
      });
    });
    return () => { cancelled = true; selectedMarkerRef.current?.remove(); mapRef.current?.remove(); mapRef.current = null; };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    (map.getSource("incident-areas") as import("maplibre-gl").GeoJSONSource | undefined)?.setData(areaCollection(incidents));
    (map.getSource("incident-points") as import("maplibre-gl").GeoJSONSource | undefined)?.setData(pointCollection(incidents));
  }, [incidents, mapReady]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    (map.getSource("selected-incident-area") as import("maplibre-gl").GeoJSONSource | undefined)?.setData(selectedIncidentAreaCollection(selected));
    (map.getSource("selected-incident") as import("maplibre-gl").GeoJSONSource | undefined)?.setData(selectedIncidentCollection(selected));
  }, [selected, mapReady]);

  useEffect(() => {
    let cancelled = false;
    selectedMarkerRef.current?.remove();
    selectedMarkerRef.current = null;
    if (!selected || !mapRef.current || !mapReady || mode !== "LIVE") return;
    import("maplibre-gl").then(({ default: maplibregl }) => {
      if (cancelled || !mapRef.current) return;
      const element = document.createElement("button");
      element.className = "selected-map-marker";
      element.type = "button";
      element.ariaLabel = `Selected incident ${selected.id}`;
      element.addEventListener("click", () => onSelectRef.current(selected));
      selectedMarkerRef.current = new maplibregl.Marker({ element, anchor: "center" })
        .setLngLat([selected.longitude, selected.latitude])
        .addTo(mapRef.current);
    });
    return () => {
      cancelled = true;
      selectedMarkerRef.current?.remove();
      selectedMarkerRef.current = null;
    };
  }, [selected, mode, mapReady]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    (map.getSource("risk-zones") as import("maplibre-gl").GeoJSONSource | undefined)?.setData(riskCollection(riskZones, selectedRisk));
    (map.getSource("risk-points") as import("maplibre-gl").GeoJSONSource | undefined)?.setData(riskPointCollection(riskZones, selectedRisk));
  }, [riskZones, selectedRisk, mapReady]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    (map.getSource("validator-position") as import("maplibre-gl").GeoJSONSource | undefined)?.setData(validatorCollection(validatorPosition));
  }, [validatorPosition, mapReady]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const liveLayers = ["incident-halo", "incident-blur", "incident-line", "selected-incident-area-fill", "selected-incident-area-line", "scan-preview-fill", "scan-preview-line", "clusters", "cluster-count", "incident-dot", "selected-incident-ring", "selected-incident-dot"];
    const predictionLayers = ["risk-fill", "risk-outline", "analogue-outline", "risk-center-glow", "risk-center", "risk-percent", "risk-name"];
    for (const layer of liveLayers) map.setLayoutProperty(layer, "visibility", mode === "LIVE" ? "visible" : "none");
    for (const layer of predictionLayers) map.setLayoutProperty(layer, "visibility", mode === "PREDICTION" ? "visible" : "none");
    if (mode === "PREDICTION") showAllRiskZones(map, riskZones, 700);
  }, [mode, mapReady, riskZones]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    (map.getSource("scan-preview") as import("maplibre-gl").GeoJSONSource | undefined)?.setData(previewCollection(preview ?? null));
    if (preview) map.easeTo({ center: [preview.longitude, preview.latitude], zoom: Math.max(map.getZoom(), 16), duration: 650 });
  }, [preview, mapReady]);

  useEffect(() => {
    if (!selected || !mapRef.current || !mapReady) return;
    const offset: [number, number] = window.innerWidth > 900 ? [-170, 0] : [0, -120];
    const camera = { center: [selected.longitude, selected.latitude] as [number, number], zoom: Math.max(mapRef.current.getZoom(), 15.5), offset };
    if (focusedIncidentRef.current === null) mapRef.current.easeTo({ ...camera, duration: 0 });
    else if (focusedIncidentRef.current !== selected.id) mapRef.current.easeTo({ ...camera, duration: 650 });
    focusedIncidentRef.current = selected.id;
  }, [selected, mapReady]);

  return <div ref={container} className="map-canvas" aria-label="Interactive map of London incidents" />;
}
