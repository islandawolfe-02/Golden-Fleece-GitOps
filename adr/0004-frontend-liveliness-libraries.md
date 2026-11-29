# ADR 0004: Frontend liveliness libraries

- Status: **Accepted** (owner, 2026-11-28) for Motion, canvas-confetti, TanStack Query and Tailwind CSS. Howler.js is rejected.
- Date: 2026-11-28

## Context
The frontend is TypeScript + React + JavaScript (decided). The owner wants it to feel polished, with Apple-website-style
transitions between menus. The backend is the showcase, but the frontend must still look like a finished game. The brief
says visual polish alone does not meet the criteria, so none of this may displace the tested flow. The owner notes the game
choice may still change, so nothing here depends on the 3x3 board: components are written around "a screen" and "a piece",
not around specific cells. Every npm dependency needs this ADR, must be explainable live, and adds to the supply chain.

## Options considered
| Need | Option | Outcome |
|---|---|---|
| Motion and transitions | Motion (Framer Motion) | **Accepted** |
| | react-spring; CSS transitions only | not chosen |
| Win celebration | canvas-confetti | **Accepted** |
| Server state | TanStack Query | **Accepted** |
| | plain `fetch` + `useState` | not chosen |
| Styling | Tailwind CSS | **Accepted** |
| | plain CSS | not chosen |
| Sound | Howler.js | **Rejected** (owner) |
| Not recommended | Phaser, PixiJS, react-konva, Lottie | not chosen |

## Decision (owner, 2026-11-28)
Use Motion, canvas-confetti, TanStack Query and Tailwind CSS. No sound library.

Transition design (menus feel like one connected surface, as on Apple product pages):
- **Screen enter and exit:** Motion `AnimatePresence` wraps the current screen (menu, game, result) so a screen animates out before the next animates in.
- **Shared elements:** Motion `layoutId` links an element that appears on two screens (for example the title, or a menu card that grows into the game panel), so it moves between them instead of cutting.
- **Easing:** spring transitions, not linear or fixed-duration easing. The spring numbers (stiffness, damping) are named constants with a comment saying why.
- **Option noted, not chosen:** the browser's native View Transitions API (`document.startViewTransition`) can do cross-screen transitions with no library. It is a possible later swap; it is not used now because support and React integration need checking at build time (`TBD (blocked: verify at build time)`).
- **Accessibility:** respect `prefers-reduced-motion` (Motion's reduced-motion support or a media query). With it on, screens swap with a plain fade or no animation, and confetti is skipped.

## Trade-offs
Each library saves code and costs a dependency, bundle weight and one more thing the owner must explain line by line.
Tailwind adds build tooling and utility classes to explain; the owner accepted that for speed of polish. Rule from the style
guide still applies: keep component files short and give animation values names.

## No vulnerable packages
Versions are `TBD (blocked: choose and pin exact versions with the lockfile)`. CVE scan for each library, run as
`npm audit --omit=dev` plus a CI gate that fails on high or critical findings:

| Library | Exact version | Scan result |
|---|---|---|
| Motion | TBD | pending scan (needs network) |
| canvas-confetti | TBD | pending scan (needs network) |
| TanStack Query | TBD | pending scan (needs network) |
| Tailwind CSS | TBD | pending scan (needs network) |

Transitive packages are included in the scan. A scan that cannot run here is pending, never passed. Prefer fewer
dependencies if a scan finds a problem, and check each is still maintained when pinning.

## Consequences
- Every accepted library is pinned exactly in the lockfile, recorded in the handover, and covered by the browser test.
- The UI shows the server's response as the truth after each action (criterion 1: UI and GET agree). TanStack Query must never serve a cached game state as the answer to an action; refetch or use the response. Animations never decide game outcomes.
- Reduced-motion is required. No mute control is needed because there is no sound.
- Board-specific details (cell size, piece moves) stay in one small component so the game choice can change.
