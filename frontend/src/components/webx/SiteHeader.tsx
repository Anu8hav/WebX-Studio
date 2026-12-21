"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { Menu, Moon, Sun, X } from "lucide-react";
import Image from "next/image";

interface SiteHeaderProps<Route extends string> {
  items: readonly { id: Route; label: string; href: string }[];
  page: Route | null;
  homeHref?: string;
  logoSrc?: string;
  dark: boolean;
  onThemeChange: () => void;
  onNavigate: (page: Route) => void;
  onAuth: (action: "login" | "signin") => void;
  accessibilityActions?: ReactNode;
  authenticatedActions?: ReactNode;
}

export default function SiteHeader<Route extends string>({ items, page, homeHref = "#home", logoSrc = "/webx-studio.svg", dark, onThemeChange, onNavigate, onAuth, accessibilityActions, authenticatedActions }: SiteHeaderProps<Route>) {
  const [menuOpen, setMenuOpen] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);
  const header = useRef<HTMLElement>(null);

  useEffect(() => {
    if (!menuOpen) return;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    header.current?.querySelector<HTMLAnchorElement>(".site-navigation a")?.focus();
    const closeOutside = (event: PointerEvent) => {
      if (event.target instanceof Node && !header.current?.contains(event.target)) {
        setMenuOpen(false);
      }
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMenuOpen(false);
        event.preventDefault();
        menuButton.current?.focus();
      }
    };
    const desktop = window.matchMedia("(min-width: 768px)");
    const closeOnResize = () => {
      if (desktop.matches && Number(document.documentElement.dataset.fontScale ?? 100) <= 100) setMenuOpen(false);
    };
    document.addEventListener("pointerdown", closeOutside);
    document.addEventListener("keydown", closeOnEscape);
    desktop.addEventListener("change", closeOnResize);
    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener("pointerdown", closeOutside);
      document.removeEventListener("keydown", closeOnEscape);
      desktop.removeEventListener("change", closeOnResize);
    };
  }, [menuOpen]);

  const authButtons = () => authenticatedActions ?? <>
    <button className="site-login" type="button" onClick={() => { setMenuOpen(false); onAuth("login"); }}>Login</button>
    <button className="site-signin" type="button" onClick={() => { setMenuOpen(false); onAuth("signin"); }}>Sign Up</button>
  </>;

  return (
    <header ref={header} className="site-header" onBlur={(event) => {
      if (event.relatedTarget instanceof Node && !event.currentTarget.contains(event.relatedTarget)) setMenuOpen(false);
    }}>
      <a className="site-skip-link" href="#main-content">Skip to main content</a>
      <div className="site-header-inner">
        <a className="site-brand" href={homeHref} aria-label="Site-Studio homepage" onClick={() => {
          const home = items.find(({ href }) => href === homeHref);
          if (home) onNavigate(home.id);
          setMenuOpen(false);
        }}>
          <Image src={logoSrc} width={24} height={48} alt="" unoptimized />
        </a>
        <nav id="site-navigation" className={`site-navigation${menuOpen ? " is-open" : ""}`} aria-label="Main">
          <ul>
          {items.map(({ id, label, href }) => (
            <li key={id}><a href={href} aria-current={page === id ? "page" : undefined} onClick={() => {
              onNavigate(id);
              setMenuOpen(false);
              document.getElementById("main-content")?.focus();
            }}>{label}</a></li>
          ))}
          </ul>
          <div className="site-mobile-auth">{authButtons()}</div>
        </nav>
        <div className="site-header-actions">
          {accessibilityActions}
          <button className="site-theme-toggle" type="button" aria-label={`Switch to ${dark ? "light" : "dark"} mode`} onClick={onThemeChange}>
            <span key={dark ? "sun" : "moon"} className="site-theme-icon">{dark ? <Sun size={17} aria-hidden="true" /> : <Moon size={17} aria-hidden="true" />}</span>
          </button>
          <div className="site-desktop-auth">{authButtons()}</div>
          <button ref={menuButton} className="site-menu-toggle" type="button" aria-label={menuOpen ? "Close navigation" : "Open navigation"} aria-expanded={menuOpen} aria-controls="site-navigation" onClick={() => setMenuOpen(!menuOpen)}>
            {menuOpen ? <X size={20} aria-hidden="true" /> : <Menu size={20} aria-hidden="true" />}
          </button>
        </div>
      </div>
    </header>
  );
}
