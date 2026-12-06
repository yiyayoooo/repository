"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  LessonAdmin,
  LessonDraft,
  TrackId,
  adminLessons,
} from "@/lib/content-api";

const TRACKS: { id: TrackId; label: string }[] = [
  { id: "kaoyan", label: "考研" },
  { id: "workplace", label: "职场" },
  { id: "travel", label: "旅游" },
  { id: "daily", label: "日常" },
];

const ACTIVITY_TYPES = ["choice", "fill", "order", "retell"] as const;

const inputCls =
  "w-full rounded-lg border border-[var(--line)] bg-[var(--paper)] px-3 py-2 text-sm text-[var(--ink)] outline-none transition focus:border-[var(--ink)] disabled:cursor-not-allowed disabled:opacity-60";

const ACTIVITY_PLACEHOLDER = `[
  {
    "type": "choice",
    "prompt": "Choose the best answer.",
    "options": ["A", "B"],
    "answer": 0,
    "explain": "A fits the context."
  }
]`;

type FormState = {
  id: string;
  track: TrackId;
  title: string;
  subtitle: string;
  cefr: string;
  minutes: string;
  sort: string;
  objectives: string;
  activities: string;
};

type FieldErrors = Partial<Record<keyof FormState, string>>;

type Toast = { kind: "success" | "error"; text: string };

function emptyForm(track: TrackId = "kaoyan"): FormState {
  return {
    id: "",
    track,
    title: "",
    subtitle: "",
    cefr: "",
    minutes: "10",
    sort: "10",
    objectives: "",
    activities: "[]",
  };
}

function lessonToForm(lesson: LessonAdmin): FormState {
  return {
    id: lesson.id,
    track: lesson.track,
    title: lesson.title,
    subtitle: lesson.subtitle,
    cefr: lesson.cefr,
    minutes: String(lesson.minutes),
    sort: String(lesson.sort),
    objectives: lesson.objectives.join("\n"),
    activities: JSON.stringify(lesson.activities, null, 2),
  };
}

function isStringArray(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item) => typeof item === "string");
}

function validateActivities(value: unknown): string | null {
  if (!Array.isArray(value)) return "activities 必须是数组";
  for (let i = 0; i < value.length; i++) {
    const raw: unknown = value[i];
    const at = `第 ${i + 1} 个活动`;
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) return `${at}必须是对象`;
    const item = raw as Record<string, unknown>;
    const type = item.type;
    if (typeof type !== "string" || !ACTIVITY_TYPES.includes(type as (typeof ACTIVITY_TYPES)[number])) {
      return `${at}的 type 需为 choice / fill / order / retell`;
    }
    if (typeof item.prompt !== "string" || !item.prompt.trim()) return `${at}缺少 prompt`;
    if (item.explain !== undefined && typeof item.explain !== "string") return `${at}的 explain 必须是字符串`;

    if (type === "choice") {
      if (!isStringArray(item.options) || item.options.length < 2) return `${at}的 options 至少需要 2 项`;
      if (
        typeof item.answer !== "number" ||
        !Number.isInteger(item.answer) ||
        item.answer < 0 ||
        item.answer >= item.options.length
      ) {
        return `${at}的 answer 需为 0 到 ${item.options.length - 1} 的整数`;
      }
    } else if (type === "fill") {
      if (!isStringArray(item.answer) || item.answer.length === 0) return `${at}的 answer 需为非空字符串数组`;
    } else if (type === "order") {
      if (!isStringArray(item.items) || item.items.length < 2) return `${at}的 items 至少需要 2 项`;
      if (!isStringArray(item.answer) || item.answer.length === 0) return `${at}的 answer 需为非空字符串数组`;
      const pool = new Set(item.items);
      if (!item.answer.every((entry) => pool.has(entry))) return `${at}的 answer 只能使用 items 中的内容`;
    } else {
      if (!isStringArray(item.keywords) || item.keywords.length === 0) return `${at}的 keywords 需为非空字符串数组`;
      if (typeof item.min_hits !== "number" || !Number.isInteger(item.min_hits) || item.min_hits < 1) {
        return `${at}的 min_hits 需为正整数`;
      }
    }
  }
  return null;
}

function parseActivities(text: string): { activities?: Activity[]; error?: string } {
  let parsed: unknown;
  try {
    parsed = JSON.parse(text);
  } catch (e) {
    return { error: `JSON 解析失败：${e instanceof Error ? e.message : "格式有误"}` };
  }
  const error = validateActivities(parsed);
  return error ? { error } : { activities: parsed as Activity[] };
}

function buildDraft(form: FormState, activities: Activity[]): LessonDraft {
  return {
    id: form.id.trim(),
    track: form.track,
    title: form.title.trim(),
    subtitle: form.subtitle.trim(),
    cefr: form.cefr.trim().toUpperCase(),
    minutes: Number(form.minutes),
    sort: Number(form.sort),
    objectives: form.objectives
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean),
    activities,
  };
}

function validateForm(form: FormState): { draft?: LessonDraft; errors: FieldErrors } {
  const errors: FieldErrors = {};

  if (!form.id.trim()) errors.id = "请填写课程 ID";
  else if (!/^[A-Za-z0-9][A-Za-z0-9_-]*$/.test(form.id.trim())) {
    errors.id = "ID 只能包含字母、数字、- 和 _";
  }
  if (!form.title.trim()) errors.title = "请填写课程标题";
  if (!form.cefr.trim()) errors.cefr = "请填写 CEFR 等级，如 B1";
  if (!/^\d+$/.test(form.minutes) || Number(form.minutes) < 1) errors.minutes = "请输入大于 0 的整数";
  if (!/^\d+$/.test(form.sort)) errors.sort = "请输入 0 或更大的整数";

  const parsed = parseActivities(form.activities);
  if (parsed.error) errors.activities = parsed.error;

  if (Object.keys(errors).length > 0 || !parsed.activities) return { errors };
  return { draft: buildDraft(form, parsed.activities), errors };
}

function errText(e: unknown): string {
  return e instanceof Error ? e.message : "操作失败，请稍后重试";
}

function Field({
  label,
  error,
  hint,
  children,
}: {
  label: string;
  error?: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <label className="block">
      <span className="text-xs font-medium text-[var(--muted)]">{label}</span>
      <div className="mt-1">{children}</div>
      {error ? (
        <div className="mt-1 text-[11px] text-[var(--accent)]">{error}</div>
      ) : hint ? (
        <div className="mt-1 text-[11px] text-[var(--muted)]">{hint}</div>
      ) : null}
    </label>
  );
}

export default function AdminContentPage() {
  const [lessons, setLessons] = useState<LessonAdmin[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [filter, setFilter] = useState<TrackId | "all">("all");

  const [editorOpen, setEditorOpen] = useState(false);
  const [editing, setEditing] = useState<LessonAdmin | null>(null);
  const [form, setForm] = useState<FormState>(emptyForm());
  const [snapshot, setSnapshot] = useState("");
  const [errors, setErrors] = useState<FieldErrors>({});
  const [saving, setSaving] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [toast, setToast] = useState<Toast | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setLoadError("");
    try {
      setLessons(await adminLessons.list());
    } catch (e) {
      setLoadError(errText(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 3200);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const counts = useMemo(() => {
    const map: Record<TrackId, number> = { kaoyan: 0, workplace: 0, travel: 0, daily: 0 };
    for (const lesson of lessons) map[lesson.track] += 1;
    return map;
  }, [lessons]);

  const groups = useMemo(
    () =>
      TRACKS.filter((track) => filter === "all" || filter === track.id).map((track) => ({
        ...track,
        items: lessons
          .filter((lesson) => lesson.track === track.id)
          .sort((a, b) => a.sort - b.sort || a.title.localeCompare(b.title)),
      })),
    [lessons, filter]
  );

  const dirty = editorOpen && JSON.stringify(form) !== snapshot;
  const published = editing?.status === "published";
  const publishHint = !editing
    ? "保存课程后才能发布"
    : dirty
      ? "有未保存的修改，请先保存再发布"
      : "";
  const deleteHint = !editing
    ? "保存课程后才能删除"
    : published
      ? "已发布的课程需先取消发布"
      : "";

  function openLesson(lesson: LessonAdmin) {
    const next = lessonToForm(lesson);
    setEditing(lesson);
    setForm(next);
    setSnapshot(JSON.stringify(next));
    setErrors({});
    setEditorOpen(true);
  }

  function startNew() {
    const track: TrackId = filter === "all" ? "kaoyan" : filter;
    const next = emptyForm(track);
    next.sort = String(lessons.filter((l) => l.track === track).reduce((max, l) => Math.max(max, l.sort), 0) + 10);
    setEditing(null);
    setForm(next);
    setSnapshot(JSON.stringify(next));
    setErrors({});
    setEditorOpen(true);
  }

  function closeEditor() {
    setEditorOpen(false);
    setEditing(null);
    setErrors({});
  }

  function applySaved(lesson: LessonAdmin, message: string) {
    setLessons((prev) => {
      const exists = prev.some((item) => item.id === lesson.id);
      const next = exists ? prev.map((item) => (item.id === lesson.id ? lesson : item)) : [...prev, lesson];
      return next.sort((a, b) => a.track.localeCompare(b.track) || a.sort - b.sort);
    });
    if (filter !== "all" && filter !== lesson.track) setFilter("all");
    const nextForm = lessonToForm(lesson);
    setEditing(lesson);
    setForm(nextForm);
    setSnapshot(JSON.stringify(nextForm));
    setErrors({});
    setEditorOpen(true);
    setToast({ kind: "success", text: message });
  }

  async function handleSave() {
    if (saving) return;
    const { draft, errors: nextErrors } = validateForm(form);
    setErrors(nextErrors);
    if (!draft) {
      setToast({ kind: "error", text: "请先修正表单中的错误" });
      return;
    }

    setSaving(true);
    try {
      if (editing) {
        const saved = await adminLessons.update({ ...draft, status: editing.status });
        applySaved(saved, `已保存「${saved.title}」`);
      } else {
        const saved = await adminLessons.create(draft);
        applySaved(saved, `已创建「${saved.title}」`);
      }
    } catch (e) {
      setToast({ kind: "error", text: errText(e) });
    } finally {
      setSaving(false);
    }
  }

  async function togglePublish() {
    if (!editing || dirty || saving) return;
    const target = editing.status !== "published";
    setSaving(true);
    try {
      const saved = await adminLessons.setPublished(editing.id, target);
      applySaved(saved, target ? `已发布「${saved.title}」` : `已取消发布「${saved.title}」`);
    } catch (e) {
      setToast({ kind: "error", text: errText(e) });
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(lesson: LessonAdmin) {
    if (lesson.status === "published" || deletingId) return;
    if (!window.confirm(`删除草稿「${lesson.title || lesson.id}」？此操作不可撤销。`)) return;

    setDeletingId(lesson.id);
    try {
      await adminLessons.remove(lesson.id);
      setLessons((prev) => prev.filter((item) => item.id !== lesson.id));
      if (editing?.id === lesson.id) closeEditor();
      setToast({ kind: "success", text: "已删除草稿" });
    } catch (e) {
      setToast({ kind: "error", text: errText(e) });
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <div className="space-y-6 pt-4">
      {toast && (
        <div
          role="status"
          className="fixed right-5 top-20 z-50 max-w-sm rounded-xl px-4 py-3 text-sm text-white shadow-lg"
          style={{ background: toast.kind === "error" ? "var(--accent)" : "var(--green)" }}
        >
          {toast.text}
        </div>
      )}

      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <Link href="/admin" className="text-sm text-[var(--muted)] underline underline-offset-4">
            ← 返回后台
          </Link>
          <h1 className="font-display mt-2 text-3xl font-bold">课程管理</h1>
          <p className="mt-1 text-sm text-[var(--muted)]">编辑草稿、发布与下架，变更即时生效。</p>
        </div>
        <div className="flex items-center gap-2">
          <span className="chip">{lessons.length} 节课</span>
          <button type="button" className="btn btn-primary" onClick={startNew}>
            新建课程
          </button>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
        <section className="card flex min-h-[460px] flex-col overflow-hidden">
          <div className="flex items-center justify-between border-b border-[var(--line)] px-4 py-3">
            <span className="text-sm font-semibold">课程列表</span>
            <span className="text-xs text-[var(--muted)]">{filter === "all" ? "全部轨道" : TRACKS.find((t) => t.id === filter)?.label}</span>
          </div>

          <div className="flex flex-wrap gap-2 border-b border-[var(--line)] px-4 py-3">
            <button
              type="button"
              onClick={() => setFilter("all")}
              className={`chip ${filter === "all" ? "border-[var(--ink)] bg-[var(--ink)] text-[var(--paper)]" : ""}`}
            >
              全部 {lessons.length}
            </button>
            {TRACKS.map((track) => (
              <button
                key={track.id}
                type="button"
                onClick={() => setFilter(track.id)}
                className={`chip ${filter === track.id ? "border-[var(--ink)] bg-[var(--ink)] text-[var(--paper)]" : ""}`}
              >
                {track.label} {counts[track.id]}
              </button>
            ))}
          </div>

          <div className="flex-1 overflow-y-auto px-4 py-4">
            {loading ? (
              <div className="space-y-3">
                {[0, 1, 2].map((i) => (
                  <div key={i} className="h-20 animate-pulse rounded-xl bg-[var(--paper-2)]" />
                ))}
                <div className="pt-1 text-center text-xs text-[var(--muted)]">加载中…</div>
              </div>
            ) : loadError ? (
              <div className="py-10 text-center">
                <div className="text-sm text-[var(--accent)]">{loadError}</div>
                <div className="mt-4 flex flex-wrap justify-center gap-2">
                  <button type="button" className="btn btn-ghost" onClick={() => void load()}>
                    重试
                  </button>
                  <Link href="/login" className="btn btn-primary">
                    去登录
                  </Link>
                </div>
              </div>
            ) : lessons.length === 0 ? (
              <div className="py-12 text-center">
                <div className="font-display text-lg font-semibold">还没有课程</div>
                <p className="mt-1 text-sm text-[var(--muted)]">从第一节课程开始搭建内容。</p>
                <button type="button" className="btn btn-primary mt-4" onClick={startNew}>
                  新建课程
                </button>
              </div>
            ) : (
              <div className="space-y-5">
                {groups.map((group) => (
                  <div key={group.id} className="space-y-2">
                    <div className="flex items-center justify-between text-xs font-semibold text-[var(--muted)]">
                      <span>{group.label}</span>
                      <span>{group.items.length}</span>
                    </div>
                    {group.items.length === 0 ? (
                      <div className="rounded-xl border border-dashed border-[var(--line)] px-3 py-4 text-center text-xs text-[var(--muted)]">
                        该轨道暂无课程
                      </div>
                    ) : (
                      group.items.map((lesson) => {
                        const active = editing?.id === lesson.id;
                        return (
                          <div
                            key={lesson.id}
                            className={`rounded-xl border p-3 transition ${
                              active
                                ? "border-[var(--ink)] bg-[var(--paper-2)]"
                                : "border-[var(--line)] bg-[#fffdf8] hover:bg-[var(--paper-2)]"
                            }`}
                          >
                            <div className="flex items-start gap-2">
                              <button
                                type="button"
                                onClick={() => openLesson(lesson)}
                                className="min-w-0 flex-1 text-left"
                              >
                                <div className="truncate text-sm font-semibold">{lesson.title || lesson.id}</div>
                                <div className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-[var(--muted)]">
                                  <span>{lesson.cefr}</span>
                                  <span>·</span>
                                  <span>{lesson.minutes} 分钟</span>
                                  <span>·</span>
                                  <span>排序 {lesson.sort}</span>
                                </div>
                                <div className="mt-1 truncate text-[11px] text-[var(--muted)]">{lesson.id}</div>
                              </button>
                              <span
                                className="chip shrink-0"
                                style={
                                  lesson.status === "published"
                                    ? { borderColor: "var(--green)", color: "var(--green)" }
                                    : { borderColor: "var(--line)", color: "var(--muted)" }
                                }
                              >
                                {lesson.status === "published" ? "已发布" : "草稿"}
                              </span>
                            </div>
                            <div className="mt-2 flex items-center gap-4 text-xs">
                              <button
                                type="button"
                                className="underline underline-offset-4"
                                onClick={() => openLesson(lesson)}
                              >
                                编辑
                              </button>
                              <button
                                type="button"
                                className="text-[var(--accent)] underline underline-offset-4 disabled:cursor-not-allowed disabled:text-[var(--muted)] disabled:no-underline"
                                disabled={lesson.status === "published" || deletingId === lesson.id}
                                title={lesson.status === "published" ? "已发布的课程需先取消发布" : undefined}
                                onClick={() => void handleDelete(lesson)}
                              >
                                {deletingId === lesson.id ? "删除中…" : "删除"}
                              </button>
                            </div>
                          </div>
                        );
                      })
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>

        <section className="card self-start p-5 lg:sticky lg:top-20">
          {!editorOpen ? (
            <div className="py-16 text-center">
              <div className="font-display text-lg font-semibold">选择课程开始编辑</div>
              <p className="mt-1 text-sm text-[var(--muted)]">从左侧列表选择，或新建一节课程。</p>
              <button type="button" className="btn btn-ghost mt-4" onClick={startNew}>
                新建课程
              </button>
            </div>
          ) : (
            <div className="space-y-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h2 className="font-display text-xl font-bold">{editing ? "编辑课程" : "新建课程"}</h2>
                  <p className="mt-1 text-xs text-[var(--muted)]">
                    {editing ? `当前状态：${published ? "已发布" : "草稿"}` : "新课程默认保存为草稿"}
                  </p>
                </div>
                <button type="button" className="text-xs text-[var(--muted)] underline underline-offset-4" onClick={closeEditor}>
                  关闭
                </button>
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <Field
                  label="ID"
                  error={errors.id}
                  hint={editing ? "ID 保存后不可修改" : "如 kaoyan-13，仅字母数字和 - _"}
                >
                  <input
                    className={inputCls}
                    value={form.id}
                    disabled={Boolean(editing)}
                    placeholder="kaoyan-13"
                    onChange={(e) => setForm({ ...form, id: e.target.value })}
                  />
                </Field>
                <Field label="轨道" error={errors.track}>
                  <select
                    className={inputCls}
                    value={form.track}
                    onChange={(e) => setForm({ ...form, track: e.target.value as TrackId })}
                  >
                    {TRACKS.map((track) => (
                      <option key={track.id} value={track.id}>
                        {track.label}
                      </option>
                    ))}
                  </select>
                </Field>
              </div>

              <Field label="标题" error={errors.title}>
                <input
                  className={inputCls}
                  value={form.title}
                  placeholder="课程标题"
                  onChange={(e) => setForm({ ...form, title: e.target.value })}
                />
              </Field>

              <Field label="副标题" error={errors.subtitle}>
                <input
                  className={inputCls}
                  value={form.subtitle}
                  placeholder="一句话说明课程内容"
                  onChange={(e) => setForm({ ...form, subtitle: e.target.value })}
                />
              </Field>

              <div className="grid gap-3 sm:grid-cols-3">
                <Field label="CEFR" error={errors.cefr} hint="如 A2 / B1 / B2">
                  <input
                    className={inputCls}
                    value={form.cefr}
                    placeholder="B1"
                    onChange={(e) => setForm({ ...form, cefr: e.target.value })}
                  />
                </Field>
                <Field label="时长（分钟）" error={errors.minutes}>
                  <input
                    className={inputCls}
                    value={form.minutes}
                    inputMode="numeric"
                    onChange={(e) => setForm({ ...form, minutes: e.target.value })}
                  />
                </Field>
                <Field label="排序" error={errors.sort} hint="数字越小越靠前">
                  <input
                    className={inputCls}
                    value={form.sort}
                    inputMode="numeric"
                    onChange={(e) => setForm({ ...form, sort: e.target.value })}
                  />
                </Field>
              </div>

              <Field label="学习目标" error={errors.objectives} hint="每行一条">
                <textarea
                  className={`${inputCls} min-h-[88px] resize-y`}
                  value={form.objectives}
                  placeholder={"掌握 10 个考研高频词\n能复述短文要点"}
                  onChange={(e) => setForm({ ...form, objectives: e.target.value })}
                />
              </Field>

              <Field
                label="活动（JSON）"
                error={errors.activities}
                hint='数组，type 支持 choice / fill / order / retell'
              >
                <textarea
                  className={`${inputCls} min-h-[220px] resize-y font-mono text-xs ${
                    errors.activities ? "border-[var(--accent)]" : ""
                  }`}
                  value={form.activities}
                  spellCheck={false}
                  placeholder={ACTIVITY_PLACEHOLDER}
                  onChange={(e) => setForm({ ...form, activities: e.target.value })}
                />
              </Field>

              <div className="flex flex-wrap items-center gap-2 border-t border-[var(--line)] pt-4">
                <button type="button" className="btn btn-primary" onClick={() => void handleSave()} disabled={saving}>
                  {saving ? "保存中…" : "保存"}
                </button>
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={() => void togglePublish()}
                  disabled={!editing || dirty || saving}
                  title={publishHint || undefined}
                >
                  {published ? "取消发布" : "发布"}
                </button>
                <button
                  type="button"
                  className="btn btn-ghost disabled:cursor-not-allowed"
                  style={!editing || published ? undefined : { color: "var(--accent)" }}
                  onClick={() => editing && void handleDelete(editing)}
                  disabled={!editing || published || saving || deletingId === editing?.id}
                  title={deleteHint || undefined}
                >
                  {deletingId && deletingId === editing?.id ? "删除中…" : "删除草稿"}
                </button>
                <button type="button" className="btn btn-ghost ml-auto" onClick={closeEditor} disabled={saving}>
                  取消
                </button>
              </div>

              {(publishHint || deleteHint) && (
                <p className="text-[11px] text-[var(--muted)]">{publishHint || deleteHint}</p>
              )}
              {dirty && <p className="text-[11px] text-[var(--muted)]">有未保存的修改。</p>}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
