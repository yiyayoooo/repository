"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { api, CheckoutInfo, ensureUser, notifyUserChanged, User } from "@/lib/api";

const planLabel: Record<string, string> = { plus: "进阶", pro: "专业" };

export default function CheckoutPage() {
  const params = useParams<{ checkoutId: string }>();
  const checkoutId = Array.isArray(params.checkoutId) ? params.checkoutId[0] : params.checkoutId;
  const [user, setUser] = useState<User | null>(null);
  const [checkout, setCheckout] = useState<CheckoutInfo | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  useEffect(() => {
    let active = true;
    ensureUser()
      .then(async (next) => {
        if (!active) return;
        setUser(next);
        const info = await api.billingCheckout(checkoutId);
        if (active) setCheckout(info);
      })
      .catch((err) => {
        if (active) setError(String(err).includes("404") ? "结账会话不存在。" : "结账信息加载失败。");
      });
    return () => {
      active = false;
    };
  }, [checkoutId]);

  async function confirm() {
    setBusy(true);
    setError("");
    try {
      const result = await api.confirmBillingCheckout(checkoutId);
      setUser(result.user);
      setCheckout(result.checkout);
      setDone(true);
      notifyUserChanged();
    } catch (err) {
      const text = String(err);
      setError(
        text.includes("410")
          ? "结账会话已过期，请返回价格页重新选择。"
          : text.includes("409")
            ? "该结账会话已处理，请查看账号页。"
            : "开通失败，请稍后重试。"
      );
    } finally {
      setBusy(false);
    }
  }

  if (error && !checkout) {
    return (
      <div className="mx-auto max-w-xl pt-10">
        <div className="card p-6 text-center">
          <div className="font-display text-xl font-bold">无法打开结账</div>
          <p className="mt-2 text-sm text-[var(--muted)]">{error}</p>
          <Link href="/pricing" className="btn btn-primary mt-5">
            返回价格页
          </Link>
        </div>
      </div>
    );
  }

  if (!checkout || !user) {
    return <div className="pt-10 text-center text-[var(--muted)]">加载结账信息…</div>;
  }

  const paid = done || checkout.status === "paid";

  return (
    <div className="mx-auto max-w-xl pt-8">
      <div className="card p-6">
        <span className="chip">演示结账</span>
        <h1 className="font-display mt-4 text-3xl font-bold">
          {paid ? "订阅已开通" : `开通 ${planLabel[checkout.plan] ?? checkout.plan}`}
        </h1>
        <p className="mt-2 text-sm text-[var(--muted)]">
          {paid
            ? "权益已写入账号，可在账号页查看到期日或取消续订。"
            : "这是本地 mock 结账，不会产生真实扣费。确认后立即获得 30 天权益。"}
        </p>

        <div className="mt-6 space-y-2 rounded-xl bg-[var(--paper-2)] px-4 py-3 text-sm">
          <div className="flex justify-between gap-3">
            <span className="text-[var(--muted)]">计划</span>
            <span>{planLabel[checkout.plan] ?? checkout.plan}</span>
          </div>
          <div className="flex justify-between gap-3">
            <span className="text-[var(--muted)]">账号</span>
            <span>{user.name}</span>
          </div>
          <div className="flex justify-between gap-3">
            <span className="text-[var(--muted)]">提供方</span>
            <span>{checkout.provider}</span>
          </div>
        </div>

        {error && (
          <div className="mt-4 rounded-xl bg-[var(--paper-2)] px-4 py-3 text-sm" style={{ color: "var(--accent)" }}>
            {error}
          </div>
        )}

        {paid ? (
          <div className="mt-6 flex flex-wrap gap-3">
            <Link href="/account" className="btn btn-primary">
              查看订阅
            </Link>
            <Link href="/learn" className="btn btn-ghost">
              开始学习
            </Link>
          </div>
        ) : (
          <button onClick={confirm} disabled={busy} className="btn btn-primary mt-6 w-full disabled:opacity-50">
            {busy ? "处理中…" : "确认开通（演示环境）"}
          </button>
        )}
      </div>
    </div>
  );
}
