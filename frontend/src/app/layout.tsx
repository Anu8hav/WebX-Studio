import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import "./globals.css";
import "@/components/webx/webx-tokens.css";
import "@/components/webx/webx-fonts.css";
import "@/components/webx/webx-app.css";

const ibmPlexSans = localFont({
  variable: "--font-ibm-plex-sans",
  display: "swap",
  src: [
    { path: "../../public/fonts/IBMPlexSans-400.ttf", weight: "400", style: "normal" },
    { path: "../../public/fonts/IBMPlexSans-500.ttf", weight: "500", style: "normal" },
    { path: "../../public/fonts/IBMPlexSans-600.ttf", weight: "600", style: "normal" },
  ],
});

const ibmPlexMono = localFont({
  variable: "--font-ibm-plex-mono",
  display: "swap",
  src: [
    { path: "../../public/fonts/IBMPlexMono-400.ttf", weight: "400", style: "normal" },
    { path: "../../public/fonts/IBMPlexMono-500.ttf", weight: "500", style: "normal" },
  ],
});

export const metadata: Metadata = {
  title: "Site Studio",
  description: "A workspace for building websites.",
  icons: { icon: "/favicon.svg" },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#203850",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${ibmPlexSans.variable} ${ibmPlexMono.variable}`}>
      <body>{children}</body>
    </html>
  );
}
