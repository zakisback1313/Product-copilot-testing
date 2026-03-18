# NFR Design Patterns — UNIT-05: Web UI + Admin Dashboard

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — NFR Design

---

## DP-UI-01: 5-Second Progress Timer (NFR-UI-P02)

**Pattern**: `useEffect` with `setTimeout` inside `ChatPage`

```javascript
// In ChatPage state:
const [isSubmitting, setIsSubmitting] = useState(false);
const [progressVisible, setProgressVisible] = useState(false);
const progressTimerRef = useRef(null);

// When isSubmitting changes to true, start the timer:
useEffect(() => {
  if (isSubmitting) {
    progressTimerRef.current = setTimeout(() => {
      setProgressVisible(true);
    }, 5000);
  } else {
    clearTimeout(progressTimerRef.current);
    setProgressVisible(false);
  }
  return () => clearTimeout(progressTimerRef.current);
}, [isSubmitting]);
```

`LoadingIndicator` reads `progressVisible` prop. Timer is cancelled on response receipt or unmount.

---

## DP-UI-02: Admin Dashboard Auto-Poll (NFR-UI-R02)

**Pattern**: `useEffect` with `setInterval` in `AdminPage`

```javascript
useEffect(() => {
  fetchSources();
  fetchMetrics();
  fetchReviewQueue();

  const intervalId = setInterval(() => {
    fetchSources();
    fetchMetrics();
  }, 30_000);

  return () => clearInterval(intervalId); // cleanup on unmount
}, []);
```

Errors within `fetchSources` / `fetchMetrics` set local error state but do NOT clear the interval.

---

## DP-UI-03: Fetch Wrapper with Timeout (NFR-UI-P02)

**Pattern**: `AbortController` with 35-second timeout for POST /query

```javascript
async function fetchWithTimeout(url, options, timeoutMs = 35_000) {
  const controller = new AbortController();
  const timerId = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(url, { ...options, signal: controller.signal });
    clearTimeout(timerId);
    return response;
  } catch (err) {
    clearTimeout(timerId);
    throw err;  // AbortError or network error
  }
}
```

Only applied to `POST /query`. Admin GET calls use default fetch (no timeout needed for short polling calls).

---

## DP-UI-04: React Error Boundary (NFR-UI-R01)

**Pattern**: Class component `ErrorBoundary` wrapping entire app

```javascript
class ErrorBoundary extends React.Component {
  state = { hasError: false };

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  componentDidCatch(error, info) {
    // Log error details internally (console.error) — never render to DOM
    console.error("ErrorBoundary caught:", error, info);
  }

  render() {
    if (this.state.hasError) {
      return <div>Something went wrong. Please refresh the page.</div>;
    }
    return this.props.children;
  }
}
```

Wraps `<App />` in `main.jsx`. No stack traces in rendered output (NFR-UI-SEC02).

---

## DP-UI-05: Safe Text Rendering (NFR-UI-SEC01)

**Pattern**: React's default JSX text rendering — no innerHTML

All response text, citations, and error messages are rendered as React text nodes or component props:

```javascript
// SAFE: React escapes this automatically
<p>{message.text}</p>

// NEVER use:
<p dangerouslySetInnerHTML={{ __html: message.text }} />
```

Citation markers `[n]` in response text are replaced by `<CitationMarker>` React components via a string-split approach:

```javascript
function renderWithCitations(text, citations) {
  // Split on citation patterns like [1], [2]
  // Replace each with <CitationMarker> component
  // Return array of strings and React elements
}
```

---

## DP-UI-06: API Error Sanitisation (NFR-UI-SEC02)

**Pattern**: Never propagate raw API error objects to UI text

```javascript
async function safeQueryFetch(query) {
  try {
    const response = await fetchWithTimeout('/query/', { method: 'POST', ... });
    if (!response.ok) {
      return { error: "Something went wrong. Please try your query again." };
    }
    return { data: await response.json() };
  } catch (err) {
    // err may be AbortError, TypeError (network), etc.
    // Never expose err.message to the UI
    return { error: "Something went wrong. Please try your query again." };
  }
}
```

Similar pattern for admin API calls with distinct user-facing messages.

---

## DP-UI-07: ARIA Live Region for Chat Messages (NFR-UI-UX01)

**Pattern**: `aria-live="polite"` on message list container

```html
<div role="log" aria-live="polite" aria-label="Conversation">
  <!-- MessageBubble components -->
</div>
```

New messages are announced to screen readers when appended. Loading indicator uses `role="status"`.
