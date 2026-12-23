"""Visitor-only website. Public requests never open a working image."""
from html import escape
from io import BytesIO
from pathlib import Path
import re
from zipfile import ZipFile, ZIP_DEFLATED

SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
RESERVED = {"desktop", "event", "accounts", "export", "setup", "login", "activate",
            "status", "logout", "library", "install", "inspect", "site"}
CSS = b"""
*{box-sizing:border-box}
body{margin:0;background:#faf9f5;color:#172f32;font:18px/1.65 system-ui,sans-serif}
header,main,footer{width:min(90%,1050px);margin:auto}
header,nav{display:flex;align-items:center;flex-wrap:wrap;gap:8px 22px}
header{padding:26px 0;border-bottom:1px solid #bdcfca;justify-content:space-between}
a{color:#146359;text-underline-offset:6px}
nav{font-size:15px}
nav a:not([aria-current]){text-decoration:none}
nav a:hover{text-decoration:underline}
.brand{font-weight:750;letter-spacing:-.03em;text-decoration:none;font-size:22px;color:#172f32}
h1,h2{font-family:Georgia,serif;font-weight:400;line-height:1.08;letter-spacing:-.035em}
h1{font-size:clamp(44px,7vw,92px);margin:0 0 .5em;max-width:18ch}
h2{font-size:clamp(28px,4vw,40px);margin:1.4em 0 .45em}
main{padding:clamp(45px,9vw,100px) 0;min-height:65vh}
main:before{display:block;content:'';background:#c3673c;width:60px;height:5px;margin-bottom:30px}
p{white-space:pre-line;max-width:63ch;margin:0 0 1.2em}
h1+p{font-size:clamp(20px,2.5vw,26px);line-height:1.5;color:#335b56;max-width:52ch}
footer{padding:24px 0;border-top:1px solid #bdcfca;color:#536f6b;font-size:15px}
body{overflow-wrap:anywhere}
"""


def validate(page):
    if type(page) is not dict:
        raise ValueError("Expected a page.")
    for key, limit in (("slug", 64), ("title", 100), ("body", 20000)):
        value = page.get(key)
        if type(value) is not str or not value.strip() or len(value) > limit:
            raise ValueError(f"Enter a {key} of 1 to {limit} characters.")
    slug = page["slug"]
    if not SLUG.fullmatch(slug) or slug in RESERVED:
        raise ValueError("Choose an available page address using lowercase letters, numbers and hyphens.")


def build(site):
    """Render only the designated title, address and body of each selected page."""
    if type(site) is not dict or type(site.get("pages")) is not list:
        raise ValueError("Expected a website.")
    pages, name = site["pages"], site.get("name")
    if type(name) is not str or not name.strip() or len(name) > 80:
        raise ValueError("Enter a site name of 1 to 80 characters.")
    if not 1 <= len(pages) <= 30:
        raise ValueError("Include a home page and up to 29 additional pages.")
    for page in pages:
        validate(page)
    slugs = [p["slug"] for p in pages]
    if slugs[0] != "home" or len(slugs) != len(set(slugs)):
        raise ValueError("Start with home and use a unique address for each page.")
    files = {"style.css": CSS}
    for page in pages:
        links = []
        for other in pages:
            link = "/" if other["slug"] == "home" else "/" + other["slug"] + "/"
            current = ' aria-current="page"' if other is page else ""
            links.append(f'<a href="{link}"{current}>{escape(other["title"])}</a>')
        blocks = []
        for block in re.split(r"\n\s*\n", page["body"].strip()):
            if block.startswith("## "):
                blocks.append(f"<h2>{escape(block[3:])}</h2>")
            else:
                blocks.append(f"<p>{escape(block)}</p>")
        label, title = escape(name), escape(page["title"])
        filename = "index.html" if page["slug"] == "home" else page["slug"] + "/index.html"
        files[filename] = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} · {label}</title><link rel="stylesheet" href="/style.css"></head>
<body><header><a class="brand" href="/">{label}</a>
<nav aria-label="Pages">{''.join(links)}</nav></header>
<main><h1>{title}</h1>{''.join(blocks)}</main>
<footer>{label}</footer></body></html>""".encode()
    return files


def archive(files):
    stream = BytesIO()
    with ZipFile(stream, "w", ZIP_DEFLATED) as output:
        for name, body in files.items():
            output.writestr(name, body)
    return stream.getvalue()


class Website:
    def __init__(self, files):
        self.files = files

    def __call__(self, env, respond):
        method, path = env["REQUEST_METHOD"], env["PATH_INFO"]
        key = path[1:] + ("index.html" if path.endswith("/") else "")
        headers = [("X-Content-Type-Options", "nosniff"), ("Cache-Control", "no-store"),
                   ("Content-Security-Policy", "default-src 'none'; style-src 'self'; base-uri 'none'; frame-ancestors 'none'")]
        if method not in ("GET", "HEAD"):
            headers.append(("Allow", "GET, HEAD"))
            status, body = "405 Method Not Allowed", b"Method not allowed"
        elif key in self.files and path.startswith("/"):
            status, body = "200 OK", self.files[key]
        else:
            status, body = "404 Not Found", b"Page not found"
        mime = "text/css" if key == "style.css" else "text/html"
        respond(status, headers + [("Content-Type", mime + "; charset=utf-8"), ("Content-Length", str(len(body)))])
        return [b"" if method == "HEAD" else body]


def load(path):
    """Read a generated release in memory. Never extract or serve a directory."""
    with ZipFile(path) as bundle:
        items = bundle.infolist()
        if len(items) > 31 or sum(i.file_size for i in items) > 8_000_000:
            raise ValueError("Website exceeds the release size limit.")
        files = {}
        for item in items:
            name = item.filename
            if name in files:
                raise ValueError("Duplicate file.")
            if name not in ("index.html", "style.css"):
                slug, _, tail = name.partition("/")
                if not SLUG.fullmatch(slug) or slug in RESERVED or tail != "index.html":
                    raise ValueError("Expected a website ZIP. Never deploy a Webjects image.")
            files[name] = bundle.read(item)
        if not {"style.css", "index.html"} <= files.keys():
            raise ValueError("Missing website files.")
        return files


def main():
    import argparse
    import ipaddress
    from zipfile import BadZipFile
    from .transport import HOST, HTTPS, local_certificate

    parser = argparse.ArgumentParser(description="Serve a Webjects visitor ZIP over HTTPS.")
    parser.add_argument("release", type=Path)
    parser.add_argument("--bind", type=ipaddress.IPv4Address, default=HOST)
    parser.add_argument("--port", type=int, default=8443)
    parser.add_argument("--cert", type=Path)
    parser.add_argument("--key", type=Path)
    args = parser.parse_args()
    host = str(args.bind)
    if bool(args.cert) != bool(args.key) or (host != HOST and not args.cert):
        parser.error("Provide both --cert and --key for a non-local address.")
    try:
        site = Website(load(args.release))
        cert = (args.cert, args.key) if args.cert else local_certificate(Path(".webjects-tls"))
        server = HTTPS(site, args.port, *cert, host=host)
    except (OSError, ValueError, BadZipFile) as exc:
        parser.error(str(exc))
    print("Visitor website", server.origin, flush=True)
    try:
        server.serve_forever()
    finally:
        server.listener.close()


if __name__ == "__main__":
    main()
