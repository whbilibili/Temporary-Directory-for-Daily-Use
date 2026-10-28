import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = { title: "Agent Lab · 本地实验台", description: "本地 Agent 对话与工具运行实验" };
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="zh-CN"><body>{children}</body></html>;
}
