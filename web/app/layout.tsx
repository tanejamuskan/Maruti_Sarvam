import type { Metadata, Viewport } from "next";
import { Inter } from "next/font/google";
import "@livekit/components-styles";
import "./globals.css";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });

export const metadata: Metadata = {
  title: "Customer Care | Talk to Riya | Maruti Suzuki",
  description:
    "Talk to Riya, the Maruti Suzuki voice assistant, to book a test drive or service, get help with your car, find a showroom or ask anything about owning a Maruti Suzuki.",
};

export const viewport: Viewport = {
  themeColor: "#1a2b6d",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className={inter.variable}>
      <body className="font-sans antialiased">{children}</body>
    </html>
  );
}
