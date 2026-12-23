# Webjects · University course pilot

The intended host is `helpdesk.socs.uoguelph.ca` behind the University of Guelph VPN. Keep it VPN-only. The Webjects [developer mode design](DESIGN.md#developer-mode-on-a-hosted-image) uses the same HTTPS site and university login as students. Developer Mode requires a private workspace worker and explicit site membership. The SSH tunnel for the legacy Helpdesk is independent of Webjects sign-in.

See the [Server Administration guide](ADMINISTRATION.md), the [academic-006 request guide](REQUESTS.md), the [academic-005 private questions guide](DISCUSSIONS.md) and the [academic-004 administration guide and original Helpdesk comparison](COURSE-ADMIN.md).

## Review on this Mac

Use fictional data. Open **Webjects Images.command**, select **Start from academic-006**, install a separate copy and create its private desktop owner. The owner account is for authoring only. The new image needs the updated runtime.

1. Choose **Course**, enter a title and choose **Create test course**. Four private links open distinct fictional roles. Keep the links private. They expire when that launcher stops.
2. Open **Instructor**, choose **Post assignment**, and specify a due date including the time zone.
3. Open **Student** in its own tab. Submit a text answer and post a question. Choose the teaching team or instructors only. Other students cannot see your question. Use **Request an extension** to propose a deadline or **Request special consideration** to seek another arrangement. Leave out medical records and sensitive personal details.
4. Open **TA**, view **Submissions** and return a grade and feedback. Refresh the student's tab and open **My submission and feedback**. Compare with **Second student**. Only instructors can decide extension requests. Save drafts before refreshing.

5. From **Instructor → Course roster**, use **Edit roles** to combine roles. Try **View as sample-student**. Review the read-only banner, then choose **Return to my account**. Review **Recent course activity**.
6. Use **Identify this offering** to give the initial course a code and term, for example CIS*1500 and F26. Use **Create another offering** to start W27. The selector appears once you belong to two offerings. Enroll sample-student in the new offering and refresh that student's tab. Check that work and privileges from F26 stay in F26.

## Membership and authorization

| Capability | Student | Undergraduate TA | Graduate TA or existing TA | Instructor |
|---|---|---|---|---|
| Read assignments and ask staff questions | Yes | Yes | Yes | Yes |
| Submit work and see own feedback | Yes | — | — | — |
| See all submissions and grade others | — | — | Yes | Yes |
| View extension and consideration requests | Own | — | — | All |
| Decide others' requests and post assignments | — | — | — | Yes |
| Manage this roster and preview enrolled non-instructors | — | — | — | Yes |

Roles combine within one offering. Nobody may grade their own submission or decide their own request. Granting a student a grading role gives visibility into classmates' work. Confirm conflicts of interest and TA responsibilities before granting roles. Instructors can appoint other instructors. They cannot edit their own roles or disable themselves. The founding instructor is protected on the initial roster and can create offerings. New offerings start with the creator as protected founding instructor and optionally one additional instructor. Roles persist until explicitly changed or disabled. Calendar changes never automatically end access.

Preview returns one filtered read-only view. It leaves the session identity unchanged and records the instructor, target and time. The interface disables edits and returns to the real account on exit or reload. Course activity shows the latest 30 administrative, preview, grading and extension-decision events. Prior grade and feedback versions are retained in the private course store. There is no grade-history viewer yet.

Older stores keep their original roster and work. Take an offline backup first. For a legacy database without a founding instructor, designate an existing enabled instructor once with the service stopped using `python -m webjects.course private/course.db --assign-manager USERNAME`. For a legacy demo, use its course-demo.db and sample-instructor. Existing TA records retain grading access. Review every role before a live pilot.

Submissions are timestamped in UTC and limited to one text response per student per assignment. Approved extensions display a personal deadline. Deadlines are informational. No file uploads, automatic cutoffs, notifications or appeals are included yet. Discussion displays the enrolled identifier. Verify its suitability before using real identities.

The local simulator uses `course-demo.db` beside the image database. The server rejects demo databases. The server ZIP includes the protected Desktop and Inspector assets. It omits the simulator and Library. Course data is stored in a separate private Pyrsisto store with classless objects. Never put that store under a web document root. Image rollback and image ZIPs do not include it. Test an offline backup and isolated restoration before using any live data.

## VPN-only deployment with direct LDAP

The **academic-001** course server supports two separate authentication modes. This section covers direct LDAP. The alternative gateway setup is below. An LDAP course requires users to enter Central Login credentials on its own HTTPS page. Confirm institutional approval for direct password handling before live use. The editor, demo and website downloads never need university credentials.

Unpack the **updated Webjects-Server.zip** under a dedicated account outside a document root. The server package needs Python 3.11 or newer and python-ldap built for that interpreter. On Linux, building python-ldap may require OpenLDAP, SASL and Python development files. The existing helpdesk system Python 3.9 installation is insufficient for the application. The LDAP adapter itself passed a strict, anonymous TLS check using the existing system CA bundle on helpdesk. No administrator change was needed for that check.

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements-ldap.txt
mkdir -m 700 private
.venv/bin/python -m webjects.course private/course.db --init --auth ldap
.venv/bin/python -m webjects.course private/course.db --auth ldap \
  --origin https://helpdesk.socs.uoguelph.ca --port 8443 \
  --cert /path/to/backend-chain.pem --key /path/to/backend.key
```

Use an approved dedicated browser origin and set the first instructor by their exact Central Login username, without an email domain. Enroll other users from **Course roster**. Course creation records the authentication mode. A gateway or demo database cannot be switched to LDAP by changing launch options. Never pass a password on the command line.

The listener stays on loopback. Configure a VPN-only HTTPS reverse proxy to preserve Host and Origin and verify the backend TLS certificate. Do not replace an existing helpdesk application, share the origin with other applications, forward desktop ports, or log request bodies, cookies or credentials. The server does not trust gateway identity headers in LDAP mode.

The directory endpoint is `ldaps://directory.uoguelph.ca:636`. The adapter requires certificate and hostname verification with `/etc/ssl/certs/ca-certificates.crt` by default. Use `--ldap-ca /path/to/trusted-bundle.pem` to select a different trusted bundle. The HTTPS certificate for the course listener is separate. Directory failure does not grant access. Webjects stores the roster and roles, never directory passwords. Sessions use an HTTPS-only, HttpOnly cookie and expire after 30 minutes idle or 8 hours total. Signing out revokes the current token. Disabling an enrollment revokes all current LDAP sessions for that identity. They can sign in again to any remaining active offerings. Pre-enroll TAs and instructors by their verified Central Login usernames. Unenrolled users cannot self-register or promote themselves.

### Session storage and capacity

Run one course service per store under a private account, with a private parent directory. The adjacent `course.db.security.db` SQLite file holds token digests, session times, rate-limit state and an operational log of issued sessions, rejected binds, directory failures, logout and revocation. Each event records time, enrolled username and outcome. Events older than seven days are purged at the next logged event. Review retention before deployment. Keep it during ordinary restarts. Exclude it and its journal files from copies, backups, transfers and rollbacks. For restoration, stop the service and start with a fresh security file to invalidate older logins. Keep the system clock accurate. A browser still needs its session cookie.

The LDAP service uses eight Waitress threads with at most four concurrent sign-ins. It serializes course store access and releases storage locks before directory calls. Five attempts per enrolled identity and a configurable total of 360 binds per rolling minute are pilot defaults. Set `--ldap-budget N` to an approved limit. Requests above capacity can receive HTTP 429. A directory outage produces 503. Confirm limits and latency with the university before a class-sized rollout. Coordinate rate limits across services if operating separate stores.

The browser warns five minutes before expiry. **Continue session** renews idle time within the eight-hour limit. A status check does not renew a session. Signing out clears views in other open tabs using BroadcastChannel in supported browsers. Automatic expiry locks the page. The demo and gateway do not use the LDAP timers.

## Private course drafts

The updated course runtime saves text in a private Pyrsisto object under the author's enrollment about every two seconds while editing. It also offers **Save draft** and **Discard draft**. Wait for **Saved at** before closing the page. Acknowledged drafts survive signing out, restarting the service and changing computers. Reopen the same offering as the same user. Unconfirmed edits can still be lost on closing the page or a network failure. If a session expires, the same tab can also recover recent unsaved text after reauthentication.

This applies to assignment instructions, student work, discussions, extension requests, grading feedback and extension decisions. Saving is separate from submitting, posting or returning feedback. A successful final action clears that draft in the same transaction. Autosave does not renew an LDAP session. If two tabs change the same draft, copy any conflicting edits before refreshing. An obsolete grade version or closed request will no longer restore into a form.

Only the author can retrieve drafts through the course interface. **View as** omits them. Drafts remain in the course database and its backups, separate from portable images. Protect backups accordingly. The simulator shares fictional identities with anyone holding the corresponding test links.

## Alternative deployment with an SSO gateway

Gateway mode requires university single sign-on. The SSO gateway mode accepts no password or demo login. The current integration point assumes a same-host reverse proxy authenticated through the university's SSO service. This arrangement still needs confirmation from the server administrator and CCS. The server has not been enrolled with the university or deployed.

1. Confirm the VPN restriction for IPv4 and IPv6, the authorized HTTPS hostname, and whether an existing application already uses the host's root path. The pilot expects a dedicated origin. Do not replace an existing helpdesk site. A separate approved VPN-only hostname can be used.
2. Confirm the SSO gateway's protocol, stable identifier, logout and session expiry behavior, and approval process with [CCS Web Access Management](https://www.uoguelph.ca/ccs/service-keywords/single-sign). The gateway must authenticate every course request including API, HTML and asset requests, remove incoming `X-Webjects-Subject` values and set exactly one from the verified identity. Do not trust browser-supplied identity or role headers. Use an approved non-sensitive stable identifier of up to 128 ASCII characters. The local roster maps exact identifiers to course roles. No automatic enrollment is performed.
3. Use a dedicated proxy client certificate and a CA trusted solely for that proxy. The backend binds to 127.0.0.1 and requires mutual TLS. The proxy must verify the upstream server certificate and preserve the original Host and Origin. Never forward Library or developer desktop ports. Do not expose a second path to the backend or send credentials in URLs. Avoid logging request bodies or private content.
4. After the host and SSO integration are approved, unpack the server ZIP under an unprivileged service account on the Unix host. Keep code, data and keys outside document roots. Substitute the actual approved origin and certificate paths below. Never use a student's or instructor's SSO password for setup.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
mkdir -m 700 private
.venv/bin/python -m webjects.course private/course.db --init
.venv/bin/python -m webjects.course private/course.db \
  --origin https://helpdesk.socs.uoguelph.ca --port 8443 \
  --cert /path/to/backend-chain.pem --key /path/to/backend.key \
  --gateway-ca /path/to/dedicated-gateway-client-ca.pem
```

Initialization prompts for the course title and first instructor's exact university identifier offline. Sign in through the gateway and use **Course roster** to enroll each student, TA or other instructor. Disable access to revoke future requests. The gateway handles logout and session expiry. Do not leave confidential pages open on a shared computer.

5. Before live use, test authorized and unauthorized roles through the actual VPN and gateway with test identities. Have the university review the privacy and retention model, grading integrity, accessibility, backup and recovery, logging, service supervision and load. DNS, firewall, SSO registration, certificate renewal and proxy configuration have not been changed by this package.

## Separate information pages

**Website** stores pages under `application.website`. Use **New page** to add a syllabus or announcements. Additional pages start as drafts. Enable **Include in the visitor site** on the pages to publish. **Preview site** creates a local visitor snapshot. Open the HTTPS link and preview again after editing. **Download website** generates a ZIP of only the selected HTML pages and stylesheet. It contains no course portal. Review the included pages before distributing them.

An ordinary image ZIP can contain drafts, application data and executable code. Never deploy it as web content. The separate visitor service serves only a generated website ZIP. It has no authentication. Keep it behind the VPN and an appropriate gateway if enabled. Run on loopback for review.

```sh
.venv/bin/python -m webjects.website website.zip --port 8444
```

Both services use the desktop's HTTPS and Waitress transport. Only gateway mode requires a dedicated gateway client certificate.


## Developer Mode

The course image stores site-wide membership under `db.security.groups.developers.members`. An operator grants or revokes an exact LDAP username using `python -m webjects.developer /data/course.db grant USERNAME` or `revoke` while the service is stopped. The command invalidates that user's existing LDAP sessions. Never infer this grant from the course roster. Each deployment starts with no developer. Never include a live store or its membership in a starter ZIP.

Run a separate, resource-limited worker for each trusted developer. The server option `--workspaces /bridge` selects a read-only parent directory containing one private subdirectory per username. Mount only that developer's subdirectory at /link in their worker. Launch `python -B -m webjects.desktop_worker USERNAME /workspace/image /link` without a network, course store, TLS keys, credentials or Docker socket. The personal academic-001 working image persists under /workspace/image. Granting this role permits arbitrary Python in that workspace. Only grant it to trusted developers.

Sign in through the normal course page. **Developer Mode** opens the Desktop. **Inspect workspace** supports edits to your personal development image. **Live image** reads current offering metadata, assignment descriptions and developer membership from the server image. It excludes submissions, grades, rosters, drafts and sessions. Workspace edits do not automatically publish or modify the running course application. **Course** returns to the ordinary view. **Sign out** ends the shared session. The server checks current membership on each request, including direct asset requests, and denies developer requests during a user preview.

## Welcome page publishing in academic-002

On a hosted site, open **Developer Mode → Welcome page** to inspect the private classless object `application.welcomePage`. Click the value of **heading** or **message** and save. Use **Preview privately** to compare the two saved fields with the current live content. A publisher can choose **Publish to live site** and confirm. A fresh visit to the sign-in page shows the published text above the login form. The form and its credential handling stay fixed. No other objects, code or credentials are published. The signed-in course dashboard stays unchanged.

**Earlier revisions** lists up to 19 previous versions. Restoring one creates a new revision and leaves the private draft intact. A preview expires if anyone publishes a change before you confirm. Reopen the preview and compare again. The private image persists independently and does not synchronize with later publications.

The hosted service checks both developers and publishers in the live image. An operator can call `welcome.grant(db, name)` inside a stopped course store transaction for an existing developer. Revoke publishing by deleting that name from `db.security.groups.publishers.members`. Invalidate existing sessions on privilege changes. Developer revocation removes publishing permission. Local starter installations support private preview only.

## Publishing site content with academic-003

Open **Cookie disclosure** in Developer Mode or inspect `application.cookieDisclosure`. Edit the short summary, expandable heading and message. Save the fields, then select **Preview privately**. Only a publisher can confirm **Publish to live site**. After a reload, visitors see the disclosure on the sign-in form and signed-in users see it in the footer. Use **Earlier revisions** to restore published text. The welcome page and cookie disclosure each have their own history. Keep the wording consistent with the actual session settings. Editing text cannot change authentication, cookie attributes or timeouts.

The classless objects originate in boot-005. The academic fork supplies the existing Helpdesk wording. When the hosted release starts, it adds missing content objects to the live store and private desktops without replacing existing objects. The local Image Library supports private preview. Publishing requires a hosted developer session and publisher membership.
