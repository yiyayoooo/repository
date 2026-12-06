"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, ensureUser, GrowthToday, PlanTask } from "@/lib/api";

const kindLabel: Record<PlanTask["kind"], string> = {
  review: "复习",
  lesson: "主课",
  tutor: "口语",
};

export default function DailyPlan() {
  const [data, setData] = useState<GrowthToday | null>(null);

  useEffect(() => {
    let active = true;
    ensureUser()
      .then(() => api.growthToday())
      .then((value) => {
        if (active) setData(value);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  if (!data?.plan?.tasks?.length) return null;

  return (
    <section
      aria-labelledby="daily-plan"
      className="rounded-3xl border border-[var(--line)] bg-white/70 p-6"
    >
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="text-xs uppercase tracking-[0.2em] text-[var(--muted)]">今日计划</div>
          <h2 id="daily-plan" className="font-display mt-2 text-2xl font-bold">
            按你的目标排好下一步
          </h2>
        </div>
        <Link href="/account" className="text-sm text-[var(--muted)] underline-offset-4 hover:underline">
          调整目标
        </Link>
      </div>

      <div className="mt-5 grid gap-3 md:grid-cols-3">
        {data.plan.tasks.map((task) => (
          <Link
            key={task.id}
            href={task.href}
            className="group rounded-2xl border border-[var(--line)] bg-[var(--paper)] p-4 transition hover:-translate-y-0.5 hover:border-[var(--ink)]"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="chip text-[11px]">{kindLabel[task.kind] ?? task.kind}</span>
              {typeof task.count === "number" && (
                <span className="text-xs text-[var(--muted)]">{task.count} 项</span>
              )}
            </div>
            <div className="mt-3 font-semibold leading-snug">{task.title}</div>
            <p className="mt-2 text-sm leading-relaxed text-[var(--muted)]">{task.reason}</p>
            <div className="mt-4 text-sm font-medium group-hover:text-[var(--accent)]">开始 →</div>
          </Link>
        ))}
      </div>
    </section>
  );
}
