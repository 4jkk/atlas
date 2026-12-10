from contextlib import contextmanager
from urllib.parse import urlsplit

from atlas.tools.web import public_address


@contextmanager
def browser_session(confirm):
    """Open Chromium in a fresh context and require approval for interactions."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            context = browser.new_context(
                accept_downloads=False, service_workers="block",
            )
            yield BrowserTools(context.new_page(), confirm)
        finally:
            browser.close()


class BrowserTools:
    def __init__(self, page, confirm):
        self.page = page
        self.confirm = confirm
        self.page.set_default_timeout(8000)

    def navigate(self, url):
        parts = urlsplit(url)
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            raise ValueError("Expected a public web URL.")
        public_address(parts.hostname, parts.port or (443 if parts.scheme == "https" else 80))
        if not self.confirm(f"Navigate browser to {url}?"):
            return {"status": "declined"}
        self.page.goto(url, wait_until="domcontentloaded")
        return {"url": self.page.url, "title": self.page.title()}

    def visible_text(self):
        return self.page.locator("body").inner_text()[:12000]

    def click(self, selector):
        if not self.confirm(f"Click {selector!r} on {self.page.url}?"):
            return {"status": "declined"}
        self.page.locator(selector).click()
        return {"status": "clicked", "url": self.page.url}

    def fill(self, selector, text):
        if not self.confirm(f"Enter {text!r} in {selector!r} on {self.page.url}?"):
            return {"status": "declined"}
        self.page.locator(selector).fill(text)
        return {"status": "filled"}
