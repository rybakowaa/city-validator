"use client";

import type { CheckInResult, Incident } from "@/lib/types";
import { DEMO_MODE } from "@/lib/api";

export function IncidentCard({ incident, busy, onAnswer, onClose, requireOnsite = false, checkIn, checkInBusy = false, onCheckIn }: {
  incident: Incident;
  busy: boolean;
  onAnswer: (answer: boolean) => void;
  onClose?: () => void;
  requireOnsite?: boolean;
  checkIn?: CheckInResult | null;
  checkInBusy?: boolean;
  onCheckIn?: (mode: "DEVICE" | "SIMULATION") => void;
}) {
  const isPublicLiveCamera = incident.camera_source === "public_live_camera" || incident.camera_source === "tfl_public_camera";
  const resolution = incident.status === "AWAITING_RESOLUTION_VALIDATION";
  const questions: Record<string, string> = {
    WASTE: "Is there waste here?",
    ROADS: "Is the road damaged or obstructed here?",
    ACCESSIBILITY: "Is the pavement or access obstructed here?",
    INFRASTRUCTURE: "Is this street infrastructure damaged?",
    VANDALISM: "Is there vandalism here?",
    ENVIRONMENT: "Is there an environmental hazard here?",
  };
  const bbox = incident.ai_bbox;
  const bboxStyle = bbox ? {
    left: `${bbox[0] * 100}%`,
    top: `${bbox[1] * 100}%`,
    width: `${(bbox[2] - bbox[0]) * 100}%`,
    height: `${(bbox[3] - bbox[1]) * 100}%`,
  } : undefined;
  const evidenceStyle = incident.evidence_width && incident.evidence_height
    ? { aspectRatio: `${incident.evidence_width} / ${incident.evidence_height}` }
    : undefined;
  return <aside className="incident-card">
    <div className="card-heading">
      <div><span className="eyebrow">{incident.subcategory.replaceAll("_", " ")}</span><h2>{incident.title}</h2></div>
      {onClose && <button className="icon-button" onClick={onClose} aria-label="Close">×</button>}
    </div>
    <div className={`camera-provenance ${isPublicLiveCamera ? "camera-live" : ""}`}>
      <span>{incident.camera_source === "tfl_public_camera" ? "● TFL PUBLIC CAMERA" : incident.camera_source === "public_live_camera" ? "● PUBLIC LIVE CAMERA" : incident.camera_source === "simulation" ? "SIMULATED CAMERA" : "CAMERA EVIDENCE"}</span>
      <strong>{incident.camera_name}{DEMO_MODE ? " · saved frame" : ""}</strong>
    </div>
    <div className="status-line"><span className={`status-dot ${incident.status.toLowerCase()}`} />{incident.status.replaceAll("_", " ")}</div>
    <div className="evidence" style={evidenceStyle}>
      {/* The backend evidence URL is intentionally off-chain. */}
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={incident.evidence_image_url} alt="Camera evidence" />
      {bbox && <span className="bbox" style={bboxStyle} />}
      <span className="confidence">{incident.ai_model || "AI"} · {Math.round(incident.confidence * 100)}%</span>
    </div>
    <div className="incident-location">
      <span>⌖</span>
      <div><strong>Incident area</strong><small>{incident.latitude.toFixed(5)}, {incident.longitude.toFixed(5)} · ±{Math.round(incident.location_uncertainty_m)} m</small></div>
    </div>
    {requireOnsite && <div className={`onsite-check ${checkIn?.onsite ? "onsite-ready" : ""}`}>
      {checkIn?.onsite ? <>
        <span className="onsite-icon">✓</span>
        <div><strong>On-site position confirmed</strong><small>{checkIn.location_mode === "SIMULATION" ? "Demo position" : "Device GPS"} · {Math.round(checkIn.distance_m)} m from incident</small></div>
      </> : <>
        <div className="onsite-copy"><strong>Confirm from the location</strong><small>For the demo, move the validator to this incident or use device GPS.</small></div>
        <div className="arrival-actions">
          <button disabled={checkInBusy} onClick={() => onCheckIn?.("SIMULATION")}>Simulate arrival</button>
          <button disabled={checkInBusy} onClick={() => onCheckIn?.("DEVICE")}>Use my GPS</button>
        </div>
        {checkIn && !checkIn.onsite && <small className="too-far">You are {Math.round(checkIn.distance_m)} m away. Move closer to answer on-site.</small>}
      </>}
    </div>}
    <p className="question">{resolution ? "Is this problem still here?" : questions[incident.category] || "Is this urban incident visible?"}</p>
    <div className="answers">
      <button disabled={busy || (requireOnsite && !checkIn?.onsite)} className="answer no" onClick={() => onAnswer(false)}>No</button>
      <button disabled={busy || (requireOnsite && !checkIn?.onsite)} className="answer yes" onClick={() => onAnswer(true)}>Yes <small>+5 GEM</small></button>
    </div>
    <div className="vote-meter"><span style={{ width: `${Math.min(100, incident.votes_yes * 28)}%` }} /><small>{incident.votes_yes.toFixed(1)} yes · {incident.votes_no.toFixed(1)} no</small></div>
  </aside>;
}
