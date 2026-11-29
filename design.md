# TraceLens — Design System and Product Design

## 1. Design intent

TraceLens should feel like a dependable engineering instrument: precise, calm, information-rich, and predictable under pressure. The interface should prioritize operational clarity over decoration.

## 2. Brand attributes

- Technical
- Trustworthy
- Focused
- Evidence-led
- Self-hosted and transparent

Suggested tagline: **Understand the signal. Trace the cause.**

## 3. Design principles

1. **Clarity under pressure:** important incident information must be immediately scannable.
2. **Evidence is first-class:** every AI claim should link to source evidence.
3. **Progressive disclosure:** show summaries first; reveal detailed attributes and raw payloads on demand.
4. **Consistent semantics:** the same status and severity must look and behave the same everywhere.
5. **Honest visualization:** missing, delayed, partial, and zero data are different states.
6. **Accessible by default:** keyboard access, semantic markup, and sufficient contrast are baseline requirements.

## 4. Color system

Use semantic tokens rather than hard-coded colors throughout components.

| Token | Intended use |
|---|---|
| `--background` | App canvas |
| `--surface` | Cards, panels, menus |
| `--surface-raised` | Dialogs and elevated panels |
| `--border` | Dividers and component outlines |
| `--text-primary` | Main content |
| `--text-secondary` | Supporting content |
| `--text-muted` | Metadata and low-emphasis labels |
| `--accent` | Primary action and selected navigation |
| `--success` | Healthy/resolved states |
| `--warning` | Warning severity and degraded states |
| `--danger` | Critical/error states |
| `--info` | Informational states |

Recommended direction: dark neutral surfaces, restrained blue/violet accent, and semantic severity colors. Validate actual contrast ratios before release. Provide a light theme only after dark-theme tokens and component semantics are stable.

## 5. Typography

Use a highly legible UI sans-serif for interface text and a monospace face for IDs, code, trace IDs, timestamps where appropriate, and raw attributes.

Suggested hierarchy:
- Page title: 24–30 px, semibold.
- Section title: 16–20 px, semibold.
- Body: 14–16 px.
- Metadata: 12–13 px.
- Dense telemetry: 12–14 px with carefully controlled line height.

Avoid using tiny text to fit excessive information. Use truncation with a way to inspect the full value.

## 6. Spacing, shape, and elevation

- Use a consistent 4 px base spacing scale.
- Prefer compact, consistent panel padding.
- Use subtle borders instead of heavy shadows.
- Use modest corner radii; reserve larger radii for dialogs and major containers.
- Keep table row heights consistent.
- Use elevation only to clarify layering, not as decoration.

## 7. Iconography

Use a consistent outline icon family. Icons must have accessible labels when they are the only content in a control. Do not mix unrelated icon styles.

## 8. Data visualization

- Use a consistent time axis and timezone display.
- Label units and aggregation windows.
- Show gaps for missing data rather than connecting misleading lines.
- Include legends and accessible text summaries.
- Use consistent severity semantics.
- Avoid 3D charts and decorative chart effects.
- Make chart selection and hover details keyboard-accessible where feasible.

## 9. Status and severity semantics

| Concept | Meaning |
|---|---|
| Healthy | Signals are within configured healthy bounds |
| Degraded | A non-critical issue or warning condition exists |
| Critical | A critical threshold or condition is active |
| No data | No usable samples are available |
| Stale | Data exists but has not updated within the expected interval |
| Resolved | Incident or alert condition has been resolved |
| Acknowledged | An engineer has acknowledged the event |
| Investigating | Active investigation is in progress |

Always pair semantic color with a text label.

## 10. Component design rules

### Buttons
- Primary: one dominant action per view.
- Secondary: supportive actions.
- Destructive: explicit danger treatment and confirmation.
- Loading: show progress and prevent duplicate submission.

### Forms
- Persistent labels.
- Inline validation.
- Clear required/optional indication.
- Preserve user input after recoverable errors.
- Never expose secrets in normal read views.

### Tables
- Clear column labels.
- Consistent alignment for numbers and timestamps.
- Sort indicators.
- Empty and loading states.
- Row actions accessible without hover-only behavior.

### Cards and panels
- Use cards to group related information.
- Avoid nesting multiple card layers.
- Keep titles and actions aligned consistently.

### Drawers and dialogs
- Use drawers for inspect-in-context details.
- Use dialogs for focused decisions and destructive confirmation.
- Preserve the underlying page context.

### AI evidence UI
- Render evidence IDs as interactive references.
- Distinguish observed facts from hypotheses.
- Show provider/model and generation time.
- Include an advisory disclaimer and limitations.
- Make the source record inspectable.

## 11. Motion

Motion should be functional:
- Short transitions for navigation and drawers.
- Subtle loading indicators.
- No animated chart movement that obscures changing values.
- Respect reduced-motion preferences.
- Avoid continuous decorative animation.

## 12. Responsive behavior

Desktop is optimized for multi-panel operational workflows. Tablet collapses navigation and stacks panels. Mobile prioritizes incident review, alerts, and log details; complex trace waterfalls may become a hierarchical span list.

## 13. Design quality gates

Before release:
- Test contrast in both normal and high-contrast conditions.
- Verify keyboard focus order.
- Check long service names, trace IDs, and log messages.
- Test empty, stale, partial, and error states.
- Validate dense tables at common laptop widths.
- Ensure charts remain understandable without color.
- Confirm the AI evidence panel never visually implies unsupported certainty.
