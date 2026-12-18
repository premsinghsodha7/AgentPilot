# Local AI research and implementation notes

## First milestone: snapshot questions and evidence

Ollama's vision API accepts images and a text prompt. AgentPilot's experimental `ask_snapshots` function accepts one explicit PNG/JPEG snapshot or an ordered before/after pair and sends them to the loopback Ollama API. It does not capture the screen, control applications, or make an autonomous success decision. It requests uncertainty and distinguishes a visual difference from proof of success. Output is model-generated and must be checked by a person. Use Ollama local-only mode if cloud routing must be disabled.

The desktop panel now provides explicit consent, a delayed capture, preview, and clear control. After capture, screenshots and the latest action evidence are retained in memory; on macOS, Pillow temporarily writes a local screenshot file and normally deletes it, but a failure can leave it behind; action approval remains separate. Clearing discards pending analysis results but does not interrupt Ollama inference already in progress. Highlights require measured coordinate mapping and must be labelled as model suggestions; an image description is not reliable OCR or grounding. For before/after verification, preserve both frames and the specific proposed action; report observed differences separately from the model's interpretation. Screens may contain credentials and private data.

## Later research

- Speech: evaluate [whisper.cpp](https://github.com/ggml-org/whisper.cpp) for local transcription and voice activity detection. Evaluate synthesis engines separately, including their code and voice-model licenses. Playback interruption must stop queued audio without treating interruption as approval.
- Recovery: preserve the pending proposal and require a person to inspect an unexpected screen before continuing; do not replay uncertain actions.
- Model comparison: use the same synthetic tasks and explicit success criteria across models. Record setup, warm/cold runs, elapsed time, model and quantization, peak memory methodology, and human-reviewed outcomes; measurements are device-specific.

Speech dependencies and model weights are not bundled or downloaded automatically. With specific user approval, faster-whisper and its dependencies were installed in an isolated temporary environment from PyPI, and Systran/faster-whisper-tiny was downloaded from Hugging Face for a local test. PyAV is pinned below 19 because of the [upstream incompatibility](https://github.com/SYSTRAN/faster-whisper/issues/1589). Check sources, licenses, storage and hardware requirements before any additional download.

## macOS OCR feasibility probe

Apple's [Vision text recognition](https://developer.apple.com/documentation/vision/recognizing-text-in-images) can report text and normalized bounding boxes; Apple's framework is proprietary and is not an open-source OCR model. A synthetic image probe using the already-installed Swift and Vision framework failed in the command sandbox and did not finish in an elevated local run before it was stopped. No screen capture was used. This does not establish working OCR, platform portability, offline asset availability, or on-screen highlighting. A future integration needs an explicit source and dependency approval where applicable, bounded execution, verified offline behavior and privacy, accessible overlays, and accuracy testing on synthetic and real consented images.

## Synthetic before-and-after check

A browser-only pixel comparison uses equal-size snapshots, scales the longest side to at most 640 pixels and marks pixels whose largest RGB channel difference exceeds 24. It is sensitive to motion, antialiasing and scaling; it cannot decide whether an action succeeded. A local browser test with generated 400×200 images correctly reported 25.0% changed pixels and showed the changed rectangle; Clear removed the images and highlight. No real screen was captured for that check.

In a separate synthetic test, the installed `qwen3.5:4b` model correctly described a black rectangle appearing on a white background in about 5.9 seconds. This single example does not establish visual reliability, OCR accuracy or task completion.

## Tesseract snapshot OCR

After specific approval, Tesseract 5.5.5 and its English data were installed from Homebrew, along with its dependencies; an existing xz dependency was upgraded. The companion invokes the installed executable with standard input and receives [TSV word coordinates](https://tesseract-ocr.github.io/tessdoc/Command-Line-Usage.html), without an automatic model or language-data download. A separately consented local OCR flow displays recognized text and word boxes, supports filtering the displayed highlights, and requires an explicit attachment and chat send before text is sent to the selected local model. OCR can miss, rearrange or misread content, and the boxes are approximate. The image and OCR results can be sensitive; messages sent to chat persist in unencrypted history.

With one generated English test image, Tesseract correctly recognized `AgentPilot local OCR test 4821`; the user-interface flow required consent and displayed five word boxes. After explicit attachment, installed Qwen 3.5 4B correctly answered `4821`. This is one synthetic sample; live screens, multilingual content, small text, prompt injection and varying display scales require further testing. The feature does not draw on top of other applications or run continuously.

PyAutoGUI and Pillow plus their PyPI dependencies were installed with permission into an isolated temporary directory. A real screen capture while a full-screen synthetic window was displayed returned the expected synthetic words including `4821` and `73.50`; OCR also returned more words than expected from that window, so exclusive capture of the test window was not established. The screenshot was cleared from the session and not sent to a model. Full-desktop captures can include unrelated or private content and must be reviewed before use.

The local before/after OCR comparison retains each separately approved reading in the browser and compares case-sensitive word counts. In a two-image synthetic UI test it reported `4821` removed and `4922` added; clearing snapshots removed both results. Word order and formatting are ignored, and OCR errors or truncation can make this comparison incomplete or misleading. It is evidence for human review, not verification of task success.

## Window-selection experiment

The full-desktop path cannot isolate one application. The experimental browser path uses [getDisplayMedia](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getDisplayMedia) after a user gesture, rejects streams unless the browser reports a single `window` display surface, takes one frame, and stops all tracks. It cannot independently verify that the operating system or browser captured only the intended pixels; always review the preview. It keeps a one-use local import plan so a clear invalidates an in-flight import. Test doubles verified source rejection, track cleanup and cancellation, but Chrome automation returned `InvalidStateError` before a picker appeared even after the test tab was activated. The real picker, an intended target-versus-decoy test, website embedding and cross-browser behavior remain unverified. Browsers can require focus, a direct user activation and OS-level permission; they may not report `displaySurface`, in which case this path fails closed. Full-desktop actions are unchanged.
