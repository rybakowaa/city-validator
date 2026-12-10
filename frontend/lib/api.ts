import type { CheckInPayload, CheckInResult, Incident, PhotoScanResult, Profile, Reward, RiskZone, ValidationResult } from "./types";

export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
export const DEMO_MODE = process.env.NEXT_PUBLIC_DEMO_MODE === "true";
const DEMO_TOKEN_KEY = "city-validator-field-token-v2";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  if (DEMO_MODE) {
    const { demoRequest } = await import("./demo-api");
    return demoRequest<T>(path, init);
  }
  const response = await fetch(`${API_URL}${path}`, { cache: "no-store", ...init });
  if (!response.ok) {
    const message = await response.text();
    throw new Error(message || `${response.status} ${response.statusText}`);
  }
  return response.json() as Promise<T>;
}

export async function ensureDemo(): Promise<string | null> {
  if (typeof window === "undefined") return null;
  if (DEMO_MODE) return "browser-demo";
  const existing = window.localStorage.getItem(DEMO_TOKEN_KEY);
  if (existing) return existing;
  try {
    const suffix = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`.slice(-12);
    const signup = await request<{ access_token: string }>("/auth/signup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username: `field_${suffix}`, email: `field.${suffix}@demo.local`, password: "demo-password" }),
    });
    window.localStorage.setItem(DEMO_TOKEN_KEY, signup.access_token);
    return signup.access_token;
  } catch {
    const demo = await request<{ validator_tokens: string[] }>("/demo/bootstrap", { method: "POST" });
    const token = demo.validator_tokens[0];
    window.localStorage.setItem(DEMO_TOKEN_KEY, token);
    return token;
  }
}

export const api = {
  incidents: (all = false) => request<Incident[]>(`/incidents${all ? "?include_resolved=true" : ""}`),
  nextTask: (token: string) => request<Incident | null>("/validation/next", { headers: { Authorization: `Bearer ${token}` } }),
  validate: (incidentId: number, answer: boolean, token: string, location?: CheckInPayload) => request<ValidationResult>(`/incidents/${incidentId}/validations`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: JSON.stringify({ answer, ...location }),
  }),
  checkIn: (incidentId: number, location: CheckInPayload, token: string) => request<CheckInResult>(`/incidents/${incidentId}/check-in`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: JSON.stringify(location),
  }),
  riskZones: () => request<RiskZone[]>("/predictions/zones"),
  leaderboard: () => request<Profile[]>("/leaderboard"),
  me: (token: string) => request<Profile>("/users/me", { headers: { Authorization: `Bearer ${token}` } }),
  rewards: () => request<Reward[]>("/rewards"),
  redeem: (rewardId: number, token: string) => request(`/rewards/${rewardId}/redeem`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
  }),
  scanPhoto: (cameraId: number, image: File) => {
    const body = new FormData();
    body.append("image", image);
    return request<PhotoScanResult>(`/cameras/${cameraId}/scan`, { method: "POST", body });
  },
  bootstrap: () => request<{ validator_tokens: string[] }>("/demo/bootstrap", { method: "POST" }),
};
