"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { CityMap } from "@/components/CityMap";
import { IncidentCard } from "@/components/IncidentCard";
import { PredictionCard } from "@/components/PredictionCard";
import { api, DEMO_MODE, ensureDemo } from "@/lib/api";
import type { CheckInPayload, CheckInResult, Incident, RiskZone, ScanPreview } from "@/lib/types";

type MapMode = "LIVE" | "PREDICTION";

function answeredIncidentIds(): Set<number> {
  try { return new Set<number>(JSON.parse(window.localStorage.getItem("gemm-answered-incidents") || "[]")); }
  catch { return new Set<number>(); }
}

export default function MapPage() {
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [riskZones, setRiskZones] = useState<RiskZone[]>([]);
  const [selected, setSelected] = useState<Incident | null>(null);
  const [selectedRisk, setSelectedRisk] = useState<RiskZone | null>(null);
  const [mode, setMode] = useState<MapMode>("LIVE");
  const [busy, setBusy] = useState(false);
  const [category, setCategory] = useState("All");
  const [scanBusy, setScanBusy] = useState(false);
  const [scanMessage, setScanMessage] = useState<string | null>(null);
  const [scanPreview, setScanPreview] = useState<ScanPreview | null>(null);
  const [checkIn, setCheckIn] = useState<CheckInResult | null>(null);
  const [checkInBusy, setCheckInBusy] = useState(false);
  const [gemReward, setGemReward] = useState<number | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const initialIncidentApplied = useRef(false);

  const load = useCallback(async () => {
    await ensureDemo();
    let rows = await api.incidents();
    if (!rows.length) { await api.bootstrap(); rows = await api.incidents(); }
    const answered = answeredIncidentIds();
    rows = [...rows].sort((a, b) => Number(answered.has(a.id)) - Number(answered.has(b.id)) || Number(b.ai_provider === "ollama") - Number(a.ai_provider === "ollama") || b.id - a.id);
    const forecasts = await api.riskZones();
    const requestedIncidentId = Number(new URLSearchParams(window.location.search).get("incident") || (DEMO_MODE ? "70" : ""));
    const requestedIncident = !initialIncidentApplied.current && Number.isInteger(requestedIncidentId)
      ? rows.find((item) => item.id === requestedIncidentId) ?? null
      : null;
    initialIncidentApplied.current = true;
    setIncidents(rows);
    setRiskZones(forecasts);
    setSelected((current) => requestedIncident ?? (current ? rows.find((item) => item.id === current.id) ?? rows[0] ?? null : rows[0] ?? null));
    setSelectedRisk((current) => current ? forecasts.find((item) => item.id === current.id) ?? forecasts[0] ?? null : forecasts[0] ?? null);
  }, []);

  useEffect(() => { load().catch(console.error); }, [load]);
  useEffect(() => {
    if (new URLSearchParams(window.location.search).get("mode") === "prediction") setMode("PREDICTION");
    window.scrollTo(0, 0);
  }, []);

  const chooseIncident = (incident: Incident) => {
    setSelected(incident);
    setCheckIn(null);
    setScanPreview(null);
  };

  const switchMode = (nextMode: MapMode) => {
    setMode(nextMode);
    setCheckIn(null);
    setScanPreview(null);
    setScanMessage(null);
    if (nextMode === "LIVE" && !selected) setSelected(incidents[0] ?? null);
    if (nextMode === "PREDICTION" && !selectedRisk) setSelectedRisk(riskZones[0] ?? null);
  };

  const performCheckIn = async (locationMode: "DEVICE" | "SIMULATION") => {
    if (!selected) return;
    setCheckInBusy(true);
    try {
      const token = await ensureDemo();
      if (!token) throw new Error("Demo account is not ready");
      let location: CheckInPayload;
      if (locationMode === "SIMULATION") {
        location = { latitude: selected.latitude, longitude: selected.longitude, location_accuracy_m: 5, location_mode: "SIMULATION" };
      } else {
        if (!navigator.geolocation) throw new Error("Geolocation is not available in this browser");
        const position = await new Promise<GeolocationPosition>((resolve, reject) => navigator.geolocation.getCurrentPosition(resolve, reject, {
          enableHighAccuracy: true, timeout: 12_000, maximumAge: 0,
        }));
        location = {
          latitude: position.coords.latitude,
          longitude: position.coords.longitude,
          location_accuracy_m: position.coords.accuracy,
          location_mode: "DEVICE",
        };
      }
      const result = await api.checkIn(selected.id, location, token);
      setCheckIn(result);
      setScanMessage(result.onsite
        ? `Location confirmed: ${Math.round(result.distance_m)} m from the incident.`
        : `You are ${Math.round(result.distance_m)} m away. On-site confirmation requires ${Math.round(result.allowed_radius_m)} m or less.`);
    } catch (error) {
      setScanMessage(error instanceof Error ? error.message : "Location check failed");
    } finally {
      setCheckInBusy(false);
    }
  };

  const answer = async (value: boolean) => {
    if (!selected || !checkIn?.onsite) return;
    setBusy(true);
    try {
      const token = await ensureDemo();
      if (!token) return;
      const location: CheckInPayload = {
        latitude: checkIn.latitude,
        longitude: checkIn.longitude,
        location_accuracy_m: checkIn.location_accuracy_m,
        location_mode: checkIn.location_mode,
      };
      const result = await api.validate(selected.id, value, token, location);
      const answered = answeredIncidentIds();
      answered.add(selected.id);
      window.localStorage.setItem("gemm-answered-incidents", JSON.stringify([...answered]));
      setGemReward(result.reward_gem);
      window.dispatchEvent(new CustomEvent("gemm:wallet-updated", { detail: { balance: result.gem_balance, delta: result.reward_gem } }));
      setScanMessage(`On-site answer saved · +${result.reward_gem} GEM added to your wallet.`);
      setTimeout(() => setGemReward(null), 2600);
      await load();
      setSelected(null);
      setCheckIn(null);
    } catch (error) {
      setScanMessage(error instanceof Error ? error.message : "Validation failed");
    } finally {
      setBusy(false);
    }
  };

  const scanPhoto = async (file: File | undefined) => {
    if (!file || !selected) return;
    setScanBusy(true);
    setScanMessage("Gemma is scanning the photo…");
    try {
      const result = await api.scanPhoto(selected.camera_id, file);
      setScanPreview(result.suggested_area);
      if (result.incident_id) await load();
      setScanMessage(result.observation.detected
        ? `${result.observation.model_name}: ${result.observation.subcategory.replaceAll("_", " ")} ${Math.round(result.observation.confidence * 100)}%. Area projected on the map.`
        : `${result.observation.model_name}: no supported urban incident detected.`);
    } catch (error) {
      setScanMessage(error instanceof Error ? error.message : "Photo scan failed");
    } finally {
      setScanBusy(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  };

  const visible = category === "All" ? incidents : incidents.filter((item) => item.category === category.toUpperCase());
  const highRisk = riskZones.filter((item) => item.risk_level === "RED").length;
  const skippedChecks = riskZones.filter((item) => item.recommended_visits === 0).length;
  const publicLiveIncidents = incidents.filter((item) => ["public_live_camera", "tfl_public_camera"].includes(item.camera_source)).length;

  return <AppShell><section className={`map-page mode-${mode.toLowerCase()}`}>
    <div className="map-toolbar map-toolbar-wide">
      <div className="map-mode-switch">
        <button className={mode === "LIVE" ? "active" : ""} onClick={() => switchMode("LIVE")}><i className="live-pulse" />Live incidents</button>
        <button className={mode === "PREDICTION" ? "active prediction-active" : ""} onClick={() => switchMode("PREDICTION")}>◇ Predictions</button>
      </div>
      {mode === "LIVE" && <div className="category-switch">
        {["All", "Waste", "Roads", "Infrastructure", "Accessibility", "Vandalism", "Environment"].map((item) => <button key={item} className={category === item ? "active" : ""} onClick={() => setCategory(item)}>{item}</button>)}
        <button className="scan-button" disabled={!selected || scanBusy} onClick={() => DEMO_MODE ? setScanMessage("Photo scanning runs with local Gemma. Open the GitHub project to scan your own photos.") : fileInput.current?.click()}>{scanBusy ? "Scanning…" : "Scan photo · Gemma"}</button>
      </div>}
      {mode === "PREDICTION" && <div className="prediction-horizon"><span>Forecast horizon</span><strong>Next 24–48 hours</strong><em>Simulation</em></div>}
      <input ref={fileInput} className="visually-hidden" type="file" accept="image/*" onChange={(event) => scanPhoto(event.target.files?.[0])} />
    </div>

    <CityMap incidents={visible} selected={mode === "LIVE" ? selected : null} preview={mode === "LIVE" ? scanPreview : null}
      onSelect={chooseIncident} mode={mode} riskZones={riskZones} selectedRisk={selectedRisk} onSelectRisk={setSelectedRisk}
      validatorPosition={checkIn?.onsite ? checkIn : null} />

    {mode === "LIVE" ? <div className="city-health"><strong>{incidents.length}</strong><span>active signals</span><i /><strong>{incidents.filter((item) => item.status === "VERIFIED").length}</strong><span>verified</span><i /><strong>{publicLiveIncidents}</strong><span>public live</span></div>
      : <><div className="risk-legend"><span><i className="legend-risk-red" />High ≥70%</span><span><i className="legend-risk-yellow" />Watch 40–69%</span><span><i className="legend-risk-green" />Low &lt;40%</span><span><i className="legend-analogue" />Gemma analogue</span></div><div className="city-health forecast-health"><strong>{highRisk}</strong><span>high-risk zones</span><i /><strong>{skippedChecks}</strong><span>checks can be skipped</span></div></>}

    {mode === "LIVE" && selected && <><div className="connector"/><IncidentCard incident={selected} busy={busy} onAnswer={answer}
      onClose={() => { setSelected(null); setCheckIn(null); }} requireOnsite checkIn={checkIn} checkInBusy={checkInBusy} onCheckIn={performCheckIn} /></>}
    {mode === "PREDICTION" && selectedRisk && <><div className={`connector prediction-connector ${selectedRisk.inference_type === "ANALOGUE" ? "analogue-connector" : ""}`}/><PredictionCard zone={selectedRisk} onClose={() => setSelectedRisk(null)} /></>}
    {scanMessage && <button className="scan-toast" onClick={() => setScanMessage(null)}>{scanMessage}</button>}
    {gemReward && <div className="gem-celebration"><span>◈</span><strong>+{gemReward} GEM</strong><small>Added to your wallet</small></div>}
  </section></AppShell>;
}
