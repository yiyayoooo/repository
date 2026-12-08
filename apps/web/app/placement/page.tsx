"use client";

import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";

const questions = [
  { q: "I ___ to Beijing last year.", options: ["go", "went", "gone", "going"], answer: 1 },
  { q: "If I ___ more time, I would travel around the world.", options: ["have", "had", "will have", "having"], answer: 1 },
  { q: "The report ___ by the committee last week.", options: ["released", "was released", "has released", "is releasing"], answer: 1 },
  { q: "The extent ___ which this affects us is still unclear.", options: ["in", "to", "for", "at"], answer: 1 },
  { q: "Hardly ___ the meeting started when the power went out.", options: ["had", "has", "did", "was"], answer: 0 },
];

const levels = [
  { min: 0, cefr: "A2", label: "基础可用", track: "旅游英语", trackId: "travel", href: "/learn?track=travel" },
  { min: 2, cefr: "B1", label: "能完成日常对话", track: "职场英语", trackId: "workplace", href: "/learn?track=workplace" },
  { min: 4, cefr: "B2", label: "能讨论抽象话题", track: "考研英语二", trackId: "kaoyan", href: "/learn?track=kaoyan" },
  { min: 5, cefr: "C1", label: "接近流利", track: "考研英语二 · 冲刺", trackId: "kaoyan", href: "/learn?track=kaoyan" },
];

export default function Placement() {
  const [index, setIndex] = useState(0);
  const [picked, setPicked] = useState<number | null>(null);
  const [score, setScore] = useState(0);
  const [done, setDone] = useState(false);

  const question = questions[index];

  function next() {
    if (picked === null) return;
    const total = score + (picked === question.answer ? 1 : 0);
    if (index + 1 >= questions.length) {
      const level = [...levels].reverse().find((l) => total >= l.min) || levels[0];
      setScore(total);
      setDone(true);
      api.savePlacement(level.cefr, level.trackId).catch(() => undefined);
      return;
    }
    setScore(total);
    setIndex(index + 1);
    setPicked(null);
  }

  if (done) {
    const level = [...levels].reverse().find((l) => score >= l.min) || levels[0];
    return (
      <div className="mx-auto max-w-xl pt-10">
        <div className="card p-8 text-center">
          <div className="text-sm text-[var(--muted)]">你的定级结果</div>
          <div className="font-display mt-2 text-6xl font-bold text-[var(--accent)]">{level.cefr}</div>
          <div className="mt-2 text-lg">{level.label}</div>
          <div className="mt-1 text-sm text-[var(--muted)]">
            答对 {score} / {questions.length} 题 · 推荐轨道：{level.track}
          </div>
          <div className="mt-8 flex flex-col gap-3">
            <Link href={level.href} className="btn btn-accent">
              开始第一节课 →
            </Link>
            <Link href="/tutor" className="btn btn-ghost">
              先和 AI 聊两句
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-xl pt-10">
      <div className="flex items-center justify-between text-sm text-[var(--muted)]">
        <span>定级测试</span>
        <span>
          {index + 1} / {questions.length}
        </span>
      </div>
      <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-[var(--paper-2)]">
        <div
          className="h-full rounded-full bg-[var(--accent)] transition-all"
          style={{ width: `${((index + 1) / questions.length) * 100}%` }}
        />
      </div>

      <div className="card mt-6 p-7">
        <h1 className="font-display text-2xl font-bold leading-snug">{question.q}</h1>
        <div className="mt-6 space-y-3">
          {question.options.map((option, i) => (
            <button
              key={option}
              onClick={() => setPicked(i)}
              className={`w-full rounded-xl border px-4 py-3 text-left transition ${
                picked === i
                  ? "border-[var(--ink)] bg-[var(--ink)] text-[var(--paper)]"
                  : "border-[var(--line)] bg-white hover:bg-[var(--paper-2)]"
              }`}
            >
              <span className="mr-2 text-xs opacity-50">{"ABCD"[i]}</span>
              {option}
            </button>
          ))}
        </div>
        <button onClick={next} disabled={picked === null} className="btn btn-primary mt-6 w-full disabled:opacity-40">
          {index + 1 === questions.length ? "查看结果" : "下一题"}
        </button>
      </div>
      <p className="mt-4 text-center text-xs text-[var(--muted)]">题目只用于推荐起点，不影响后续难度调整。</p>
    </div>
  );
}
