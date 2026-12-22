import type { Metadata, Viewport } from "next";
import "@livekit/components-styles";
import "./globals.css";

export const metadata: Metadata = {
  title: "Riya · Maruti Suzuki Voice Assistant (Demo)",
  description:
    "Talk live to a multilingual voice agent that books test drives and services, troubleshoots car issues and answers FAQs. Built on Sarvam AI and LiveKit.",
};

export const viewport: Viewport = {
  themeColor: "#0b1f44",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body className="antialiased">{children}</body>
    </html>
  );
}
