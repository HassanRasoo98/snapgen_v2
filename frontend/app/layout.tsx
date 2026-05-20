import type { Metadata } from "next";
import "./globals.css";
import { Providers } from "./providers";
import { TopBar } from "@/components/shared/TopBar";
import { RequireAuth } from "@/components/auth/RequireAuth";

export const metadata: Metadata = {
  title: "SnapGen — AI Image & Video Studio",
  description:
    "Generate beautiful images and cinematic videos with Gemini and Veo. Manage your gallery in one place.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body>
        <Providers>
          <div className="min-h-screen flex flex-col">
            <TopBar />
            <RequireAuth>
              <main className="flex-1">{children}</main>
            </RequireAuth>
            <footer className="border-t mt-auto">
              <div className="container py-4 text-xs text-muted-foreground flex justify-between">
                <span>SnapGen · Built with Gemini + Veo</span>
                <span>v0.1.0</span>
              </div>
            </footer>
          </div>
        </Providers>
      </body>
    </html>
  );
}
