"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { api, ensureUser, WeeklyReport } from "@/lib/api";

const TRACK_COLORS: Record<string, string> = {
  kaoyan: "#d9481c",
  workplace: "#2f6f4e",
  travel: "#2f4fd8",
  daily: "#8a5a2b",
};

function shortDate(value: string) {
  const [, month, day] = value.split("-");
  return `${Number(month)}月${Number(day)}日`;
}

function deltaText(value: number, suffix = "") {
  if (value === 0) return "持平";
  return `${value > 0 ? "+" : ""}${value}${suffix}`;
}

function fillRoundRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  width: number,
  height: number,
  radius: number,
  color: string
) {
  ctx.beginPath();
  ctx.moveTo(x + radius, y);
  ctx.lineTo(x + width - radius, y);
  ctx.quadraticCurveTo(x + width, y, x + width, y + radius);
  ctx.lineTo(x + width, y + height - radius);
  ctx.quadraticCurveTo(x + width, y + height, x + width - radius, y + height);
  ctx.lineTo(x + radius, y + height);
  ctx.quadraticCurveTo(x, y + height, x, y + height - radius);
  ctx.lineTo(x, y + radius);
  ctx.quadraticCurveTo(x, y, x + radius, y);
  ctx.closePath();
  ctx.fillStyle = color;
  ctx.fill();
}

function drawShareCard(canvas: HTMLCanvasElement, report: WeeklyReport) {
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const width = 1080;
  const height = 1350;
  canvas.width = width;
  canvas.height = height;

  ctx.fillStyle = "#f6f1e7";
  ctx.fillRect(0, 0, width, height);
  ctx.fillStyle = "#efe7d8";
  ctx.beginPath();
  ctx.arc(930, 120, 220, 0, Math.PI * 2);
  ctx.fill();

  fillRoundRect(ctx, 60, 60, width - 120, 330, 36, "#171310");
  ctx.fillStyle = "#f6f1e7";
  ctx.font = '700 56px "Noto Serif CJK SC", Georgia, serif';
  ctx.fillText("YiYaYo", 110, 160);
  ctx.fillStyle = "#c9bfae";
  ctx.font = '400 28px "Noto Sans CJK SC", sans-serif';
  ctx.fillText("成人英语 · 最近 7 天学习周报", 110, 205);
  ctx.fillStyle = "#f6f1e7";
  ctx.font = '700 100px "Noto Sans CJK SC", sans-serif';
  ctx.fillText(String(report.this_week.study_days), 110, 330);
  ctx.font = '500 34px "Noto Sans CJK SC", sans-serif';
  ctx.fillStyle = "#e8dfcf";
  ctx.fillText("天学习", 180, 330);
  ctx.fillStyle = "#c9bfae";
  ctx.font = '400 24px "Noto Sans CJK SC", sans-serif';
  ctx.fillText(`${shortDate(report.this_week.start)} — ${shortDate(report.this_week.end)}`, 110, 370);

  const cards = [
    ["完成课程", `${report.this_week.lessons}`, "节", "#d9481c"],
    ["答题", `${report.this_week.answers}`, "道", "#2f6f4e"],
    ["获得 XP", `${report.this_week.xp}`, "", "#2f4fd8"],
    ["当前连续", `${report.streak}`, "天", "#8a5a2b"],
  ];
  cards.forEach(([label, value, unit, color], index) => {
    const x = 60 + (index % 2) * 490;
    const y = 430 + Math.floor(index / 2) * 200;
    fillRoundRect(ctx, x, y, 460, 170, 26, "#fffdf8");
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(x + 42, y + 44, 12, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#6f6459";
    ctx.font = '400 26px "Noto Sans CJK SC", sans-serif';
    ctx.fillText(label, x + 70, y + 52);
    ctx.fillStyle = "#171310";
    ctx.font = '700 64px "Noto Sans CJK SC", sans-serif';
    ctx.fillText(value, x + 36, y + 132);
    if (unit) {
      ctx.fillStyle = "#6f6459";
      ctx.font = '400 24px "Noto Sans CJK SC", sans-serif';
      ctx.fillText(unit, x + 52 + ctx.measureText(value).width, y + 132);
    }
  });

  ctx.fillStyle = "#171310";
  ctx.font = '700 36px "Noto Sans CJK SC", sans-serif';
  ctx.fillText("和上周比", 60, 900);
  const rows = [
    ["XP", report.this_week.xp, report.last_week.xp],
    ["课程", report.this_week.lessons, report.last_week.lessons],
    ["答题", report.this_week.answers, report.last_week.answers],
  ];
  rows.forEach(([label, current, previous], index) => {
    const y = 950 + index * 70;
    const max = Math.max(Number(current), Number(previous), 1);
    ctx.fillStyle = "#6f6459";
    ctx.font = '400 24px "Noto Sans CJK SC", sans-serif';
    ctx.fillText(String(label), 60, y);
    fillRoundRect(ctx, 160, y - 22, 640, 24, 12, "#e5dac9");
    fillRoundRect(ctx, 160, y - 22, Math.max(18, (Number(current) / max) * 640), 24, 12, "#d9481c");
    ctx.fillStyle = "#171310";
    ctx.font = '600 22px "Noto Sans CJK SC", sans-serif';
    ctx.fillText(`${current}`, 830, y);
    ctx.fillStyle = "#6f6459";
    ctx.font = '400 20px "Noto Sans CJK SC", sans-serif';
    ctx.fillText(`上周 ${previous}`, 890, y);
  });

  fillRoundRect(ctx, 60, 1160, 960, 110, 24, "#fffdf8");
  ctx.fillStyle = "#6f6459";
  ctx.font = '400 24px "Noto Sans CJK SC", sans-serif';
  ctx.fillText("本周薄弱轨道", 90, 1205);
  ctx.fillStyle = report.this_week.weakest_track
    ? TRACK_COLORS[report.this_week.weakest_track] || "#171310"
    : "#171310";
  ctx.font = '700 36px "Noto Sans CJK SC", sans-serif';
  ctx.fillText(
    report.this_week.weakest_track_name
      ? `${report.this_week.weakest_track_name} · 平均 ${report.this_week.weakest_track_avg} 分`
      : "完成课程测验后生成",
    90,
    1248
  );

  ctx.fillStyle = "#6f6459";
  ctx.font = '400 24px "Noto Sans CJK SC", sans-serif';
  ctx.fillText("每天 10 分钟，把英语说出口。", 60, 1310);
  ctx.textAlign = "right";
  ctx.fillText("YiYaYo", 1020, 1310);
  ctx.textAlign = "left";
}

export default function ReportPage() {
  const [report, setReport] = useState<WeeklyReport | null>(null);
  const [error, setError] = useState("");
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    let alive = true;
    ensureUser()
      .then(() => api.weeklyReport())
      .then((value) => {
        if (alive) setReport(value);
      })
      .catch(() => {
        if (alive) setError("周报加载失败，请刷新重试。");
      });
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    if (report && canvasRef.current) drawShareCard(canvasRef.current, report);
  }, [report]);

  function download() {
    const canvas = canvasRef.current;
    if (!canvas || !report) return;
    canvas.toBlob((blob) => {
      if (!blob) return;
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `yiyayo-weekly-${report.this_week.start}.png`;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    }, "image/png");
  }

  const metrics = report
    ? [
        { label: "完成课程", value: report.this_week.lessons, unit: "节", delta: report.delta.lessons },
        { label: "答题", value: report.this_week.answers, unit: "道", delta: report.delta.answers },
        { label: "获得 XP", value: report.this_week.xp, unit: "", delta: report.delta.xp },
        {
          label: "本周连续",
          value: report.this_week.streak,
          unit: "天",
          delta: report.this_week.streak - report.last_week.streak,
        },
      ]
    : [];

  return (
    <div className="space-y-8" data-testid="report-page">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <span className="chip">v1.5 · 学习周报</span>
          <h1 className="font-display mt-4 text-4xl font-bold sm:text-5xl">最近 7 天，你学得怎么样？</h1>
          <p className="mt-3 max-w-2xl text-[var(--muted)]">
            {report?.message || "把每周的学习变成一张可以保存、分享的卡片。"}
          </p>
        </div>
        <Link href="/" className="btn btn-ghost">
          返回首页
        </Link>
      </header>

      {error && <div className="rounded-2xl border border-[var(--accent)] bg-[var(--accent-soft)] p-4 text-sm">{error}</div>}

      {!report && !error && (
        <div className="card p-8 text-sm text-[var(--muted)]" role="status">
          正在生成周报…
        </div>
      )}

      {report && (
        <>
          <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4" aria-label="本周概览">
            {metrics.map((metric) => (
              <div key={metric.label} className="card p-5">
                <div className="text-sm text-[var(--muted)]">{metric.label}</div>
                <div className="mt-3 flex items-baseline gap-2">
                  <span className="font-display text-4xl font-bold">{metric.value}</span>
                  <span className="text-sm text-[var(--muted)]">{metric.unit}</span>
                </div>
                <div
                  className={`mt-3 text-xs ${
                    metric.delta > 0
                      ? "text-[var(--green)]"
                      : metric.delta < 0
                        ? "text-[var(--accent)]"
                        : "text-[var(--muted)]"
                  }`}
                >
                  较上周 {deltaText(metric.delta, metric.unit)}
                </div>
              </div>
            ))}
          </section>

          {!report.has_data && (
            <div className="card flex flex-wrap items-center justify-between gap-4 border-dashed p-6">
              <div>
                <div className="font-semibold">本周还没有学习记录</div>
                <div className="mt-1 text-sm text-[var(--muted)]">完成一节课或一次 AI 对话，周报就会有内容。</div>
              </div>
              <Link href="/learn" className="btn btn-accent">
                去学一节课 →
              </Link>
            </div>
          )}

          <section className="grid gap-6 lg:grid-cols-[1.05fr_0.95fr]">
            <div className="space-y-6">
              <div className="card p-6">
                <div className="flex items-center justify-between gap-4">
                  <h2 className="font-display text-2xl font-bold">本周 vs 上周</h2>
                  <span className="text-xs text-[var(--muted)]">
                    {shortDate(report.this_week.start)} — {shortDate(report.this_week.end)}
                  </span>
                </div>
                <div className="mt-6 space-y-5">
                  {[
                    ["XP", report.this_week.xp, report.last_week.xp],
                    ["课程", report.this_week.lessons, report.last_week.lessons],
                    ["答题", report.this_week.answers, report.last_week.answers],
                    ["学习天数", report.this_week.study_days, report.last_week.study_days],
                  ].map(([label, current, previous]) => {
                    const max = Math.max(Number(current), Number(previous), 1);
                    return (
                      <div key={String(label)}>
                        <div className="flex items-center justify-between text-sm">
                          <span>{label}</span>
                          <span className="text-[var(--muted)]">
                            本周 {current} · 上周 {previous}
                          </span>
                        </div>
                        <div className="mt-2 space-y-1">
                          <div className="h-2 rounded-full bg-[var(--paper-2)]">
                            <div
                              className="h-2 rounded-full bg-[var(--accent)]"
                              style={{ width: `${(Number(current) / max) * 100}%` }}
                            />
                          </div>
                          <div className="h-2 rounded-full bg-[var(--paper-2)]">
                            <div
                              className="h-2 rounded-full bg-[var(--ink)]/30"
                              style={{ width: `${(Number(previous) / max) * 100}%` }}
                            />
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              <div className="card p-6">
                <div className="text-sm text-[var(--muted)]">本周薄弱轨道</div>
                {report.this_week.weakest_track_name ? (
                  <div className="mt-3 flex flex-wrap items-end justify-between gap-3">
                    <div>
                      <div className="font-display text-3xl font-bold">{report.this_week.weakest_track_name}</div>
                      <div className="mt-1 text-sm text-[var(--muted)]">
                        平均 {report.this_week.weakest_track_avg} 分 · {report.this_week.weakest_track_attempts} 次测验
                      </div>
                    </div>
                    <Link href={`/learn?track=${report.this_week.weakest_track}`} className="btn btn-ghost">
                      去补强 →
                    </Link>
                  </div>
                ) : (
                  <p className="mt-3 text-sm text-[var(--muted)]">
                    完成一次课程测验后，这里会显示最需要补强的轨道。
                  </p>
                )}
                <div className="mt-5 rounded-xl bg-[var(--paper-2)] p-4 text-sm text-[var(--muted)]">
                  当前连续学习 {report.streak} 天。周报按 UTC 日切，统计最近 7 天与上一个 7 天。
                </div>
              </div>
            </div>

            <div className="card p-4 sm:p-5">
              <div className="flex items-center justify-between gap-3 px-1">
                <h2 className="font-display text-xl font-bold">分享卡</h2>
                <span className="text-xs text-[var(--muted)]">PNG · 1080×1350</span>
              </div>
              <canvas
                ref={canvasRef}
                data-testid="report-share-card"
                aria-label="学习周报分享卡"
                className="mt-3 w-full rounded-2xl border border-[var(--line)] bg-[var(--paper)]"
              />
              <button
                type="button"
                className="btn btn-primary mt-4 w-full"
                onClick={download}
                data-testid="report-download"
              >
                下载分享卡
              </button>
              <p className="mt-3 text-center text-xs text-[var(--muted)]">不依赖外部图片服务，直接保存到本地。</p>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
