# CogniDSA UI Redesign — "Signal"

This is the design that is now implemented in `src/dsa_visualizer/template.html`
and `index.html`. It replaces the previous dark, rounded-card dashboard.

## The shift

The old UI was a dashboard: two gradient cards side by side, a slider at the
bottom, a permanent form sidebar. Recolouring it did not make it feel different.
"Signal" changes the structure, not just the palette.

| | Before | Now |
|---|---|---|
| Paradigm | dark dashboard, rounded cards | editorial / technical sheet |
| Shell | permanent 360px form sidebar | launch screen → full-bleed workspace |
| Setup | always visible | one-time composer, collapses after generating |
| Timeline | range slider | filmstrip of clickable step ticks |
| Step position | small `3 / 24` text | **large display numeral** in the stage header |
| Narration | 13px UI text | serif "Why" strip, set like a caption |
| Chat | always-present panel | right drawer + floating trigger |
| Surfaces | gradients, shadows, 14px radius | flat paper, 1px rules, 2px radius |
| Accent | amber + teal | vermillion `#ff3d00` on paper |

## Palette

Light (default)

    paper      #f6f5f2   ink        #0c0e11   signal  #ff3d00
    surface    #ffffff   ink-2      #555b66   signal-strong #c92f00
    elevated   #efeee9   ink-3      #8b919c   ok #0f7b4f, warn #b45309, danger #c81e1e

Dark

    paper      #0c0e11   ink        #f4f2ee   signal  #ff5a2e
    surface    #14171c   ink-2      #a8aeb8   signal-strong #ff8a66
    elevated   #1b1f26   ink-3      #6b7280

## Type

- Display: **Archivo** 600/700, tight tracking — big numerals and headlines
- UI: **IBM Plex Sans** 400/500 — labels, controls
- Mono: **IBM Plex Mono** — code, variables, values, counters
- Reading: **Instrument Serif** italic — narration and the launch tagline

## Layout

Trace screen

    ┌─────────────────────────────────────────────────────────────┐
    │ CogniDSA.   problem title        MSS   07/24        ◐       │
    ├───────────────────────┬─────────────────────────────────────┤
    │ SOURCE      LOG HIDE  │ STEP                                │
    │ 1 def f():            │ 07      LIVE STATE    Ask  Expand   │
    │ 2   ...               │ ─────────────────────────────────── │
    │ ▸ 3   active line     │ arr  [3][1][2]                      │
    │ 4   ...               │ i    0                              │
    │ CALL  return ...      │ j    0                              │
    │ OUTPUT ▾              │ n    3                              │
    │                       │ WHY  serif narration                │
    ├───────────────────────┴─────────────────────────────────────┤
    │ ⏮ ◀ PLAY ▶   ▮▮▮▮▮▮ filmstrip ▮▮▮▮▮        SPEED 1×        │
    └─────────────────────────────────────────────────────────────┘

Shell

- Launch: big serif headline, composer (problem on the left, concept / learner /
  generate on the right). No permanent sidebar.
- After generating: the composer is replaced by the full-bleed trace iframe.
- Learner + cognitive-model records live in a right drawer.
- Header carries learner chip, session state, New, Tutor, theme.

## Interaction

- Click any filmstrip tick to jump to that step.
- `Space` play/pause, `←/→` step, `R` restart, `C` collapse source,
  `F` expand canvas, `T` theme, `?` tutor.
- Chat drawer opens from the floating trigger, the header Tutor button, or
  "Ask tutor"; closes with Esc.
- Theme is shared shell → frame via postMessage; the frame hides its own brand
  and theme control when embedded.

## Compatibility kept

All hooks the Python generator and E2E tests rely on are preserved:
`#title #mssBadge #curStep #totalSteps #codeView #varView #consoleView
#eventTag #eventText #explainText #btnPlay #btnPrev #btnNext #btnRestart
#speed #chatPanel #btnToggleChat #btnFloatingChatDrawer #chatInput
#btnSendChat #chatStepIdx #chatStepHint #chatResolvedCheck #varPanel
#codePanel #panelResizer`, the `chat-collapsed` / `chat-expanded` classes,
`depth-*` and `mss-*-emphasis` body classes, MSS badge labels, and the
`__TITLE__ / __TRACE_JSON__ / __CODE_LINES_JSON__ / __OUTPUT_JSON__ /
__ADAPTATION_CONTEXT_JSON__` template slots.

Shell hooks: `#problemInput #conceptSelect #learnerSelect #newLearnerInput
#btnCreateLearner #btnRun #statusBox #vizFrame #emptyState #btnToggleRightSidebar
#conceptList #livePulse #btnFullProfile #profileModal`.

## Verified

- `pytest tests/` — 65 passed
- `playwright test tests/e2e/visualizer_adaptation.spec.js` — 4 passed
- Electron right-drawer spec not run here (needs the Python server); the drawer
  toggle now also works through postMessage, so it does not depend on
  same-origin frame access.
