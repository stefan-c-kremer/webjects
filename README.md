# Webjects.py 1.0

Webjects.py is a web server that implements a content management system via a web interface. It is somewhat inspired by the Smalltalk environments, but uses the Python programming language. The [webject-image GitHub repository](https://github.com/stefan-c-kremer/webject-image) contains start-up environments from which websites can be built.

Webjects opens a persistent Python desktop from a Pyrsisto image. Teams work with **one developer per local working Image** and share text revisions through GitHub. The six primitive Webject classes and the Workspace live in the [Bootstrap Image](https://github.com/stefan-c-kremer/webject-image/blob/975b0b9f957cdfcf7f5ec19ff5814d64286e82c9/bootstrap/image.json).

## Install from source

Use Python 3.11 or newer. Run these commands from an empty parent folder. The runtime uses the sibling Pyrsisto checkout and the pinned [webject-image](https://github.com/stefan-c-kremer/webject-image) submodule.

```sh
git clone https://github.com/stefan-c-kremer/pyrsisto.git pyrsisto-repo
git -C pyrsisto-repo checkout --detach 5d27029389a77274edb86128eb69befdf9a64f90
git clone --recurse-submodules https://github.com/stefan-c-kremer/webjects.git
cd webjects
```

For an existing clone without the image, run `git submodule update --init` from this directory.

## Open the desktop

On macOS, double-click **Webjects.command**. Alternatively, run these commands from this directory with Python 3.11 or newer.

```sh
python3 -m webjects --open
```

The release includes [Pyrsisto](https://github.com/stefan-c-kremer/pyrsisto/tree/5d27029389a77274edb86128eb69befdf9a64f90). The development tree uses the sibling Pyrsisto checkout. The [image graph](https://github.com/stefan-c-kremer/webject-image/blob/975b0b9f957cdfcf7f5ec19ff5814d64286e82c9/bootstrap/image.json) records the tested revision. The runtime needs no other Python packages. Omit `--open` to print the private launch URL without opening a window. Stop the server with Ctrl-C.

**Only run trusted code and images.** The Workspace has your Python process's full local permissions. Keep its launch URL private. The developer server listens on 127.0.0.1, verifies the origin and launch token, and delegates Python to a separate local process. This process is not a sandbox. Never expose this server through a tunnel, reverse proxy or public web application. Importing a text image with `--trust-image` authorizes its code for that local copy. Review the entire directory first.

## First session

1. Click **Do it** to run the example. The transcript lists the six classes.
2. Select `classes.Button.render.source` and choose **Print it** to inspect the implementation currently used by both buttons.
3. Replace the editor text with `desktop.workspace.execute.text = "Run"` and click **Do it**. Restart the desktop in the same folder to see the changed caption.
4. To build a second tool, paste [the inspector example](examples/inspector.py) into the editor. Read its method, enable **Trust method edits** and run the whole block once. Type `workspace` in the new inspector's Name field and choose **Inspect**. The inspector remains available after a restart.

**Do it** executes statements. **Print it** evaluates an expression. Both use the selection if present. Use Command or Ctrl with Enter to execute, adding Shift to evaluate. Each evaluation starts with fresh Python locals. A successful run saves the full editor text and latest transcript. Unsubmitted edits live only in the tab.

| Workspace name | Meaning |
| --- | --- |
| `desktop`, `application`, `classes` | Persistent roots in the working database |
| `self` | Persistent Workspace panel |
| `Page`, `Panel`, `Button`, `TextArea`, `Container`, `Webject` | Persistent classes available by name |
| `Class`, `Method`, `db` | Pyrsisto class and method declarations and the local owner connection |
| `children(panel)` | Ordered pairs of child names and Webjects |
| `interaction`, `event` | Isolated desktop snapshot and the current click |

Stored methods get their own Python namespace. Use `from webjects import interaction, event` inside a callback. Its `self` is its receiver in the snapshot. An ordinary tool's edits in the snapshot affect that response only. The Workspace deliberately runs against the persistent roots and redraws from them after a successful edit. The HTTP request stays inside the runtime.

**Trust method edits** authorizes storing new method revisions for one run. Pyrsisto binds approval to each definition, field and source revision. The checkbox controls persistence of these approvals, not Python execution. Review all code before running it. Uncaught exceptions normally roll back the database transaction. Files, subprocesses, network access and other side effects are outside that transaction. The worker times out after 30 seconds.

## Collaborate through GitHub

Each developer runs a private copy of Webjects. Share a Git repository containing the exported image directory. Keep each developer's SQLite database, approvals and launch URL private. Two tabs on one server share the same saved Workspace and Python permissions.

1. Create a branch in your local image repository. Import its reviewed text image into a fresh private folder using the commands below. Starting from the same commit preserves the object identities used in diffs.
2. Develop locally. Export back into the image directory on your branch with `--update`. Review the diff, commit the intended changes and open a pull request.
3. Resolve conflicts in the text files. When two developers edit the same method, review the combined behaviour. For graph conflicts preserve object IDs, links and field order.
4. Test the merged revision by importing it into another fresh folder. Confirm both changes work together before switching to it. A Git pull changes the text files only. An existing working database keeps its own state, so export pending edits before taking upstream changes.

## Save an image revision

First launch installs the text in `images/bootstrap/` into a new private `.working/` directory. Later launches reopen its `desktop.db` and local `desktop.approvals.json`. The Bootstrap Image remains unchanged. For an exact personal backup, stop the server and copy the entire private working folder.

For Git, export a dedicated subdirectory of your image repository. Keep the repository's `.git` outside that subdirectory. Review all changes before publishing. The commands below assume a sibling directory called `my-images`.

```sh
python3 -m webjects .working --export ../my-images/desktop
```

After editing in the Workspace, update that export with the following command. This replaces the previous export, including hand-edited methods. Commit or import those edits first.

```sh
python3 -m webjects .working --export ../my-images/desktop --update
```

Commit the entire exported directory. The default export substitutes the starter text and a fresh transcript for the personal Workspace contents. Use `--include-workspace` to retain them. Other object data, including any secrets embedded in code or application fields, is included. The exporter rejects service credentials, grants, detached objects and unsupported schemas.

## Open a reviewed revision or recover

Choose a new private folder for every import. The first command below installs the reviewed definitions and approves their methods locally. The second opens that copy. Repeat just the second command to resume it.

```sh
python3 -m webjects .working/review --import-image ../my-images/desktop --trust-image
python3 -m webjects .working/review --open
```

To recover from a broken edit, use the same process with a known-good revision, or run `python3 -m webjects .working/recovery --open` with an unused folder to start from the bundled Bootstrap Image. Leave the broken database in place for salvage. The pre-1.0 binary prototype is not an import format.

Read [the image contract](BOOTSTRAP.md) for the boundary between the frozen host and image development.

## Verification and scope

```sh
python3 -B -m unittest discover -s tests -v
node tests/browser.cjs
```

The optional browser test needs Playwright and Chrome. Tests use temporary copies. The [bootstrap plan](BOOTSTRAP.md) and [design notes](DESIGN.md) describe the larger system. This version implements a single vertical desktop and synchronous clicks. The public application server, user and session management, multiple pages, general layout managers and async dialogs remain future work. The local bridge uses Pyrsisto internals for ordered fields, approvals and copying a small database into memory per interaction.

Run `python3 package_release.py` to build local distribution archives with the sibling Pyrsisto checkout and pinned Bootstrap Image.

## License

Licensed under the [Apache License 2.0](LICENSE).
