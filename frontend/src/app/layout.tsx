import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

// Absolute URLs for share previews: set NEXT_PUBLIC_SITE_URL, or let Vercel provide its domain.
const siteUrl =
  process.env.NEXT_PUBLIC_SITE_URL ??
  (process.env.VERCEL_PROJECT_PRODUCTION_URL
    ? `https://${process.env.VERCEL_PROJECT_PRODUCTION_URL}`
    : "http://localhost:3000");

const description =
  "Watch six large language models play a hidden-traitor game. Read their private thoughts, intercept their whispers, and catch them lying.";

export const metadata: Metadata = {
  metadataBase: new URL(siteUrl),
  title: "Double Agent: six AI models, two traitors",
  description,
  openGraph: {
    title: "Double Agent: six AI models, two traitors",
    description,
    type: "website",
  },
  twitter: { card: "summary_large_image" },
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="grain bg-ops min-h-full flex flex-col">{children}</body>
    </html>
  );
}
