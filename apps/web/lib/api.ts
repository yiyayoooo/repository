export type User = {
  id: number;
  name: string;
  email: string | null;
  is_guest: boolean;
  region: string;
  cefr: string;
  goal: string;
  plan: "free" | "plus" | "pro";
  role: "learner" | "admin";
  email_verified: boolean;
  xp: number;
  streak: number;
  freeze_cards: number;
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

export type ListenQuestion = {
  type: "choice" | "fill";
  options?: string[];
  answer?: number | string[];
  explain?: string;
};

export type Activity = {
  type: "choice" | "fill" | "order" | "retell" | "listen" | "shadow";
  prompt: string;
  audio?: string;
  question?: ListenQuestion;
  options?: string[];
  items?: string[];
  keywords?: string[];
  min_hits?: number;
  explain?: string;
};

export type Lesson = LessonSummary & { activities: Activity[] };

export type DailyTask = { id: string; label: string; done: boolean; progress: number; target: number };

export type Today = { tasks: DailyTask[]; lessons: number; answers: number; tutor_turns: number; xp: number };

export type PlanTask = {
  id: "review" | "lesson" | "tutor";
  kind: "review" | "lesson" | "tutor";
  title: string;
  reason: string;
  href: string;
  count?: number;
  lesson_id?: string | null;
  persona?: string;
};

export type DailyPlan = { tasks: PlanTask[]; source: string; goal: string; cefr: string };

export type GrowthToday = Today & {
  date: string;
  week_xp: number;
  streak: number;
  freeze_cards: number;
  plan: DailyPlan;
};

export type WeeklyPeriod = {
  start: string;
  end: string;
  lessons: number;
  answers: number;
  tutor_turns: number;
  xp: number;
  study_days: number;
  streak: number;
  weakest_track: string | null;
  weakest_track_name: string | null;
  weakest_track_avg: number | null;
  weakest_track_attempts: number;
};

export type WeeklyReport = {
  generated_at: string;
  period_days: number;
  range: { this_week: { start: string; end: string }; last_week: { start: string; end: string } };
  this_week: WeeklyPeriod;
  last_week: WeeklyPeriod;
  delta: Record<"lessons" | "answers" | "tutor_turns" | "xp" | "study_days", number>;
  has_data: boolean;
  streak: number;
  current_streak: number;
  weakest_track: string | null;
  message: string;
};

export type Quota = {
  day: string;
  plan: "free" | "plus" | "pro";
  role: "learner" | "admin";
  unlimited: boolean;
  lessons_used: number;
  lessons_limit: number | null;
  lessons_remaining: number | null;
  ai_seconds_used: number;
  ai_seconds_limit: number | null;
  ai_seconds_remaining: number | null;
  upgrade_url: string;
};

export type BillingSubscription = {
  plan: "free" | "plus" | "pro";
  status: "none" | "active" | "cancelled" | "expired" | string;
  started_at: string | null;
  expires_at: string | null;
  cancel_at_period_end: boolean;
  provider: string | null;
  active: boolean;
  days_left: number;
};

export type CheckoutInfo = {
  id: string;
  plan: "plus" | "pro";
  provider: string;
  status: "pending" | "paid" | "expired" | string;
  created_at: string;
  expires_at: string;
  confirmed_at: string | null;
  checkout_url: string;
};

export type SubscribeResult = {
  mode: "checkout" | "immediate";
  plan: "free" | "plus" | "pro";
  checkout_id: string | null;
  checkout_url: string | null;
  provider: string | null;
  expires_at?: string;
  user: User;
};

export type FunnelStep = {
  key: string;
  name: string;
  label: string;
  count: number;
  rate: number;
  overall: number;
  conversion: number;
};

export type AdminFunnel = {
  days: number;
  start: string;
  end: string;
  window: { start: string; end: string };
  steps: FunnelStep[];
  counts: Record<string, number>;
  registered: number;
  placement: number;
  first_lesson: number;
  first_tutor: number;
  paid: number;
};

export type RetentionCohort = {
  date: string;
  cohort: string;
  size: number;
  users: number;
  d1: number;
  d1_users: number;
  d1_rate: number;
  d7: number;
  d7_users: number;
  d7_rate: number;
};

export type AdminRetention = {
  days: number;
  start: string;
  end: string;
  cohorts: RetentionCohort[];
  summary: {
    cohorts: number;
    users: number;
    d1: number;
    d1_rate: number;
    d7: number;
    d7_rate: number;
  };
};

export type LeaderboardEntry = { id: number; name: string; xp: number };

export type ExamQuestion = {
  id: number;
  type: "choice" | "fill" | "order";
  prompt: string;
  options?: string[] | null;
  items?: string[] | null;
  lesson_title: string;
};

export type Exam = { id: string; track: string; total: number; seconds: number; questions: ExamQuestion[] };

export type ExamDetail = {
  id: number;
  prompt: string;
  your_answer: unknown;
  correct_answer: string;
  correct: boolean;
  explain: string;
};

export type ExamResult = {
  id: string;
  score: number;
  correct: number;
  total: number;
  xp_earned: number;
  detail: ExamDetail[];
};

export type ReviewItem = {
  id: number;
  lesson_id: string;
  lesson_title: string | null;
  activity_index: number;
  activity_type: "choice" | "fill" | "order" | "retell";
  prompt: string;
  user_answer: string;
  correct_answer: string;
  interval_days: number;
  ease: number;
  due_at: string;
  created_at: string;
  updated_at: string;
};

export type ReviewRating = "again" | "hard" | "good" | "easy";

const TOKEN_KEY = "yiyayo_token";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string) {
  window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken() {
  if (typeof window !== "undefined") window.localStorage.removeItem(TOKEN_KEY);
}

export function notifyUserChanged() {
  window.dispatchEvent(new Event("yiyayo:user"));
}

export class ApiError extends Error {
  status: number;
  body: unknown;

  constructor(status: number, message: string, body: unknown) {
    super(`${status}: ${message}`);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
  }
}

function errorMessage(body: unknown, fallback: string): string {
  if (typeof body === "string") return body.slice(0, 200);
  if (body && typeof body === "object") {
    const data = body as { detail?: unknown; message?: unknown };
    const detail = data.detail;
    if (typeof detail === "string") return detail;
    if (detail && typeof detail === "object" && "message" in detail) {
      return String((detail as { message: unknown }).message);
    }
    if (typeof data.message === "string") return data.message;
  }
  return fallback;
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
    let body: unknown = text;
    try {
      body = JSON.parse(text);
    } catch {
      // keep raw text
    }
    throw new ApiError(res.status, errorMessage(body, text.slice(0, 200)), body);
  }
  return (await res.json()) as T;
}

let guestPromise: Promise<User> | null = null;

async function guestLogin(): Promise<User> {
  const data = await request<{ token: string; user: User }>("/api/auth/guest", {
    method: "POST",
    body: JSON.stringify({ name: "学习者", goal: "kaoyan" }),
  });
  setToken(data.token);
  return data.user;
}

export async function ensureUser(): Promise<User> {
  const token = getToken();
  if (token) {
    try {
      const data = await request<{ user: User }>("/api/me");
      return data.user;
    } catch {
      clearToken();
    }
  }
  if (!guestPromise) {
    guestPromise = guestLogin().finally(() => {
      guestPromise = null;
    });
  }
  return guestPromise;
}

export const api = {
  me: () =>
    request<{
      user: User;
      attempts: { lesson_id: string; score: number }[];
      completed_lessons: number;
      total_lessons: number;
      today: Today;
    }>("/api/me"),
  register: (email: string, password: string, name: string) =>
    request<{ token: string; user: User }>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password, name }),
    }),
  login: (email: string, password: string) =>
    request<{ token: string; user: User }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  guest: guestLogin,
  upgrade: (email: string, password: string, name: string) =>
    request<{ user: User }>("/api/auth/upgrade", {
      method: "POST",
      body: JSON.stringify({ email, password, name }),
    }),
  logout: async () => {
    try {
      await request("/api/auth/logout", { method: "POST" });
    } finally {
      clearToken();
    }
  },
  tracks: () => request<{ tracks: Track[] }>("/api/catalog/tracks"),
  lessons: (track?: string) =>
    request<{ lessons: LessonSummary[] }>(`/api/catalog/lessons${track ? `?track=${track}` : ""}`),
  lesson: (id: string) => request<Lesson>(`/api/lessons/${id}`),
  answer: (id: string, activityIndex: number, answer: unknown) =>
    request<{ correct: boolean; score: number; expected: string; explain: string; today: { tasks: DailyTask[]; xp: number } }>(
      `/api/lessons/${id}/answer`,
      { method: "POST", body: JSON.stringify({ activity_index: activityIndex, answer }) }
    ),
  complete: (id: string, score: number) =>
    request<{
      xp_earned: number;
      score: number;
      streak: number;
      user: User;
      today: { tasks: DailyTask[]; xp: number };
    }>(`/api/lessons/${id}/complete`, { method: "POST", body: JSON.stringify({ score }) }),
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
  tutorTurn: (persona: string, stage: number, text: string, durationMs = 0) =>
    request<{
      reply: string;
      stage: number;
      done: boolean;
      tip: string | null;
      source: "llm" | "script";
      today: { tasks: DailyTask[]; xp: number };
    }>(
      "/api/tutor/turn",
      { method: "POST", body: JSON.stringify({ persona, stage, text, duration_ms: durationMs }) }
    ),
  growthToday: () => request<GrowthToday>("/api/growth/today"),
  weeklyReport: () => request<WeeklyReport>("/api/growth/weekly"),
  quota: () => request<Quota>("/api/quota"),
  leaderboard: () =>
    request<{ week_start: string; entries: LeaderboardEntry[]; me: LeaderboardEntry & { rank: number } }>(
      "/api/growth/leaderboard"
    ),
  plans: () =>
    request<{
      plans: { id: string; name: string; price_cn: string; price_global: string; ai_minutes: number; features: string[] }[];
    }>("/api/plans"),
  subscribe: (plan: string) =>
    request<SubscribeResult>("/api/subscribe", { method: "POST", body: JSON.stringify({ plan }) }),
  billingSubscription: () => request<BillingSubscription>("/api/billing/subscription"),
  billingCheckout: (id: string) => request<CheckoutInfo>(`/api/billing/checkout/${id}`),
  confirmBillingCheckout: (id: string) =>
    request<{ user: User; subscription: BillingSubscription; checkout: CheckoutInfo; duplicate: boolean }>(
      `/api/billing/checkout/${id}/confirm`,
      { method: "POST" }
    ),
  cancelBilling: () => request<BillingSubscription>("/api/billing/cancel", { method: "POST" }),
  resumeBilling: () => request<BillingSubscription>("/api/billing/resume", { method: "POST" }),
  createExam: (track: string, count = 8) =>
    request<Exam>("/api/exams", { method: "POST", body: JSON.stringify({ track, count }) }),
  submitExam: (id: string, answers: unknown[]) =>
    request<ExamResult>(`/api/exams/${id}/submit`, { method: "POST", body: JSON.stringify({ answers }) }),
  getExam: (id: string) => request<Exam | (ExamResult & { detail: ExamDetail[] })>(`/api/exams/${id}`),
  reviewQueue: () => request<{ items: ReviewItem[]; count: number }>("/api/review/queue"),
  rateReview: (id: number, rating: ReviewRating) =>
    request<{ item: ReviewItem }>(`/api/review/${id}`, {
      method: "POST",
      body: JSON.stringify({ rating }),
    }),
  adminStats: () =>
    request<{
      users: number;
      registered: number;
      guests: number;
      active_today: number;
      attempts: number;
      exams: number;
      avg_score: number;
      plans: Record<string, number>;
      lessons_by_track: Record<string, number>;
      recent: { name: string; lesson_id: string; score: number; completed_at: string }[];
    }>("/api/admin/stats"),
  savePlacement: (cefr: string, goal?: string) =>
    request<{ user: User }>("/api/placement", { method: "POST", body: JSON.stringify({ cefr, goal }) }),
  adminFunnel: (days = 30) => request<AdminFunnel>(`/api/admin/funnel?days=${days}`),
  adminRetention: (days = 56) => request<AdminRetention>(`/api/admin/retention?days=${days}`),
};
