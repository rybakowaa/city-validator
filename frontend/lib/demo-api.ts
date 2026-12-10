import type { CheckInPayload, Incident, Profile, Reward, RiskZone } from "./types";

type Snapshot = { incidents: Incident[]; zones: RiskZone[]; rewards: Reward[] };
type State = { answers: Record<string, boolean>; balance: number; redemptions: Record<string, number> };
const STATE_KEY = "gemm-public-demo-v1";
let snapshotPromise: Promise<Snapshot> | undefined;
let memory: State = { answers: {}, balance: 500, redemptions: {} };

function state(): State {
  try { return JSON.parse(localStorage.getItem(STATE_KEY) || "null") || memory; }
  catch { return memory; }
}
function save(value: State) {
  memory = value;
  try { localStorage.setItem(STATE_KEY, JSON.stringify(value)); } catch { /* Session-only fallback. */ }
}
function profile(value: State): Profile {
  const contributions = Object.keys(value.answers).length;
  return { id: 1, username: "demo_guardian", reputation: 100 + contributions, contributions, accuracy: 1, level: 1, gem_balance: value.balance };
}
function distance(location: CheckInPayload, incident: Incident) {
  const radians = Math.PI / 180;
  const dLat = (location.latitude - incident.latitude) * radians;
  const dLon = (location.longitude - incident.longitude) * radians;
  const a = Math.sin(dLat / 2) ** 2 + Math.cos(location.latitude * radians) * Math.cos(incident.latitude * radians) * Math.sin(dLon / 2) ** 2;
  return 6371000 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

export async function demoRequest<T>(path: string, init?: RequestInit): Promise<T> {
  snapshotPromise ??= fetch("/demo/snapshot.json").then(response => {
    if (!response.ok) throw new Error("Demo data could not be loaded. Please reload.");
    return response.json();
  }).catch(error => { snapshotPromise = undefined; throw error; });
  const snapshot = await snapshotPromise;
  const current = state();
  const incidents = snapshot.incidents.map(item => ({ ...item,
    votes_yes: item.votes_yes + (current.answers[item.id] === true ? 1 : 0),
    votes_no: item.votes_no + (current.answers[item.id] === false ? 1 : 0),
  }));
  const route = path.split("?")[0];
  let result: unknown;
  if (route === "/incidents") result = incidents;
  else if (route === "/predictions/zones") result = snapshot.zones;
  else if (route === "/users/me") result = profile(current);
  else if (route === "/leaderboard") result = [profile(current)];
  else if (route === "/rewards") result = snapshot.rewards;
  else if (route === "/validation/next") result = incidents.find(item => !(item.id in current.answers)) || null;
  else if (route === "/demo/bootstrap") {
    save({ answers: {}, balance: 500, redemptions: {} });
    localStorage.removeItem("gemm-answered-incidents");
    result = { validator_tokens: ["browser-demo"] };
  } else if (/^\/incidents\/\d+\/(check-in|validations)$/.test(route)) {
    const incident = incidents.find(item => item.id === Number(route.split("/")[2]));
    if (!incident) throw new Error("Incident not found");
    const body = JSON.parse(String(init?.body || "{}"));
    const location: CheckInPayload = body.latitude != null ? body : {
      latitude: incident.latitude, longitude: incident.longitude, location_accuracy_m: 5, location_mode: "SIMULATION",
    };
    const distance_m = distance(location, incident);
    const onsite = distance_m <= 100;
    if (route.endsWith("check-in")) result = { ...location, incident_id: incident.id, onsite, distance_m, allowed_radius_m: 100 };
    else {
      if (!onsite) throw new Error("Move closer to the incident or use Simulate arrival.");
      const reward = incident.id in current.answers ? 0 : 5;
      if (reward) { current.answers[incident.id] = Boolean(body.answer); current.balance += reward; save(current); }
      result = { id: incident.id, reward_gem: reward, gem_balance: current.balance, incident_status: incident.status, is_onsite: onsite, distance_to_incident_m: distance_m };
    }
  } else if (/^\/rewards\/\d+\/redeem$/.test(route)) {
    const reward = snapshot.rewards.find(item => item.id === Number(route.split("/")[2]));
    if (!reward || current.balance < reward.cost_gem) throw new Error("Not enough demo GEM");
    current.balance -= reward.cost_gem;
    current.redemptions[reward.id] = (current.redemptions[reward.id] || 0) + 1;
    save(current);
    window.dispatchEvent(new CustomEvent("gemm:wallet-updated", {detail: {balance: current.balance, delta: 0}}));
    result = { redemption_code: "DEMO-ONLY · no real voucher" };
  } else if (route.endsWith("/scan")) {
    throw new Error("Photo scanning runs with local Gemma. Use the full project on GitHub to scan your own photos.");
  } else throw new Error("This action is unavailable in the public demo.");
  return result as T;
}
