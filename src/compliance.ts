/**
 * Structured local policy packs and region resolver for DPDP Act (India), GDPR (EU), and WCAG 2.1 AA.
 * Mirrors app/compliance.py so AI Studio preview and local Python stay in sync.
 */

export type ComplianceRegionRequest = "auto" | "india" | "europe" | "both" | "global";
export type ResolvedComplianceRegion = "india" | "europe" | "both" | "global";

export interface PolicyRule {
  id: string;
  title: string;
  requirement: string;
}

export interface PolicyPack {
  id: string;
  name: string;
  short_label: string;
  jurisdiction: string;
  summary: string;
  rules: PolicyRule[];
  clarifying_questions: string[];
}

export interface ComplianceProfile {
  region: ResolvedComplianceRegion;
  requested_region: ComplianceRegionRequest;
  source: "manual" | "auto_detected" | "default_global";
  label: string;
  frameworks: string[];
  required_controls: string[];
  clarifying_questions: string[];
  disclaimer: string;
}

export const DISCLAIMER_TEXT =
  "Automated compliance scaffolding supports readiness for applicable privacy and accessibility " +
  "standards but does not constitute formal legal advice or statutory certification. Replace " +
  "placeholder organization and officer contact details before production launch.";

export const DPDP_POLICY_PACK: PolicyPack = {
  id: "india_dpdp",
  name: "DPDP Act 2023 (India)",
  short_label: "DPDP (India)",
  jurisdiction: "India",
  summary:
    "Digital Personal Data Protection Act, 2023 (with DPDP Rules) requirements for " +
    "notice, affirmative consent, easy withdrawal, Data Principal rights, and grievance redressal.",
  rules: [
    {
      id: "dpdp_notice",
      title: "Privacy Notice (Sec. 5)",
      requirement:
        "Provide a clear, accessible Privacy Notice modal/page detailing what personal data is " +
        "collected, processing purpose, retention summary, Data Protection Board of India (DPBI) " +
        "complaint path, and English + regional scheduled-language readiness note.",
    },
    {
      id: "dpdp_consent",
      title: "Free & Affirmative Consent (Sec. 6)",
      requirement:
        "Include an UNCHECKED affirmative consent checkbox (never pre-ticked, never bundled) " +
        "before submitting personal data forms, stating the specific purpose clearly.",
    },
    {
      id: "dpdp_withdrawal",
      title: "Easy Consent Withdrawal (Sec. 6(4)-(5))",
      requirement:
        "Provide a one-click Withdraw/Manage Consent control in the footer or Privacy Center " +
        "that is as easy to use as giving consent.",
    },
    {
      id: "dpdp_grievance",
      title: "Grievance Officer & Redressal (Sec. 13)",
      requirement:
        "Display clearly labeled placeholder Grievance Officer contact details (e.g., " +
        "grievance@example.com) and an interactive grievance submission or redressal section.",
    },
    {
      id: "dpdp_rights",
      title: "Data Principal Rights (Sec. 11, 12, 14)",
      requirement:
        "Provide controls to view a summary of stored data (Sec. 11), edit/correct or erase " +
        "records (Sec. 12), and record a nominee contact note for death/incapacity (Sec. 14).",
    },
    {
      id: "dpdp_children_security",
      title: "Children's Data & Safeguards (Sec. 8 & 9)",
      requirement:
        "Note verifiable parental consent safeguards for users under 18 (no behavioral tracking " +
        "of minors) and document reasonable security safeguards and breach-reporting readiness.",
    },
  ],
  clarifying_questions: [
    "Will your app collect data from users under 18 (requiring verifiable parental consent under DPDP Sec. 9)?",
    "Which Indian scheduled languages besides English should the Privacy Notice prioritize?",
  ],
};

export const GDPR_POLICY_PACK: PolicyPack = {
  id: "eu_gdpr",
  name: "GDPR (Europe)",
  short_label: "GDPR (EU)",
  jurisdiction: "European Union / EEA",
  summary:
    "General Data Protection Regulation and ePrivacy requirements covering lawful basis, " +
    "equal-weight cookie consent, transparency notice, Data Subject rights, DPO info, and retention.",
  rules: [
    {
      id: "gdpr_cookie_banner",
      title: "Prior Cookie Consent (No Dark Patterns)",
      requirement:
        "Show a cookie/tracking consent banner with EQUAL visual weight for 'Accept All', " +
        "'Reject All', and 'Manage Preferences'. Non-essential toggles must default OFF (no pre-ticked boxes).",
    },
    {
      id: "gdpr_withdrawal",
      title: "Persistent Consent Withdrawal & Proof",
      requirement:
        "Include a persistent footer link ('Cookie Settings' / 'Manage Consent') to reopen " +
        "preferences and withdraw consent anytime, plus log consent status, version, and timestamp.",
    },
    {
      id: "gdpr_notice",
      title: "Transparency Privacy Notice (Art. 13/14)",
      requirement:
        "Provide a Privacy Notice specifying controller placeholder details, lawful basis per purpose " +
        "(Art. 6), recipients, international data transfer note, and explicit data retention periods.",
    },
    {
      id: "gdpr_rights",
      title: "Data Subject Rights (Art. 15-17, 21)",
      requirement:
        "Provide working UI and API controls for machine-readable data export (JSON/CSV, Art. 15), " +
        "rectification (Art. 16), erasure / Right to be Forgotten (Art. 17), and object/restrict " +
        "processing (Art. 21), noting the 30-day response SLA.",
    },
    {
      id: "gdpr_dpo",
      title: "DPO Contact & Governance",
      requirement:
        "Display placeholder Data Protection Officer (DPO) contact details (e.g., dpo@example.com) " +
        "inside the Privacy Notice and footer privacy panel.",
    },
  ],
  clarifying_questions: [
    "Does your app use any optional analytics/marketing cookies (blocked until opt-in) or strictly necessary only?",
    "What default data retention period should apply before inactive records are purged or anonymized?",
  ],
};

export const WCAG_AA_POLICY_PACK: PolicyPack = {
  id: "wcag_2_1_aa",
  name: "WCAG 2.1 AA Accessibility",
  short_label: "WCAG 2.1 AA",
  jurisdiction: "Global (Always On)",
  summary:
    "Core Web Content Accessibility Guidelines 2.1 Level AA patterns ensuring perceivable, " +
    "operable, understandable, and robust interfaces across keyboard and assistive technologies.",
  rules: [
    {
      id: "wcag_landmarks",
      title: "Language, Skip Link & Landmarks",
      requirement:
        "Declare <html lang='en'>, add a visible-on-focus skip link (<a href='#main-content'>Skip to main content</a>), " +
        "and wrap content in semantic <header>, <main id='main-content'>, and <footer> landmarks with one <h1>.",
    },
    {
      id: "wcag_labels",
      title: "Explicit Form Labels & Errors",
      requirement:
        "Associate every input/select/textarea with a visible <label for='...'> (never placeholder-only), " +
        "and wire validation errors using aria-invalid and role='alert' / aria-describedby.",
    },
    {
      id: "wcag_dialogs",
      title: "Keyboard-Accessible Dialogs",
      requirement:
        "Mark modals with role='dialog' and aria-modal='true', close on Escape key, and return focus " +
        "to the triggering button when closed.",
    },
    {
      id: "wcag_live_focus",
      title: "Focus Visible, Contrast & Live Regions",
      requirement:
        "Provide high-contrast :focus-visible outlines, >= 4.5:1 text contrast, aria-live='polite' " +
        "status/toast announcements, and @media (prefers-reduced-motion: reduce).",
    },
  ],
  clarifying_questions: [],
};

const INDIA_PATTERN =
  /\b(?:india|indian|dpdp|dpdpa|inr|rupees?|mumbai|bengaluru|bangalore|delhi|hyderabad|chennai|pune|kolkata|ahmedabad|grievance\s+officer|data\s+fiduciary|data\s+principal|dpbi)\b|₹/i;

const EUROPE_PATTERN =
  /\b(?:europe|european|eu|eea|gdpr|eur|euros?|germany|france|spain|italy|netherlands|ireland|sweden|poland|portugal|belgium|austria|denmark|finland|norway|berlin|paris|amsterdam|dublin|madrid|rome|data\s+subject|dpo|eprivacy|right\s+to\s+be\s+forgotten|cookie\s+consent)\b|€/i;

const REGION_LABELS: Record<ResolvedComplianceRegion, string> = {
  india: "India · DPDP Act 2023 + WCAG 2.1 AA",
  europe: "Europe · GDPR + WCAG 2.1 AA",
  both: "India + Europe · DPDP + GDPR + WCAG 2.1 AA",
  global: "Global · WCAG 2.1 AA",
};

export function resolveComplianceProfile(
  prompt: string,
  requestedRegion: string | null | undefined = "auto"
): ComplianceProfile {
  const normalized = (requestedRegion ?? "auto").trim().toLowerCase();
  let region: ResolvedComplianceRegion;
  let source: ComplianceProfile["source"];
  let reqRegion: ComplianceRegionRequest = "auto";

  if (
    normalized === "india" ||
    normalized === "europe" ||
    normalized === "both" ||
    normalized === "global"
  ) {
    region = normalized;
    reqRegion = normalized;
    source = "manual";
  } else {
    const hasIndia = INDIA_PATTERN.test(prompt || "");
    const hasEurope = EUROPE_PATTERN.test(prompt || "");
    if (hasIndia && hasEurope) {
      region = "both";
      source = "auto_detected";
    } else if (hasIndia) {
      region = "india";
      source = "auto_detected";
    } else if (hasEurope) {
      region = "europe";
      source = "auto_detected";
    } else {
      region = "global";
      source = "default_global";
    }
  }

  const packs: PolicyPack[] = [];
  if (region === "india" || region === "both") packs.push(DPDP_POLICY_PACK);
  if (region === "europe" || region === "both") packs.push(GDPR_POLICY_PACK);
  packs.push(WCAG_AA_POLICY_PACK);

  return {
    region,
    requested_region: reqRegion,
    source,
    label: REGION_LABELS[region],
    frameworks: packs.map((p) => p.name),
    required_controls: packs.flatMap((p) => p.rules.map((r) => r.title)),
    clarifying_questions: packs.flatMap((p) => p.clarifying_questions),
    disclaimer: DISCLAIMER_TEXT,
  };
}

export function formatCompliancePromptBlock(profile?: ComplianceProfile | null): string {
  const active = profile ?? resolveComplianceProfile("", "global");
  const region = active.region;
  const lines: string[] = [
    `ACTIVE COMPLIANCE PROFILE: ${active.label} (region=${region}, source=${active.source})`,
    "You MUST implement ALL controls listed below in frontend/preview.html, frontend/src/App.vue, and backend/app/main.py (where API routes apply):",
  ];
  if (region === "india" || region === "both") {
    lines.push("\n[DPDP Act 2023 — India]");
    for (const rule of DPDP_POLICY_PACK.rules) {
      lines.push(`- ${rule.title}: ${rule.requirement}`);
    }
  }
  if (region === "europe" || region === "both") {
    lines.push("\n[GDPR — Europe]");
    for (const rule of GDPR_POLICY_PACK.rules) {
      lines.push(`- ${rule.title}: ${rule.requirement}`);
    }
  }
  lines.push("\n[WCAG 2.1 AA Accessibility — Always Required]");
  for (const rule of WCAG_AA_POLICY_PACK.rules) {
    lines.push(`- ${rule.title}: ${rule.requirement}`);
  }
  lines.push(`\nNote: Include a concise disclaimer: "${DISCLAIMER_TEXT}"`);
  return lines.join("\n");
}

export function getPolicyPackCatalog(): PolicyPack[] {
  return [DPDP_POLICY_PACK, GDPR_POLICY_PACK, WCAG_AA_POLICY_PACK];
}
