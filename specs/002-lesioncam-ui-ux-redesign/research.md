# UI/UX Planning Research

## Verified starting point

The repository is a JavaScript React application with one Flask process for the offline build and a Vite proxy for development. The lockfile records React and React DOM 19.3.1, Vite 8.4.0, the Vite React plugin 6.3.0, Vitest 4.1.12, React Testing Library 16.3.3 and jsdom 27.4.0. The verified local runtime uses Node 24.22.3 and npm 11.19.1. Vite's locked engine range includes that Node release, Testing Library's React peers include React 19, and the Vitest lock includes Vite 8 in its peers. Read [frontend/package-lock.json](../../frontend/package-lock.json) and the verified [baseline setup](../001-lesioncam-research-app/quickstart.md). Package candidates below were evaluated from upstream metadata and documentation. The redesign stack has yet to be installed or smoke-tested.

## Styling

**Decision** Keep plain CSS. Add one theme entry for semantic tokens and common controls, then adapt the existing analysis and research styles. This directly serves FR-001, FR-012 and FR-013 with one light theme, two page layouts and a small responsive matrix. The existing Vite pipeline already builds CSS. Styles remain understandable in the browser inspector, and the behavioral tests continue to use accessible names and roles.

**Alternative considered** Tailwind CSS with its Vite plugin can centralize tokens and provide responsive utilities and a local CSS build. Tailwind and its Vite plugin are MIT licensed. The upstream v4 Vite plugin metadata includes Vite 8 among its peers. The plugin works at build time, independent of React's major version. Upstream v4 targets modern browsers, including Chromium versions in the range of the local Edge baseline. Node and npm installation would still need a clean lock and Vite smoke check for the selected versions, including platform-specific build dependencies. Migration would require token translation, reviewing preflight effects on inputs, tables and SVGs, and rechecking responsive and visual behavior. Its utility compiler would add build dependencies, while generated CSS size would depend on the class usage. Plain CSS already meets the requirement with a smaller migration. [Tailwind Vite setup](https://tailwindcss.com/docs/installation/using-vite) · [Tailwind compatibility](https://tailwindcss.com/docs/compatibility) · [Plugin metadata](https://raw.githubusercontent.com/tailwindlabs/tailwindcss/main/packages/@tailwindcss-vite/package.json)

## Components and iconography

**Decision** Retain current page modules and native components. Share CSS for buttons, cards, form and focus states. Extract only presentational parts where ownership becomes clearer. Native labels, radio groups, range inputs, links and disclosure elements cover FR-001, FR-002, FR-006, FR-009 and FR-012 without additional runtime packages. This also keeps the JavaScript code and existing semantic test approach.

**Alternatives considered** Current page-specific JSX alone minimizes file movement but would repeat visual and status rules across pages. A larger internal component system would add prop and state adapters without another consumer. Selective shadcn/ui adoption is viable in an existing Vite project. The MIT project documents a JavaScript CLI option. Its standard Vite recipe introduces Tailwind and config changes, and selected components may add primitive dependencies with their own React peer and license requirements. Vendored components could run offline after installation, while the team would own copied code, styling and updates. The planned controls are native and small. These advantages do not justify adoption or a separate peer-resolution exercise. [shadcn/ui Vite setup](https://ui.shadcn.com/docs/installation/vite) · [JavaScript support](https://ui.shadcn.com/docs/javascript) · [Upstream repository and license](https://github.com/shadcn-ui/ui)

**Icons** Use descriptive text for action, status and navigation. Native indicators and a small number of local decorative marks are enough for the approved light theme. Lucide React supplies local inline SVGs and supports named imports that can be tree-shaken. Upstream ISC package metadata accepts React 19 and ships JavaScript modules suitable for the Vite build. It would add an npm installation and whichever icons are imported to the runtime bundle. A broad or dynamic import would be unnecessary. No approved workflow needs icon-only controls or an icon library. If a visual marker is used, hide it from assistive technology when the adjacent text provides its meaning. [Lucide React](https://lucide.dev/guide/react) · [Lucide package metadata](https://raw.githubusercontent.com/lucide-icons/lucide/main/packages/lucide-react/package.json)

## Research visualizations

**Decision** Keep the existing SVG curve paths and explicit plot data for FR-009–FR-011. Add labeled CSS bars or a small SVG comparison only where it improves reading a recorded metric. Preserve source points and precise values, documented axes and units, existing series, class/fold/stage order and reference comparisons. Use patterned strokes and numeric alternatives. Expandable tables show the recorded values locally. Charts and disclosures consume already-validated responses.

**Alternative considered** Recharts can provide responsive SVG and common interactions. Its MIT package metadata accepts React, React DOM and React Is 19. Installation would require a matching React Is peer, a lockfile and verified clean build on the current Node/npm environment. Its additional dependencies and layout behavior would add bundle and browser test work. A migration would need to prove exact axes, formatting, data ordering and all references, and test responsive measurement outside jsdom. The existing per-class SVGs already represent the required curves and the remaining comparisons are simple. There is no need to import a chart library or alter the public research payload. [Recharts installation](https://recharts.github.io/en-US/guide/installation/) · [Recharts package metadata](https://raw.githubusercontent.com/recharts/recharts/main/package.json)

## Automated accessibility verification

**Decision** The project leader approved the plan and exact `axe-core@4.13.0` as the sole new development-only package. Clean npm installation, isolated Edge smoke testing and production-bundle exclusion remain implementation verification. FR-012, FR-013 and SC-006 require automated plus manual checks. Vitest, Testing Library and jsdom provide controlled behavioral and semantic assertions. The browser audit covers computed layout and contrast on the built application. Keep the auditors and reports outside the production entry and bundle.

The upstream v4.13.0 package declares MPL-2.0, a Node minimum of 4 and a local browser script with no React or Vite peer requirement. Node 24.22.3 and npm 11.19.1 can load the published browser payload without changing React or Vite. Deque lists Edge support and identifies limited jsdom support, including the contrast rule. Its DevTools execution uses the installed package file, with no external network or hosted audit during the demo. Maintain a pinned version and review rule changes deliberately. Verify npm resolution and a real Edge smoke run in implementation before treating the audit as acceptance evidence. Bundled runtime JS and CSS should contain no axe dependency. [Pinned package metadata](https://raw.githubusercontent.com/dequelabs/axe-core/v4.13.0/package.json) · [Supported browsers and jsdom limits](https://github.com/dequelabs/axe-core#supported-browsers) · [Axe API](https://github.com/dequelabs/axe-core/blob/v4.13.0/doc/API.md)

Reuse the local Edge DevTools approach from the baseline. The later test harness may attach only to an isolated Edge session on loopback and inject the installed script into the compiled app under test. Limit audit output to rule IDs, state, viewport and safe descriptions. Run applicable WCAG 2/2.1/2.2 A/AA tags and check reported incomplete items manually. Scan initial, populated, collapsed/expanded and controlled error views as available. Controlled Vitest tests keep exact visibility and state assertions, but geometry, focus occlusion, zoom, target spacing, score cues and screen-reader announcements require manual confirmation in Edge. A manually loaded local script can reproduce a spot check, while an extension would require separate acquisition and version management. A browser download or new browser driver dependency is unnecessary. No automated result or targeted review constitutes a comprehensive WCAG conformance assessment. [WCAG 2.2](https://www.w3.org/TR/WCAG22/)

## Contrast check

**Decision** Adopt the provisional light palette with paired foregrounds and backgrounds. Listed ratios were calculated from the proposed solid hex colors using WCAG relative luminance, with rounded display. They do not include alpha, layout or browser-rendered states. Verify those during acceptance and use visible text, line patterns and state cues. [Text contrast](https://www.w3.org/TR/WCAG22/#contrast-minimum) · [Non-text contrast](https://www.w3.org/TR/WCAG22/#non-text-contrast)

| Pair | Calculated ratio | Use |
| --- | ---: | --- |
| Main `#0F172A` on canvas `#F8FAFC` / white | 17.06 / 17.85 | Main text |
| Muted `#64748B` on canvas / white | 4.55 / 4.76 | Supporting text on these two surfaces only |
| Supporting `#475569` on canvas / white | 7.24 / 7.58 | Longer supporting copy |
| White on primary `#0F766E` / hover `#115E59` / active `#134E4A` | 5.47 / 7.58 / 9.48 | Labeled actions |
| Focus `#1D4ED8` on canvas / white / quiet `#E2E8F0` | 6.41 / 6.70 / 5.44 | Visible outline with offset or light gap |
| Control border `#64748B` on quiet `#E2E8F0` | 3.86 | Essential boundary. Use darker text for labels on quiet surfaces |
| Error `#991B1B` on `#FEF2F2`, success `#115E59` on `#F0FDFA` | 7.60 / 7.27 | Interface messages with visible wording |
| Disabled text `#334155` on quiet `#E2E8F0` | 8.40 | Readable disabled controls |
| Accent `#0F766E` on canvas / white | 5.23 / 5.47 | Neutral score bars or labeled chart marks |
| Warm series `#B45309` on white | 5.02 | Reference mark only, with a distinct stroke pattern and label |

The quiet surface with muted text yields 3.86, so that pair does not serve as ordinary text. Use the planned supporting or main color there. Avoid thin low-contrast axis features carrying data by themselves. Modal controls and sticky navigation are unnecessary for these journeys. Verify the applicable 320 CSS px reflow, 24 × 24 CSS px target rule or documented exception, and visible unobscured focus on actual pages. [Reflow](https://www.w3.org/TR/WCAG22/#reflow) · [Target size](https://www.w3.org/TR/WCAG22/#target-size-minimum) · [Focus visibility](https://www.w3.org/TR/WCAG22/#focus-visible) · [Focus obscuration](https://www.w3.org/TR/WCAG22/#focus-not-obscured-minimum)

## Layout and state ownership

**Decision** Use widths below 48rem, 48rem to below 64rem, and 64rem and above. Retain one explanation view selected by native radios below the wide breakpoint. CSS controls which existing figures are visible. Only the existing target controls request a different attribution. Existing state owners continue to validate responses and manage lifecycles. Native details disclosure preserves keyboard operations and accessible expanded state while making detailed results reachable without a router or custom accordion.

**Alternatives considered** A JavaScript layout observer or three independently fetching panels would add resize/request coordination. A third-party router or global store adds lifecycle and navigation changes to two pages with verified navigation. Keep simple page links and reuse the existing interaction semantics. [HTML disclosure element](https://html.spec.whatwg.org/multipage/interactive-elements.html#the-details-element)

## Deferred implementation checks

All product decisions are resolved. The approved package pin and local audit harness await clean installation, the isolated Edge smoke check and production-bundle exclusion verification. Actual icon, chart and layout sizes, rendered contrast, keyboard and speech outcomes, resource observations, regression results and any recorded WCAG exceptions await implementation and acceptance. No measurements of redesign performance or usability were taken in planning.
