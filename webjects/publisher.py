"""Private website editor. Keep page identities stable across saves."""
import hashlib
import json

from .website import validate


def edit_site(db, request):
    if not isinstance(request, dict):
        raise ValueError("Choose a website operation.")
    app = db.application
    if "website" not in app:
        site = app.website = db.Object()
        site.format = "webjects-pages-1"
        site.name = "My site"
        site.pages = db.Dict()
        home = site.pages["home"] = db.Object()
        home.title = "Welcome"
        home.body = "This is my first page made with Webjects."
        home.included = True
    site = app.website
    if getattr(site, "format", None) != "webjects-pages-1":
        raise ValueError("application.website already has other content. No changes were made.")

    def state():
        pages = [dict(slug=slug, title=site.pages[slug].title, body=site.pages[slug].body,
                      included=site.pages[slug].included is True) for slug in site.pages]
        pages.sort(key=lambda p: p["slug"] != "home")
        revision = hashlib.sha256(json.dumps([site.name, pages]).encode()).hexdigest()
        return dict(name=site.name, pages=pages, revision=revision)

    current = state()
    action = request.get("action")
    if action == "read":
        return current
    if request.get("revision") != current["revision"]:
        raise ValueError("The website changed in another session. Copy your draft and reopen Website.")
    if action == "release":
        return dict(name=site.name, pages=[p for p in current["pages"] if p["included"]])
    if action != "save":
        raise ValueError("Unknown website operation.")
    name = request.get("name")
    if not isinstance(name, str) or not name.strip() or len(name) > 80:
        raise ValueError("Enter a site name of 1 to 80 characters.")
    page = request.get("page")
    validate(page)
    slug = page["slug"]
    if request.get("new") is True:
        if slug in site.pages:
            raise ValueError("That page address is already in use.")
        if len(site.pages) >= 30:
            raise ValueError("This starter supports up to 30 pages.")
        target = site.pages[slug] = db.Object()
    elif slug in site.pages:
        target = site.pages[slug]
    else:
        raise ValueError("Reopen the site to choose a page.")
    site.name = name.strip()
    target.title = page["title"].strip()
    target.body = page["body"]
    target.included = slug == "home" or page.get("included") is True
    db.check_integrity()
    return state()
