"use client";

import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { api, ensureDemo } from "@/lib/api";
import type { Profile, Reward } from "@/lib/types";

export default function RewardsPage() {
  const [items, setItems] = useState<Reward[]>([]); const [user, setUser] = useState<Profile | null>(null); const [message, setMessage] = useState("");
  const load = async () => { const token = await ensureDemo(); const [rewards, profile] = await Promise.all([api.rewards(), token ? api.me(token) : null]); setItems(rewards); setUser(profile); };
  useEffect(() => { load().catch(console.error); }, []);
  const redeem = async (id: number) => { const token = await ensureDemo(); if (!token) return; try { const value = await api.redeem(id, token) as { redemption_code: string }; setMessage(`Issued code ${value.redemption_code}`); await load(); } catch { setMessage("Earn more GEM to unlock this reward."); } };
  return <AppShell><section className="content-page"><div className="rewards-head"><div className="page-intro"><span className="eyebrow">REWARDS</span><h1>Make the city better.<br/>Get something back.</h1></div><div className="balance-card"><small>Your balance</small><strong>◈ {user?.gem_balance.toLocaleString() ?? "—"}</strong><span>GEM cannot be bought or transferred.</span></div></div>
    {message && <div className="toast">{message}</div>}<div className="reward-grid">{items.map((reward, index) => <article className={`reward reward-${index}`} key={reward.id}><span className="reward-icon">{["☕", "↗", "▶", "✦"][index % 4]}</span><small>{reward.partner}</small><h2>{reward.name}</h2><p>{reward.description}</p><button onClick={() => redeem(reward.id)}>◈ {reward.cost_gem.toLocaleString()} GEM</button></article>)}</div>
  </section></AppShell>;
}
