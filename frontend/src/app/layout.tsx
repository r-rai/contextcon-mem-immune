import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "MEM-IMMUNE | Enterprise Procurement Audit & Memory Immune System",
  description:
    "Deterministic causal blame, non-destructive quarantine, and signed antibody vaccination over governed multi-agent memory.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
