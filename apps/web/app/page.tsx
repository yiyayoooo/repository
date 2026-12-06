import Link from "next/link";
import DailyPlan from "@/components/daily-plan";

const tracks = [
  { name: "考研英语二", desc: "长难句、熟词僻义、复试口语", color: "#d9481c", href: "/learn?track=kaoyan" },
  { name: "职场英语", desc: "会议、邮件、面试表达", color: "#2f6f4e", href: "/learn?track=workplace" },
  { name: "旅游英语", desc: "机场、酒店、餐厅应急", color: "#2f4fd8", href: "/learn?track=travel" },
  { name: "日常口语", desc: "社交、兴趣、生活话题", color: "#8a5a2b", href: "/learn?track=daily" },
];

export default function Home() {
  return (
    <div className="space-y-20">
      <section className="grid items-center gap-10 pt-8 lg:grid-cols-[1.15fr_0.85fr]">
        <div>
          <span className="chip">考研 · 职场 · 旅游 · 成人英语</span>
          <h1 className="font-display mt-6 text-5xl leading-[1.08] font-bold sm:text-6xl">
            每天 10 分钟，
            <br />
            把英语<span className="text-[var(--accent)]">说出口</span>。
          </h1>
          <p className="mt-6 max-w-xl text-lg leading-relaxed text-[var(--muted)]">
            不是背单词，是在场景里把话说完。AI 陪练按你的水平调整语速与纠错强度，考研复试、会议、机场都能练。
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link href="/placement" className="btn btn-accent">
              3 分钟定级 →
            </Link>
            <Link href="/learn" className="btn btn-ghost">
              直接试听一节课
            </Link>
            <Link href="/review" className="btn btn-ghost">
              复习错题
            </Link>
          </div>
          <div className="mt-8 flex flex-wrap gap-4 text-sm text-[var(--muted)]">
            <span>✓ 无广告</span>
            <span>✓ 免费层每天 1 课</span>
            <span>✓ 中文提示可开关</span>
          </div>
        </div>

        <div className="card relative overflow-hidden p-6">
          <div className="absolute right-[-40px] top-[-40px] h-32 w-32 rounded-full bg-[var(--accent-soft)]" />
          <div className="relative">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-full bg-[var(--accent)] text-sm font-bold text-white">
                S
              </div>
              <div>
                <div className="text-sm font-semibold">Sam · 复试考官</div>
                <div className="text-xs text-[var(--muted)]">考研英语二 · 复试口语</div>
              </div>
            </div>
            <div className="mt-5 space-y-3 text-sm">
              <div className="max-w-[85%] rounded-2xl rounded-tl-sm bg-[var(--paper-2)] px-4 py-3">
                Good afternoon. Could you briefly introduce yourself and your research interest?
              </div>
              <div className="ml-auto max-w-[85%] rounded-2xl rounded-tr-sm bg-[var(--ink)] px-4 py-3 text-[var(--paper)]">
                I majored in finance, and last year I led a team analyzing rural credit data.
              </div>
              <div className="max-w-[85%] rounded-2xl rounded-tl-sm bg-[var(--paper-2)] px-4 py-3">
                Good. Why did you choose this field?
              </div>
            </div>
            <div className="mt-5 rounded-xl border border-[var(--line)] bg-white/60 p-3 text-xs text-[var(--muted)]">
              实时纠错：单轮最多两处；先完成沟通目标，再改表达。
            </div>
          </div>
        </div>
      </section>

      <DailyPlan />

      <section>
        <div className="flex items-end justify-between gap-4">
          <h2 className="font-display text-3xl font-bold">四条轨道，按目标选</h2>
          <Link href="/learn" className="text-sm text-[var(--muted)] underline-offset-4 hover:underline">
            查看全部课时
          </Link>
        </div>
        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {tracks.map((track) => (
            <Link key={track.name} href={track.href} className="card group p-5 transition hover:-translate-y-0.5">
              <div className="h-1.5 w-10 rounded-full" style={{ background: track.color }} />
              <div className="mt-4 text-lg font-semibold">{track.name}</div>
              <div className="mt-1 text-sm text-[var(--muted)]">{track.desc}</div>
              <div className="mt-6 text-sm text-[var(--muted)] group-hover:text-[var(--ink)]">开始 →</div>
            </Link>
          ))}
        </div>
      </section>

      <section className="grid gap-6 rounded-3xl bg-[var(--ink)] p-8 text-[var(--paper)] lg:grid-cols-3">
        <div className="lg:col-span-1">
          <h2 className="font-display text-3xl font-bold">怎么学</h2>
          <p className="mt-3 text-sm text-white/60">
            10 分钟一节课：复习 → 输入 → 跟读 → 角色对话 → 总结。
          </p>
        </div>
        <div className="grid gap-4 sm:grid-cols-3 lg:col-span-2">
          {[
            ["01", "定级", "3 分钟测出 CEFR 与推荐轨道"],
            ["02", "每天一节课", "10 分钟完成输入与跟读"],
            ["03", "和 AI 对话", "在场景里把话说完整"],
          ].map(([no, title, desc]) => (
            <div key={no} className="rounded-2xl border border-white/10 p-4">
              <div className="text-xs text-white/40">{no}</div>
              <div className="mt-2 font-semibold">{title}</div>
              <div className="mt-1 text-sm text-white/60">{desc}</div>
            </div>
          ))}
        </div>
      </section>

      <section className="grid gap-6 lg:grid-cols-[1fr_1.1fr]">
        <div>
          <h2 className="font-display text-3xl font-bold">先免费用，觉得有用再订阅</h2>
          <p className="mt-3 text-[var(--muted)]">
            免费层每天 1 节课 + 3 分钟 AI 对话，没有广告。Plus 解锁无限课程与 15 分钟对话，Pro 给考研党和高频练习者。
          </p>
          <Link href="/pricing" className="btn btn-primary mt-6">
            查看定价
          </Link>
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          {[
            ["Free", "¥0", "每天 1 课 + 3 分钟 AI"],
            ["Plus", "¥25/月", "无限课程 + 15 分钟 AI"],
            ["Pro", "¥45/月", "无限 AI + 模考"],
          ].map(([name, price, desc]) => (
            <div key={name} className="card p-4">
              <div className="text-sm font-semibold">{name}</div>
              <div className="font-display mt-2 text-2xl font-bold">{price}</div>
              <div className="mt-2 text-xs text-[var(--muted)]">{desc}</div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
