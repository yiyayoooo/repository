"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { ensureUser, User } from "@/lib/api";

const links = [
  { href: "/learn", label: "学习", compact: true },
  { href: "/review", label: "复习", compact: true },
  { href: "/exam", label: "模考", compact: true },
  { href: "/tutor", label: "陪练", compact: true },
  { href: "/voice", label: "语音", compact: true },
  { href: "/report", label: "周报", compact: true },
  { href: "/leaderboard", label: "排行", compact: false },
  { href: "/pricing", label: "定价", compact: false },
  { href: "/admin", label: "后台", compact: false },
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
      <div className="mx-auto flex w-full max-w-6xl items-center justify-between gap-3 px-5 py-3">
        <Link href="/" className="flex shrink-0 items-baseline gap-2">
          <span className="font-display text-2xl font-bold tracking-tight">YiYaYo</span>
          <span className="hidden text-xs text-[var(--muted)] sm:inline">成人英语</span>
        </Link>

        <nav className="flex items-center gap-1 overflow-x-auto text-sm">
          {links.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              className={`whitespace-nowrap rounded-full px-3 py-2 transition ${
                link.compact ? "" : "hidden md:inline-flex"
              } ${
                pathname.startsWith(link.href)
                  ? "bg-[var(--ink)] text-[var(--paper)]"
                  : "text-[var(--muted)] hover:bg-[var(--paper-2)]"
              }`}
            >
              {link.label}
            </Link>
          ))}
        </nav>

        <div className="flex shrink-0 items-center gap-2 text-xs">
          {user && <span className="chip hidden sm:inline-flex">🔥 {user.streak}</span>}
          <Link
            href={user ? "/account" : "/login"}
            className="flex items-center gap-2 rounded-full border border-[var(--line)] bg-white px-3 py-1.5 hover:bg-[var(--paper-2)]"
          >
            <span className="flex h-6 w-6 items-center justify-center rounded-full bg-[var(--ink)] text-[10px] font-bold text-[var(--paper)]">
              {user ? user.name.slice(0, 1) : "?"}
            </span>
            <span className="hidden max-w-[92px] truncate sm:inline">
              {user ? (user.is_guest ? "游客 · 绑定" : user.name) : "登录"}
            </span>
            {user && !user.is_guest && <span className="hidden text-[var(--muted)] sm:inline">{user.plan}</span>}
          </Link>
        </div>
      </div>
    </header>
  );
}
