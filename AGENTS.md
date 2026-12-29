# Repository Guidelines

## Project Structure & Module Organization

This repository is a small, plain browser application. Keep the page markup in `index.html`, interactive behavior in `script.js`, and presentation rules in `style.css`. Place additional static files, such as images or icons, in an `assets/` directory and use relative paths. There is currently no separate source, test, or build directory; add one only when the project grows enough to benefit from it.

## Build, Test, and Development Commands

No package manager, build tool, or test runner is configured. For a quick local preview, open `index.html` in a browser. For development that needs a local web server, run `python -m http.server 8000` from the repository root and visit `http://localhost:8000`. Stop the server with Ctrl+C. Check browser developer tools for script errors and failed asset requests.

## Coding Style & Naming Conventions

Use semantic HTML elements and keep document structure readable. Indent HTML, CSS, and JavaScript with two spaces. Use lowercase, hyphen-separated names for CSS classes and asset files (for example, `.main-content` and `assets/site-logo.svg`). Use `const` by default and `let` when reassignment is needed; use descriptive camelCase names for JavaScript variables and functions. Keep styles in `style.css` and behavior in `script.js` rather than adding inline CSS or event handlers. No formatter or linter is currently configured.

## Testing Guidelines

There is no automated test suite yet. After changes, load the page in a browser and check the affected interactions and layout. Test at a narrow and a wide viewport, and inspect the console for errors. If automated tests are added, document their command here and keep test files in a clearly named `tests/` directory.

## Commit & Pull Request Guidelines

Git history is not available in this checkout, so no repository-specific commit convention can be confirmed. Write short, imperative commit subjects (for example, `Add responsive navigation`). Pull requests should explain the user-visible change, list notable implementation details, and include screenshots for visual changes. Link related issues when available.

## Security & Configuration Tips

Do not commit passwords, API keys, or other private configuration. Keep browser-facing code free of secrets; any future credentials should be handled by an appropriate server-side component.
