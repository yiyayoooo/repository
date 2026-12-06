export type User = {
  id: number;
  name: string;
  region: string;
  cefr: string;
  goal: string;
  plan: "free" | "plus" | "pro";
  xp: number;
  streak: number;
  last_study: string | null;
};

export type Track = { id: string; name: string; desc: string; color: string; lessons: number };

export type LessonSummary = {
  id: string;
  track: string;
  title: string;
  subtitle: string;
  cefr: string;
  minutes: number;
  objectives: string[];
  activity_count: number;
};

export type Activity = {
  type: "choice" | "fill" | "order" | "retell";
  prompt: string;
  options?: string[];
  items?: string[];
  keywords?: string[];
  explain?: string;
};

export type Lesson = LessonSummary & { activities: Activity[] };

const TOKEN_KEY = "yiyayo_token";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string) {
  window.localStorage.setItem(TOKEN_KEY, token);
}

export function notifyUserChanged() {
  window.dispatchEvent(new Event("yiyayo:user"));
}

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
    throw new Error(`${res.status}: ${text.slice(0, 200)}`);
  }
  return (await res.json()) as T;
}

export async function ensureUser(): Promise<User> {
  const token = getToken();
  if (token) {
    try {
      const data = await request<{ user: User }>("/api/me");
      return data.user;
    } catch {
      window.localStorage.removeItem(TOKEN_KEY);
    }
  }
  const data = await request<{ token: string; user: User }>("/api/auth/demo", {
    method: "POST",
    body: JSON.stringify({ name: "学习者", goal: "kaoyan" }),
  });
  setToken(data.token);
  return data.user;
}

export const api = {
  me: () => request<{ user: User; attempts: { lesson_id: string; score: number }[]; completed_lessons: number; total_lessons: number }>("/api/me"),
  tracks: () => request<{ tracks: Track[] }>("/api/catalog/tracks"),
  lessons: (track?: string) =>
    request<{ lessons: LessonSummary[] }>(`/api/catalog/lessons${track ? `?track=${track}` : ""}`),
  lesson: (id: string) => request<Lesson>(`/api/lessons/${id}`),
  answer: (id: string, activityIndex: number, answer: unknown) =>
    request<{ correct: boolean; score: number; expected: string; explain: string }>(
      `/api/lessons/${id}/answer`,
      { method: "POST", body: JSON.stringify({ activity_index: activityIndex, answer }) }
    ),
  complete: (id: string, score: number) =>
    request<{ xp_earned: number; score: number; streak: number; user: User }>(
      `/api/lessons/${id}/complete`,
      { method: "POST", body: JSON.stringify({ score }) }
    ),
  tutorStart: (persona: string) =>
    request<{
      persona: string;
      name: string;
      role: string;
      tagline: string;
      color: string;
      reply: string;
      stage: number;
      total_stages: number;
      done: boolean;
    }>("/api/tutor/sessions", { method: "POST", body: JSON.stringify({ persona }) }),
  tutorTurn: (persona: string, stage: number, text: string) =>
    request<{ reply: string; stage: number; done: boolean; tip: string | null }>("/api/tutor/turn", {
      method: "POST",
      body: JSON.stringify({ persona, stage, text }),
    }),
  plans: () =>
    request<{
      plans: { id: string; name: string; price_cn: string; price_global: string; ai_minutes: number; features: string[] }[];
    }>("/api/plans"),
  subscribe: (plan: string) =>
    request<{ user: User; plan: string }>("/api/subscribe", { method: "POST", body: JSON.stringify({ plan }) }),
  adminStats: () =>
    request<{
      users: number;
      attempts: number;
      avg_score: number;
      plans: Record<string, number>;
      lessons_by_track: Record<string, number>;
      recent: { name: string; lesson_id: string; score: number; completed_at: string }[];
    }>("/api/admin/stats"),
};
