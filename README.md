# AgentPilot

An experimental browser agent that connects a local vision model to a dedicated Chromium session. Its local workbench displays the browser view and proposed action for human approval; a separate terminal mode can record an audit trail containing event metadata only.

**[Visit the project website](https://agentpilot-prem.premsinghsodha7.chatgpt.site)** for setup instructions, model links, and safety boundaries.

## What it demonstrates

- Screen → vision model → validated action → human approval → browser → next screen loop.
- Exact HTTPS hostname allowlist for browser navigations, including redirects and frame navigations; new tabs are closed.
- An isolated temporary browser profile, blocked downloads and service workers, a bounded step count, and an explicit action/key allowlist.
- Local Ollama inference; no API key required. The workbench lists installed models and keeps session activity in memory. Terminal audit entries exclude screenshots, prompts, typed text, and URLs.

## Run

Requires Python 3.10+, [Ollama](https://ollama.com/), an installed vision-capable model supporting images, and a graphical desktop. Model availability, tool behavior, and memory requirements vary.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
python -m playwright install chromium
ollama pull qwen3.5:4b
agentpilot-workbench
```

The command opens a private local URL with a session token. Choose an installed image-capable model, enter the starting HTTPS page, allowed hostnames, and task, then approve or stop each proposed action. Keep the local URL private. The model receives screenshots and task text at the **loopback** Ollama endpoint. The browser is a fresh profile, not the user's existing browser session. The workbench is bound to loopback and uses a session token, origin checks, and host checks; these controls do not protect against a compromised local machine or a user sharing their token.

For the terminal interface, run `agentpilot --url https://example.com --allow-host example.com --task "Read the page and summarize it"`. Approve a proposal by typing `y`; any other input stops the session. To use additional domains, repeat `--allow-host` with exact hostnames.

## Boundaries

This is an early research prototype, not a replacement for Skydive or a production automation system. It has no voice interface, screen overlay, accessibility-tree integration, persistent memory, cloud orchestration, or unattended mode. Model output can be wrong and repeated invalid actions stop the session. In local evaluation Qwen summarized a page and executed an approved scroll, but a later proposal was invalid. Visually inspect the page and each action before approving it; a click or typed text may submit a form or trigger a purchase. Never put credentials or sensitive information in the task or browser. Site scripts, third-party subresources, DNS, and browser behavior remain outside the navigation allowlist; the allowlist is not a network sandbox or a prompt-injection guarantee. Generated model summaries are unverified.

The model and Ollama runtime are separate third-party software. Model weights are not included. Review their licenses and usage terms. See the [Qwen3.5 model card](https://huggingface.co/Qwen/Qwen3.5-4B), [Ollama API](https://docs.ollama.com/api/chat), and [Playwright Python documentation](https://playwright.dev/python/).

## Check

`python -m unittest discover -s tests` runs the offline action and URL policy checks.
