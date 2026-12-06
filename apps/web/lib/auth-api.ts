import { getToken, User } from "@/lib/api";

export type AuthUser = User & {
  email_verified?: boolean;
  role?: "learner" | "admin";
};

export type AuthSession = {
  created_at: string;
  expires_at: string;
  current: boolean;
};

export type VerifyRequestResult = { sent: true; dev_token?: string };

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const res = await fetch(path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init.headers || {}),
    },
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`${res.status} ${res.statusText}${text ? `: ${text.slice(0, 200)}` : ""}`);
  }
  return (await res.json()) as T;
}

export const authApi = {
  requestVerify: () => request<VerifyRequestResult>("/api/auth/verify/request", { method: "POST" }),
  verify: (token: string) =>
    request<{ user: AuthUser }>("/api/auth/verify", {
      method: "POST",
      body: JSON.stringify({ token }),
    }),
  forgot: (email: string) =>
    request<{ sent: true }>("/api/auth/forgot", {
      method: "POST",
      body: JSON.stringify({ email }),
    }),
  reset: (token: string, password: string) =>
    request<{ ok: true }>("/api/auth/reset", {
      method: "POST",
      body: JSON.stringify({ token, password }),
    }),
  sessions: () => request<{ sessions: AuthSession[] }>("/api/auth/sessions"),
  revokeOtherSessions: () =>
    request<{ revoked: number }>("/api/auth/sessions?keep_current=1", { method: "DELETE" }),
  changePassword: (currentPassword: string, newPassword: string) =>
    request<{ ok: true }>("/api/auth/change-password", {
      method: "POST",
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    }),
};
