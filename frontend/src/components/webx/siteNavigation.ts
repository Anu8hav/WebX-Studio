export const siteLinks = [
  { id: "home", label: "Home", href: "#home" },
  { id: "templates", label: "Templates", href: "#templates" },
  { id: "documentation", label: "Documentation", href: "#documentation" },
  { id: "support", label: "Help & Support", href: "#support" },
] as const;

export type SitePage = typeof siteLinks[number]["id"];
