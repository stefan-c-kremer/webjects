# Server Administration in boot-006

Open **Server Administration** in the desktop toolbar. The same panel ships in academic-006 through its boot-006 parent. No server address, credentials or administrator memberships travel with a starter.

## Local desktop

An image owner with account management permission can see the local image name, database size and HTTPS status. **Create backup** saves a consistent SQLite copy and its method approvals under the library's hidden `.backups` folder. The panel shows the saved path. These copies contain account data. Keep them private. Use the Image Library for local starter installation and upgrades.

A local desktop has no connection to Helpdesk. It cannot operate the university server. Older boot-005 copies can upgrade in the Image Library if their shipped interface and system methods are unchanged.

## Hosted desktop

Sign in through the ordinary course page. Open **Developer Mode → Server Administration**. The live image must grant both developer and server administrator membership. Publishing rights, instructor access and a private workspace do not confer server access. A read-only user preview cannot perform administration.

| Tab | Actions |
| --- | --- |
| Overview | Check the active release, website and workspace services, restart both, and review the recent operation history. |
| Releases | Install a pre-approved starter and runtime bundle, or roll back to the previous approved release. Rollback keeps current data. |
| Backups | Back up the live application database and restore a verified copy from the same release. |
| Logs | Review recent systemd service events. Student content, application output and authentication logs are excluded. |
| Source | Read text snapshots that a host operator has reviewed and published. There is no general filesystem browser. |

A maintenance confirmation expires after five minutes or when the overview is refreshed. Only one operation can run at a time. An accepted job continues outside the web process. During restarts the browser may disconnect. Reopen the panel and check **Recent operations** before retrying.

An installation replaces the runtime and bundled starter assets. It preserves the live application database. A release must support the existing database and private workspace format. A switch or restore takes a recovery copy first. If service startup or the HTTPS and workspace checks fail, the supervisor attempts to restore the preceding services and recovery data. A machine failure or failed recovery can still require SSH.

Restoring replaces the application database including content, submissions, roles and administrator permissions. Sessions are invalidated. It excludes private developer workspaces, certificates, the LDAP session store and the host release catalogue. Backups stay on the same host. Arrange independent off-host backups separately.

## One-time setup on Helpdesk

From the verified academic-005 installation, run **deployment/Install Server Administration.command**. This single launcher installs academic-006 and its private workspace worker, installs the separate systemd supervisor, grants the existing developer `skremer` server administration rights and ends that user's current sessions. Use the SSH and sudo prompts in Terminal. The launcher waits for Return before closing. The ordinary **Install Requests.command** installs academic-006 alone.

The supervisor setup follows the academic-006 health check. If setup fails after activation, the site may already be running academic-006. Check the active version and supervisor before retrying. The normal SSH recovery procedure remains independent.

The course process authenticates the user and checks the live groups on every request. The supervisor checks the connecting Linux UID and process ID against the active course container. The private workspace only mounts its individual socket directory. The website receives no Docker socket, SSH key or sudo password. Browser input cannot supply executable commands, Docker arguments or filesystem paths.

## Operator reference

The supervisor is installed as `webjects-administration.service`. Its files and append-only operation history live under `/srv/webjects/administration`. Managed backups live under `/srv/webjects/backups/managed`. The supervisor uses `/srv/webjects/bridge/administration.sock` and the deployment lock shared with the SSH installer. The packaged supervisor targets the current Helpdesk service names, volumes and HTTPS host. Other sites must configure a corresponding service adapter.

The initial catalogue lists only the installed release. A trusted host operator or a separate deployment pipeline must stage and approve each additional compatible Docker image. Use a unique release name and the full immutable local image ID after reviewing the build. For example, with the approved name and ID in shell variables, run on the host

```sh
sudo python3 -I -B /srv/webjects/administration/supervisor.py approve "$release" "$image_id"
```

Only approved bundles can be activated through the panel. Keep older image IDs available for rollback. The panel does not upload untrusted ZIPs or automatically pull images.

To publish a read-only source snapshot, place a reviewed UTF-8 copy under `/srv/webjects/administration/sources` as root. Use a short filename such as `helpdesk.py` or `student_content.py` with a single .py, .js, .html, .css or .txt suffix. Use mode 0600. Each copy is limited to 120,000 bytes. Exclude credentials, personal records and confidential settings. Symlinks and group- or world-writable files are excluded. The browser displays the snapshot as plain text.

Only an operator can grant or revoke server administration. For an existing developer with a configured workspace, use one of these commands on the host. Both invalidate that user's sessions.

```sh
docker exec webjects-course python -B -m webjects.developer /data/course.db grant-admin USERNAME
docker exec webjects-course python -B -m webjects.developer /data/course.db revoke-admin USERNAME
```

Revoking developer access also removes the server administrator grant. Re-enabling developer access alone does not restore it.
