# ADR 0016: Frontend build, test and lint tooling for `Golden-Fleece-Quest-Web`

- Status: **Accepted** (owner, 2026-11-28; plan question Q6; no MSW)
- Date: 2026-11-28
- Relates to: ADR 0004 (the runtime libraries, Accepted), ADR 0002 (NGINX serves the build), ADR 0014 and 0015 (the same idea for the services repo)

## Context
ADR 0004 accepted four libraries for the look and feel (Motion, canvas-confetti, TanStack Query, Tailwind CSS) but did not choose the **build tool, the test tools, the lint tools or the browser tooling**. The frontend plan needs all of them: a bundler that produces a static folder for NGINX, unit and component tests, the supplied Playwright checker (pinned **1.61.0**, unchanged), our own end-to-end and accessibility tests, and a lint gate that makes the beginner-readable rules fail the build (as the compile probes do in the services repo). The rule is: no new dependency without an ADR, none vulnerable, each explainable live, and fewer is better.

## Options

| Need | Chosen (proposed) | Alternatives, one line each |
|---|---|---|
| Build and dev server | **Vite** with `@vitejs/plugin-react` | Next.js (needs a server or SSR, we serve static files); Create React App (not maintained); Parcel or rsbuild (less common with Vitest and Tailwind); no bundler (cannot build React with TypeScript and Tailwind) |
| Language | **TypeScript** (strict) | JavaScript only (loses the type checks the owner wants) |
| Styling build | **Tailwind CSS** and its Vite plugin (`@tailwindcss/vite`) | the PostCSS route (more config files); plain CSS (ADR 0004 already chose Tailwind) |
| Unit and component tests | **Vitest** (shares the Vite config) with **jsdom** | Jest (a second toolchain and transform setup); happy-dom (faster, less used; jsdom has fewer surprises) |
| Component testing helpers | **`@testing-library/react`**, its peer **`@testing-library/dom`**, **`@testing-library/user-event`** | `react-test-renderer` (tests structure, not what a user sees); fireEvent only (keyboard tests less realistic) |
| Network in tests | **a hand-written fake `fetch`** (no package) | MSW (a package tree for about 60 lines of code; owner may choose it, Q6) |
| Our end-to-end tests | **`@playwright/test`** at the same exact version as the supplied checker | plain Playwright scripts like the supplied one (no reporter, traces or fixtures); Cypress (a second browser tool, not the supplied one) |
| The supplied checker | **`playwright` 1.61.0**, copied unchanged with its own lockfile in `browser-checks/supplied/` | edit it in place (forbidden: copy, never edit) |
| Accessibility checks | **`@axe-core/playwright`** (axe-core runs in the real browser, so it can test contrast and focus); static **`eslint-plugin-jsx-a11y`** | `jest-axe` in jsdom (jsdom has no layout, so contrast cannot be tested); Lighthouse (heavier, a score rather than a failing rule) |
| Lint | **ESLint**, `@eslint/js`, `typescript-eslint`, `eslint-plugin-react-hooks`, `eslint-plugin-jsx-a11y` | Biome (a different tool to learn); a formatter such as Prettier (skipped, `.editorconfig` is enough) |
| Fonts | **vendored woff2 files** with their OFL licence texts (no package) | Fontsource npm packages (more packages to scan) |
| Container base | **a non-root NGINX image** (recommended `nginxinc/nginx-unprivileged`), pinned by digest | the official `nginx` image run as root (against the least-privilege rule); a custom-built NGINX (more to maintain) |

## Dependency list (exact versions pinned in `package-lock.json` when online)

| Package | Kind | Purpose | Exact version | Scan |
|---|---|---|---|---|
| `react`, `react-dom` | runtime | the UI | TBD (blocked: network) | pending scan (npm audit, needs network) |
| `motion` | runtime (ADR 0004) | transitions | TBD | pending scan |
| `@tanstack/react-query` | runtime (ADR 0004) | server state | TBD | pending scan |
| `canvas-confetti` | runtime (ADR 0004) | win celebration | TBD | pending scan |
| `typescript` | dev | strict type checking | TBD | pending scan |
| `vite`, `@vitejs/plugin-react` | dev | build and dev server | TBD | pending scan |
| `tailwindcss`, `@tailwindcss/vite` | dev (ADR 0004 library; only its CSS output ships) | styling | TBD | pending scan |
| `vitest`, `jsdom` | dev | unit and component tests | TBD | pending scan |
| `@testing-library/react`, `@testing-library/dom`, `@testing-library/user-event` | dev | test what the user sees and does | TBD | pending scan |
| `@types/react`, `@types/react-dom`, `@types/canvas-confetti` | dev | type declarations | TBD | pending scan |
| `eslint`, `@eslint/js`, `typescript-eslint`, `eslint-plugin-react-hooks`, `eslint-plugin-jsx-a11y` | dev | the style and accessibility gate | TBD | pending scan |
| `@playwright/test` | dev | our end-to-end and accessibility tests | **1.61.0** (same as the supplied checker; the two must match so one browser build serves both) | pending scan |
| `playwright` (in `browser-checks/supplied/`) | dev, supplied | the supplied checker | **1.61.0** (`IR/browser/package.json:8`) | pending scan |
| `@axe-core/playwright` (brings `axe-core`) | dev | accessibility rules in a real browser | TBD | pending scan |

Runtime packages are exactly ADR 0004's four plus React and React DOM. Whether each package is still actively maintained and has no known advisory at the pinned version is **not claimed**: it is proven by the scans below, or marked pending.

## No vulnerable packages: the scans
- `npm audit --omit=dev --audit-level=high` (runtime tree) and `npm audit --audit-level=high` (including dev tools) in CI; the command exits non-zero at or above the level, so the job fails. Results: `pending scan (npm audit, needs network)`. A scan that cannot run offline is pending, not passed.
- Trivy or Grype on the built harbour image (the edge proxy) (the NGINX base and its packages), `pending scan (needs network: Mac or CI)`.
- Dependabot for `npm`, `github-actions` and `docker`. Every Action pinned to a 40-character SHA. `npm ci` with the committed lockfile and `save-exact`.
- A dev-only finding may be waived by the owner with a written reason and an expiry; a runtime finding blocks the release. The gate is never loosened.

## Trade-offs
Vite, ESLint and Playwright each bring a large **transitive** tree (native build binaries, many plugins). That is the cost of a modern toolchain; most of it never ships (only the five runtime packages reach the browser). The gain: a style gate that fails on `any`, `!`, magic numbers and `dangerouslySetInnerHTML`, real-browser accessibility tests, and one test runner for the app. Fewer-package alternatives exist (plain JavaScript, no lint, hand-run browser scripts), but they would make the owner's live-explain and quality bar harder to prove.

## Decision
**Accepted (owner, 2026-11-28), no MSW.** If MSW is preferred for network doubles, it is a small additive change to this table and the test support folder.

## Consequences
- Each package is pinned exactly in `package-lock.json`, listed in the handover, and its scan result goes in the evidence index.
- If the owner rejects option "Vite", the plan changes at steps 1, 12, 18 (bundler config, Tailwind plugin, Containerfile build stage); the component code does not.
- If the owner rejects `@axe-core/playwright`, accessibility is proven by `eslint-plugin-jsx-a11y`, a keyboard-only playthrough and a manual contrast test only, and the plan says so.
- The supplied checker is never edited: a guard test compares SHA-256 values recorded at step 0.
- Cost to reverse: low for test and lint tools, moderate for the bundler (one config and one Containerfile stage).

---

## Amendment 1 (2026-11-28, by plan-architect; records facts from frontend step 1 and proposes one choice)

The Accepted decision above is not rewritten. This section records what was pinned and opens one question.

### Pinned versions (frontend step 1, `package.json`; scans: `npm audit` by the parent, re-run in CI)

| Package | Pinned | Note |
|---|---|---|
| react, react-dom | 19.3.1 | runtime |
| typescript | **6.0.3** | not 7.0.2: typescript-eslint 8.74.0 needs below 6.1 |
| eslint, @eslint/js | **9.39.5** | not 10: eslint-plugin-jsx-a11y 6.10.2 supports up to ^9; npm marks 9.39.5 "unsupported" (dev-only, 0 CVEs reported) |
| typescript-eslint | 8.74.0 | |
| eslint-plugin-jsx-a11y, eslint-plugin-react-hooks | 6.10.2, 7.1.1 | |
| vite, @vitejs/plugin-react | 8.4.0, 6.3.0 | |
| vitest, jsdom | 5.1.2, 31.0.1 | jsdom wants Node 22.22.2 or newer, WSL has 22.22.1 (warning only) |
| @testing-library/react, dom, user-event | 16.3.3, 10.4.2, 14.6.13 | |
| @types/react, @types/react-dom | 19.3.3, 19.3.0 | |

Not yet installed (later steps): motion, @tanstack/react-query, canvas-confetti, tailwindcss and @tailwindcss/vite, @types/canvas-confetti, @playwright/test and playwright 1.61.0, @axe-core/playwright.

### Decision: which ESLint line? Option B ACCEPTED (owner, 2026-11-28)

| Option | What | Trade-offs |
|---|---|---|
| A | Keep ESLint 9.39.5 and `eslint-plugin-jsx-a11y` | Static a11y rules stay in the gate. ESLint 9 is flagged unsupported by npm, so security fixes may stop; dev-only, 0 CVEs now. Revisit when jsx-a11y supports 10 |
| B (parent recommends) | ESLint 10.16.0, drop `eslint-plugin-jsx-a11y` | Supported ESLint line. Accessibility is proven by `@axe-core/playwright` in a real browser and role-based Testing Library queries; weaker static feedback while editing. Re-add jsx-a11y when it supports ESLint 10 |

Consequences of B: `eslint.config.js` loses the `jsxA11y` line; the plan's accessibility step must not claim a static a11y gate until jsx-a11y returns; the owned-change must re-run the six probes. Consequences of A: a recorded waiver for the unsupported flag. Cost to reverse: low either way.

Decision (owner, 2026-11-28): **option B**. ESLint 10 (latest 10.x, exact pin; 10.16.0 was the proposed figure, confirm in the lockfile) and `eslint-plugin-jsx-a11y` is DROPPED. Accessibility evidence comes from `@axe-core/playwright` and role-based Testing Library queries. Re-add jsx-a11y when it supports ESLint 10. Where the table and lists above name jsx-a11y or ESLint 9.39.5, this amendment supersedes them. Built by frontend step 1a (branch `fix/step-01a-eslint-10-and-review-fixes`); not yet built.

Status: **Amendment 1 Accepted (owner, 2026-11-28)**.
