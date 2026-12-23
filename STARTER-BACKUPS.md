# Starter backups

The [image repository](https://github.com/stefan-c-kremer/webject-image) contains the original boot-000 in `bootstrap/` plus the versioned boot and academic directories. Webjects pins a reviewed Git commit through the `images` submodule. A recursive checkout reproduces that version. The [starter-backups branch](https://github.com/stefan-c-kremer/webject-image/commits/starter-backups/) records later development snapshots separately.

## Coverage

The backup reads the public starter text files in **this runtime checkout's images directory**. It includes saved changes to approved source paths even before you commit them. Each new snapshot contains the complete starter set. A run with identical content creates no commit. Changes reverted between runs are not captured.

Keep confidential data out of all starter files. The branch is public. Checks reject unrecognized paths, symbolic links, unexpected root fields, altered editor or transcript contents, binary data and some common credential patterns. These checks cannot detect every possible secret. New starters, new assets or changes to the editor defaults need a reviewed update on the image repository's main branch first.

The automatic job does not back up other clones, local installations, SQLite databases, student records, private workspaces, deployment secrets, ZIPs or runtime changes. Back up the live application separately. Snapshotting to a second branch does not protect against loss of the GitHub repository itself.

## Run manually

From a reviewed Webjects source checkout with Python 3.11+, recent Git, and noninteractive GitHub SSH access, run

```sh
python3 -B backup_starters.py
python3 -B backup_starters.py --publish
```

The first command checks the files and reports whether a snapshot is needed. The second pushes changed snapshots to the dedicated branch and confirms the remote revision. Neither changes main, the submodule pin, your working files or your staging area. An outdated submodule, missing remote branch or failed validation stops the backup. Review any differences before syncing. Never force-push a snapshot.

## Recover into a separate folder

Choose the desired commit on the backup branch and copy its full hash into the command below. Use an empty recovery directory outside your working tree.

```sh
git clone --branch starter-backups https://github.com/stefan-c-kremer/webject-image.git recovered-starters
git -C recovered-starters checkout --detach COMMIT_HASH
```

Review the recovered files before importing a starter. Image methods contain executable Python. The pinned version for a specific runtime release remains available through that release's submodule.
