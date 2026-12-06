"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { ApiError, api, ensureUser, Lesson, notifyUserChanged, Quota } from "@/lib/api";
import { QuotaMeter, QuotaNotice } from "@/components/quota";
import { speak, useSpeechInput } from "@/lib/useSpeech";
import { VoiceApiError, voiceApi, VoiceStatus } from "@/lib/voice-api";

type Feedback = { correct: boolean; score: number; expected: string; explain: string };

const typeLabel: Record<string, string> = {
  choice: "选择",
  fill: "填空",
  order: "排序",
  retell: "复述",
  listen: "听力",
  shadow: "跟读",
};

function blobToBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = String(reader.result || "");
      resolve(result.includes(",") ? result.split(",")[1] : result);
    };
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });
}

export default function LessonPage() {
  const params = useParams();
  const lessonId = String(params.lessonId);
  const [lesson, setLesson] = useState<Lesson | null>(null);
  const [index, setIndex] = useState(0);
  const [choice, setChoice] = useState<number | null>(null);
  const [fill, setFill] = useState("");
  const [order, setOrder] = useState<string[]>([]);
  const [retell, setRetell] = useState("");
  const [shadow, setShadow] = useState("");
  const [feedback, setFeedback] = useState<Feedback | null>(null);
  const [results, setResults] = useState<number[]>([]);
  const [finished, setFinished] = useState<null | { xp: number; streak: number; score: number }>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [quota, setQuota] = useState<Quota | null>(null);
  const [quotaError, setQuotaError] = useState("");
  const [voiceStatus, setVoiceStatus] = useState<VoiceStatus | null>(null);
  const [playing, setPlaying] = useState(false);
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const recorder = useRef<MediaRecorder | null>(null);
  const chunks = useRef<Blob[]>([]);
  const { supported: micSupported, listening, start: startMic, stop: stopMic } = useSpeechInput((text) =>
    setRetell(text)
  );
  const shadowSpeech = useSpeechInput((text) => setShadow(text));

  async function loadQuota() {
    try {
      setQuota(await api.quota());
    } catch {
      // the completion endpoint still enforces the quota
    }
  }

  useEffect(() => {
    ensureUser()
      .then(async () => {
        await loadQuota();
        return voiceApi.status();
      })
      .then(setVoiceStatus)
      .catch(() => setVoiceStatus(null));
    api
      .lesson(lessonId)
      .then(setLesson)
      .catch((e) => setError(String(e)));
  }, [lessonId]);

  const activity = lesson?.activities[index];
  const progress = lesson ? ((index + (feedback ? 1 : 0)) / lesson.activities.length) * 100 : 0;
  const listenQuestion = activity?.type === "listen" ? activity.question : undefined;
  const isChoice =
    activity?.type === "choice" ||
    (activity?.type === "listen" && listenQuestion?.type === "choice");
  const isFill =
    activity?.type === "fill" || (activity?.type === "listen" && listenQuestion?.type === "fill");
  const choiceOptions = isChoice
    ? activity?.type === "listen"
      ? listenQuestion?.options
      : activity?.options
    : undefined;

  const answer = useMemo(() => {
    if (!activity) return null;
    if (isChoice) return choice;
    if (isFill) return fill;
    if (activity.type === "order") return order;
    if (activity.type === "shadow") return shadow;
    return retell;
  }, [activity, choice, fill, isChoice, isFill, order, retell, shadow]);

  const canCheck =
    activity &&
    ((isChoice && choice !== null) ||
      (isFill && fill.trim().length > 0) ||
      (activity.type === "order" && order.length === (activity.items?.length ?? 0)) ||
      (activity.type === "retell" && retell.trim().length > 0) ||
      (activity.type === "shadow" && shadow.trim().length > 0));

  async function check() {
    if (!activity || !canCheck) return;
    setBusy(true);
    setError("");
    try {
      const res = await api.answer(lessonId, index, answer);
      setFeedback(res);
      setResults((prev) => [...prev, res.score]);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function next() {
    if (!lesson) return;
    stopShadowRecording();
    setFeedback(null);
    setChoice(null);
    setFill("");
    setOrder([]);
    setRetell("");
    setShadow("");
    setNotice("");
    if (index + 1 < lesson.activities.length) {
      setIndex(index + 1);
      return;
    }
    setBusy(true);
    setQuotaError("");
    try {
      const avg = Math.round(results.reduce((a, b) => a + b, 0) / Math.max(1, results.length));
      const res = await api.complete(lessonId, avg);
      notifyUserChanged();
      setFinished({ xp: res.xp_earned, streak: res.streak, score: res.score });
    } catch (e) {
      if (e instanceof ApiError && e.status === 402) {
        setQuotaError(e.message.replace(/^402:\s*/, ""));
      } else {
        setError(String(e));
      }
    } finally {
      setBusy(false);
      await loadQuota();
    }
  }

  async function playAudio(text: string) {
    if (!text || playing) return;
    setPlaying(true);
    setNotice("");
    try {
      if (voiceStatus?.tts.configured) {
        const speech = await voiceApi.speak(text);
        const audio = new Audio(`data:${speech.mime};base64,${speech.audio_base64}`);
        audio.onended = () => setPlaying(false);
        audio.onerror = () => setPlaying(false);
        await audio.play().catch(() => setPlaying(false));
      } else {
        speak(text);
        setPlaying(false);
      }
    } catch {
      setNotice("播放失败，可以重试。");
      setPlaying(false);
    }
  }

  async function startShadowRecording() {
    if (recording || transcribing || feedback) return;
    setNotice("");
    if (voiceStatus?.asr.configured) {
      if (!navigator.mediaDevices || typeof MediaRecorder === "undefined") {
        setNotice("当前浏览器不支持录音，请直接输入。");
        return;
      }
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        const mime = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
          ? "audio/webm;codecs=opus"
          : "";
        const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
        chunks.current = [];
        rec.ondataavailable = (event) => {
          if (event.data.size > 0) chunks.current.push(event.data);
        };
        rec.onstop = async () => {
          stream.getTracks().forEach((track) => track.stop());
          setRecording(false);
          const blob = new Blob(chunks.current, { type: rec.mimeType || "audio/webm" });
          if (!blob.size) {
            setNotice("没有录到声音，请重试或直接输入。");
            return;
          }
          setTranscribing(true);
          try {
            const audio = await blobToBase64(blob);
            const result = await voiceApi.transcribe(audio, blob.type || "audio/webm");
            setShadow(result.text);
            setNotice("识别完成，可以修改文本后检查。");
          } catch (error) {
            setNotice(error instanceof VoiceApiError ? error.message : "语音识别失败，请直接输入。");
          } finally {
            setTranscribing(false);
          }
        };
        rec.start();
        recorder.current = rec;
        setRecording(true);
      } catch {
        setNotice("没有拿到麦克风权限，请允许后重试或直接输入。");
      }
      return;
    }
    if (shadowSpeech.supported) {
      shadowSpeech.start();
      return;
    }
    setNotice("服务端 ASR 未配置，且浏览器不支持语音输入，请直接输入文本。");
  }

  function stopShadowRecording() {
    if (recorder.current?.state === "recording") recorder.current.stop();
    if (shadowSpeech.listening) shadowSpeech.stop();
    setRecording(false);
  }

  if (error && !lesson) {
    return <div className="pt-20 text-center text-[var(--muted)]">课程加载失败：{error}</div>;
  }
  if (!lesson) return <div className="pt-20 text-center text-[var(--muted)]">加载中…</div>;

  if (finished) {
    return (
      <div className="mx-auto max-w-xl pt-10">
        <div data-testid="lesson-complete" className="card p-8 text-center">
          <div className="text-sm text-[var(--muted)]">课时完成</div>
          <div data-testid="lesson-score" className="font-display mt-2 text-6xl font-bold text-[var(--green)]">{finished.score}</div>
          <div className="mt-2 text-sm text-[var(--muted)]">综合得分</div>
          <div className="mt-6 flex justify-center gap-3">
            <span data-testid="xp-earned" className="chip">+{finished.xp} XP</span>
            <span data-testid="streak-earned" className="chip">🔥 {finished.streak} 天</span>
          </div>
          <div className="mt-8 flex flex-col gap-3">
            <Link href="/learn" className="btn btn-primary">
              返回学习页
            </Link>
            <Link href="/tutor" className="btn btn-ghost">
              去和 AI 练一轮
            </Link>
          </div>
        </div>
      </div>
    );
  }

  if (!activity) return null;

  return (
    <div className="mx-auto max-w-2xl pt-4">
      <div className="flex items-center justify-between gap-2 text-sm">
        <Link href="/learn" className="text-[var(--muted)] hover:underline">
          ← 返回
        </Link>
        <div className="flex flex-wrap items-center justify-end gap-2">
          <QuotaMeter quota={quota} />
          <span className="text-[var(--muted)]">
            {index + 1} / {lesson.activities.length}
          </span>
        </div>
      </div>
      <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-[var(--paper-2)]">
        <div className="h-full rounded-full bg-[var(--accent)] transition-all" style={{ width: `${progress}%` }} />
      </div>
      {quotaError && (
        <div className="mt-4">
          <QuotaNotice message={quotaError} />
        </div>
      )}

      <div className="mt-6 flex items-center gap-2 text-xs text-[var(--muted)]">
        <span className="chip">{typeLabel[activity.type]}</span>
        <span>{lesson.title}</span>
      </div>

      <div className="card mt-4 p-7">
        <h1 data-testid="activity-prompt" className="font-display text-2xl font-bold leading-snug">
          {activity.type === "shadow" ? "跟读下面的句子" : activity.prompt}
        </h1>

        {activity.type === "listen" && (
          <div className="mt-6 rounded-xl border border-[var(--line)] bg-[var(--paper-2)] p-4">
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={() => playAudio(activity.audio || "")}
                disabled={playing || !!feedback}
                data-testid="listen-play"
                className="btn btn-ghost px-4 py-2 text-sm disabled:opacity-40"
              >
                {playing ? "播放中…" : "▶ 播放录音"}
              </button>
              <span className="text-xs text-[var(--muted)]">
                {voiceStatus?.tts.configured ? "服务端语音" : "浏览器语音"} · 可重播
              </span>
            </div>
            {notice && <div className="mt-2 text-xs text-[var(--accent)]">{notice}</div>}
          </div>
        )}

        {isChoice && (
          <div className="mt-6 space-y-3">
            {choiceOptions?.map((option, i) => (
              <button
                key={option}
                data-testid={`choice-option-${i}`}
                onClick={() => !feedback && setChoice(i)}
                disabled={!!feedback}
                className={`w-full rounded-xl border px-4 py-3 text-left transition ${
                  choice === i
                    ? "border-[var(--ink)] bg-[var(--ink)] text-[var(--paper)]"
                    : "border-[var(--line)] bg-white hover:bg-[var(--paper-2)]"
                }`}
              >
                <span className="mr-2 text-xs opacity-50">{"ABCD"[i]}</span>
                {option}
              </button>
            ))}
          </div>
        )}

        {isFill && (
          <input
            value={fill}
            data-testid="fill-input"
            onChange={(e) => setFill(e.target.value)}
            disabled={!!feedback}
            placeholder="输入答案"
            className="mt-6 w-full rounded-xl border border-[var(--line)] bg-white px-4 py-3 outline-none focus:border-[var(--ink)]"
          />
        )}

        {activity.type === "shadow" && (
          <div className="mt-6 space-y-3">
            <div className="rounded-xl border border-[var(--line)] bg-[var(--paper-2)] p-4">
              <div className="text-xs text-[var(--muted)]">跟读句子</div>
              <p className="mt-1 font-medium leading-relaxed">{activity.prompt}</p>
              <button
                type="button"
                onClick={() => playAudio(activity.prompt)}
                disabled={playing || !!feedback}
                className="mt-2 text-xs text-[var(--muted)] underline disabled:opacity-40"
              >
                🔊 听示范
              </button>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={recording || shadowSpeech.listening ? stopShadowRecording : startShadowRecording}
                disabled={!!feedback || transcribing}
                data-testid="shadow-record"
                className={`btn px-4 py-2 text-sm ${
                  recording || shadowSpeech.listening ? "btn-accent" : "btn-ghost"
                }`}
              >
                {transcribing
                  ? "识别中…"
                  : recording || shadowSpeech.listening
                    ? "■ 停止录音"
                    : "🎤 录音跟读"}
              </button>
              <span className="chip text-[11px]">
                {voiceStatus?.asr.configured
                  ? "服务端 ASR"
                  : shadowSpeech.supported
                    ? "浏览器语音"
                    : "手动输入"}
              </span>
            </div>
            <textarea
              value={shadow}
              data-testid="shadow-input"
              onChange={(e) => setShadow(e.target.value)}
              disabled={!!feedback}
              rows={3}
              placeholder="录音后会自动填入识别文本，也可以直接输入"
              className="w-full rounded-xl border border-[var(--line)] bg-white px-4 py-3 outline-none focus:border-[var(--ink)]"
            />
            {notice && <div className="text-xs text-[var(--muted)]">{notice}</div>}
          </div>
        )}

        {activity.type === "order" && (
          <div className="mt-6 space-y-4">
            <div className="min-h-12 rounded-xl border border-dashed border-[var(--line)] bg-white p-3">
              {order.length === 0 ? (
                <span className="text-sm text-[var(--muted)]">按顺序点击下方句子</span>
              ) : (
                <div className="flex flex-col gap-2">
                  {order.map((item, i) => (
                    <button
                      key={`${item}-${i}`}
                      onClick={() => !feedback && setOrder(order.filter((_, j) => j !== i))}
                      className="rounded-lg bg-[var(--ink)] px-3 py-2 text-left text-sm text-[var(--paper)]"
                    >
                      {i + 1}. {item}
                    </button>
                  ))}
                </div>
              )}
            </div>
            <div data-testid="order-pool" className="flex flex-col gap-2">
              {activity.items
                ?.filter((item) => !order.includes(item))
                .map((item) => (
                  <button
                    key={item}
                    onClick={() => !feedback && setOrder([...order, item])}
                    className="rounded-lg border border-[var(--line)] bg-white px-3 py-2 text-left text-sm hover:bg-[var(--paper-2)]"
                  >
                    {item}
                  </button>
                ))}
            </div>
          </div>
        )}

        {activity.type === "retell" && (
          <div>
            {micSupported && (
              <button
                onClick={listening ? stopMic : startMic}
                disabled={!!feedback}
                className={`btn mb-2 px-4 py-2 text-sm ${listening ? "btn-accent" : "btn-ghost"}`}
              >
                {listening ? "■ 停止录音" : "🎤 语音作答"}
              </button>
            )}
          <textarea
            value={retell}
            data-testid="retell-input"
            onChange={(e) => setRetell(e.target.value)}
            disabled={!!feedback}
            rows={4}
            placeholder="用英语写下来（语音版将在 App 内提供）"
            className="mt-2 w-full rounded-xl border border-[var(--line)] bg-white px-4 py-3 outline-none focus:border-[var(--ink)]"
          />
          </div>
        )}

        {feedback && (
          <div
            data-testid="answer-feedback"
            className={`mt-6 rounded-xl border p-4 ${
              feedback.correct
                ? "border-[var(--green)]/30 bg-[var(--green)]/5"
                : "border-[var(--accent)]/30 bg-[var(--accent)]/5"
            }`}
          >
            <div className="flex items-center justify-between text-sm font-semibold">
              <span>{feedback.correct ? "答对了" : "再试一次也没关系"}</span>
              <span>{feedback.score} 分</span>
            </div>
            {feedback.expected && (
              <div className="mt-2 text-sm text-[var(--muted)]">参考：{feedback.expected}</div>
            )}
            {feedback.explain && <div className="mt-2 text-sm">{feedback.explain}</div>}
            {!feedback.correct && (
              <div className="mt-2 text-xs text-[var(--muted)]">已加入错题本，明天可到复习页重做。</div>
            )}
          </div>
        )}

        {error && <div className="mt-4 text-sm text-[var(--accent)]">{error}</div>}

        <div className="mt-6 flex gap-3">
          {!feedback ? (
            <button
              onClick={check}
              disabled={!canCheck || busy}
              data-testid="check-answer"
              className="btn btn-primary flex-1 disabled:opacity-40"
            >
              {busy ? "判分中…" : "检查"}
            </button>
          ) : (
            <button
              onClick={next}
              disabled={busy}
              data-testid="next-activity"
              className="btn btn-accent flex-1 disabled:opacity-40"
            >
              {index + 1 === lesson.activities.length ? (busy ? "结算中…" : "完成课时") : "下一题"}
            </button>
          )}
        </div>

        {(activity.type === "listen" || activity.type === "shadow") && !feedback && (
          <button
            type="button"
            onClick={next}
            disabled={busy}
            data-testid="skip-activity"
            className="mt-3 w-full text-xs text-[var(--muted)] underline disabled:opacity-40"
          >
            暂时跳过这题
          </button>
        )}
      </div>

      <div className="mt-4 flex flex-wrap gap-2 text-xs text-[var(--muted)]">
        {lesson.objectives.map((o) => (
          <span key={o} className="chip">
            {o}
          </span>
        ))}
      </div>
    </div>
  );
}
