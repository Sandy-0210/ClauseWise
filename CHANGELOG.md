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

### Fixed
- Mobile navigation drawer now closes with Escape, locks background scrolling while open, and closes automatically when the window widens to desktop size.

## [0.0.0-planning] — 2026-11-11
### Added
- Phase 0 planning documentation: requirements, architecture, database design, API plan, RAG workflow, roadmap, testing strategy, deployment strategy.
- README, TASKS, CHANGELOG, `.gitignore`.
- Git repository initialized.
