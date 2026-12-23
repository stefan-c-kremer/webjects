# Extensions and special consideration in academic-006

## What carries over from Helpdesk

This comparison comes from a read-only review of source under `/srv/helpdesk`. It describes the code paths reviewed, without reading student records or inferring current university policy.

| Original Helpdesk | academic-006 |
| --- | --- |
| The student menu checks the sub-deliverable's enabled question types. Both default to enabled. An extension appears through the original due time. Special consideration remains available afterward if enabled. | Extensions apply to assignments. Special consideration can concern an assignment or the course. The new forms do not enforce the old availability window or per-item switches. |
| The extension form asks for hours and an explanation. | The student proposes a deadline in Guelph time. An instructor confirms the actual date and time. |
| The consideration form directs students to the Undergraduate Calendar and asks for medical, psychological or compassionate grounds and an explanation. It advises that only one request per assignment will be considered. | Students describe the impact and arrangement they need without a required health category. There is one active request per student, scope and type. A student may submit again after a decision or withdrawal. |
| The ordinary TA queue excludes these types. The broader overview and direct thread screens also admit GTA accounts. | Only the requester and instructors can access the request in the course interface. An instructor cannot decide their own request. |

### Requests and actual deadlines

- `Resources/load_student_content.html.py` lines 103–185 compare the current time to the original sub-deliverable deadline. The lookup of a personal due date is commented out. This is a menu restriction. The reviewed request handler does not independently enforce that cutoff.
- `modules/helpdesk.py` lines 1079–1107 and 1150–1207 collect the extra fields and save them in `ExtraInfo` alongside a sequenced `QandA` exchange. Students can edit an unanswered entry or close it. The one-request instruction appears in the form copy. I found no corresponding hard limit in that handler.
- `Resources/tickets.html.py`, `Resources/overview.html.py` and `Resources/show_thread.html.py` distinguish queue selection from individual thread access. The answer handlers record a reply. I found no automatic write from an answer into the extension table in the reviewed source.
- `util/mktables.py` defines a separate `Extensions` record keyed by login and assignment. In `AutoMarker/am.py` lines 463–475 the recorded `ExtraHours` replaces the default two-hour grace period. The marker uses that interval to select the Git revision at the adjusted cutoff. A recorded 24 hours therefore gives a cutoff 24 hours after the due date, not 26. The separate late-grade check in `get_grade` is inactive.

Webjects records an approval and displays its deadline. It does not write to the old marking database. Future submission and grading tools should read the approved deadline directly and define how it interacts with any grace period.

## Student workflow

1. Open an assignment and choose **Request an extension**. Propose a date and time in Guelph local time and describe the impact on the work. Use **Request special consideration** for a different arrangement, such as an alternate sitting. For a course-wide issue use the form above the assignments.
2. Drafts save privately. **Send request** places the request in the instructor queue. Only the requesting student and the offering's instructors can see the conversation through the course interface. Avoid diagnoses, medical records and identifying details about others.
3. Use **Update request** to revise a pending request or **Withdraw request** to remove it from review. A clarification request lets you answer in the same conversation. The timeline retains earlier messages and decisions.
4. Refresh to check the result. An approved extension shows **Your approved deadline** on that assignment. Asking again, withdrawing the new request or receiving a refusal does not cancel an earlier approval.

## Instructor workflow

Open **Awaiting review** to see pending requests oldest first by latest submission. Open a student's entry, then approve, decline or ask for clarification. Write the response and confirm the actual deadline when granting extra time. The date may differ from the proposed one. A clarification request moves out of the queue until the student responds. Decisions and outstanding clarifications remain under **Waiting for students and past decisions**.

An instructor cannot decide their own request, including with a combined student role. Current offering membership, actor, role and request version are checked before changes. Refresh after another reviewer or the student changes a request. The administrative activity log identifies the actor and target without copying the explanation. The private timeline holds the messages.

**Developer Mode → Request guide** opens the classless `application.requestGuide` object. Edit its heading or message, preview privately, then publish or restore a revision. The guide appears on signed-in student and instructor pages. Publishing guidance does not change permissions or deadlines.

## Compatibility and limits

Existing academic-005 extension objects stay in place. A legacy text decision is shown as an earlier decision without guessing a deadline or outcome. Old entries do not gain invented timestamps. A structured approval changes only the student's displayed deadline. Special consideration records an agreement for the instructor to implement separately. There are no automatic submission cutoffs, grade changes, email notifications, evidence uploads or sub-assignment rules in this release.

For automatic comparison use a local ISO deadline such as `2030-03-01T16:00`. New extension dates must be later than a comparable assignment deadline or a previous approved date. For free-text or timezone-qualified assignment deadlines, the instructor must check the proposed time against the displayed original.
