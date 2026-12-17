"""Bounded, optional hints for visible controls in the current main frame."""


def visible_controls(page):
    # Values are deliberately excluded. Labels and state are untrusted page data.
    return page.evaluate("""() => {
      const result = [];
      for (const el of document.querySelectorAll('a[href], button, input, textarea, select, [role="button"]')) {
        if (result.length >= 80) break;
        const type = (el.getAttribute('type') || '').toLowerCase();
        if (['hidden', 'password', 'file'].includes(type) || el.disabled) continue;
        const rect = el.getBoundingClientRect(), css = getComputedStyle(el);
        const x = Math.round(rect.left + rect.width / 2), y = Math.round(rect.top + rect.height / 2);
        if (!rect.width || !rect.height || css.visibility !== 'visible' || css.display === 'none' ||
            x < 0 || y < 0 || x >= innerWidth || y >= innerHeight) continue;
        const hit = document.elementFromPoint(x, y);
        if (!hit || (hit !== el && !el.contains(hit))) continue;
        const labels = el.labels ? Array.from(el.labels).map(l => l.innerText).join(' ') : '';
        const adjacent = el.nextSibling && el.nextSibling.nodeType === Node.TEXT_NODE ? el.nextSibling.textContent : '';
        const label = (el.getAttribute('aria-label') || labels || el.innerText || adjacent ||
          el.getAttribute('placeholder') || el.getAttribute('title') || '').replace(/\\s+/g, ' ').trim().slice(0, 120);
        const hint = {id: result.length + 1, kind: type || el.getAttribute('role') || el.tagName.toLowerCase(), label, x, y};
        if (type === 'checkbox' || type === 'radio') hint.checked = el.checked;
        result.push(hint);
      }
      return result;
    }""")


def resolve_target(proposal, controls):
    """Resolve an explicit control ID to the exact captured coordinates."""
    if not isinstance(proposal, dict) or "target" not in proposal:
        return proposal
    target = proposal["target"]
    if isinstance(target, str) and target.isascii() and target.isdigit() and len(target) <= 3:
        target = int(target)
    if proposal.get("action") not in {"click", "type", "press"} or type(target) is not int:
        raise ValueError('For click, type, or press, target must be a visible control ID; press may omit target to use current focus')
    matches = [item for item in controls if item["id"] == target]
    if not matches:
        raise ValueError("Control target is not in the current visible control list")
    chosen = matches[0]
    if proposal["action"] in {"type", "press"} and chosen.get("kind") not in {"input", "text", "email", "search", "url", "tel", "number", "textarea"}:
        raise ValueError("Targeted typing and keypresses require a visible text-entry control")
    return {**proposal, "x": chosen["x"], "y": chosen["y"]}
