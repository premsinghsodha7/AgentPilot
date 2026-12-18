# AgentPilot

An experimental browser agent that connects a local vision model to a dedicated Chromium session. Its local workbench displays the browser view and proposed action for human approval; a separate terminal mode can record an audit trail containing event metadata only.

**[Open the AgentPilot workspace](https://agentpilot-prem.premsinghsodha7.chatgpt.site/workspace.html)** for setup instructions and a full-page connection to your local companion. The [project website](https://agentpilot-prem.premsinghsodha7.chatgpt.site) has model links and safety boundaries.

## What it demonstrates

- Screen → vision model → validated action → human approval → browser → next screen loop, with prior action details and outcomes provided to the local model.
- Exact HTTPS hostname allowlist for browser navigations, including redirects and frame navigations; new tabs are closed.
- An isolated temporary browser profile, blocked downloads and service workers, a bounded step count, and an explicit action/key allowlist.
- Local Ollama inference; no API key required. The workbench lists installed models, optionally supplies visible control hints, highlights targets, and lets you override a target, request revisions, review completion claims, and export a metadata-only session summary. It asks the model to reconsider a repeated action once while still allowing intentional repeats with approval. Terminal audit entries exclude screenshots, prompts, typed text, and URLs.
- If the browser connection is lost, the workbench pauses and offers to reopen the last allowed address in the temporary profile. It does not replay actions. A model request failure also pauses for retry without deliberately closing an otherwise open browser.
- The conversation workspace keeps local chat history, supports search, rename, deletion, branching, copy, Markdown rendering, and an explicit backup/merge workflow. Attach a small text file or explicitly choose and preview a file from a local project folder, use prompt starters or reply follow-ups, or build a task brief. Per-conversation instructions are sent with each chat request and included in branches and backups; the context indicator shows how much saved history currently fits. Chat and saved recipes are stored unencrypted on the computer; exports and backups contain their text. Drafts stay in the current tab. A smaller recent context is sent to the model. Browser task activity is shared across chats and remains supervised.
- Add an optional success checklist before a browser session. Criteria are sent to the model for this session and its follow-ups. Only the user can mark an item reviewed; marks do not prove an outcome or approve an action. After completion or the proposal limit, the browser stays open for inspection and a follow-up on the same page and allowed hosts. The latest five task descriptions and unverified completion reports are held in memory and sent with follow-ups in that browser session. Use the review shortcuts to draft verification on the page or analysis in chat; actions still require approval. An optional task report includes task text, reported results, the current URL, checklist marks and action metadata, but no screenshots. Close the browser session explicitly when finished.
- Optional macOS desktop mode proposes screen-based actions for individual approval. It requires a separate startup flag, explicit session consent, Screen Recording and Accessibility permissions, and optional dependencies. Its target-area check cannot detect every change elsewhere on the desktop.
- A user-initiated model download streams progress from the local Ollama service and can be stopped; Ollama may keep partial files.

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

The command opens a private local URL with a session token. Choose an installed image-capable model, enter the starting HTTPS page, allowed hostnames, task, and proposal limit, then approve, request a revision, or stop each proposal. The limit counts proposals, including revisions and completion claims. A marker highlights the model's proposed click, typing, or scroll position on the screenshot. For clicks and typing, you can choose a captured visible control to replace the coordinates; the preview shows the exact point that will be approved. Inspect every action before approving it. When the model claims it is finished, review the page and either accept the claim or request more work. Acceptance does not independently verify the summary. Keep the local URL private. The local model receives screenshots, task text, recent actions, and revision guidance at the **loopback** Ollama endpoint. By default it also receives up to 80 visible main-frame control labels, positions and checkbox states; you can turn this off before starting. Input values are not included in those hints, though they may appear in screenshots or action history. Hints are untrusted page data and may be incomplete or wrong. Recent action history is held in memory and can include text proposed by the model. The browser is a fresh profile, not the user's existing browser session. The workbench is bound to loopback and uses a session token, origin checks, and host checks; these controls do not protect against a compromised local machine or a user sharing their token.

If the browser is closed, choose **Reopen last page** to continue; the page is reloaded and unsaved page state may be lost. A pending proposal is invalidated. If the browser closed during an approved action, its outcome is unknown: inspect the site before deciding whether to retry. Recovery does not guarantee that a crashed browser or site state can be restored. When the model is unavailable or repeatedly returns invalid proposals, **Retry local model** keeps the browser open and requests a fresh proposal.

After downloading a model with Ollama, use **Refresh installed models** to update the workbench's suggestions. Requests are sent to the Ollama endpoint on this computer, and AgentPilot filters out advertised remote models and requires a downloaded model entry. Ollama can also route cloud models through its local API, so for stronger local-only assurance, configure [Ollama's local-only mode](https://github.com/ollama/ollama/blob/main/docs/faq.mdx#how-do-i-disable-ollama-cloud-features) and verify your own runtime configuration. AgentPilot does not change that configuration. Chat messages, conversation instructions, and model choices are saved in the local, unencrypted history database; unsent drafts remain in the current browser tab. The current browser task and model are also kept in memory for display when the page reloads; the activity export excludes the task text. If a request is in progress when chat is cleared, its eventual reply is discarded; the model may keep computing until that request ends. Chat has no access to screenshots, page data, or browser actions. Copy a message into the task form when you want to start a separately supervised session. Browser tasks require an image-capable model; text chat can use a text model.

For the terminal interface, run `agentpilot --url https://example.com --allow-host example.com --task "Read the page and summarize it"`. Approve a proposal by typing `y`; any other input stops the session. To use additional domains, repeat `--allow-host` with exact hostnames.

The prompt, local history, reusable task recipe and review ideas draw on patterns in [Libre WebUI](https://github.com/libre-webui/libre-webui), [Open WebUI](https://github.com/open-webui/open-webui), and [Browser Use](https://github.com/browser-use/browser-use-pi). AgentPilot implements its own interface and retains its supervised action model. Markdown is rendered with locally bundled [Marked](https://github.com/markedjs/marked) and sanitized with [DOMPurify](https://github.com/cure53/DOMPurify); their licenses are included in `agentpilot/web/vendor/`.

## Local project questions and public checkout

In the conversation composer, **Project files · read-only** lets you explicitly choose a local folder, preview a small source file and attach it to a message for the selected Ollama model. The file contents become part of the unencrypted chat history when sent. The folder picker does not edit files and filters hidden paths, but review for secrets yourself.

The optional public GitHub checkout flow uses installed Git and requires a separate confirmation of the normalized repository URL and a new destination. It disables Git credential helpers, global/system configuration, hooks, redirects and submodule recursion, and does not run the repository's code. It does not support private repositories or authenticated checkout. It may leave a partial folder on failure and may continue if the companion disconnects after it starts. The resulting folder must be selected separately for read-only questions. The checkout implementation was tested against octocat/Hello-World in a temporary folder; the browser confirmation flow was tested separately with a mocked Git process. See [coding workspace research](docs/coding-workspace-research.md) for private access and MCP constraints.

The project panel also offers an experimental connection to an already-running loopback MCP server. Connecting and each exact tool call require separate consent. The server is not sandboxed and can have full user permissions; descriptions and results are untrusted. An approved call may still run after disconnect. No server is installed or started, and results are only sent to a model when explicitly attached. Only Streamable HTTP is supported; see the research notes for limitations.

The model comparison runs three fixed synthetic prompts per selected installed model, including an action-sequencing question, reports exact-match scores after trimming surrounding whitespace, response times and Ollama's reported model allocation. Allocation is not peak RAM, and this small comparison does not measure general task success. Loading models can consume memory or evict other models.

## Optional local speech transcription

Speech is opt-in. Configure `AGENTPILOT_SPEECH_PYTHON` with the absolute path to an isolated Python environment containing the optional speech dependencies and `AGENTPILOT_SPEECH_MODEL` with the absolute path to an already downloaded compatible faster-whisper model directory. Start the companion with those variables set. The worker forces Hugging Face offline mode and opens the local model path; it does not download a model. The optional `speech` extra pins PyAV below version 19 because faster-whisper 1.2.1 is incompatible with PyAV 19.

In **Voice input**, explicitly record or choose a small audio file, confirm consent, and choose Transcribe. The recording is sent to the local companion only when requested; the transcript is shown for review before adding it to a message. Clear/cancel stops the worker when possible and discards its result; an in-flight process can take a moment to terminate. Recordings are limited to 60 seconds or 8 MB. Microphone recording requires browser permission. The public website's frame must allow microphone access, and browser-specific behavior needs verification. On macOS, an explicit reply action can read text aloud using the installed macOS system voice; the Stop spoken reply control interrupts it. Starting microphone recording also requests playback to stop. This fallback uses Apple system software, not an open-source voice model, and inherits your system voice settings. No system volume or mute settings are changed. An open-source synthesis model and automatic barge-in remain unimplemented.

## Local history and backups

Chat history and saved task recipes are stored in `~/.agentpilot/conversations.sqlite3` on macOS and Linux, or `%LOCALAPPDATA%\AgentPilot\conversations.sqlite3` on Windows. `AGENTPILOT_HOME` overrides the directory. The database is **not encrypted**; on Unix the file is restricted to the current user where the filesystem supports permissions. Protect your account and backups accordingly. Chat messages from older versions that only existed in memory cannot be recovered after their old companion stops; export them before upgrading.

The sidebar can delete one conversation, clear all conversations, or export a JSON backup of all chats and saved recipes. Restoring a backup merges copies without replacing current data; imports are limited to 10 MB. Clearing chats does not delete saved recipes. Deletion does not erase device backups or filesystem snapshots. A single companion at a time may use the same history directory to prevent conflicting writes; open its existing workspace or stop it before launching another.

The browser-task composer offers built-in and locally saved recipes, exact extra allowed hostnames, and proposal limits. The action timeline keeps up to 500 metadata-only events for the current browser session; its export contains action types, outcomes, steps, and timestamps, not page text or a recording. Recipe instructions are stored locally and do not include attached files or starting URLs unless you put them in the message itself.

## Boundaries

This is an early research prototype, not a replacement for Skydive or a production automation system. It has no screen overlay, desktop accessibility-tree integration, persistent agent memory beyond saved chat history, cloud orchestration, or unattended mode. The optional macOS desktop mode is experimental and limited to its supported action and key allowlists; it is not guaranteed to complete arbitrary tasks. Model output can be wrong and repeated invalid actions pause the session for review. In local samples, Qwen completed an approved scroll and a supervised multi-page checkbox and input task; the latter required human target corrections. These examples do not establish general reliability. Visually inspect the page and each action before approving it; a click or typed text may submit a form or trigger a purchase. Never put credentials or sensitive information in the task or browser. Site scripts, third-party subresources, DNS, and browser behavior remain outside the navigation allowlist; the allowlist is not a network sandbox or a prompt-injection guarantee. Generated model summaries are unverified.

The model and Ollama runtime are separate third-party software. Model weights are not included. Review their licenses and usage terms. See the [Qwen3.5 model card](https://huggingface.co/Qwen/Qwen3.5-4B), [Ollama API](https://docs.ollama.com/api/chat), and [Playwright Python documentation](https://playwright.dev/python/).

## Check

`python -m unittest discover -s tests` runs the offline action and URL policy checks.

### Models and system capacity

The conversation-first workbench lists downloaded Ollama models with their on-disk sizes and reports total physical memory and free space on the home volume where available. Ollama may store models on a different volume. Model file size is not a minimum RAM or GPU-memory requirement: quantization, context, concurrency and offloading affect runtime memory. The workbench links to Ollama's current model library and offers an explicit live search of public Hugging Face repositories. Search terms are sent to Hugging Face; repository storage is not the size of a particular download or a RAM requirement. Review each model's license and compatibility; the workbench can request a user-selected Ollama model download through the local Ollama service.

A starting page's hostname is filled in automatically, and additional exact hosts can be added before starting. Browser navigation remains restricted to that reviewed list; optional desktop control is separately enabled and supervised.


### Use the public website with the local companion

The workspace provides a downloadable macOS or Windows launcher and Linux script. First-time setup downloads the companion and Chromium; later starts reuse the installation. Install Python 3.10+ and Ollama first, start Ollama, then open the launcher and follow its prompts. It installs a pinned public AgentPilot revision, Python dependencies and Playwright Chromium into a user-owned virtual environment; it does not require Git or a repository checkout. The scripts are unsigned and fetch dependencies from package registries: review them and your OS warnings before running. The workspace also provides manual commands. This is not a signed native installer, and a website cannot execute it automatically.

Once the companion is running, the website attempts to find it at the selected loopback port. Pair with the private code inside the companion frame. Installed Ollama models are detected automatically; if none are available, the workbench offers an explicit Qwen 3.5 4B download with progress and cancellation. A model download consumes bandwidth and disk space; check its license and hardware needs first.

Start the local companion with `agentpilot-workbench --website`. This opts in to embedding only by the official AgentPilot website and uses port 8765 by default, or an available port if 8765 is occupied. The website link includes the chosen port; `--port` selects one explicitly. Open the [full-page workspace](https://agentpilot-prem.premsinghsodha7.chatgpt.site/workspace.html), select **Connect workspace**, and enter the private code printed after `#` in the terminal URL **inside the companion frame**. Your browser may ask for loopback-network permission. The website and local frame are different origins: the page does not receive the code or direct access to the companion API. Treat the official site as trusted while it is connected. **Revoke access** rotates the code and stops active sessions; the new code is printed in the companion terminal. Stopping the companion also invalidates its code. Local HTTP token and origin checks remain in force.

Use the download form to request an Ollama model by name. Downloads consume disk space and bandwidth and may retain partial files after cancellation. Check each model's license and hardware requirements first. Local inference depends on your Ollama configuration; use its local-only mode if you require it.

### Phone access (experimental)

Phone access is opt-in and requires a private [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve) HTTPS connection, a normal signed-in phone on the same tailnet, and tailnet access rules that permit that device. Tailscale must supply its user identity header; tagged devices without that header are not supported. Do **not** use Tailscale Funnel or expose the loopback service directly. This mode has local origin and token checks, but it is experimental and has not been verified on every Tailscale configuration.

On the computer, first install the optional desktop dependencies and grant macOS Screen Recording and Accessibility to the Python app. Stop the existing companion so its history lock is released. Replace the example device name below with your exact Tailscale HTTPS device origin:

```bash
~/.agentpilot/companion-venv/bin/python -m pip install 'PyAutoGUI>=0.9.54,<1' 'Pillow>=10,<13'
~/.agentpilot/companion-venv/bin/agentpilot-workbench --website --desktop --port 8765 --mobile-origin https://YOUR-DEVICE.YOUR-TAILNET.ts.net
```

For the standalone macOS app, run `TAILSCALE_BE_CLI=1 /Applications/Tailscale.app/Contents/MacOS/Tailscale serve 8765` in a separate terminal in the foreground. Other installations may provide `tailscale serve 8765` on your PATH. In the computer's local workbench, open **Desktop control → Use from your phone**, show the separate phone code, and enter it at the Tailscale HTTPS address on the phone. Do not put the code in the URL. The phone code grants access to the companion, saved chats, screenshots and its enabled tools; share it only with a trusted phone. Revoking the phone code invalidates it and requests the desktop session to stop, but an action already in flight may finish. Stop Serve and the companion when finished. Desktop control remains experimental, macOS-only, and requires consent and approval of every proposal; it is not unrestricted remote desktop.

### Snapshot questions and visual evidence

With desktop mode enabled, open **Desktop control → Screen questions and before/after evidence**. Confirm consent and capture a snapshot; capture waits four seconds so you can bring the intended window forward. Preview each image before asking an installed Ollama vision model a question or comparing a before/after pair. Snapshots and answers are held in companion memory and cleared from the session when you clear, revoke, or stop it. An in-flight model request may retain its input until it finishes; clearing discards its result but does not cancel Ollama inference. This feature does not perform actions. Full-screen images can include sensitive content, and model answers may be incorrect. Enable Ollama local-only mode when required.

For two snapshots of identical dimensions, **Highlight pixel changes** compares scaled-down pixels in the browser and draws an approximate red overlay on the after image. The reported percentage counts pixels with a color-channel difference greater than 24; animations, antialiasing, scaling and lighting can affect it. It is a visual aid, not OCR, an on-screen desktop overlay, or proof that an action succeeded. Clearing snapshots removes the displayed images and canvas buffer from the tab as well as requesting that the companion clear its copies.

For approved desktop actions, AgentPilot keeps the latest immediately-before and after images in memory for manual inspection. You may explicitly load that evidence into the snapshot question tool; it is not sent to the model by this operation alone. Images show appearances rather than proof of a successful transaction or outcome. If after-image capture fails, the session stops and reports that the action was executed but its outcome needs manual verification. Clear evidence when finished. Screen questions and evidence access are limited to the local computer.

### Optional macOS desktop control

Install the optional dependencies with `pip install -e '.[desktop]'` and start with `agentpilot-workbench --website --desktop` (omit `--website` for the local-only workbench). Enable Screen Recording and Accessibility for the Python app that launches the companion in macOS System Settings, then restart it if needed. The workbench checks permission without granting it automatically. A desktop session requires an explicit consent checkbox and approval of each action. A desktop screenshot can include any visible application and is sent to the configured local Ollama service; close or conceal sensitive material before use.

Desktop mode supports a bounded set of clicks, printable ASCII typing, focused keypresses, scrolling and selected shortcuts. Keyboard actions click the selected point first. A changed target area cancels the action; the check does not detect changes outside that region, and focus or application state can still change. Keep the target unobscured, inspect the proposed action, and stop the session if uncertain. PyAutoGUI's top-left fail-safe is enabled. Other operating systems and arbitrary desktop actions are not supported.
