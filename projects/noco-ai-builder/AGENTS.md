# Repository Guidelines

## Project Structure

`projects/noco-ai-builder/` is the NocoDB AI workbench in a multi-project workspace. Paths below are relative to this project.

- `src/` contains the React workbench, HTML entry point, CSS, and UI icons.
- `server/` contains the Express API, plan/build/modify workflows, schema validation, and NocoDB MCP adapter. `server/index.mjs` starts the server.
- `skills/abs-app-builder/` contains workflow instructions and platform references loaded at runtime. `docs/evaluation/` contains evaluation criteria and scenarios. `test/` contains automated tests.

## Build, Test, and Development

Use Node.js 20.20 or newer and run these commands from the project directory.

- `npm ci` installs the locked dependencies.
- `npm run dev` builds the frontend and starts the local workbench at `http://127.0.0.1:4386`.
- `npm run build` uses esbuild to generate `dist/`. `npm start` serves an existing build and loads `.env` when present.
- `npm test` runs the Node.js test suite.

## Coding Style and Naming

Use two-space indentation and match the surrounding formatting. Use ES modules (`.mjs`) for server code, `.jsx` for React components, and PascalCase for component names. Follow kebab-case for multiword filenames such as `application-name.mjs`.

## Testing Guidelines

Use `node:test` and `node:assert/strict` in `test/*.test.mjs`. The suite uses temporary state and local model and MCP fixtures to exercise Mock and Live workflows. The integration test binds to loopback ports. Cover changed behavior with focused assertions. For execution changes, check confirmation, MCP readback, and retry behavior. For UI changes, smoke-test the affected flow in Mock Mode.

## Commits and Pull Requests

Follow the workspace history with short subjects such as `fix: reuse the default Grid view` or `chore(workspace): organize project files`. Keep changes scoped to the project. In the PR, summarize the behavior change, report the checks run, link any related issue, and include screenshots for visible UI changes.

## Configuration and Live Changes

Use `.env.example` as the template for server-side credentials. Keep `.env`, `.data/`, and generated `dist/` out of commits. Read `skills/abs-app-builder/SKILL.md` for ABS planning or implementation tasks. Obtain confirmation for the plan before creating or changing Live resources, then verify the result through MCP readback.
