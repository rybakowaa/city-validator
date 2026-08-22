"use client";

import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { IncidentCard } from "@/components/IncidentCard";
import { api, ensureDemo } from "@/lib/api";
import type { Incident } from "@/lib/types";

export default function ValidatePage() {
  const [task, setTask] = useState<Incident | null>(null);
  const [busy, setBusy] = useState(false);
  const [earned, setEarned] = useState(0);
  const load = useCallback(async () => { const token = await ensureDemo(); if (token) setTask(await api.nextTask(token)); }, []);
  useEffect(() => { load().catch(console.error); }, [load]);
  const answer = async (value: boolean) => {
    if (!task) return; setBusy(true);
    try { const token = await ensureDemo(); if (token) { await api.validate(task.id, value, token); setEarned((value) => value + 5); await load(); } } finally { setBusy(false); }
  };
  const bbox = task?.ai_bbox;
  const bboxStyle = bbox ? {
    left: `${bbox[0] * 100}%`,
    top: `${bbox[1] * 100}%`,
    width: `${(bbox[2] - bbox[0]) * 100}%`,
    height: `${(bbox[3] - bbox[1]) * 100}%`,
  } : undefined;
  const evidenceStyle = task?.evidence_width && task.evidence_height
    ? { aspectRatio: `${task.evidence_width} / ${task.evidence_height}` }
    : undefined;
  return <AppShell><section className="content-page validate-page">
    <div className="page-intro"><span className="eyebrow">VALIDATION QUEUE</span><h1>One question. Real-world impact.</h1><p>Independent answers turn AI suggestions into verified city incidents.</p><div className="earned">◈ {earned} earned this session</div></div>
    {task ? <div className="validation-stage"><div className="large-evidence"><div className="large-evidence-content" style={evidenceStyle}><img src={task.evidence_image_url} alt="Evidence"/>{bbox && <div className="target-box" style={bboxStyle}/>}</div></div><IncidentCard incident={task} busy={busy} onAnswer={answer}/></div> : <div className="empty-state"><span>✓</span><h2>Queue cleared</h2><p>There are no unanswered incidents for this account.</p><button onClick={() => api.bootstrap().then(load)}>Create another demo incident</button></div>}
  </section></AppShell>;
}
