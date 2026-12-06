"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { notifyUserChanged } from "@/lib/api";
import { authApi } from "@/lib/auth-api";

type Tab = "forgot" | "reset" | "verify";

const tabs: { id: Tab; label: string }[] = [
  { id: "forgot", label: "忘记密码" },
  { id: "reset", label: "重置密码" },
  { id: "verify", label: "验证邮箱" },
];

const inputClass =
  "w-full rounded-xl border border-[var(--line)] bg-white px-4 py-3 text-sm outline-none focus:border-[var(--ink)]";

function describeError(tab: Tab, error: unknown) {
  const text = String(error);
  if (text.includes("429")) return "操作太频繁，请稍后再试。";
  if (tab === "verify") {
    if (text.includes("400")) return "token 无效或已过期。";
    return "邮箱验证失败，请稍后再试。";
  }
  if (tab === "reset") {
    if (text.includes("400")) return "token 无效或已过期，或新密码不符合要求（至少 8 位）。";
    return "密码重置失败，请稍后再试。";
  }
  return "提交失败，请稍后再试。";
}

export default function ResetPage() {
  const [tab, setTab] = useState<Tab>("forgot");
  const [email, setEmail] = useState("");
  const [token, setToken] = useState("");
  const [password, setPassword] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const urlToken = params.get("token") ?? "";
    const mode = (params.get("mode") ?? params.get("tab") ?? "").toLowerCase();
    if (urlToken) setToken(urlToken);
    if (mode === "verify" || mode === "email") setTab("verify");
    else if (mode === "forgot" || mode === "request") setTab("forgot");
    else if (urlToken) setTab("reset");
  }, []);

  function switchTab(next: Tab) {
    setTab(next);
    setMessage("");
    setError("");
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMessage("");
    setError("");

    if (tab === "reset" && password.length < 8) {
      setError("新密码至少 8 位。");
      return;
    }

    setBusy(true);
    try {
      if (tab === "forgot") {
        await authApi.forgot(email);
        setSent(true);
        setMessage("重置申请已提交。如果该邮箱已注册，会收到重置邮件。");
      } else if (tab === "reset") {
        await authApi.reset(token, password);
        setPassword("");
        setMessage("密码已重置，请使用新密码登录。");
      } else {
        await authApi.verify(token);
        notifyUserChanged();
        setMessage("邮箱验证成功。");
      }
    } catch (err) {
      setError(describeError(tab, err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-xl space-y-6 pt-4">
      <div>
        <span className="chip">账号</span>
        <h1 className="font-display mt-4 text-3xl font-bold">找回账号访问</h1>
        <p className="mt-1 text-sm text-[var(--muted)]">重置密码或验证邮箱。链接里的 token 会自动填入。</p>
      </div>

      <div className="card p-6">
        <div className="flex gap-2 rounded-full bg-[var(--paper-2)] p-1 text-sm">
          {tabs.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => switchTab(item.id)}
              className={`flex-1 rounded-full px-3 py-2 ${
                tab === item.id ? "bg-[var(--ink)] text-[var(--paper)]" : "text-[var(--muted)]"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>

        <form onSubmit={submit} className="mt-5 space-y-3">
          {tab === "forgot" && (
            <>
              <input
                type="email"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="注册邮箱"
                autoComplete="email"
                className={inputClass}
              />
              <button type="submit" disabled={busy} className="btn btn-primary w-full disabled:opacity-50">
                {busy ? "提交中…" : "发送重置邮件"}
              </button>

              {sent && (
                <div className="rounded-xl bg-[var(--paper-2)] p-4">
                  <div className="text-sm font-semibold">已有 token？</div>
                  <p className="mt-1 text-xs text-[var(--muted)]">
                    演示环境没有邮件服务，token 由后端提供。粘贴后继续重置密码。
                  </p>
                  <input
                    value={token}
                    onChange={(event) => setToken(event.target.value)}
                    placeholder="重置 token"
                    className={`${inputClass} mt-2`}
                  />
                  <button
                    type="button"
                    onClick={() => switchTab("reset")}
                    disabled={!token.trim()}
                    className="btn btn-ghost mt-3 w-full disabled:opacity-50"
                  >
                    去重置密码
                  </button>
                </div>
              )}
            </>
          )}

          {tab === "reset" && (
            <>
              <input
                value={token}
                onChange={(event) => setToken(event.target.value)}
                placeholder="重置 token"
                required
                className={inputClass}
              />
              <input
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder="新密码（至少 8 位）"
                minLength={8}
                autoComplete="new-password"
                required
                className={inputClass}
              />
              <button type="submit" disabled={busy} className="btn btn-primary w-full disabled:opacity-50">
                {busy ? "提交中…" : "重置密码"}
              </button>
            </>
          )}

          {tab === "verify" && (
            <>
              <input
                value={token}
                onChange={(event) => setToken(event.target.value)}
                placeholder="邮箱验证 token"
                required
                className={inputClass}
              />
              <button type="submit" disabled={busy} className="btn btn-primary w-full disabled:opacity-50">
                {busy ? "验证中…" : "验证邮箱"}
              </button>
            </>
          )}

          {error && (
            <div className="rounded-xl bg-[var(--paper-2)] px-4 py-3 text-sm" style={{ color: "var(--accent)" }}>
              {error}
            </div>
          )}
          {message && (
            <div className="rounded-xl bg-[var(--paper-2)] px-4 py-3 text-sm" style={{ color: "var(--green)" }}>
              {message}
            </div>
          )}

          {tab === "reset" && message && (
            <Link href="/login" className="btn btn-ghost w-full">
              去登录
            </Link>
          )}
          {tab === "verify" && message && (
            <Link href="/account" className="btn btn-ghost w-full">
              返回账号页
            </Link>
          )}
        </form>

        <p className="mt-4 text-xs text-[var(--muted)]">
          忘记邮箱或无法重置？<Link href="/login" className="underline">回到登录页</Link>
        </p>
      </div>
    </div>
  );
}
