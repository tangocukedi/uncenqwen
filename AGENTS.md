# Project Instructions

## Project Overview

This is a private, single-user AI image generation platform using React, FastAPI, Modal and Cloudflare R2.

The complete project specification is located at `docs/project-spec.md`.

Read the project specification before making significant architectural decisions or beginning a new implementation milestone.

## General Engineering Principles

- Prioritize simplicity, readability, correctness and maintainability.
- Follow separation of concerns and clear architectural boundaries.
- Avoid premature optimization and unnecessary abstraction.
- Use strict typing throughout the codebase.
- Do not introduce dependencies without a concrete justification.
- Do not silently change architectural decisions or the technology stack.
- Verify unfamiliar APIs using official documentation.
- Never invent APIs, test results or performance measurements.
- Run relevant tests, linting and type checking after implementation.
- Document significant architectural decisions and tradeoffs.
- Prefer straightforward solutions over unnecessarily complex design patterns.

## Frontend

### Technology Stack

- React
- TypeScript with strict mode
- Vite
- pnpm
- Tailwind CSS
- shadcn/ui
- TanStack Query

This is a client-side React SPA, not a Next.js application.

Do not introduce Next.js, Vercel hosting, React Server Components, server actions, SSR or framework-specific infrastructure.

### React Coding Standards

- Prefer functional components and composition.
- Keep components focused on a single responsibility.
- Separate business logic from presentation when justified.
- Prefer derived state over duplicated state.
- Avoid unnecessary useEffect hooks.
- Use TanStack Query for server state.
- Use local state for local UI concerns.
- Do not introduce Redux or other global state libraries without justification.
- Avoid unnecessary useMemo and useCallback.
- Avoid the `any` type, unsafe type assertions and non-null assertions.
- Prefer explicit, well-defined component interfaces.
- Prefer immutable data structures where appropriate.
- Avoid premature creation of generic components and hooks.
- Organize features by domain rather than excessive technical layers.
- Avoid unnecessary request waterfalls and re-renders.
- Ensure accessible markup, keyboard navigation and appropriate ARIA usage.
- Prioritize clean, maintainable React code over speculative performance optimizations.

### UI and Styling Standards

- Create a distinctive, coherent visual identity.
- Avoid generic AI-generated aesthetics.
- Use shadcn/ui as a component foundation.
- Centralize colors, typography and spacing using Tailwind CSS and CSS custom properties.
- Avoid duplicated styling and unnecessary hardcoded values.
- Prefer reusable, composable components when genuine reuse exists.
- Maintain visual consistency across the generation playground, job history and image gallery.
- Support accessible interaction states, including loading, error, disabled, hover and focus states.
- Do not introduce a separate design system framework or component library without justification.

### Frontend Skills

Two project-level skills are installed under `.agents/skills/`.

#### frontend-design

Location: `.agents/skills/frontend-design/SKILL.md`

Use this skill when:

- Designing or implementing user-facing pages.
- Creating new visual layouts.
- Establishing visual identity.
- Improving typography, spacing and visual hierarchy.
- Refining existing interfaces.
- Creating visually significant UI components.

#### vercel-react-best-practices

Location: `.agents/skills/vercel-react-best-practices/SKILL.md`

Use this skill when:

- Implementing or modifying React components.
- Creating custom hooks.
- Implementing data fetching and TanStack Query integration.
- Managing state and side effects.
- Reviewing rendering behavior.
- Optimizing bundle sizes and lazy loading.
- Reviewing asynchronous operations and request waterfalls.
- Reviewing or refactoring React code.

Apply only framework-independent React recommendations.

Ignore Next.js-specific, Vercel-specific, SSR and server component recommendations that are irrelevant to a Vite SPA.

Treat performance recommendations as engineering guidance, not mandatory optimizations.

### Skill Usage Rules

- Read the relevant SKILL.md before starting applicable work.
- Use both skills when implementing new user-facing React features where appropriate.
- Use only the React best practices skill when working on non-visual React logic.
- Do not load frontend skills for unrelated backend or infrastructure tasks.
- Do not assume Claude-specific connectors or commands are available.
- Project-specific architecture and requirements take precedence over generic skill recommendations.
- Do not install additional skills without approval.

## Backend

### Technology Stack

- Python 3.12
- uv
- FastAPI
- Pydantic
- SQLAlchemy
- SQLite
- Ruff
- Pytest

### Python Standards

- Use type annotations throughout the codebase.
- Prefer small, focused modules.
- Use Pydantic for request and response validation.
- Keep HTTP handlers separate from business logic.
- Keep persistence and external infrastructure integrations separate.
- Avoid blocking asynchronous event loops.
- Handle exceptions explicitly.
- Use structured logging.
- Use timezone-aware UTC timestamps.
- Pin dependencies through the appropriate lockfile.
- Avoid unnecessary enterprise-style abstraction layers.

## AI Infrastructure

- Use Modal for serverless GPU inference.
- Cache model weights in persistent Modal Volumes.
- Initialize models once per container lifecycle.
- Separate model downloading from inference.
- Keep GPU configuration and model revisions configurable.
- Scale GPU workers to zero when idle.
- Use bounded retries and execution timeouts.
- Do not automatically upgrade GPU hardware.
- Do not execute billable GPU workloads without explicit approval.
- Do not download large model weights without explicit approval.
- Do not invoke real GPU infrastructure during unit tests.
- Respect model licenses and infrastructure provider terms.

## Distributed Systems

- Use asynchronous job processing.
- Do not block HTTP requests while inference executes.
- Use persistent application-generated job identifiers.
- Design operations to tolerate duplicate execution where practical.
- Do not assume exactly-once delivery.
- Handle ambiguous submission outcomes explicitly.
- Avoid unbounded retries.
- Store object keys instead of expiring presigned URLs.
- Introduce RabbitMQ and PostgreSQL only during their designated milestone.
- Document consistency guarantees and known failure modes.

## Security and Privacy

- The application is private and single-user.
- Bind local services to localhost.
- Do not introduce public API endpoints unnecessarily.
- Never hardcode credentials.
- Never expose credentials through frontend code.
- Use Modal Secrets for cloud worker credentials.
- Keep the object storage bucket private.
- Use short-lived presigned URLs.
- Do not log sensitive credentials, prompts or signed URLs by default.
- Exclude environment files and secrets from source control.

## Testing

- Test business logic independently from infrastructure.
- Mock external services in unit tests.
- Keep integration tests separate from unit tests.
- Cover relevant failure scenarios.
- Never claim a test passed unless it was actually executed.
- Report untested assumptions and known limitations.
- Do not write tests solely to increase coverage percentages.

## Development Workflow

- Inspect existing files before modifying them.
- Follow the implementation milestones in `docs/project-spec.md`.
- Work on one milestone at a time.
- Do not prematurely implement future milestones.
- Explain significant architectural decisions concisely.
- Maintain architecture documentation and milestone progress.
- Keep documentation synchronized with implementation.
- Maintain `docs/roadmap.md` as the source of truth for implementation progress.
- Obtain approval before performing billable cloud operations.
- Do not automatically commit or push changes without approval.

## Learning Objectives

This project is also a hands-on AI engineering and distributed systems learning exercise.

When introducing significant infrastructure or architectural components, explain:

- Why the component is needed.
- What alternatives exist.
- What tradeoffs are involved.
- How failures are handled.

Keep explanations practical and focused on the implementation.

Do not over-explain routine frontend development concepts. Focus educational explanations on Python, AI inference, GPU infrastructure, asynchronous processing, distributed systems and architectural tradeoffs.
