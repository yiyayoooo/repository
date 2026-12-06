"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { ensureUser, User } from "@/lib/api";

const links = [
  { href: "/learn", label: "学习" },
  { href: "/tutor", label: "AI 陪练" },
  { href: "/pricing", label: "定价" },
  { href: "/admin", label: "后台" },
];

export default function Nav() {
  const pathname = usePathname();
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    const load = () =>
      ensureUser()
        .then(setUser)
        .catch(() => setUser(null));
    load();
    window.addEventListener("yiyayo:user", load);
    return () => window.removeEventListener("yiyayo:user", load);
  }, [pathname]);

  return (
    <header className="sticky top-0 z-30 border-b border-[var(--line)] bg-[var(--paper)]/90 backdrop-blur">
      <div className="mx-auto flex w-full max-w-6xl items-center justify-between gap-4 px-5 py-3">
        <Link href="/" className="flex items-baseline gap-2">
          <span className="font-display text-2xl font-bold tracking-tight">YiYaYo</span>
          <span className="hidden text-xs text-[var(--muted)] sm:inline">成人英语</span>
        </Link>
        <nav className="flex items-center gap-1 text-sm">
          {links.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              className={`rounded-full px-3 py-2 transition ${
                pathname.startsWith(link.href)
                  ? "bg-[var(--ink)] text-[var(--paper)]"
                  : "text-[var(--muted)] hover:bg-[var(--paper-2)]"
              }`}
            >
              {link.label}
            </Link>
          ))}
        </nav>
        <div className="hidden items-center gap-2 text-xs text-[var(--muted)] sm:flex">
          {user ? (
            <>
              <span className="chip">🔥 {user.streak} 天</span>
              <span className="chip">{user.plan === "free" ? "Free" : user.plan === "plus" ? "Plus" : "Pro"}</span>
            </>
          ) : (
            <span className="chip">连接中…</span>
          )}
        </div>
      </div>
    </header>
  );
}
