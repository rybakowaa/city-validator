"use client";

import type { RiskZone } from "@/lib/types";

export function PredictionCard({ zone, onClose }: { zone: RiskZone; onClose?: () => void }) {
  const probability = Math.round(zone.probability * 100);
  const analogue = zone.inference_type === "ANALOGUE";
  const riskLabel = zone.risk_level === "RED" ? "HIGH RISK" : zone.risk_level === "YELLOW" ? "WATCH AREA" : "LOW RISK";
  return <aside className={`incident-card prediction-card risk-${zone.risk_level.toLowerCase()} ${analogue ? "analogue-inference" : ""}`}>
    <div className="card-heading">
      <div><span className="eyebrow">{analogue ? "GEMMA ANALOGUE · COVERAGE GAP" : `PREDICTION · ${zone.category}`}</span><h2>{zone.name}</h2></div>
      {onClose && <button className="icon-button" onClick={onClose} aria-label="Close">×</button>}
    </div>
    <div className="risk-summary"><i /><strong>{analogue ? "UNOBSERVED AREA" : riskLabel}</strong><span>{analogue ? "On-site evidence required" : `${zone.subcategory.replaceAll("_", " ")} predicted here`}</span></div>
    <div className="forecast-meta"><span>{zone.horizon}</span><span>{zone.borough}</span></div>
    {analogue && <div className="analogue-match"><span>Most similar observed incident area</span><strong>{zone.analogue_name}</strong><b>{Math.round((zone.similarity_score || 0) * 100)}% contextual match</b></div>}
    <div className="probability-block">
      <div className="probability-number"><strong>{probability}%</strong><small>{analogue ? "priority to verify" : "incident probability"}</small></div>
      <div className="probability-track"><span style={{ width: `${probability}%` }} /></div>
      <p>{analogue ? `possible ${zone.subcategory.replaceAll("_", " ")} · no camera coverage` : `${zone.subcategory.replaceAll("_", " ")} · peak ${zone.peak_window}`}</p>
    </div>
    <div className="visit-plan">
      <div><small>Routine plan</small><strong>{zone.baseline_visits}×</strong><span>checks / day</span></div>
      <b>→</b>
      <div className="recommended"><small>GEMM recommends</small><strong>{zone.recommended_visits}×</strong><span>checks today</span></div>
    </div>
    <div className="recommendation"><span>↗</span><p>{zone.recommendation}</p></div>
    <ul className="forecast-signals">{zone.explanation.map((item) => <li key={item}>{item}</li>)}</ul>
    <div className="simulation-note">{analogue ? "Gemma similarity simulation · no incident has been visually detected here. On-site confirmation is required." : "Simulation forecast · validate with real historical and service data before operational use."}</div>
  </aside>;
}
