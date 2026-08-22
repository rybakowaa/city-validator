"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api, ensureDemo } from "@/lib/api";
import type { Profile } from "@/lib/types";

const links = [["/", "Map"], ["/validate", "Validate"], ["/rewards", "Rewards"], ["/profile", "Profile"]];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [walletDelta, setWalletDelta] = useState<number | null>(null);
  useEffect(() => { ensureDemo().then((token) => token ? api.me(token) : null).then((value) => value && setProfile(value)).catch(() => undefined); }, []);
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    const updateWallet = (event: Event) => {
      const detail = (event as CustomEvent<{ balance: number; delta: number }>).detail;
      setProfile((current) => current ? { ...current, gem_balance: detail.balance } : current);
      setWalletDelta(detail.delta);
      if (timer) clearTimeout(timer);
      timer = setTimeout(() => setWalletDelta(null), 2400);
    };
    window.addEventListener("gemm:wallet-updated", updateWallet);
    return () => { window.removeEventListener("gemm:wallet-updated", updateWallet); if (timer) clearTimeout(timer); };
  }, []);
  return <main className="app-shell">
    <header className="topbar">
      <Link href="/" className="brand"><span className="brand-mark">G</span><span>GEMM</span></Link>
      <div className="city-selector">London <span>⌄</span></div>
      <nav>{links.map(([href, label]) => <Link className={pathname === href ? "active" : ""} href={href} key={href}>{label}</Link>)}</nav>
      <div className="account"><span className={`gem ${walletDelta ? "gem-pulse" : ""}`}>◈ {profile?.gem_balance.toLocaleString() ?? "—"} GEM{walletDelta ? <b>+{walletDelta}</b> : null}</span><Link href="/profile">@{profile?.username ?? "validator"}</Link></div>
    </header>
    {children}
  </main>;
}
