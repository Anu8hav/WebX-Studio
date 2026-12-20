import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import "./globals.css";
import "@/components/webx/webx-tokens.css";
import "@/components/webx/webx-fonts.css";
import "@/components/webx/site-header.css";
import "@/components/webx/webx-app.css";

/* Locally bundled typefaces for the enhanced WebX design: Inter (body),
   Space Grotesk (display/headings), JetBrains Mono (navigation and technical
   labels). All three are SIL Open Font License 1.1. They are bundled with
   next/font/local so production builds do not depend on Google Fonts network
   access, matching the repository's existing font strategy. */

const inter = localFont({
  variable: "--font-inter",
  display: "swap",
  src: [
    { path: "../../public/fonts/Inter-400.woff2", weight: "400", style: "normal" },
    { path: "../../public/fonts/Inter-500.woff2", weight: "500", style: "normal" },
    { path: "../../public/fonts/Inter-600.woff2", weight: "600", style: "normal" },
  ],
});

const spaceGrotesk = localFont({
  variable: "--font-space-grotesk",
  display: "swap",
  src: [
    { path: "../../public/fonts/SpaceGrotesk-500.woff2", weight: "500", style: "normal" },
    { path: "../../public/fonts/SpaceGrotesk-600.woff2", weight: "600", style: "normal" },
    { path: "../../public/fonts/SpaceGrotesk-700.woff2", weight: "700", style: "normal" },
  ],
});

const jetbrainsMono = localFont({
  variable: "--font-jetbrains-mono",
  display: "swap",
  src: [
    { path: "../../public/fonts/JetBrainsMono-400.woff2", weight: "400", style: "normal" },
    { path: "../../public/fonts/JetBrainsMono-500.woff2", weight: "500", style: "normal" },
  ],
});

/* Runs before first paint so the saved/system theme is applied with no flash.
   Mirrors the WebX source `index.html` bootstrap; reads the same
   "site-studio-theme" key that the workspace toggle persists. */
const themeInitScript = `(() => {
  let theme;
  try { theme = localStorage.getItem("site-studio-theme"); } catch {}
  document.documentElement.dataset.theme = theme === "dark" || theme === "light"
    ? theme : matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content",
    document.documentElement.dataset.theme === "dark" ? "#14111f" : "#fff8ec");
})();`;

export const metadata: Metadata = {
  title: "Site Studio",
  description: "A workspace for building websites.",
  icons: { icon: "/favicon.svg" },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#fff8ec",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning className={`${inter.variable} ${spaceGrotesk.variable} ${jetbrainsMono.variable}`}>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeInitScript }} />
      </head>
      <body>{children}</body>
    </html>
  );
}
