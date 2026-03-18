# NFR Design Plan — UNIT-05: Web UI + Admin Dashboard

**Unit**: UNIT-05 Web UI + Admin Dashboard
**Stage**: CONSTRUCTION — NFR Design
**Generated**: 2026-03-18

---

## Execution Checklist

- [x] Step 1: Analyze NFR requirements
- [x] Step 2: Create NFR design plan (this document)
- [x] Step 3: Generate context-appropriate questions
- [x] Step 4: Store plan
- [x] Step 5: Collect and analyze answers — DONE (Q1=A, Q2=A)
- [x] Step 6: Resolve ambiguities — DONE (none)
- [x] Step 7: Generate `nfr-design-patterns.md` — DONE
- [x] Step 8: Generate `logical-components.md` — DONE
- [x] Step 9: Update aidlc-state.md — DONE
- [x] Step 10: Present completion message — DONE
- [ ] Step 11: Wait for explicit approval

---

## Questions

**Question 1 — 5-second progress timer implementation**
Where should the 5-second progress timer live?

A) **`useEffect` inside ChatPage** — `setTimeout` starts when `isSubmitting` becomes true; clears when `isSubmitting` becomes false. Simple, collocated with submission logic.
B) **Custom hook `useProgressTimer`** — extracted into a reusable hook. Slightly more abstract but adds a file.

[Answer]: A

---

**Question 2 — Admin polling implementation**
How should the 30-second admin dashboard polling be implemented?

A) **`useEffect` with `setInterval` in AdminPage** — starts on mount, clears on unmount. Refetches are `async` functions called directly; no abstraction needed.
B) **Custom hook `useAdminPoller`** — extracted hook managing the interval.

[Answer]: A

---
