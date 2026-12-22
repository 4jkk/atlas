from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from atlas.tools.web import public_address


@contextmanager
def browser_session(confirm, *, headed=False):
    """Open Chromium in a fresh context and require approval for interactions."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise RuntimeError("Launch Atlas with ATLAS_BROWSER_ENABLED=1 to use browser skills.") from None

    with sync_playwright() as playwright:
        if not Path(playwright.chromium.executable_path).is_file():
            raise RuntimeError("Install Chromium with uv run --extra browser playwright install chromium.")
        browser = playwright.chromium.launch(
            headless=not headed,
            args=["--disable-background-networking", "--disable-component-update",
                  "--disable-sync", "--disable-breakpad", "--no-pings"],
        )
        try:
            context = browser.new_context(
                accept_downloads=False, service_workers="block",
            )
            context.route("**/*", guard_public_request)
            context.route_web_socket("**/*", lambda socket: socket.close())
            yield BrowserTools(context.new_page(), confirm)
        finally:
            browser.close()


def validate_url(url):
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username is not None:
        raise ValueError("Expected a public HTTP(S) URL without credentials.")
    public_address(parts.hostname, parts.port or (443 if parts.scheme == "https" else 80))


def guard_public_request(route):
    try:
        validate_url(route.request.url)
    except (OSError, ValueError):
        route.abort()
    else:
        route.continue_()


class BrowserTools:
    def __init__(self, page, confirm):
        self.page = page
        self.confirm = confirm
        self.page.set_default_timeout(8000)

    def navigate(self, url):
        validate_url(url)
        if not self.confirm(f"Navigate browser to {url}?"):
            return {"status": "declined"}
        self.page.goto(url, wait_until="domcontentloaded")
        validate_url(self.page.url)
        return {"url": self.page.url, "title": self.page.title()}

    def visible_text(self):
        validate_url(self.page.url)
        return self.page.locator("body").inner_text()[:12000]

    def inspect_page(self):
        validate_url(self.page.url)
        if not self.confirm("Share visible page text and controls with the model?"):
            return {"status": "declined"}
        controls = self.page.evaluate("""() => {
            document.querySelectorAll("[data-atlas-control]").forEach(
                element => element.removeAttribute("data-atlas-control")
            );
            return Array.from(document.querySelectorAll(
                "a[href], button, input:not([type=hidden]), textarea, select, [role=button]"
            )).filter(element => element.getClientRects().length &&
                getComputedStyle(element).visibility === "visible").slice(0, 80).map((element, index) => {
                element.setAttribute("data-atlas-control", index);
                const label = element.getAttribute("aria-label") ||
                    Array.from(element.labels || []).map(item => item.innerText).join(" ") ||
                    element.innerText || element.getAttribute("placeholder") || "";
                return {
                    selector: '[data-atlas-control="' + index + '"]',
                    label: label.trim().slice(0, 160),
                    type: element.getAttribute("type") || element.tagName.toLowerCase()
                };
            });
        }""")
        return {"url": self.page.url, "text": self.visible_text(), "controls": controls}

    def click(self, selector, purpose=""):
        validate_url(self.page.url)
        control = self.page.locator(selector)
        label = control.evaluate(
            """element => (element.innerText || element.getAttribute("aria-label") ||
                           (element.tagName === "INPUT" && ["submit", "button", "reset"].includes(element.type) ? element.value : "") || "").trim().slice(0, 160)"""
        )
        if not self.confirm(f"Click {label or selector!r} on {self.page.url}?\n{purpose}".rstrip()):
            return {"status": "declined"}
        control.click()
        return {"status": "clicked", "url": self.page.url}

    def fill(self, selector, text):
        validate_url(self.page.url)
        control = self.page.locator(selector)
        metadata = control.evaluate("""element => [
            element.type, element.autocomplete, element.name, element.id,
            element.getAttribute("aria-label"), element.getAttribute("placeholder")
        ].filter(Boolean).join(" ").toLowerCase()""")
        if any(term in metadata for term in (
            "password", "one-time-code", "otp", "cc-", "card", "cvv", "cvc", "pin code",
        )):
            return {"status": "manual_input_required"}
        if not self.confirm(f"Enter {text!r} in {selector!r} on {self.page.url}?"):
            return {"status": "declined"}
        control.fill(text)
        return {"status": "filled"}

    def handoff(self, instructions):
        if not self.confirm(
            f"Use the open Chromium window to complete this step: {instructions}\n"
            "Return here and choose Approve when you are ready to continue."
        ):
            return {"status": "declined"}
        return {"status": "ready"}
