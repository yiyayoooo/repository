export type TrackId = "kaoyan" | "workplace" | "travel" | "daily";

export type LessonStatus = "draft" | "published";

export type ChoiceActivity = {
  type: "choice";
  prompt: string;
  options: string[];
  answer: number;
  explain: string;
};

export type FillActivity = {
  type: "fill";
  prompt: string;
  answer: string[];
  explain: string;
};

export type OrderActivity = {
  type: "order";
  prompt: string;
  items: string[];
  answer: string[];
  explain: string;
};

export type RetellActivity = {
  type: "retell";
  prompt: string;
  keywords: string[];
  min_hits: number;
  explain: string;
};

export type Activity = ChoiceActivity | FillActivity | OrderActivity | RetellActivity;

export type LessonAdmin = {
  id: string;
  track: TrackId;
  title: string;
  subtitle: string;
  cefr: string;
  minutes: number;
  sort: number;
  status: LessonStatus;
  objectives: string[];
  activities: Activity[];
};

export type LessonDraft = Omit<LessonAdmin, "status">;

export class ContentApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ContentApiError";
    this.status = status;
  }
}

const TOKEN_KEY = "yiyayo_token";

function authToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

function errorMessage(status: number, body: string): string {
  let detail = body;
  try {
    const data = JSON.parse(body) as { detail?: unknown; message?: unknown };
    if (typeof data.detail === "string") detail = data.detail;
    else if (typeof data.message === "string") detail = data.message;
  } catch {
    // Non-JSON body: fall back to the raw text.
  }
  detail = detail.trim().slice(0, 200);

  if (status === 403) return detail ? `需要管理员权限：${detail}` : "需要管理员权限";
  if (status === 401) return "登录已失效，请重新登录管理员账号";
  if (status === 409) return detail || "已发布的课程不能删除，请先取消发布";
  return detail ? `${status}: ${detail}` : `请求失败（${status}）`;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = authToken();
  const res = await fetch(path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init.headers || {}),
    },
  });

  if (!res.ok) {
    throw new ContentApiError(errorMessage(res.status, await res.text()), res.status);
  }
  return (await res.json()) as T;
}

function lessonPath(id: string): string {
  return `/api/admin/lessons/${encodeURIComponent(id)}`;
}

export const adminLessons = {
  list: async (): Promise<LessonAdmin[]> => {
    const data = await request<{ lessons: LessonAdmin[] }>("/api/admin/lessons");
    return data.lessons;
  },

  create: async (lesson: LessonDraft): Promise<LessonAdmin> => {
    const data = await request<{ lesson: LessonAdmin }>("/api/admin/lessons", {
      method: "POST",
      body: JSON.stringify({ lesson: { ...lesson, status: "draft" } }),
    });
    return data.lesson;
  },

  update: async (lesson: LessonAdmin): Promise<LessonAdmin> => {
    const data = await request<{ lesson: LessonAdmin }>(lessonPath(lesson.id), {
      method: "PUT",
      body: JSON.stringify({ lesson }),
    });
    return data.lesson;
  },

  setPublished: async (id: string, published: boolean): Promise<LessonAdmin> => {
    const data = await request<{ lesson: LessonAdmin }>(`${lessonPath(id)}/publish`, {
      method: "POST",
      body: JSON.stringify({ published }),
    });
    return data.lesson;
  },

  remove: async (id: string): Promise<void> => {
    await request<{ ok: true }>(lessonPath(id), { method: "DELETE" });
  },
};
