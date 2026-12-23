# Webjects.py 1.0

Webjects.py is a web server that implements a content management system via a web interface. It is somewhat inspired by the Smalltalk environments, but uses the Python programming language. The [webject-image GitHub repository](https://github.com/stefan-c-kremer/webject-image) contains start-up environments from which websites can be built.

Webjects opens a persistent Python desktop from a Pyrsisto image. A local working image can have multiple trusted owners. They share a single Workspace and transcript. Use separate copies for independent work. The six primitive Webject classes and the Workspace live in the [Bootstrap Image](https://github.com/stefan-c-kremer/webject-image/blob/975b0b9f957cdfcf7f5ec19ff5814d64286e82c9/bootstrap/image.json).

## Current starters

Use **Webjects Images.command** for the Image Library. [boot-006](images/boot-006) adds Server Administration and [academic-006](images/academic-006) inherits it alongside private questions, extensions and special consideration. See [Server Administration](ADMINISTRATION.md), [course setup](COURSE.md) and [starter backups and recovery](STARTER-BACKUPS.md).

## boot-003 · Website publisher

Use **Website** to prepare, preview and download public pages. This general starter includes the Workspace and editable Object Inspector.

## academic-001 · Academic Helpdesk

This fork adds course tools to boot-003. Earlier pilot copies named boot-003 with a Course button still work and retain their local data.


Open **Course** to try multiple offerings, combined roles and read-only previews with fictional users. On the VPN server, select direct university LDAP sign-in or an authenticated SSO gateway when initializing a course. Use **Website** to prepare public information pages separately. Start with fictional users. See the [course workflow and deployment guide](COURSE.md).

## Install a shared image on macOS

1. Install [Python 3.11 or newer](https://www.python.org/downloads/macos/) if needed. Unzip the Webjects runtime in a writable folder you plan to keep. Leave the separate Webjects **image ZIP** compressed.
2. Double-click **Webjects Images.command**. This opens a launcher window and a private browser page. No commands or existing account are required. Leave the window running. First use may need Internet access to install dependencies into a local virtual environment.
3. Under **Install a separate copy**, choose **Import ZIP** and select the exported ZIP. To start fresh without a download, choose **Starter templates** and select **boot-000** for the minimal Workspace **boot-001** for the read-only Object Inspector, **boot-002** for editing, **boot-003** for website publishing or **academic-001** for Academic Helpdesk. Check the image type and local name. Use **Review files and source code** to inspect the contents. A trusted image can run Python with your local permissions. Continue only if you trust its author and contents.
4. Check the trust box and choose **Install and open**. Public templates ask you to create the first owner. Private transfers prompt for the sender’s temporary password and your own new username and password.
5. To reopen an image, return to the library using Back or relaunch **Webjects Images.command** and choose **Open saved copy** under **Your saved copies**. Each named installation has its own private database in `.webjects-images/` inside the runtime folder. Keep that directory when upgrading. Close the launcher to stop the library and the desktops it opened.

The library accepts ZIPs from **Export** and the standalone Bootstrap Image ZIP. It accepts a single enclosing folder, ignores Finder metadata and checks each image path. If Safari automatically expands the image ZIP, use Finder’s **Compress** action on the image folder and select the resulting ZIP. The recipient runtime ZIP is a separate application package. Its maximum uncompressed size is 64 MiB and the archive may contain up to 4,096 files. Only the archive and name you review are installed. Existing installations are never replaced. A new import of the same ZIP creates an independent copy under a different name.

The library uses a local HTTPS certificate. Browsers may show a warning for a self-signed certificate. Verify the certificate against the local file identified by the launcher before trusting it. The launcher does not change system trust settings. The separate **Webjects.command** still opens the original development desktop.

## Saved copies and starter templates

**Install** creates an independent copy with its own accounts and data. The basic Workspace defaults to `boot-000-local` and the Workspace with Object Inspector to `boot-001-local`. Additional copies use suffixes such as `-2`.

**Rename** changes only the local folder name. The image retains its starter history through renames and exports. Older copies without a recorded history show which starter interface they match. A match alone cannot establish provenance.

**Upgrade to boot-001** adds the Inspector to an existing boot-000 copy. Save your work first. The launcher closes that copy's session and backs up its database and method approvals under `.webjects-images/.backups/`. Keep backups private because they include account credentials. The upgrade checks the three browser assets and the approved system response method, then replaces them and adds the inspection method. Conflicts stop the upgrade. Other stored fields, accounts and application data stay in place. Reopen the copy and sign in as usual.

To restore a backup, close the launchers and copy the backup folder into `.webjects-images/` under an unused name. Relaunch and open that copy.

## Explore boot-001

Choose **Start from boot-001** in the image library and install it under a new name. After creating the owner, click **Inspect** in the desktop toolbar. Follow **classes → Button → render** to read the implementation or **desktop → workspace → execute** to see which fields belong to the button and which come from its classes. Under **security → principalOwner** you can inspect the owner identity and follow the same object from **security → users**.

Filter by name, type or declaring class. Click a breadcrumb to go back and **Refresh** to re-read the current path. **Close** or Escape takes you back to your unsent Workspace draft. Inspection uses the interaction snapshot, follows stored keys and list positions, and reads method source without calling the selected method. It does not evaluate expressions. Only trusted owners can use the inspector. Stored application fields can include sensitive data.

The [inspection method](images/boot-001/methods/system.inspectObject.py) and [interface](images/boot-001/desktop.js) belong to the descendant image. Editing or exporting a boot-001 installation leaves boot-000 unchanged.

## Edit objects in boot-002

Install **boot-002** as a new copy, or select **Upgrade to boot-002** on a boot-001 copy to keep its accounts and work. The upgrade backs up the copy, checks for edits to the browser assets and the two Inspector-related system methods, and stops on conflicts.

Use **Back** or Escape to move up one level. The button names your destination and restores the parent’s filter and scroll position. At **Image**, **Back to Workspace** exits the Inspector. You can still jump to an ancestor using the breadcrumbs. If you have an unsaved edit, Back keeps the draft open until you save or cancel. Escape cancels the edit first.

Open **Inspect → desktop → workspace → execute**. Click the value beside **text**, type a new button label and press **Enter**. Click a field name to inspect it or follow an object reference. **Escape** cancels your edit. For multiline text, Enter inserts a newline. Use **Save** or **⌘S** (**Ctrl+S** on other platforms) to commit it. Return to the Workspace to refresh the desktop. Unsent Workspace drafts stay in the editor and take precedence over changes to the stored editor value. Existing text, integer, finite float and Boolean values keep their types. Account records, browser assets, tuple entries, object links and image history are read-only.

Open **classes → Button → render** to edit its Python source directly. Review the complete function, check the trust box and press **⌘S** or **Ctrl+S**. Further typing clears approval. Editing an inherited field or method changes the declaring class for all objects that inherit it. A saved method can run with your local permissions, including during desktop refresh. Export a backup before changing core methods. Syntax errors leave the editor open. If another session changed the value, copy your draft before cancelling and refreshing.

### Saved methods and docstrings

**Saved** means the editor shows the saved method. Editing the source changes the button to **Save**. Undoing your changes restores **Saved**. Returning to the window checks whether another session changed the method.

For a method without documentation, **Add docstring** opens a plain text editor. Start with a summary, then leave a blank line before longer explanations, parameters or examples. **Apply to draft** inserts a Python docstring with the quotes and indentation handled for you. Edit or delete the triple-quoted string directly at the top of the method. Review the source, check the trust box and choose **Save** to persist the edit. The Inspector shows the first line in method lists and includes it in searches. Click the summary above the method source to read the full documentation.

### Live method checks

Both method editors show line numbers and check the draft after a half-second pause. The server uses the same Python method validator as Save. Checking a draft does not run, approve or store it. Click the red marker or message to jump to the first problem. Correct it to see the next problem or **Syntax OK**. Runtime errors and unresolved names can still occur when a valid method executes. Saving checks again, even when the live check is unavailable.

### Method indentation and Vim syntax

New methods use two spaces per level. Enter continues indentation and adds a level after a block header. Tab indents and Shift+Tab outdents. Both shortcuts work on selected lines.

The editor sends draft text to the local Webjects server, which runs Vim with user configuration and plugins disabled. The [Vim specification](webjects/webjects-python.vim) loads the installed Python syntax file and adds rules for receivers, constants, operators and delimiters. To customize it, edit this trusted local Vimscript file. The next highlight request reads it again. In Vim, source it in a Python buffer with `:source webjects/webjects-python.vim` from the project directory. The editor palette lives in [style.css](images/boot-002/style.css).

The updated runtime includes the Vim scripts. The server needs Vim with syntax and JSON support on its PATH. If Vim is unavailable, highlighting times out, or a method exceeds 128 KiB, editing continues in plain text. Highlighting does not run or approve the method.

### Create and delete fields and methods

Open **Inspect → application** and choose **New field**. Name it `greeting`, select **Text**, and enter `Hello`. Choose **Create field**. You can also create integer, float and Boolean fields.

Choose **New method** and name it `welcome`. Replace the generated function with the following code.

```python
def welcome(self):
  return self.greeting
```

Review and trust the source, then choose **Create method**. In the Workspace, use **Print it** on `application.welcome()`. New names must be public Python identifiers and cannot duplicate local or inherited names.

**Delete** appears beside removable definitions in the parent object. Check the name and location before confirming. Removing a class definition affects every object that inherits it. Inherited items must be removed at their declaring class. Essential starter definitions, references, list entries and account records cannot be deleted here. Export a backup before removing definitions you may need later.

## Install from source

Use Python 3.11 or newer. Run these commands from an empty parent folder. The runtime uses the sibling Pyrsisto checkout and the pinned [webject-image](https://github.com/stefan-c-kremer/webject-image) submodule.

```sh
git clone https://github.com/stefan-c-kremer/pyrsisto.git pyrsisto-repo
git -C pyrsisto-repo checkout --detach 5d27029389a77274edb86128eb69befdf9a64f90
git clone --recurse-submodules https://github.com/stefan-c-kremer/webjects.git
cd webjects
```

For an existing clone without the image, run `git submodule update --init` from this directory.

The [image catalogue](catalogue.json) names the original image **boot-000**. Its pinned source remains in `images/bootstrap/`. See the [bootstrap and distribution plan](BOOTSTRAP.md).

Install dependencies once in the Webjects directory on macOS or Linux.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
```

## Open the desktop

On macOS, double-click **Webjects.command**. For command-line use, activate the environment in each new shell.

```sh
. .venv/bin/activate
python3 -m webjects --open
```

The release includes [Pyrsisto](https://github.com/stefan-c-kremer/pyrsisto/tree/5d27029389a77274edb86128eb69befdf9a64f90). The development tree uses the sibling Pyrsisto checkout. The [image graph](https://github.com/stefan-c-kremer/webject-image/blob/975b0b9f957cdfcf7f5ec19ff5814d64286e82c9/bootstrap/image.json) records the tested revision. Omit `--open` to print the private launch URL without opening a window. Stop the server with Ctrl-C.

**Only run trusted code and images.** The Workspace has your Python process's full local permissions. Keep its launch URL private. The developer server listens on 127.0.0.1, verifies the origin and launch token, and delegates Python to a separate local process. This process is not a sandbox. Never expose this server through a tunnel, reverse proxy or public web application. Importing a text image with `--trust-image` authorizes its code for that local copy. Review the entire directory first.

## HTTPS

All network connections use HTTPS on 127.0.0.1. The TLS listener hands decrypted bytes to Waitress over a private Unix socket. One Waitress thread serializes desktop requests because they share an owner session store and a Python worker pipe. The current application is local-only.

The launcher generates a self-signed 180-day server certificate and key in `.working/.webjects-tls/` on first use. It never changes browser or system trust settings. Verify the certificate before trusting it for loopback use. To supply a trusted certificate with an IP subject alternative name for 127.0.0.1, use `--cert chain.pem --key private.key`. Replace expired certificates before use. Never share the private key or copy it into a distributed image.

## Owner sign-in

The first person with the private launch link chooses a username and sets the owner password (15–256 characters). Complete setup before sharing access to your computer. On later launches use the new private link and those credentials. Older password-only installations use the username `owner` with their existing password. A link alone cannot run Workspace events. Each sign-in grants full local Python access.

**Lock** ends the current session. Sessions expire after 15 minutes without a desktop request. Unsubmitted editor text is lost on lock or expiry. Restarting the server invalidates all sessions and the launch link.

## Image accounts

First registration installs a persistent `security` root, `User` and `Group` classes, and a User Manager dialog. The principal user retains the same object identity across restarts. A separate SQLite table inside `desktop.db` stores each salt and scrypt verifier by user object ID. Session tokens stay in memory. The database is unencrypted.

Click **Users** to list accounts, create an account in a group, or disable and re-enable other accounts. The principal owner and your own account cannot be disabled through the dialog. Disabling another owner revokes their sessions. Only owners have desktop access. Developers, editors and users are reserved for future applications. Anonymous is reserved for public access. This build provides no public routes for application content.

Webjects checks the enabled account, owner membership, and Pyrsisto grants on the root, desktop and Workspace for each event. User administration also requires a security write grant. The worker rechecks authorization in the event transaction. Once admitted, owners run unrestricted Python using the local database owner's connection. They can read private metadata, change permissions or access the host. Only give this role to trusted programmers.

### Migration and recovery

Stop older launchers before upgrading. When a legacy `desktop.owner` is present, the new launcher saves a private snapshot in `.pre-security/`, imports the existing verifier and username, verifies the committed account, then retires the active owner file. Only the stock evaluator is upgraded automatically. Custom evaluators can use `db.security` and `ctx.user`. Never open a claimed image with old runtime code.

Keep the backup private. To roll back, stop Webjects, preserve the current folder and restore the three matching backup files into a fresh owner-only directory. Launching that directory with the current runtime will migrate it again. Rollback restores the old credentials and data. Removing a verifier does not reopen registration.

## First session

1. Click **Do it** to run the example. The transcript lists the six Webject classes plus User and Group.
2. Select `classes.Button.render.source` and choose **Print it** to inspect the implementation currently used by both buttons.
3. Replace the editor text with `desktop.workspace.execute.text = "Run"` and click **Do it**. Restart the desktop in the same folder to see the changed caption.
4. To build a second tool, paste [the inspector example](examples/inspector.py) into the editor. Read its method, enable **Trust method edits** and run the whole block once. Type `workspace` in the new inspector's Name field and choose **Inspect**. The inspector remains available after a restart.

**Do it** executes statements. **Print it** evaluates an expression. Both use the selection if present. Use Command or Ctrl with Enter to execute, adding Shift to evaluate. Each evaluation starts with fresh Python locals. A successful run saves the full editor text and latest transcript. Unsubmitted edits live only in the tab.

| Workspace name | Meaning |
| --- | --- |
| `desktop`, `application`, `classes` | Persistent roots in the working database |
| `self` | Persistent Workspace panel |
| `Page`, `Panel`, `Button`, `TextArea`, `Container`, `Webject` | Persistent classes available by name |
| `security`, `currentUser` | Account directory and authenticated User. Try `list(security.groups.owners.members)` or `security.principalOwner.username` with Print it. |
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

## Download an image

Choose **Export** in the desktop toolbar. Give the ZIP a name and choose the audience. You need owner access and the security write grant.

- **Public template** lets anyone who installs a copy set up their own principal account using the local launcher.
- **Private transfer** asks for a temporary password (15–256 characters). Use a unique random password per recipient. Share it separately from the ZIP. The recipient must activate within seven days of export by choosing their own username and a different permanent password. A failed or expired activation does not open registration. Export a fresh copy if it expires.

Both downloads use a consistent snapshot of saved state. They remove the private security tree, all prior accounts, credentials and memberships, restore the starter Workspace and clear the transcript. Default group permissions are recreated with a new principal identity when the recipient sets up the image. Custom grants and external links to removed objects can block the export. **Clear application data** replaces all of `application` with an empty object, including any pages or configuration there. Leave it unchecked to transfer those objects.

**Review the archive before sharing.** The exporter cannot identify secrets embedded in Python, HTML, scripts or arbitrary objects. The ZIP is readable by anyone who has it. The private ZIP includes a salted verifier in `image.json`. The temporary password gates initial setup in the normal runtime. It cannot protect the archive against someone who can read or change its files. Each independent installation can activate once. Keep private transfers out of Git, and use an encrypted delivery channel. A ZIP is not a complete backup.

### Install a downloaded ZIP

On macOS, follow [Install a shared image](#install-a-shared-image-on-macos) above. For the command-line alternative, inspect the text and executable code before granting trust. From the current Webjects directory with your virtual environment active, use an unused working folder and the downloaded file path.

```sh
python3 -m webjects .working/received --import-image ~/Downloads/example-private.zip --trust-image
python3 -m webjects .working/received --open
```

The private launch link opens **Activate image** for a transfer or **Create owner account** for a public template. Activation consumes the temporary verifier in the same database transaction that creates the principal account. Later launches require the permanent credentials. The server still runs locally. Install only reviewed images from trusted authors.

## Save an image revision

First launch installs the text in `images/bootstrap/` into a new private `.working/` directory. Later launches reopen its `desktop.db` and local `desktop.approvals.json`. The Bootstrap Image remains unchanged. For an exact personal backup, stop the server and back up the database and approvals together in encrypted storage. Keep host TLS material separate.

For Git, export a dedicated subdirectory of your image repository. Keep the repository's `.git` outside that subdirectory. Review all changes before publishing. The commands below assume a sibling directory called `my-images`.

```sh
python3 -m webjects .working --export ../my-images/desktop
```

After editing in the Workspace, update that export with the following command. This replaces the previous export, including hand-edited methods. Commit or import those edits first.

```sh
python3 -m webjects .working --export ../my-images/desktop --update
```

Commit the entire exported directory. The default export substitutes the starter text and a fresh transcript for the personal Workspace contents. Use `--include-workspace` to retain them. Other object data, including any secrets embedded in code or application fields, is included. The text exporter strips the private security tree, account classes, password records, memberships and standard grants from a temporary snapshot. Importing this text requires fresh registration. Custom grants, references into the removed tree, service credentials, detached objects and unsupported schemas block export. Review the remaining data before sharing.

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

The optional browser test needs Playwright and Chrome. Tests use temporary copies. The [bootstrap plan](BOOTSTRAP.md) and [design notes](DESIGN.md) describe the larger system. This version implements a single vertical desktop and synchronous clicks. The public application server, restricted non-owner application access, multiple pages, general layout managers and async dialogs remain future work. The local bridge uses Pyrsisto internals for ordered fields, approvals and copying a small database into memory per interaction.

Run `python3 package_release.py` to build local distribution archives with the sibling Pyrsisto checkout and pinned Bootstrap Image.

## License

Licensed under the [Apache License 2.0](LICENSE).

## Welcome page editor

**boot-004** adds a classless welcome page and a private preview to the Inspector. **academic-002** derives from boot-004 and includes the course tools from academic-001. Select **Welcome page** to edit the heading and message. See [hosted publication and revision history](COURSE.md#welcome-page-publishing-in-academic-002). Existing personal desktops on Helpdesk keep their saved objects when the hosted runtime adds the welcome page.
