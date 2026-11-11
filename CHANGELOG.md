# Changelog

All notable changes to ClauseWise are recorded here. Format based on [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]
### Added — Phase 1 foundation
- `frontend/` app: Vite 8, React 19, TypeScript, Tailwind CSS v4, React Router 7, Lucide, Recharts, Framer Motion, React Hot Toast.
- Design tokens with light/dark themes and a persisted theme switcher (light / dark / system).
- UI components: Button, Card, Badge, RiskBadge, Input, Textarea, Select, Modal, Tabs, Skeleton, EmptyState, Avatar, PageHeader.
- App layout: collapsible sidebar, mobile navigation drawer, top bar with search (⌘K), notifications and account menus.
- Routes for all 12 pages (placeholders), `/ui-kit` design-system showcase, 404 page.
- Theme choice (Light / Dark / System) in the account menu — previously only the light/dark toggle was reachable.
- Browser tab title follows the current page (e.g. "Risk Analysis · ClauseWise").

### Added — All Contracts page
- `/contracts`: status tabs with live counts, debounced search, type / risk / favourites filters, sort dropdown + sortable column headers, pagination — all stored in the URL.
- Table (desktop) and card list (phones); star to favourite (optimistic update); row "⋯" menu (view, ask AI, favourite, archive / restore, delete).
- Bulk select with archive / delete; archive toast with Undo; delete confirmation dialog listing affected contracts.
- Export CSV of all matching contracts (formula-injection safe, UTF-8 BOM for Excel).
- Empty states for no contracts, no matches, and empty tabs; loading skeleton; dims old rows while refetching.
- Reusable UI: `DropdownMenu` (portal, keyboard navigation, flips upward), `Pagination`, `Checkbox`; hooks `useDebounce`, `useContractQuery`.
- Shared in-memory mock database (`mocks/db.ts`) used by Dashboard and Contracts services.

### Fixed
- Restoring an archived contract now recomputes its status from dates (it was always set to Active).
- `PageHeader` actions no longer stack vertically when the title wraps.

### Added — Dashboard page
- `/dashboard`: greeting, an attention banner (overdue / due this week / critical risk), and 4 KPI cards that link to filtered pages.
- Charts: upcoming expiries per month (Recharts, with hover tooltip listing the contracts), risk overview as a segmented bar with legend counts, and contracts by type as ranked bars.
- Upcoming deadlines list with "Mark done" (animated removal + toast), a "Needs attention" table of the highest risk scores (stacked list on phones), and a recent-activity timeline.
- Loading skeleton and error state with retry.
- Mock data layer: `mocks/contracts|reminders|activity.ts` (dates relative to today), `services/dashboard.ts`, `hooks/useDashboard.ts`, `lib/format.ts` (INR lakh/crore, relative dates).
- Colour-blind-safe chart risk tokens (`--risk-*`) for light and dark themes.
- `/contracts/:id` placeholder route so dashboard links work before Contract Details exists.

### Fixed
- Mobile navigation drawer now closes with Escape, locks background scrolling while open, and closes automatically when the window widens to desktop size.

## [0.0.0-planning] — 2026-11-11
### Added
- Phase 0 planning documentation: requirements, architecture, database design, API plan, RAG workflow, roadmap, testing strategy, deployment strategy.
- README, TASKS, CHANGELOG, `.gitignore`.
- Git repository initialized.
