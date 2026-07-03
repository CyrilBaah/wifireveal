# Phase 1 Data Model: WiFi Password Retrieval CLI

No persistent storage exists in this feature (see Technical Context: Storage —
N/A). The entities below are in-memory value types that flow from a backend
module, through the CLI layer, to output formatting — they model data in transit
for a single invocation, not stored records.

## NetworkProfile

Represents one saved WiFi credential entry as reported by the host OS. Corresponds
to the spec's **Saved Network** entity.

| Field | Type | Notes |
|---|---|---|
| `ssid` | `str` | Network name as stored by the OS. Not unique — see Identity below. |
| `password` | `str \| None` | `None` for an open (no-password) network; never logged or written to disk anywhere this type travels. |
| `security_type` | `SecurityType` (enum: `OPEN`, `WPA_PERSONAL`, `WPA_ENTERPRISE`, `UNKNOWN`) | Drives QR encoding (`T:` field) and `--json`/display output. `UNKNOWN` used when the OS reports a type the backend doesn't recognize, rather than failing the lookup. |
| `profile_id` | `str` | Opaque, backend-specific identifier (e.g., Windows profile name, `nmcli` connection UUID, macOS Keychain item reference) used only to distinguish duplicate-SSID entries in the disambiguation picker (FR-009) — never displayed as a security-relevant value. |

**Identity / uniqueness** (per Clarifications 2026-07-03): `ssid` is explicitly
**not** a unique key. A given `ssid` may resolve to zero, one, or multiple
`NetworkProfile` records on the same machine (e.g., forgotten-and-re-added
networks). Backends MUST return all matching profiles for a requested `ssid`
rather than silently picking one.

## LookupOutcome

The result of one retrieval attempt against a backend — corresponds to the spec's
**Lookup Result** entity. Modeled as a closed set of outcomes rather than a single
type with optional fields, so the CLI layer's exhaustive `match`/`except` handling
maps 1:1 to FR-010's failure categories.

| Outcome | Carries | Triggering condition |
|---|---|---|
| `Found` | one `NetworkProfile` | Exactly one saved profile matched the request (explicit SSID, or unambiguous current-connection detection). |
| `Ambiguous` | `list[NetworkProfile]` (≥2) | More than one saved profile matched (duplicate SSID, or uncertain current-connection detection) — see FR-009/FR-009a. |
| `NotFound` | requested `ssid` (if any) | Zero saved profiles matched. |
| `PermissionDenied` | platform-specific hint text | OS denied access to the credential store for this user. |
| `UnsupportedPlatform` | detected OS name | `platform.system()` didn't match macOS/Windows/Linux. |
| `BackendUnavailable` | missing tool name | The underlying OS utility (`security`/`netsh`/`nmcli`) is not present/executable. |
| `MalformedOutput` | raw context for debugging (never the password) | The OS utility's output didn't parse as expected. |

## Exception hierarchy (backend → CLI contract)

Per the user-supplied technical plan, backends communicate `LookupOutcome`'s
non-`Found`/`Ambiguous` cases via a shared exception hierarchy raised from backend
code and caught exactly once at the CLI layer (Constitution Principle IV):

```text
WifiRevealError (base)
├── NetworkNotFoundError        → LookupOutcome.NotFound
├── AmbiguousNetworkError        → LookupOutcome.Ambiguous (carries list[NetworkProfile])
├── PermissionDeniedError        → LookupOutcome.PermissionDenied
├── UnsupportedPlatformError     → LookupOutcome.UnsupportedPlatform
├── BackendUnavailableError      → LookupOutcome.BackendUnavailable
└── MalformedBackendOutputError  → LookupOutcome.MalformedOutput
```

`Found` is the non-exceptional return value (`NetworkProfile`) of a successful
backend call — it does not need a corresponding exception.

## Backend interface (shared contract, Constitution Principle IV)

```text
class WifiBackend(Protocol):
    def get_current_ssid(self) -> str | None: ...
    def list_saved_networks(self) -> list[str]: ...          # names only — FR-006
    def find_profiles(self, ssid: str) -> list[NetworkProfile]: ...
```

- `get_current_ssid` returns `None` when not connected to any WiFi network (US1,
  Acceptance Scenario 5) — not an exception, since "not connected" is an expected,
  non-error state.
- `list_saved_networks` returns names only; it MUST NOT include password data at
  any point in its return path (FR-006).
- `find_profiles` is the single lookup primitive used by both "current network"
  and "named network" flows: 0 results → `NetworkNotFoundError`, 1 result →
  `Found`, ≥2 results → `AmbiguousNetworkError` carrying the candidates for the CLI
  layer to either present as an interactive picker or fail with a message,
  depending on TTY/output-mode (FR-009a).

## CLI-layer resolution flow (informative, not a new entity)

1. No SSID argument → `get_current_ssid()`. `None` → "not connected" message
   (US1 Scenario 5). Otherwise treat the returned SSID as the requested SSID and
   continue at step 2.
2. `find_profiles(ssid)` → 0/1/≥2 as above.
3. On ≥2 (`AmbiguousNetworkError`): if the session is interactive (TTY, and
   `--json`/`--qr` weren't requested), show a picker over the candidates; otherwise
   fail per FR-009a.
