# macOS installation research and test status

## Candidate: pipx and a guided CLI

The candidate keeps the companion in a pipx-managed Python environment. With Homebrew already installed, the planned sequence is three commands: install `pipx` and `ollama` with Homebrew, install AgentPilot from a **published, pinned** GitHub source archive with pipx, then run the installed `agentpilot-setup` command. The standard pipx executable directory is `~/.local/bin`; users who set `PIPX_BIN_DIR` must use their configured location. If Ollama is already installed, only pipx is needed in the first step. A Mac without Homebrew needs its official installation separately. Python, pipx and their Homebrew dependencies may also be installed by Homebrew.

The pipx installation downloads AgentPilot source from GitHub and Python build/runtime dependencies from PyPI. The guide checks whether Ollama is reachable and whether Playwright Chromium is installed. It asks before starting an installed Ollama service or downloading Chromium from Playwright's configured browser download servers, shows the subprocess output, and does not download a model. The user chooses and explicitly downloads a model in the workspace. Browser automation needs Chromium; chat can work without it. Use Ollama local-only mode where cloud routing must be disabled. Screen recording, Accessibility, OCR and voice features have separate dependencies or permissions.

The optional `agentpilot-setup --desktop` flag enables supervised desktop mode, but does not install its optional dependencies or grant macOS permissions. These still require a separately reviewed installation and the operating system's permission prompts.

This route does not distribute or double-click the unsigned `.command` launcher and does not modify Gatekeeper, quarantine, or macOS security settings. AgentPilot is not Apple-notarized; macOS or security tools may still show warnings depending on the source, installed components and local policy. Users should inspect the pinned source and review each command. Do not promise warning-free installation. See [pipx installation](https://pipx.pypa.io/latest/how-to/install-pipx.html), [pipx archive examples](https://pipx.pypa.io/latest/reference/examples.html), [Playwright browser setup](https://playwright.dev/python/docs/browsers), and [Apple's guidance](https://support.apple.com/en-us/102445).

The website deliberately disables copying its example until a real published commit containing `agentpilot-setup` is pinned. The candidate has not been published. The user's current Mac has Homebrew and Ollama but not pipx; no additional package was installed. Unit tests exercise prompts, refusals and service cleanup. A read-only check on the existing companion environment reached the installed local Ollama and detected Chromium. This is not a clean-Mac installation, a pipx installation test, or evidence that no system warning will appear.

## Homebrew formula alternative

A dedicated Homebrew tap could expose a shorter `brew install` command, but it needs a separately maintained tap, source checksums, Python resource declarations and cross-platform testing. Homebrew's [Python formula guidance](https://github.com/Homebrew/brew/blob/main/docs/Language-Specific-Formulae.md) describes virtualenv/resource packaging. No tap or formula has been created, published or tested; the pipx path is the current candidate because the existing package already provides a Python CLI.

## Remaining clean-Mac validation

A genuine clean-Mac or clean macOS VM run must record macOS/architecture, prerequisites, Homebrew and pipx installation, the exact public pinned source, package and Chromium downloads, model setup, launch, restart, stop, terminal output and any macOS warnings. It must test both an existing Ollama service and a new one, as well as a user declining optional Chromium. The current environment cannot establish these results without a separate clean machine and permission for its downloads/installations. Do not claim notarization or that Gatekeeper warnings cannot occur.
