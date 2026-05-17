import type { Metadata } from "next";
import { DM_Sans, Fraunces } from "next/font/google";
import "./globals.css";

const fontSans = DM_Sans({
  subsets: ["latin"],
  variable: "--font-study-sans",
  display: "swap",
});

const fontDisplay = Fraunces({
  subsets: ["latin"],
  variable: "--font-study-display",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Learnova — AI-Powered Education",
  description: "Upload your courses, get AI-generated flashcards, summaries, and adaptive exams",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body
        className={`${fontSans.variable} ${fontDisplay.variable} ${fontSans.className} font-study-sans antialiased`}
      >
        {children}
      </body>
    </html>
  );
}
