"use client";

import Link from "next/link";
import type { Quota } from "@/lib/api";

export function QuotaMeter({ quota, className = "" }: { quota: Quota | null; className?: string }) {
  if (!quota) return null;
  if (quota.unlimited) {
    return (
      <span data-testid="quota-meter" className={`chip ${className}`}>
        今日 AI 不限量 · {quota.plan.toUpperCase()}
      </span>
    );
  }
  const exhausted = (quota.lessons_remaining ?? 0) <= 0 || (quota.ai_seconds_remaining ?? 0) <= 0;
  return (
    <span
      data-testid="quota-meter"
      className={`chip ${exhausted ? "border-[var(--accent)] text-[var(--accent)]" : ""} ${className}`}
    >
      今日课程 {quota.lessons_used}/{quota.lessons_limit} · AI 剩余 {quota.ai_seconds_remaining} 秒
      {exhausted && (
        <Link href={quota.upgrade_url} className="ml-2 underline">
          升级
        </Link>
      )}
    </span>
  );
}

export function QuotaNotice({ message, upgradeUrl = "/pricing" }: { message: string; upgradeUrl?: string }) {
  return (
    <div
      data-testid="quota-notice"
      className="rounded-2xl border border-[var(--accent)] bg-[var(--accent-soft)] p-4 text-sm"
    >
      <div className="font-medium">今日免费额度已用完</div>
      <div className="mt-1 text-[var(--muted)]">{message}</div>
      <Link href={upgradeUrl} className="btn btn-accent mt-3 inline-flex">
        升级解锁更多额度 →
      </Link>
    </div>
  );
}
