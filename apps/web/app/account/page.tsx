"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { api, BillingSubscription, ensureUser } from "@/lib/api";
import { AuthSession, AuthUser, authApi } from "@/lib/auth-api";

const planLabel: Record<string, string> = { free: "免费", plus: "进阶", pro: "专业" };

const inputClass =
  "mt-1 w-full rounded-xl border border-[var(--line)] bg-white px-4 py-3 text-sm outline-none focus:border-[var(--ink)]";

function formatTime(value: string) {
  if (!value) return "—";
  const normalized = value.includes("T") ? value : `${value.replace(" ", "T")}Z`;
  const date = new Date(normalized);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("zh-CN", { hour12: false });
}

function describeError(error: unknown) {
  const text = String(error);
  if (text.includes("401")) return "登录已失效，请重新登录。";
  if (text.includes("429")) return "操作太频繁，请稍后再试。";
  if (text.includes("400")) return "输入无效，请检查后重试。";
  return "操作失败，请稍后再试。";
}

function describePasswordError(error: unknown) {
  const text = String(error);
  if (text.includes("401")) return "当前密码不正确。";
  if (text.includes("429")) return "尝试太频繁，请稍后再试。";
  if (text.includes("400")) return "新密码不符合要求（至少 8 位）。";
  return "密码更新失败，请稍后再试。";
}

export default function AccountPage() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    ensureUser()
      .then((next) => {
        if (active) setUser(next);
      })
      .catch(() => {
        if (active) setUser(null);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div data-testid="account-page" className="space-y-6 pt-4">
      <div>
        <span className="chip">账号</span>
        <h1 className="font-display mt-4 text-3xl font-bold">账号与安全</h1>
        <p className="mt-1 text-sm text-[var(--muted)]">管理邮箱验证、登录设备与密码。</p>
      </div>

      {loading ? (
        <div className="pt-10 text-center text-[var(--muted)]">加载中…</div>
      ) : !user ? (
        <LoggedOutNotice />
      ) : user.is_guest ? (
        <GuestNotice />
      ) : (
        <AccountPanel user={user} />
      )}
    </div>
  );
}

function LoggedOutNotice() {
  return (
    <div className="card max-w-xl p-6">
      <div className="font-display text-xl font-bold">还没有登录</div>
      <p className="mt-2 text-sm text-[var(--muted)]">
        登录或注册后，可以管理邮箱验证、登录设备和密码。
      </p>
      <Link href="/login" className="btn btn-primary mt-5">
        去登录 / 注册
      </Link>
      <p className="mt-3 text-xs text-[var(--muted)]">
        忘记密码？
        <Link href="/reset" className="underline">
          通过邮箱重置
        </Link>
      </p>
    </div>
  );
}

function GuestNotice() {
  return (
    <div className="card max-w-xl p-6">
      <div className="font-display text-xl font-bold">当前是游客模式</div>
      <p className="mt-2 text-sm text-[var(--muted)]">
        游客账号没有邮箱和密码。绑定邮箱后才能验证邮箱、管理登录设备和修改密码。
      </p>
      <Link href="/login" className="btn btn-primary mt-5">
        绑定邮箱
      </Link>
    </div>
  );
}

function AccountPanel({ user }: { user: AuthUser }) {
  const [sessions, setSessions] = useState<AuthSession[] | null>(null);
  const [sessionsError, setSessionsError] = useState("");
  const [sessionMessage, setSessionMessage] = useState("");
  const [devToken, setDevToken] = useState("");
  const [verifyMessage, setVerifyMessage] = useState("");
  const [copied, setCopied] = useState(false);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [passwordMessage, setPasswordMessage] = useState("");
  const [passwordError, setPasswordError] = useState("");
  const [busy, setBusy] = useState<"verify" | "sessions" | "password" | null>(null);

  const verified = Boolean(user.email_verified);

  useEffect(() => {
    void loadSessions();
  }, []);

  async function loadSessions() {
    setSessionsError("");
    try {
      const data = await authApi.sessions();
      setSessions(data.sessions);
    } catch {
      setSessions([]);
      setSessionsError("登录设备列表加载失败。");
    }
  }

  async function sendVerify() {
    setBusy("verify");
    setVerifyMessage("");
    setDevToken("");
    try {
      const res = await authApi.requestVerify();
      setVerifyMessage(
        res.dev_token ? "验证邮件已发送。演示环境可直接使用下方 token。" : "验证邮件已发送，请查收邮箱。"
      );
      if (res.dev_token) setDevToken(res.dev_token);
    } catch (error) {
      setVerifyMessage(describeError(error));
    } finally {
      setBusy(null);
    }
  }

  async function copyDevToken() {
    try {
      await navigator.clipboard.writeText(devToken);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setVerifyMessage("复制失败，请手动选中 token。");
    }
  }

  async function revokeOthers() {
    setBusy("sessions");
    setSessionMessage("");
    try {
      const res = await authApi.revokeOtherSessions();
      setSessionMessage(res.revoked > 0 ? `已退出 ${res.revoked} 台其他设备。` : "没有其他需要退出的设备。");
      await loadSessions();
    } catch (error) {
      setSessionMessage(describeError(error));
    } finally {
      setBusy(null);
    }
  }

  async function changePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPasswordMessage("");
    setPasswordError("");
    if (newPassword.length < 8) {
      setPasswordError("新密码至少 8 位。");
      return;
    }
    setBusy("password");
    try {
      await authApi.changePassword(currentPassword, newPassword);
      setPasswordMessage("密码已更新，下次登录请使用新密码。");
      setCurrentPassword("");
      setNewPassword("");
    } catch (error) {
      setPasswordError(describePasswordError(error));
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="space-y-6">
      <div className="card p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="text-sm text-[var(--muted)]">当前账号</div>
            <div className="font-display mt-1 text-3xl font-bold">{user.name}</div>
            <div data-testid="account-email" className="mt-1 text-sm text-[var(--muted)]">{user.email ?? "未绑定邮箱"}</div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="chip">计划 · {planLabel[user.plan] ?? user.plan}</span>
            <span className="chip">角色 · {user.role === "admin" ? "管理员" : "学习者"}</span>
            <span className="chip" style={{ color: verified ? "var(--green)" : "var(--accent)" }}>
              {verified ? "已验证" : "未验证"}
            </span>
          </div>
        </div>

        {!verified && (
          <div className="mt-6 rounded-xl bg-[var(--paper-2)] p-4">
            <div className="text-sm font-semibold">邮箱还没验证</div>
            <p className="mt-1 text-sm text-[var(--muted)]">验证邮箱后，找回密码才有可靠的接收地址。</p>
            <button
              onClick={sendVerify}
              disabled={busy === "verify"}
              className="btn btn-primary mt-3 disabled:opacity-50"
            >
              {busy === "verify" ? "发送中…" : "发送验证邮件"}
            </button>

            {devToken && (
              <div className="mt-3">
                <div className="text-xs text-[var(--muted)]">演示环境直接使用此 token</div>
                <div className="mt-1 flex gap-2">
                  <input
                    readOnly
                    value={devToken}
                    onFocus={(event) => event.currentTarget.select()}
                    className="w-full rounded-xl border border-[var(--line)] bg-white px-4 py-2 text-sm outline-none"
                  />
                  <button onClick={copyDevToken} className="btn btn-ghost shrink-0">
                    {copied ? "已复制" : "复制"}
                  </button>
                </div>
              </div>
            )}

            {verifyMessage && <div className="mt-3 text-sm">{verifyMessage}</div>}
          </div>
        )}
      </div>

      <BillingPanel plan={user.plan} />

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card p-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="font-display text-lg font-bold">登录设备</div>
              <p className="mt-1 text-sm text-[var(--muted)]">在其他设备上登录的会话可以一次退出。</p>
            </div>
            <button
              onClick={revokeOthers}
              disabled={busy === "sessions" || !sessions || sessions.length <= 1}
              className="btn btn-ghost disabled:opacity-50"
            >
              {busy === "sessions" ? "处理中…" : "退出其他设备"}
            </button>
          </div>

          <div className="mt-4 space-y-2">
            {sessions === null && <div className="text-sm text-[var(--muted)]">加载中…</div>}
            {sessionsError && (
              <div className="flex items-center justify-between gap-3 rounded-xl bg-[var(--paper-2)] px-3 py-2 text-sm">
                <span>{sessionsError}</span>
                <button onClick={loadSessions} className="underline">
                  重试
                </button>
              </div>
            )}
            {sessions?.length === 0 && !sessionsError && (
              <div className="text-sm text-[var(--muted)]">暂无有效会话。</div>
            )}
            {sessions?.map((session, index) => (
              <div
                key={`${session.created_at}-${index}`}
                className="rounded-xl border border-[var(--line)] px-4 py-3 text-sm"
              >
                <div className="flex items-center justify-between gap-3">
                  <span>登录时间 {formatTime(session.created_at)}</span>
                  {session.current && (
                    <span className="chip" style={{ color: "var(--green)" }}>
                      当前设备
                    </span>
                  )}
                </div>
                <div className="mt-1 text-xs text-[var(--muted)]">有效期至 {formatTime(session.expires_at)}</div>
              </div>
            ))}
          </div>

          {sessionMessage && <div className="mt-3 rounded-xl bg-[var(--paper-2)] px-4 py-3 text-sm">{sessionMessage}</div>}
        </div>

        <form onSubmit={changePassword} className="card p-6">
          <div className="font-display text-lg font-bold">修改密码</div>
          <p className="mt-1 text-sm text-[var(--muted)]">新密码至少 8 位。</p>

          <label className="mt-4 block text-sm">
            <span className="text-[var(--muted)]">当前密码</span>
            <input
              type="password"
              autoComplete="current-password"
              value={currentPassword}
              onChange={(event) => setCurrentPassword(event.target.value)}
              required
              className={inputClass}
            />
          </label>

          <label className="mt-3 block text-sm">
            <span className="text-[var(--muted)]">新密码</span>
            <input
              type="password"
              autoComplete="new-password"
              minLength={8}
              value={newPassword}
              onChange={(event) => setNewPassword(event.target.value)}
              required
              className={inputClass}
            />
          </label>

          <button type="submit" disabled={busy === "password"} className="btn btn-primary mt-5 w-full disabled:opacity-50">
            {busy === "password" ? "更新中…" : "更新密码"}
          </button>

          {passwordError && (
            <div className="mt-3 rounded-xl bg-[var(--paper-2)] px-4 py-3 text-sm" style={{ color: "var(--accent)" }}>
              {passwordError}
            </div>
          )}
          {passwordMessage && (
            <div className="mt-3 rounded-xl bg-[var(--paper-2)] px-4 py-3 text-sm" style={{ color: "var(--green)" }}>
              {passwordMessage}
            </div>
          )}
        </form>
      </div>
    </div>
  );
}

function BillingPanel({ plan }: { plan: AuthUser["plan"] }) {
  const [subscription, setSubscription] = useState<BillingSubscription | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<"cancel" | "resume" | null>(null);

  useEffect(() => {
    void load();
  }, []);

  async function load() {
    setError("");
    try {
      setSubscription(await api.billingSubscription());
    } catch {
      setError("订阅信息加载失败。");
    }
  }

  async function cancel() {
    setBusy("cancel");
    setError("");
    setMessage("");
    try {
      setSubscription(await api.cancelBilling());
      setMessage("已取消续订，当前周期结束前仍可使用付费权益。");
    } catch {
      setError("取消续订失败，请稍后重试。");
    } finally {
      setBusy(null);
    }
  }

  async function resume() {
    setBusy("resume");
    setError("");
    setMessage("");
    try {
      setSubscription(await api.resumeBilling());
      setMessage("已恢复续订。");
    } catch {
      setError("恢复续订失败，请稍后重试。");
    } finally {
      setBusy(null);
    }
  }

  if (error && !subscription) {
    return (
      <div className="card p-6">
        <div className="flex items-center justify-between gap-3">
          <div className="font-display text-lg font-bold">订阅</div>
          <button onClick={load} className="text-sm underline">
            重试
          </button>
        </div>
        <p className="mt-2 text-sm text-[var(--muted)]">{error}</p>
      </div>
    );
  }

  if (!subscription) {
    return <div className="card p-6 text-sm text-[var(--muted)]">订阅信息加载中…</div>;
  }

  const displayPlan = plan === "free" ? "free" : subscription.plan;
  const active = plan !== "free" && subscription.active;
  const cancelled = plan !== "free" && subscription.status === "cancelled";

  return (
    <div className="card p-6" data-testid="billing-panel">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="font-display text-lg font-bold">订阅</div>
          <p className="mt-1 text-sm text-[var(--muted)]">管理当前计划与自动续订。</p>
        </div>
        <span className="chip">{planLabel[displayPlan] ?? displayPlan}</span>
      </div>

      <div className="mt-4 grid gap-2 rounded-xl bg-[var(--paper-2)] px-4 py-3 text-sm sm:grid-cols-3">
        <div>
          <div className="text-xs text-[var(--muted)]">状态</div>
          <div>{cancelled ? "已取消续订" : active ? "生效中" : displayPlan === "free" ? "免费" : subscription.status === "expired" ? "已到期" : "未开通"}</div>
        </div>
        <div>
          <div className="text-xs text-[var(--muted)]">到期时间</div>
          <div>{subscription.expires_at ? formatTime(subscription.expires_at) : "—"}</div>
        </div>
        <div>
          <div className="text-xs text-[var(--muted)]">剩余</div>
          <div>{active ? `${subscription.days_left} 天` : "—"}</div>
        </div>
      </div>

      <div className="mt-4 flex flex-wrap gap-3">
        {displayPlan === "free" ? (
          <Link href="/pricing" className="btn btn-primary">
            查看升级方案
          </Link>
        ) : cancelled && active ? (
          <button onClick={resume} disabled={busy !== null} className="btn btn-primary disabled:opacity-50">
            {busy === "resume" ? "处理中…" : "恢复续订"}
          </button>
        ) : active ? (
          <button onClick={cancel} disabled={busy !== null} className="btn btn-ghost disabled:opacity-50">
            {busy === "cancel" ? "处理中…" : "取消续订"}
          </button>
        ) : (
          <Link href="/pricing" className="btn btn-primary">
            重新订阅
          </Link>
        )}
      </div>

      {message && (
        <div className="mt-3 rounded-xl bg-[var(--paper-2)] px-4 py-3 text-sm" style={{ color: "var(--green)" }}>
          {message}
        </div>
      )}
      {error && (
        <div className="mt-3 rounded-xl bg-[var(--paper-2)] px-4 py-3 text-sm" style={{ color: "var(--accent)" }}>
          {error}
        </div>
      )}
    </div>
  );
}
