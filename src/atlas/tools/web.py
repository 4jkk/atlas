import http.client
import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

from lxml import html


def public_address(host, port):
    addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    ips = [entry[4][0] for entry in addresses]
    if not ips or any(not ipaddress.ip_address(ip).is_global for ip in ips):
        raise ValueError("The URL must resolve to public IP addresses.")
    return ips[0]


def fetch_url(url):
    for _ in range(5):
        parts = urlsplit(url)
        if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username is not None:
            raise ValueError("Expected a public HTTP(S) URL without credentials.")
        secure = parts.scheme == "https"
        port = parts.port or (443 if secure else 80)
        ip = public_address(parts.hostname, port)
        connection_type = http.client.HTTPSConnection if secure else http.client.HTTPConnection
        conn = connection_type(parts.hostname, port, timeout=8)
        conn._create_connection = lambda address, timeout, source_address: socket.create_connection(
            (ip, port), timeout, source_address
        )
        try:
            path = parts.path or "/"
            if parts.query:
                path += "?" + parts.query
            conn.request("GET", path, headers={"User-Agent": "Atlas/0.1"})
            response = conn.getresponse()
            location = response.getheader("Location")
            if response.status in {301, 302, 303, 307, 308} and location:
                url = urljoin(url, location)
                continue
            if response.status != 200:
                raise ValueError(f"Page returned HTTP {response.status}.")
            content_type = response.headers.get_content_type()
            if content_type not in {"text/html", "text/plain"}:
                raise ValueError("Expected an HTML or plain text page.")
            data = response.read(524289)
            truncated = len(data) > 524288
            text = data[:524288].decode(response.headers.get_content_charset() or "utf-8", "replace")
            title = ""
            if text.strip() and content_type == "text/html":
                page = html.fromstring(text)
                title = page.xpath("string(//title)").strip()
                for node in page.xpath("//script | //style | //noscript"):
                    node.drop_tree()
                text = " ".join(page.text_content().split())
            return {"url": url, "title": title[:500], "text": text[:12000],
                    "truncated": truncated or len(text) > 12000}
        finally:
            conn.close()
    raise ValueError("Too many redirects.")
