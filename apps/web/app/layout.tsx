import type { Metadata } from "next";
import "./globals.css";
import Nav from "@/components/nav";

export const metadata: Metadata = {
  title: "YiYaYo · 每天 10 分钟，把英语说出口",
  description:
    "面向成人的英语学习产品：考研英语二、职场、旅游场景课，加上随时可用的 AI 语音陪练。",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN">
      <body>
        <Nav />
        <main className="mx-auto w-full max-w-6xl px-5 pb-24 pt-8">{children}</main>
        <footer className="border-t border-[var(--line)] py-8 text-center text-sm text-[var(--muted)]">
          YiYaYo · 演示版 v0.2 · 成人英语 · 考研 / 职场 / 旅游
        </footer>
      </body>
    </html>
  );
}
