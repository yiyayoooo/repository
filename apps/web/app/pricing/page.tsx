"use client";

import { useEffect, useState } from "react";
import { api, ensureUser, notifyUserChanged, Quota, User } from "@/lib/api";
import { QuotaMeter } from "@/components/quota";

type Plan = {
  id: string;
  name: string;
  price_cn: string;
  price_global: string;
  ai_minutes: number;
  features: string[];
};

export default function PricingPage() {
  const [plans, setPlans] = useState<Plan[]>([]);
  const [user, setUser] = useState<User | null>(null);
  const [quota, setQuota] = useState<Quota | null>(null);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState("");

  useEffect(() => {
    Promise.all([api.plans(), ensureUser()])
      .then(async ([p, u]) => {
        setPlans(p.plans);
        setUser(u);
        try {
          setQuota(await api.quota());
        } catch {
          setQuota(null);
        }
      })
      .catch(() => undefined);
  }, []);

  async function subscribe(plan: string) {
    setBusy(plan);
    setNotice("");
    try {
      const res = await api.subscribe(plan);
      setUser(res.user);
      notifyUserChanged();
      if (res.mode === "checkout" && res.checkout_url) {
        setNotice("正在跳转到结账页面…");
        window.location.href = res.checkout_url;
        return;
      }
      try {
        setQuota(await api.quota());
      } catch {
        setQuota(null);
      }
      setNotice("已切换到 Free 计划。");
    } catch {
      setNotice("操作失败，请重试。");
    } finally {
      setBusy("");
    }
  }

  return (
    <div className="pt-4">
      <div className="mx-auto max-w-2xl text-center">
        <h1 className="font-display text-4xl font-bold">简单、透明、无广告</h1>
        <p className="mt-3 text-[var(--muted)]">
          免费层每天 1 节课 + 3 分钟 AI 对话。订阅解锁更多课程与对话时长，随时可取消。
        </p>
        <div className="mt-4 flex justify-center">
          <QuotaMeter quota={quota} />
        </div>
      </div>

      {notice && <div className="mx-auto mt-6 max-w-xl rounded-xl bg-[var(--green)]/10 px-4 py-3 text-center text-sm text-[var(--green)]">{notice}</div>}

      <div className="mt-8 grid gap-4 md:grid-cols-3">
        {plans.map((plan) => {
          const active = user?.plan === plan.id;
          return (
            <div
              key={plan.id}
              className={`card flex flex-col p-6 ${plan.id === "plus" ? "ring-2 ring-[var(--ink)]" : ""}`}
            >
              <div className="flex items-center justify-between">
                <div className="text-lg font-semibold">{plan.name}</div>
                {plan.id === "plus" && <span className="chip text-xs">最受欢迎</span>}
              </div>
              <div className="font-display mt-3 text-3xl font-bold">{plan.price_cn}</div>
              <div className="mt-1 text-xs text-[var(--muted)]">海外：{plan.price_global}</div>
              <div className="mt-2 text-xs text-[var(--muted)]">每日 AI 语音 {plan.ai_minutes} 分钟</div>
              <ul className="mt-5 flex-1 space-y-2 text-sm">
                {plan.features.map((f) => (
                  <li key={f} className="flex gap-2">
                    <span className="text-[var(--green)]">✓</span>
                    <span>{f}</span>
                  </li>
                ))}
              </ul>
              <button
                onClick={() => subscribe(plan.id)}
                disabled={busy !== "" || active}
                className={`btn mt-6 w-full ${plan.id === "plus" ? "btn-accent" : "btn-ghost"} disabled:opacity-50`}
              >
                {active ? "当前计划" : busy === plan.id ? "处理中…" : plan.id === "free" ? "切换到 Free" : `选择 ${plan.name}`}
              </button>
            </div>
          );
        })}
      </div>

      <div className="mx-auto mt-10 max-w-2xl space-y-2 text-center text-xs text-[var(--muted)]">
        <p>演示环境：订阅不扣费，仅切换账号权益状态。</p>
        <p>正式版支付渠道：微信 / 支付宝 / Apple IAP / Google Play / Stripe。</p>
        <p>免费层不含广告；Pro 的"无限"受公平使用政策约束（60 分钟/日）。</p>
      </div>
    </div>
  );
}
