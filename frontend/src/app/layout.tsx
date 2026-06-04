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

import { IntroSequence } from "@/components/IntroSequence";
import { Providers } from "@/components/Providers";

export const metadata: Metadata = {
  title: "BEYORA | Intelligence Operating System",
  description: "Institutional Market Intelligence and Decision Systems.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col bg-black text-neutral-100">
        <Providers>
          <IntroSequence>{children}</IntroSequence>
        </Providers>
      </body>
    </html>
  );
}
