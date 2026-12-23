# Helpdesk on the university VPN

The target for Webjects is [HTTPS on port 443](https://helpdesk.socs.uoguelph.ca/). The original Apache application listens on 127.0.0.1 port 8443 after cutover. Port 80 retains its HTTPS redirect. No VPN firewall exception for 8443 is needed.

## Upgrade from academic-005

For the combined academic-006 and Server Administration installation, see the [setup and recovery guide](../ADMINISTRATION.md). This option enables the management service and grants skremer the separate server administrator role.

## Switch the existing installation

Run **Switch to Webjects.command** on the Mac and authenticate in Terminal. This uses the existing helpdesk SSH alias, installed Docker image, course database under /srv/webjects/course and original Apache backups. Quit any earlier Legacy Helpdesk launcher first so the local tunnel port is available.

The launcher tests Webjects locally on the server and checks the old application through an SSH tunnel. It switches 443 automatically if these checks pass. Check the final Terminal status before assuming the change is live. If a check fails during the port change, the script attempts to restore Apache. **Helpdesk Ports.command** option 2 also restores the original listeners and stops Webjects. This leaves course data in place.

## Open the old application after cutover

Run **Legacy Helpdesk.command**. It opens a separate temporary Chrome profile so the two applications do not share the browser cookie store. Use the supplied browser window and append any existing course path to the address. An empty list at the root means no courses were listed for the selected term. The launcher directs the university hostname on port 8443 to a loopback-only SSH forward and keeps normal certificate checks enabled. Quit that Chrome instance to end the tunnel.

The loopback binding prevents direct network connections to the legacy listener. Other users with local access to the server or permission to establish SSH forwards may still reach it. Existing application-level authentication remains in place.

## Helpdesk storage

Keep persistent Webjects data on local storage under `/srv/webjects`. The course image lives in `course/course.db`, session state in `course/course.db.security.db`, and private desktops in `workspaces/<username>/image/desktop.db`. Preserve each desktop’s approval file alongside its database. New deployment backups go in the root-only `backups` directory. The original Apache rollback copy may still be in `/var/backups/webjects-before-443`.

The SSH account does not need a home directory for Webjects. SSH can warn before the remote command starts. Docker builds use a disposable private directory for client settings. SSH control sockets on the Mac are local to the operator.
