"use client";

import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { api, ensureDemo } from "@/lib/api";
import type { Profile } from "@/lib/types";

export default function ProfilePage() {
  const [user, setUser] = useState<Profile | null>(null);
  useEffect(() => { ensureDemo().then((token) => token ? api.me(token) : null).then((profile) => profile && setUser(profile)).catch(console.error); }, []);
  return <AppShell><section className="content-page narrow">{user && <>
    <div className="profile-hero"><span className="profile-avatar">{user.username[0].toUpperCase()}</span><div><span className="eyebrow">CITY GUARDIAN</span><h1>@{user.username}</h1><p>Level {user.level} · London</p></div><span className="verified-proof">✓ Proof ready</span></div>
    <div className="stats-grid"><div><small>Reputation</small><strong>{user.reputation}</strong></div><div><small>Contributions</small><strong>{user.contributions.toLocaleString()}</strong></div><div><small>Accuracy</small><strong>{(user.accuracy * 100).toFixed(1)}%</strong></div><div><small>GEM balance</small><strong>◈ {user.gem_balance.toLocaleString()}</strong></div></div>
    <h2 className="section-title">Badges</h2><div className="badges"><div><span>♻</span><strong>Waste Expert</strong><small>Waste validation</small></div><div><span>⌁</span><strong>Fast Eye</strong><small>Quick, accurate answers</small></div><div><span>◇</span><strong>Founding Guardian</strong><small>Early contributor</small></div></div>
  </>}</section></AppShell>;
}
