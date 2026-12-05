# Contributing to FULATO

Thanks for helping. Bug reports, ideas, documentation and code are all welcome.

## Before you start

- **Bugs and ideas:** open an [issue](https://github.com/mahbub9179/fulato-ai-assistant/issues). Search first, in case it already exists.
- **Security problems:** do not open an issue. Follow [SECURITY.md](SECURITY.md).
- **Bigger changes:** open an issue first so we can agree on the approach before you write a lot of code.

## Set up a development copy

1. Follow the Windows install steps in the [README](README.md#-install-on-windows-step-by-step).
2. The engine is Python (`assistant/`). The UI is React + TypeScript (`app/src/`).
3. Run the UI in development mode:
   ```powershell
   cd app
   npm ci
   npm run dev
   ```

## Rules for code

- **Never commit secrets:** no API keys, passwords, tokens or personal data. `data/`, `logs/` and `.env` are ignored on purpose.
- **Keep accounts separate.** Every account's chats, memory, keys and files must stay its own. New events, files and tools must say which account they belong to.
- **Customers never control the PC.** A new tool that acts on the computer must not be added to the customer tool list.
- **Ask before acting.** Anything risky, destructive or external needs the owner's approval.
- **English only** in the user interface and code comments. The assistant itself supports every language.
- Keep changes focused: one fix or feature per pull request.

## Tests

Run all tests before you open a pull request:
```powershell
.venv\Scripts\python -m unittest discover -s tests -p "test_*.py"
.venv\Scripts\python tests\repo_check.py
```
Add a test for every bug you fix and every rule you add. Do not weaken or skip a test to make the build green.

## Pull requests

1. Fork the repository and create a branch from `main`.
2. Make your change, with tests.
3. Open a pull request that explains what changed and why, and how you tested it.
4. CI (tests, CodeQL, build) must pass before it is merged.

## License

By contributing, you agree that your contribution is licensed under the project's [MIT License](LICENSE).

## Code of conduct

Please follow our [Code of Conduct](CODE_OF_CONDUCT.md).
