import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "DeckArchitect v3.0 — Customer Presentation Studio",
  description:
    "Universal data and story to boardroom-grade consulting decks powered by DuckDB analytics, Hybrid RAG, multi-model AI routing, and native PowerPoint, 16:9 PDF, and HTML exports.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className="min-h-screen antialiased overflow-x-hidden">
        {children}
      </body>
    </html>
  );
}