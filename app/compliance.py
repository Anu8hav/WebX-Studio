"""Structured local policy packs and region resolver for DPDP Act (India), GDPR (EU), and WCAG 2.1 AA.

Provides deterministic, offline rule injection for all six agents plus metadata
for static verification and the in-app Agents inspection view.
"""

from __future__ import annotations

import re
from typing import Any, Literal

ComplianceRegion = Literal["auto", "india", "europe", "both", "global"]
ResolvedRegion = Literal["india", "europe", "both", "global"]

DISCLAIMER_TEXT = (
    "Automated compliance scaffolding supports readiness for applicable privacy and accessibility "
    "standards but does not constitute formal legal advice or statutory certification. Replace "
    "placeholder organization and officer contact details before production launch."
)

DPDP_POLICY_PACK: dict[str, Any] = {
    "id": "india_dpdp",
    "name": "DPDP Act 2023 (India)",
    "short_label": "DPDP (India)",
    "jurisdiction": "India",
    "summary": (
        "Digital Personal Data Protection Act, 2023 (with DPDP Rules) requirements for "
        "notice, affirmative consent, easy withdrawal, Data Principal rights, and grievance redressal."
    ),
    "rules": [
        {
            "id": "dpdp_notice",
            "title": "Privacy Notice (Sec. 5)",
            "requirement": (
                "Provide a clear, accessible Privacy Notice modal/page detailing what personal data is "
                "collected, processing purpose, retention summary, Data Protection Board of India (DPBI) "
                "complaint path, and English + regional scheduled-language readiness note."
            ),
        },
        {
            "id": "dpdp_consent",
            "title": "Free & Affirmative Consent (Sec. 6)",
            "requirement": (
                "Include an UNCHECKED affirmative consent checkbox (never pre-ticked, never bundled) "
                "before submitting personal data forms, stating the specific purpose clearly."
            ),
        },
        {
            "id": "dpdp_withdrawal",
            "title": "Easy Consent Withdrawal (Sec. 6(4)-(5))",
            "requirement": (
                "Provide a one-click Withdraw/Manage Consent control in the footer or Privacy Center "
                "that is as easy to use as giving consent."
            ),
        },
        {
            "id": "dpdp_grievance",
            "title": "Grievance Officer & Redressal (Sec. 13)",
            "requirement": (
                "Display clearly labeled placeholder Grievance Officer contact details (e.g., "
                "grievance@example.com) and an interactive grievance submission or redressal section."
            ),
        },
        {
            "id": "dpdp_rights",
            "title": "Data Principal Rights (Sec. 11, 12, 14)",
            "requirement": (
                "Provide controls to view a summary of stored data (Sec. 11), edit/correct or erase "
                "records (Sec. 12), and record a nominee contact note for death/incapacity (Sec. 14)."
            ),
        },
        {
            "id": "dpdp_children_security",
            "title": "Children's Data & Safeguards (Sec. 8 & 9)",
            "requirement": (
                "Note verifiable parental consent safeguards for users under 18 (no behavioral tracking "
                "of minors) and document reasonable security safeguards and breach-reporting readiness."
            ),
        },
    ],
    "clarifying_questions": [
        "Will your app collect data from users under 18 (requiring verifiable parental consent under DPDP Sec. 9)?",
        "Which Indian scheduled languages besides English should the Privacy Notice prioritize?",
    ],
}

GDPR_POLICY_PACK: dict[str, Any] = {
    "id": "eu_gdpr",
    "name": "GDPR (Europe)",
    "short_label": "GDPR (EU)",
    "jurisdiction": "European Union / EEA",
    "summary": (
        "General Data Protection Regulation and ePrivacy requirements covering lawful basis, "
        "equal-weight cookie consent, transparency notice, Data Subject rights, DPO info, and retention."
    ),
    "rules": [
        {
            "id": "gdpr_cookie_banner",
            "title": "Prior Cookie Consent (No Dark Patterns)",
            "requirement": (
                "Show a cookie/tracking consent banner with EQUAL visual weight for 'Accept All', "
                "'Reject All', and 'Manage Preferences'. Non-essential toggles must default OFF (no pre-ticked boxes)."
            ),
        },
        {
            "id": "gdpr_withdrawal",
            "title": "Persistent Consent Withdrawal & Proof",
            "requirement": (
                "Include a persistent footer link ('Cookie Settings' / 'Manage Consent') to reopen "
                "preferences and withdraw consent anytime, plus log consent status, version, and timestamp."
            ),
        },
        {
            "id": "gdpr_notice",
            "title": "Transparency Privacy Notice (Art. 13/14)",
            "requirement": (
                "Provide a Privacy Notice specifying controller placeholder details, lawful basis per purpose "
                "(Art. 6), recipients, international data transfer note, and explicit data retention periods."
            ),
        },
        {
            "id": "gdpr_rights",
            "title": "Data Subject Rights (Art. 15-17, 21)",
            "requirement": (
                "Provide working UI and API controls for machine-readable data export (JSON/CSV, Art. 15), "
                "rectification (Art. 16), erasure / Right to be Forgotten (Art. 17), and object/restrict "
                "processing (Art. 21), noting the 30-day response SLA."
            ),
        },
        {
            "id": "gdpr_dpo",
            "title": "DPO Contact & Governance",
            "requirement": (
                "Display placeholder Data Protection Officer (DPO) contact details (e.g., dpo@example.com) "
                "inside the Privacy Notice and footer privacy panel."
            ),
        },
    ],
    "clarifying_questions": [
        "Does your app use any optional analytics/marketing cookies (blocked until opt-in) or strictly necessary only?",
        "What default data retention period should apply before inactive records are purged or anonymized?",
    ],
}

WCAG_AA_POLICY_PACK: dict[str, Any] = {
    "id": "wcag_2_1_aa",
    "name": "WCAG 2.1 AA Accessibility",
    "short_label": "WCAG 2.1 AA",
    "jurisdiction": "Global (Always On)",
    "summary": (
        "Core Web Content Accessibility Guidelines 2.1 Level AA patterns ensuring perceivable, "
        "operable, understandable, and robust interfaces across keyboard and assistive technologies."
    ),
    "rules": [
        {
            "id": "wcag_landmarks",
            "title": "Language, Skip Link & Landmarks",
            "requirement": (
                "Declare <html lang='en'>, add a visible-on-focus skip link (<a href='#main-content'>Skip to main content</a>), "
                "and wrap content in semantic <header>, <main id='main-content'>, and <footer> landmarks with one <h1>."
            ),
        },
        {
            "id": "wcag_labels",
            "title": "Explicit Form Labels & Errors",
            "requirement": (
                "Associate every input/select/textarea with a visible <label for='...'> (never placeholder-only), "
                "and wire validation errors using aria-invalid and role='alert' / aria-describedby."
            ),
        },
        {
            "id": "wcag_dialogs",
            "title": "Keyboard-Accessible Dialogs",
            "requirement": (
                "Mark modals with role='dialog' and aria-modal='true', close on Escape key, and return focus "
                "to the triggering button when closed."
            ),
        },
        {
            "id": "wcag_live_focus",
            "title": "Focus Visible, Contrast & Live Regions",
            "requirement": (
                "Provide high-contrast :focus-visible outlines, >= 4.5:1 text contrast, aria-live='polite' "
                "status/toast announcements, and @media (prefers-reduced-motion: reduce)."
            ),
        },
        {
            "id": "wcag_visible_toolbar",
            "title": "Visible Accessibility Controls Panel",
            "requirement": (
                "Render a clearly labeled 'Accessibility' button in the header opening a keyboard-accessible "
                "dialog/panel (role='dialog', aria-modal='true', Escape to close) with working live toggles: "
                "High Contrast mode (data-contrast='high'), Text Size switcher (A-/A/A+), Readable Spacing, "
                "Reduce Motion, Underline Links, Reset, and a Keyboard Shortcuts summary."
            ),
        },
    ],
    "clarifying_questions": [],
}

_INDIA_PATTERN = re.compile(
    r"\b(?:india|indian|dpdp|dpdpa|inr|rupees?|mumbai|bengaluru|bangalore|delhi|hyderabad|"
    r"chennai|pune|kolkata|ahmedabad|grievance\s+officer|data\s+fiduciary|data\s+principal|dpbi)\b|₹",
    re.IGNORECASE,
)

_EUROPE_PATTERN = re.compile(
    r"\b(?:europe|european|eu|eea|gdpr|eur|euros?|germany|france|spain|italy|netherlands|"
    r"ireland|sweden|poland|portugal|belgium|austria|denmark|finland|norway|berlin|paris|"
    r"amsterdam|dublin|madrid|rome|data\s+subject|dpo|eprivacy|right\s+to\s+be\s+forgotten|"
    r"cookie\s+consent)\b|€",
    re.IGNORECASE,
)

_REGION_LABELS: dict[ResolvedRegion, str] = {
    "india": "India · DPDP Act 2023 + WCAG 2.1 AA",
    "europe": "Europe · GDPR + WCAG 2.1 AA",
    "both": "India + Europe · DPDP + GDPR + WCAG 2.1 AA",
    "global": "Global · WCAG 2.1 AA",
}


def resolve_compliance_profile(
    prompt: str,
    requested_region: str | None = "auto",
) -> dict[str, Any]:
    """Resolve the active compliance profile from an explicit UI choice or prompt cues."""
    normalized = (requested_region or "auto").strip().lower()
    if normalized in {"india", "europe", "both", "global"}:
        region: ResolvedRegion = normalized  # type: ignore[assignment]
        source = "manual"
    else:
        has_india = bool(_INDIA_PATTERN.search(prompt or ""))
        has_europe = bool(_EUROPE_PATTERN.search(prompt or ""))
        if has_india and has_europe:
            region = "both"
            source = "auto_detected"
        elif has_india:
            region = "india"
            source = "auto_detected"
        elif has_europe:
            region = "europe"
            source = "auto_detected"
        else:
            region = "global"
            source = "default_global"

    packs: list[dict[str, Any]] = []
    if region in {"india", "both"}:
        packs.append(DPDP_POLICY_PACK)
    if region in {"europe", "both"}:
        packs.append(GDPR_POLICY_PACK)
    packs.append(WCAG_AA_POLICY_PACK)

    frameworks = [pack["name"] for pack in packs]
    required_controls = [rule["title"] for pack in packs for rule in pack["rules"]]
    clarifying_questions = [q for pack in packs for q in pack.get("clarifying_questions", [])]

    return {
        "region": region,
        "requested_region": normalized if normalized in {"auto", "india", "europe", "both", "global"} else "auto",
        "source": source,
        "label": _REGION_LABELS[region],
        "frameworks": frameworks,
        "required_controls": required_controls,
        "clarifying_questions": clarifying_questions,
        "disclaimer": DISCLAIMER_TEXT,
    }


def format_compliance_prompt_block(profile: dict[str, Any] | None) -> str:
    """Render a compact, domain-first policy overlay for agent context injection."""
    active = profile or resolve_compliance_profile("", "global")
    region = active.get("region", "global")
    lines = [
        "SECONDARY COMPLIANCE & ACCESSIBILITY OVERLAY (DO NOT CHANGE THE USER'S APP DOMAIN!):",
        "- The user's requested app ALWAYS defines the app name, hero heading, layout, sections, entities, database tables, controls, and seed records.",
        "- NEVER rename the app into a compliance portal/data catalog, and NEVER invent a `users` table, login, KYC, stewards, or retention days unless the user explicitly asked for them.",
        "- Keep privacy notice/consent/rights compact inside the footer + Privacy modal (never overtaking the main workspace).",
        f"- Active profile: {active.get('label', 'Global · WCAG 2.1 AA')} (region={region}, source={active.get('source', 'default_global')})",
    ]
    if region in {"india", "both"}:
        lines.append("\n[DPDP Act 2023 — India (compact footer/modal + optional standalone ConsentRecord without fake users FK)]")
        for rule in DPDP_POLICY_PACK["rules"]:
            lines.append(f"- {rule['title']}: {rule['requirement']}")
    if region in {"europe", "both"}:
        lines.append("\n[GDPR — Europe (compact footer/banner/modal + optional standalone ConsentRecord without fake users FK)]")
        for rule in GDPR_POLICY_PACK["rules"]:
            lines.append(f"- {rule['title']}: {rule['requirement']}")
    lines.append("\n[WCAG 2.1 AA Accessibility — ALWAYS VISIBLE & INTERACTIVE ON EVERY SITE]")
    for rule in WCAG_AA_POLICY_PACK["rules"]:
        lines.append(f"- {rule['title']}: {rule['requirement']}")
    lines.append(f"\nNote: Include a concise disclaimer in the footer/Privacy modal: \"{DISCLAIMER_TEXT}\"")
    return "\n".join(lines)


def get_policy_pack_catalog() -> list[dict[str, Any]]:
    """Return structured policy packs for inspection in the /v1/meta API and Agents UI."""
    return [DPDP_POLICY_PACK, GDPR_POLICY_PACK, WCAG_AA_POLICY_PACK]
