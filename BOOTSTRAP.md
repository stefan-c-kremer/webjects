# Webjects 1.0 and the Bootstrap Image

The 1.0 host is frozen for one developer per local working Image. Multiple developers can [collaborate through GitHub](README.md#collaborate-through-github) using independent copies of the same revision. Build new tools and change their behaviour in descendant images.

## What stays fixed

- Python 3.11+ and the Pyrsisto revision recorded in the image. The host uses local Pyrsisto v3 development databases.
- A loopback server, private launch token, same-origin checks and a separate worker. JSON requests are limited to 1 MiB and the worker has a 30-second timeout. Each interaction takes a full in-memory database copy. This favours small images.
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
