import type { Metadata } from "next";
import "./globals.css";
import { AppShell } from "@/components/app-shell";

export const metadata: Metadata = { title: "Mosaic Photo-Editor", icons: "/icon.svg" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  // The server writes the saved theme into data-theme before it sends the page, so nothing flashes.
  return (
    <html lang="en-GB" data-theme="light" suppressHydrationWarning>
      <body>
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
