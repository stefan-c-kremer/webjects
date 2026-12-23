# Webjects and boot-000

Trusted owners share one Workspace per working image. Multiple developers can [collaborate through GitHub](README.md#collaborate-through-github) using independent copies of the same revision. Build new tools and change their behaviour in descendant images.

## What stays fixed

- Python 3.11+ and the Pyrsisto revision recorded in the image. The host uses local Pyrsisto v3 development databases.
- A loopback HTTPS listener with Waitress, private launch token, same-origin checks and a separate worker. JSON requests are limited to 1 MiB and the worker has a 30-second timeout. Each interaction takes a full in-memory database copy. This favours small images.
- The three browser routes serve the image's `db.browser.html`, `db.browser.css` and `db.browser.script`. Reload the tab after changing these. Browser code can act with the developer's authority.
- An authenticated POST to `/event` carries JSON null for first display or an object for an event. The server calls `db.system.respond(ctx)`. The result must be JSON-serializable and is returned under `view`. Exceptions return a traceback under `error`. HTTP objects stay inside the host.
- `ctx.db` is the persistent owner connection. `ctx.interaction` is the desktop in the temporary copy. `ctx.message` carries the request data. The image sets `ctx.event` and `ctx.editing`. Changes to approved method revisions require an explicit `approve: true` event. Local approvals stay outside the exported tree.
- Text image import/export and restoration into new private working directories. A protocol change or host defect warrants a separate host revision. Adding a widget or tool does not.

## What the image controls

The [Bootstrap Image](https://github.com/stefan-c-kremer/webject-image/blob/975b0b9f957cdfcf7f5ec19ff5814d64286e82c9/bootstrap/image.json) contains the application singleton, six primitive classes, the desktop, its browser interface and its system methods. The first desktop contains only the Workspace. Development examples such as the [inspector](examples/inspector.py) are intentionally outside the image.

Start by inspecting [system.respond](https://github.com/stefan-c-kremer/webject-image/blob/975b0b9f957cdfcf7f5ec19ff5814d64286e82c9/bootstrap/methods/system.respond.py), [system.dispatch](https://github.com/stefan-c-kremer/webject-image/blob/975b0b9f957cdfcf7f5ec19ff5814d64286e82c9/bootstrap/methods/system.dispatch.py) and [system.render](https://github.com/stefan-c-kremer/webject-image/blob/975b0b9f957cdfcf7f5ec19ff5814d64286e82c9/bootstrap/methods/system.render.py). These implement the current panel, button and text conventions. The [Workspace evaluator](https://github.com/stefan-c-kremer/webject-image/blob/975b0b9f957cdfcf7f5ec19ff5814d64286e82c9/bootstrap/methods/system.evaluate.py) and [browser interface](https://github.com/stefan-c-kremer/webject-image/blob/975b0b9f957cdfcf7f5ec19ff5814d64286e82c9/bootstrap/desktop.js) are also image content. A new control can use a new view representation by extending the stored renderer, dispatcher and browser code together. The host passes the view through unchanged.

For a first exercise, select `db.system.respond.source` and choose Print it. Then try the inspector exercise in the README. Make edits in a working copy, export them and import the result into a fresh folder before adopting it.

## Text image format

`image.json` declares `webjects-image-1`, the Pyrsisto revision and a map of stable object IDs. Each node has an ordered field list, a body and, except for the root, its owning parent and slot. Other references are aliases. Non-text mapping keys preserve their typed SQLite representation as hexadecimal. Each stored method lives in its own Python file. Browser assets are ordinary UTF-8 text files. Preserve file names and field order when resolving merge conflicts.

The importer creates a fresh SQLite database and rebuilds reference and ownership records. It checks Pyrsisto integrity, compiles method declarations and verifies the resulting graph without replaying installation or constructors. It does not import SQL, service accounts or prior approval lists. Explicit trust on import is equivalent to trusting a Python checkout. After a merge, test a fresh import and the resulting application. Structural integrity alone cannot establish correct behaviour.

## Image distribution roadmap

The [catalogue](catalogue.json) records boot-000 as the common ancestor. Preserve the original revision. Give descendants independent names and versions, with a pinned parent revision, runtime requirements, source and review history. Each release should install independently. Treat installing a Python image like installing an executable.

### Ownership and export

Claimed working databases hold the principal owner's identity, password verifier, groups and ACLs. Standard text exports remove this private account state. See [image accounts](README.md#image-accounts). A claimed image must never reopen first-owner registration if an account is missing. Keep runtime sessions and TLS keys out of the image.

The [Export dialog](README.md#download-an-image) downloads a public template or a private transfer ZIP. Private activation is local and expires seven days after export. A clean installation gets a new principal object. GitHub publishing, preserving custom security policy and Internet-facing activation remain future work.

For an exact private backup, keep the database and approvals together in encrypted storage. Rolling back a complete image can restore revoked accounts. Check access before reopening it.

### Serving and authority

Keep one HTTPS and Waitress path in development and deployment. Public operation remains future work. Require a trusted site certificate, appropriate resource limits, tested sessions and per-request Pyrsisto authorization before publishing. Keep unrestricted Workspace access private. A public host does not imply a public development desktop.

Separate ordinary data editing, invoking approved methods, proposing code, approving revisions and unrestricted Python. Use authenticated Pyrsisto clients for restricted requests. Code authors must not gain approval by changing a callback or replacing browser assets. Run mutually untrusted code only with enforced operating-system isolation and resource limits. The current Python worker is for trusted code only.
