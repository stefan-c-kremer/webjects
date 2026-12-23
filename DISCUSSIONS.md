# Private questions and answers in academic-005

## What the original Helpdesk does

The original Helpdesk implements a private ticket conversation. The student chooses a deliverable, sometimes a sub-deliverable, and a question type. Staff answer from a queue. A student can follow up or close the question. I found no open student forum in this workflow.

| Original source under /srv/helpdesk | Behavior |
| --- | --- |
| `util/mktables.py`, `modules/helpdesk.py` | Threads identify the course, term, student, deliverable and question type. Ordered QandA records carry the message, time and responder. When the final message is an unanswered question, `student_questions` preloads its text and reuses its sequence. `update_q_and_a` replaces it and resets its timestamp. ExtraInfo stores additional fields. |
| `Resources/load_student_content.html.py`, `Resources/show_student_thread.html.py` | Available question types depend on configuration and deadlines. Students can read the exchange, supply details and close a question. |
| `Resources/tickets.html.py`, `Resources/show_thread.html.py` | Staff see eligible unanswered questions oldest first. Staff roles affect which types appear. A responder can take a ticket, release it, skip it or answer. The old system can email the student. |

## One pending question per topic

A topic belongs to a student in one course offering and combines the course or assignment with the question type. For example, a student can have one pending debugging question for Lab 1 and another for Lab 2. Changing the subject or choosing a different audience cannot create a second pending debugging question for Lab 1. When sub-assignments are supported, include that distinction too.

Select the same topic under **Ask a question** to open the existing conversation. **Update question** replaces the pending text and subject, keeps the message identity and previous exchanges, and moves the question to the back of the oldest-first queue. The update clears skips and leaves any active claim in place. Staff with an outdated view must refresh before answering. **Close question** removes the question from the queue if help is no longer needed.

Once staff answer, the student can post a follow-up. It becomes the only pending question for that topic. Reopen a closed conversation to continue with the same audience. To change audiences, first resolve or close the outstanding question. The new audience has its own conversation so earlier messages are never copied to a wider audience.

## Using the new site

1. Choose **Ask a question**. Select the course or an assignment, a type and the audience. Course scope describes the topic only.
2. **Teaching team** includes instructors and all TA roles in the current offering, including undergraduate TAs. **Instructors** excludes TAs. Grading requires instructors. The author always sees the thread. Membership follows current roles, so staff joining later can see earlier questions within their role.
3. Give the question a short subject and post it. Other students cannot browse, search or reply to it. There is no public posting option. Use instructors only for concerns involving a TA.
4. Staff can select **Staff queue**, claim a question for 15 minutes, release it, or skip it for themselves. A claim coordinates answers. It does not hide the thread from other eligible staff. Use **Refresh** to check for changes.
5. Choose a message under **Reply to**. The numbered conversation shows which message each response addresses. An answer resolves the pending question. A follow-up by the author returns it to the queue. The author and instructors can close and reopen it.

The server checks the offering, role, audience, parent message and thread version. A stale response requires a refresh. Drafts are private to the writer. Threads and messages use classless objects. Existing academic-004 assignment posts remain in storage. Only instructors and each post's author can read that post through the course interface. The old posting endpoint is disabled. An old unsent draft can be copied into a new question.

Developers can edit **Discussion guide** in the Object Inspector and preview and publish its heading and message independently. These fields change guidance only. They cannot expand the audience.

## Scope

There is no automatic publication, email notification, sub-deliverable routing or deadline-based filtering in this release. Use the separate extension workflow for deadline requests.

## Planned instructor-curated FAQ

Instructors will write and review a separate explanation for the class. Private threads, student identities and original wording stay out of the FAQ. Students will have no public posting or commenting route.
