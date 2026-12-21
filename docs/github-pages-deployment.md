# GitHub Pages deployment

AgentPilot is published as a separate `/agentpilot/` directory within the existing portfolio at https://premsinghsodha7.github.io/agentpilot/. GitHub Pages hosts only the website; users start the companion and local model on their own computer.

The `f739d5e5399ad04480d3e503b45323ba0a9623d5` companion is public on the release branch. Its website mode opens the GitHub Pages workspace and permits framing from that origin; origin trust applies to the whole GitHub Pages origin, not just this path. The companion requires a private pairing code and restricts API requests to the local companion origin. Never put that code in the public website or a public URL.

The public pin was installed with pipx in a fresh temporary environment on an already configured Apple Silicon Mac. It detected the existing Ollama service, allowed declining the optional Chromium download, started locally, and returned a synthetic reply from the installed Qwen 3.5 4B model. This does not establish clean-Mac, Windows or Linux installation behavior.

Embedded discovery from the live HTTPS page failed in the in-app browser and Chrome in previous tests; the cause is not established. The live page provides a direct local-companion link after bounded discovery. This fallback was tested over HTTPS through pairing and a local model reply. It opens a separate local page, not an embedded connection.

Chrome's [local network access guidance](https://developer.chrome.com/docs/modern-web-guidance/guides/security/local-network-access) describes loopback permission and recommends initiating permission-triggering requests from a user gesture. The website now waits for the user to select Find companion instead of probing on page load. This is a consent and compatibility improvement, not proof that embedded pairing is fixed.

The consent-first update and a versioned script URL were deployed. In a Chrome test using the pinned companion on an isolated loopback port, Find companion timed out without displaying a device-access prompt; a diagnostic companion received no root request during the observed embedded attempt. The direct local link opened the companion, accepted a synthetic pairing code, and a local Qwen 3.5 4B chat returned a reply. This verifies the direct fallback in that test, not the embedded workflow or the cause of the failure. A query parameter was needed during testing to avoid an older cached HTML response.

A local-only candidate shows the frame while connecting and ignores late ready messages after timeout or cancellation. In a browser test, a same-origin temporary preview paired with a synthetic code and returned a Qwen reply inside the frame. The test harness intentionally changed the companion's ready-message target to its local preview origin. It did not reproduce the live HTTPS-to-loopback origin or permission boundary and therefore does not establish that the public embedded connection is fixed. At that point the candidate had not been deployed.

The visible-frame candidate was subsequently deployed. In a Chrome test against the live HTTPS page, the frame explicitly reported that the browser blocked a public page from connecting to devices or servers on the local network. No permission prompt appeared. The page timed out and exposed the direct local fallback, which paired with a synthetic code and received a Qwen 3.5 4B reply. The embedded route therefore remains unresolved in that configuration; the direct route was verified.

After the user reported allowing Apps on device, a further Chrome test still showed the public-to-local connection block and no prompt; the direct local companion again paired and returned a Qwen reply. Chrome's internal permission page was unavailable to automation, so the effective setting could not be independently verified. Do not assume which site or browser policy caused the block, and do not weaken browser protections to make the embedded test pass.

Per-model peak RAM remains experimental and must not be represented as reliable. Run the release checks described in [releasing.md](releasing.md), and verify the deployed page and exact installer pin before retiring earlier distribution paths.
