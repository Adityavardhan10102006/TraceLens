import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "TraceLens — Observability & AI Incident Investigation",
  description:
    "Self-hosted observability platform with AI-powered, evidence-grounded incident investigation.",
  icons: {
    icon: "/favicon.ico",
  },
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="dark">
      <body className="bg-background text-text-primary antialiased min-h-screen">
        <main className="min-h-screen flex flex-col">{children}</main>
      </body>
    </html>
  );
}
