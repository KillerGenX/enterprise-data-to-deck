import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "DeckArchitect — Universal Data & Story to Consulting Deck Studio",
  description:
    "Any input (Excel, CSV, PDF, DOCX, PPTX, URL, notes) into consulting-grade native PowerPoint decks powered by DuckDB Medallion SQL, Interactive AI Discussion, & Continuous Self-Learning.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="id" suppressHydrationWarning>
      <body className="antialiased">{children}</body>
    </html>
  );
}
