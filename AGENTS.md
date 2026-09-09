# Repository Guidelines

## Project Structure & Module Organization

- `backend/`: FastAPI endpoints (`main.py`), SQLAlchemy models, authentication, Stripe integration, and AI generation logic. Tests live in `backend/tests/`.
- `frontend-react/`: Vite, React, and TypeScript application. Routes live in `src/App.tsx`; pages, reusable components, and shared hooks/helpers live in `src/pages/`, `src/components/`, and `src/lib/`.
- `ai/`: local inference, training data, and generation prompts. ScriptForge separately uses the Anthropic API.
- `companion/rpforge_deploy/`: FiveM deployment resource. `fivem-ai-bot/` is a standalone assistant.
- `promo/`: branding assets; `generated/`: generated resources; `docs/`: implementation reports. Consult `CLAUDE.md` for detailed architecture and `DEPLOY.md` for deployment setup.

## Build, Test, and Development Commands

Run commands from the indicated directory:

- Backend: `cd backend && pip3 install -r requirements.txt`, then `python3 main.py` to serve the API on port 8000. Prefer Python 3.12, matching deployment configuration.
- Frontend: `cd frontend-react && npm install`, then `npm run dev` to start Vite on port 5500.
- Frontend: `npm run build` performs TypeScript checks and builds production assets; `npm run preview` serves the build.
- Repository root: `python3 ai/serve.py --ollama --model rpforge` starts local inference when needed.
- Backend: `python3 -m unittest discover -s tests -p 'test_*.py'` runs automated tests; `python3 tests/test_credits.py` runs one suite.

## Coding Style & Naming Conventions

Use four-space indentation and `snake_case` for Python functions/modules. Follow existing two-space indentation, single quotes, and semicolons in TypeScript. React components use PascalCase filenames; hooks use `use...` names. Reuse `src/index.css` design classes and existing API/context helpers. No dedicated lint or formatter command is configured.

## Testing Guidelines

Use Python `unittest`, isolated databases, and mocked external services. Name tests `test_*.py`. Add regression coverage for payment, authentication, and credit-accounting changes. No coverage percentage is enforced. Verify UI changes at desktop and mobile widths. Run `manual_verify_*.py` deliberately: some call paid APIs.

## Commit & Pull Request Guidelines

History mixes imperative summaries with Conventional Commits; prefer scoped messages such as `fix(credits): prevent duplicate grants`. Keep commits focused. PRs should explain the problem, resulting behavior, validation, and database/configuration changes. Link related issues and include screenshots for visible UI changes.

## Security & Payment Invariants

Keep secrets in untracked `.env` files; document settings in `.env.example`. Never commit credentials or database contents. Preserve signed-webhook verification, paid-only idempotent fulfillment, and credit restoration for failed generations. Keep frontend/backend legal versions synchronized. Use isolated databases and Stripe test mode for payment verification.
