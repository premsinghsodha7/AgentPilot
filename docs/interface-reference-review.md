# Interface reference review

## Observed comparison

The public signed-out ChatGPT home page was inspected in the in-app browser alongside the AgentPilot local workbench at a desktop viewport. The reference used a narrow left sidebar, a centered empty-state heading, and a compact single-row composer with attachment and audio controls. AgentPilot's previous empty state showed a large brand mark, subtitle, starter buttons, a context line even for an empty chat, and a taller multi-row composer with disabled task controls. AgentPilot also exposes connection and local-model information that is absent from the signed-out reference.

This iteration hides the empty context indicator, removes the empty-state brand mark, reduces heading prominence, makes file attachment an accessible icon button, hides the unavailable task handoff, and collapses project and instruction controls. These changes retain explicit local model selection and the separate supervised-task mode. A synthetic Kotlin file was selected, previewed and sent to an installed local model; the response was rendered as a conversation.

## Remaining differences and limits

The reference was signed out. A reference message could not be submitted in that session, so its authenticated conversation, model menu, streaming, approvals, voice and project interactions were not independently observed. The screenshots were visually inspected separately; a retained side-by-side artifact was not produced. The AgentPilot composer remains taller and includes visible local-model controls; its sidebar and task/evidence screens still differ. Mobile breakpoint testing needs a reliable device-size screenshot and real phone check. Streaming, voice, project editing, checkout and MCP are not equivalent to the reference.

Further work should first validate authenticated reference states with the user's own access, then compare matched viewport screenshots and focus/keyboard behavior. Keep connection status, local-data disclosure and action review discoverable while moving infrequent controls into deliberate menus. Avoid presenting unavailable actions as working controls.
