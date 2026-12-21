# Site Studio – Playwright Automation Test Results

## 1. Test Environment

- Application: Site Studio
- Framework: Next.js
- Automation: Playwright
- Browser: Chromium
- Operating system: Windows
- Base URL: http://localhost:3000

## 2. Automated Test Results

| Test | Result |
|---|---|
| Homepage loads successfully | PASS |
| Main navigation is visible | PASS |
| Projects page loads | PASS |
| Homepage mobile layout – 375 × 812 | PASS |
| Homepage large mobile – 430 × 932 | PASS |
| Homepage tablet – 768 × 1024 | PASS |
| Homepage laptop – 1366 × 768 | PASS |
| Homepage desktop – 1920 × 1080 | PASS |
| Homepage uncaught JavaScript errors | PASS |

**Total: 9 passed, 0 failed.**

## 3. Manual Testing Findings

1. Sidebar scrolls together with the main page instead of remaining independently accessible.
2. Draft button appears unresponsive.
3. Publish button appears unresponsive.
4. Preview toolbar options overflow on mobile screens.
5. Files and folders in the workspace explorer are not clickable.

These findings require frontend developer investigation.

## 4. Database Testing Blocker

The migration checksum validation for migrations 0001–0005 passed. However, PostgreSQL container startup was blocked because Docker Desktop could not connect to its Linux engine. The environment reported a Hyper-V/nested virtualization issue.

Database acceptance suites and security tests therefore remain unexecuted.

## 5. Dependency Audit

The frontend dependency audit reported two vulnerabilities: one moderate and one high. The high-severity finding involved the DOMPurify dependency chain. No forced dependency downgrade was applied.

## 6. Conclusion

Nine Playwright automated tests passed. Manual frontend testing identified five usability issues requiring investigation. Database acceptance testing remains blocked by the local Docker environment.

This report records the tests actually executed and does not claim unexecuted functionality as passed.
