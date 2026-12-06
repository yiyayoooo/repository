"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, ensureUser, notifyUserChanged, setToken, User } from "@/lib/api";

export default function LoginPage() {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [mode, setMode] = useState<"login" | "register">("register");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    ensureUser()
      .then(setUser)
      .catch(() => setUser(null))
      .finally(() => setLoading(false));
  }, []);

  async function submit() {
    setBusy(true);
    setMessage("");
    try {
      const res = mode === "login" ? await api.login(email, password) : await api.register(email, password, name);
      setToken(res.token);
      notifyUserChanged();
      setUser(res.user);
      setMessage(mode === "login" ? "登录成功。" : "账号已创建，进度已绑定。");
      setPassword("");
    } catch (e) {
      setMessage(String(e).includes("409") ? "这个邮箱已经注册过了。" : "邮箱或密码不符合要求（密码至少 8 位）。");
    } finally {
      setBusy(false);
    }
  }

  async function upgrade() {
    setBusy(true);
    setMessage("");
    try {
      const res = await api.upgrade(email, password, name);
      notifyUserChanged();
      setUser(res.user);
      setMessage("已绑定邮箱，之后的进度会保存。");
      setPassword("");
    } catch (e) {
      setMessage(String(e).includes("409") ? "这个邮箱已经注册过了。" : "绑定失败，请检查邮箱与密码。");
    } finally {
      setBusy(false);
    }
  }

  async function logout() {
    await api.logout();
    setUser(null);
    notifyUserChanged();
    setMessage("已退出登录。");
  }

  async function continueAsGuest() {
    const guest = await api.guest();
    notifyUserChanged();
    setUser(guest);
    setMessage("已切换到游客模式。");
  }

  if (loading) return <div className="pt-20 text-center text-[var(--muted)]">加载中…</div>;

  return (
    <div className="grid gap-10 pt-8 lg:grid-cols-[1fr_420px]">
      <div>
        <span className="chip">账号</span>
        <h1 className="font-display mt-5 text-4xl font-bold leading-tight">
          把学习进度
          <br />
          保存下来。
        </h1>
        <p className="mt-4 max-w-md text-[var(--muted)]">
          游客模式可以直接体验，但进度只在这台设备上。绑定邮箱后，换设备、订阅、连续天数都会跟着账号走。
        </p>
        <ul className="mt-6 space-y-3 text-sm">
          {[
            "跨设备同步学习进度与连续天数",
            "订阅权益绑定账号，换手机不丢",
            "学习报告与错题记录长期保留",
            "邮箱只用于登录，不发营销邮件",
          ].map((item) => (
            <li key={item} className="flex gap-2">
              <span className="text-[var(--green)]">✓</span>
              <span>{item}</span>
            </li>
          ))}
        </ul>
      </div>

      <div className="card p-6">
        {user && !user.is_guest ? (
          <div>
            <div className="text-sm text-[var(--muted)]">当前账号</div>
            <div data-testid="auth-current-user" className="font-display mt-1 text-2xl font-bold">{user.name}</div>
            <div className="mt-1 text-sm text-[var(--muted)]">{user.email}</div>
            <div className="mt-5 grid grid-cols-3 gap-2 text-center">
              {[
                ["连续", `${user.streak} 天`],
                ["XP", String(user.xp)],
                ["计划", user.plan],
              ].map(([label, value]) => (
                <div key={label} className="rounded-xl bg-[var(--paper-2)] p-3">
                  <div className="text-xs text-[var(--muted)]">{label}</div>
                  <div className="mt-1 font-semibold capitalize">{value}</div>
                </div>
              ))}
            </div>
            <Link href="/learn" className="btn btn-primary mt-6 w-full">
              继续学习
            </Link>
            <button onClick={logout} data-testid="auth-logout" className="btn btn-ghost mt-3 w-full">
              退出登录
            </button>
          </div>
        ) : user?.is_guest ? (
          <div>
            <div className="text-sm text-[var(--muted)]">游客模式</div>
            <div className="mt-1 text-sm">
              当前进度已记录在游客账号里。绑定邮箱后会原样保留。
            </div>
            <div className="mt-5 space-y-3">
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="昵称（可选）"
                className="w-full rounded-xl border border-[var(--line)] bg-white px-4 py-3 text-sm outline-none focus:border-[var(--ink)]"
              />
              <input
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="邮箱"
                type="email"
                className="w-full rounded-xl border border-[var(--line)] bg-white px-4 py-3 text-sm outline-none focus:border-[var(--ink)]"
              />
              <input
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="密码（至少 8 位）"
                type="password"
                className="w-full rounded-xl border border-[var(--line)] bg-white px-4 py-3 text-sm outline-none focus:border-[var(--ink)]"
              />
            </div>
            <button onClick={upgrade} disabled={busy} className="btn btn-accent mt-5 w-full disabled:opacity-50">
              {busy ? "绑定中…" : "绑定邮箱，保存进度"}
            </button>
            <button onClick={logout} data-testid="auth-logout" className="btn btn-ghost mt-3 w-full">
              退出，改用已有账号
            </button>
          </div>
        ) : (
          <div>
            <div className="flex gap-2 rounded-full bg-[var(--paper-2)] p-1 text-sm">
              {(["register", "login"] as const).map((item) => (
                <button
                  key={item}
                  onClick={() => setMode(item)}
                  data-testid={`auth-tab-${item}`}
                  className={`flex-1 rounded-full px-3 py-2 ${
                    mode === item ? "bg-[var(--ink)] text-[var(--paper)]" : "text-[var(--muted)]"
                  }`}
                >
                  {item === "register" ? "注册" : "登录"}
                </button>
              ))}
            </div>
            <div className="mt-5 space-y-3">
              {mode === "register" && (
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  data-testid="auth-name"
                  placeholder="昵称（可选）"
                  className="w-full rounded-xl border border-[var(--line)] bg-white px-4 py-3 text-sm outline-none focus:border-[var(--ink)]"
                />
              )}
              <input
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                data-testid="auth-email"
                placeholder="邮箱"
                type="email"
                className="w-full rounded-xl border border-[var(--line)] bg-white px-4 py-3 text-sm outline-none focus:border-[var(--ink)]"
              />
              <input
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                data-testid="auth-password"
                placeholder="密码（至少 8 位）"
                type="password"
                className="w-full rounded-xl border border-[var(--line)] bg-white px-4 py-3 text-sm outline-none focus:border-[var(--ink)]"
              />
              {mode === "login" && (
                <div className="flex justify-end">
                  <Link href="/reset" className="text-xs text-[var(--muted)] underline-offset-4 hover:underline">
                    忘记密码？
                  </Link>
                </div>
              )}
            </div>
            <button onClick={submit} disabled={busy} data-testid="auth-submit" className="btn btn-accent mt-5 w-full disabled:opacity-50">
              {busy ? "处理中…" : mode === "register" ? "创建账号" : "登录"}
            </button>
            <button onClick={continueAsGuest} className="btn btn-ghost mt-3 w-full">
              先以游客体验
            </button>
          </div>
        )}

        {message && <div data-testid="auth-message" className="mt-4 rounded-xl bg-[var(--paper-2)] px-4 py-3 text-sm">{message}</div>}
        <p className="mt-4 text-xs text-[var(--muted)]">
          演示环境不发送验证邮件；生产环境会加邮箱验证与找回密码。
        </p>
      </div>
    </div>
  );
}
