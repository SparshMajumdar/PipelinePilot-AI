import type { Metadata } from "next";

export const metadata: Metadata = { title: "PipelinePilot AI", description: "CI/CD failure investigations" };

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
