import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "PipelinePilot AI — CI/CD Operations Console",
  description:
    "Observability and human-gated CI/CD failure investigation console for Escalation Desk.",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
