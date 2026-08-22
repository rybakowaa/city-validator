import type { Polygon } from "geojson";

export type Incident = {
  id: number;
  camera_id: number;
  camera_name: string;
  camera_source: string;
  camera_latitude: number;
  camera_longitude: number;
  camera_heading: number;
  camera_fov: number;
  category: string;
  subcategory: string;
  title: string;
  status: string;
  confidence: number;
  latitude: number;
  longitude: number;
  estimated_bearing: number;
  location_uncertainty_m: number;
  area: Polygon;
  evidence_image_url: string;
  evidence_width: number | null;
  evidence_height: number | null;
  ai_bbox: [number, number, number, number] | null;
  ai_provider: string | null;
  ai_model: string | null;
  first_detected_at: string;
  votes_yes: number;
  votes_no: number;
};

export type ScanPreview = {
  latitude: number;
  longitude: number;
  bearing: number;
  uncertainty_m: number;
  geometry: Polygon;
};

export type PhotoScanResult = {
  frame: {
    id: number;
    camera_id: number;
    image_url: string;
  };
  observation: {
    id: number;
    detected: boolean;
    category: string;
    subcategory: string;
    confidence: number;
    bbox: [number, number, number, number];
    provider: string;
    model_name: string;
  };
  suggested_area: ScanPreview | null;
  incident_id: number | null;
};

export type Profile = {
  id: number;
  username: string;
  reputation: number;
  contributions: number;
  accuracy: number;
  level: number;
  gem_balance: number;
};

export type Reward = {
  id: number;
  name: string;
  description: string;
  cost_gem: number;
  partner: string;
  stock: number;
};

export type CheckInPayload = {
  latitude: number;
  longitude: number;
  location_accuracy_m: number;
  location_mode: "DEVICE" | "SIMULATION";
};

export type CheckInResult = CheckInPayload & {
  incident_id: number;
  onsite: boolean;
  distance_m: number;
  allowed_radius_m: number;
};

export type ValidationResult = {
  id: number;
  reward_gem: number;
  gem_balance: number;
  incident_status: string;
  is_onsite: boolean;
  distance_to_incident_m: number | null;
};

export type RiskZone = {
  id: string;
  name: string;
  borough: string;
  category: string;
  subcategory: string;
  probability: number;
  risk_level: "RED" | "YELLOW" | "GREEN";
  latitude: number;
  longitude: number;
  shape: "AREA" | "CORRIDOR" | "ROAD_PATH" | "ANALOGUE_AREA";
  inference_type: "HISTORY" | "ANALOGUE";
  analogue_zone_id: string | null;
  analogue_name: string | null;
  similarity_score: number | null;
  coverage_status: "CAMERA_COVERED" | "NO_CONNECTED_CAMERA";
  activity_signal: string | null;
  area: Polygon;
  horizon: string;
  peak_window: string;
  baseline_visits: number;
  recommended_visits: number;
  recommendation: string;
  explanation: string[];
  supporting_incidents: number;
  simulation: boolean;
};
