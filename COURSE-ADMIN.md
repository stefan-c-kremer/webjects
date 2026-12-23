# Course administration in academic-004

## Review of the original Helpdesk

I reviewed the legacy source under `/srv/helpdesk` without reading live rosters. The schema below is the one defined in the setup scripts. No student data or grants were migrated.

| Original implementation | academic-004 |
| --- | --- |
| `util/createCourse.py` inserts an offering and separately collects instructor details. `util/createRole.py` grants one role at a time. | The manager can create a new offering and appoint an additional instructor together. The optional course contact is for display only. |
| `util/mktables.py` uses login, course, term and role as a composite key. `modules/helpdesk.py` combines those grants with ALL/ALL roles. | Each offering retains its own membership and combined roles. The founding instructor manages new offerings. Developer and publisher grants remain separate. There is no automatic translation of global privileges. |
| `Resources/users.html.py` permits instructors and super users to browse logins ordered by name. `modules/helpdesk.py` renders student and instructor records separately. | Instructors see one searchable roster with role and access filters. Read-only preview is limited to active non-instructors. |
| `Resources/receive_upload.html.py` restricts CSV uploads to super users, derives logins from email and replaces student records. | The site manager reviews the changes first. Import adds students or updates selected profile fields in one transaction. A subsequent roster change invalidates the review. |
| The original student table includes program, level, revision, preferred name and pronouns. | The import uses only the seven columns below. Additional columns, including Rev, are ignored. Inspect the preview for stale data before committing. Existing roles, submissions and other fields survive. |

## Instructor workflow

1. Sign in and select an offering. Use **Identify this offering** to give an unlabelled course a code and term. Codes and terms identify one offering permanently. Use **Create another offering** for another term. The site manager can enter an additional instructor login at creation. A new offering always starts with the manager as its protected founding instructor.
2. In **Course details**, update the title and optional instructor name and email shown to enrolled members. A contact change never creates an account.
3. Open **Course roster**. Filter by login, name, student ID, section, access or role. Use **Enrol a user** for individual grants. Select every role the user needs. **Edit roles** replaces their course roles. Instructors can grant instructor privileges. Nobody may change their own entry or the protected founder. Existing secondary offerings keep their original founder information.
4. **Disable access** keeps stored work and revokes the user's current university sessions. Other course memberships remain intact. Use **Enable access** to restore access to this offering.
5. Check **Recent course activity** for actor, time and changes. Imports log counts. The roster and uploaded profile fields stay out of student views.

## Reviewing a classlist

In an identified LDAP offering, the site manager opens **Import classlist**, selects a UTF-8 CSV file, and chooses **Review classlist**. Limit each file to 200 KB and 1,500 rows. The local fictional demo supports manual enrolment using its existing accounts. File imports require the LDAP course service.

```csv
Student ID,Last Name,First Name,Section,Course,Term,E-mail
0000001,Example,Sample,01,CIS*1500,W27,fictionalstudent@uoguelph.ca
```

Rows must match the selected code and term. The university email prefix must be the person's Central Login. LDAP verifies identities at sign-in and does not check the supplied classlist. Confirm the source of the roster before granting access.

Review every addition, profile update and skipped entry. Select **Confirm import** to apply the reviewed file. Duplicates or conflicting login and student ID pairs block the whole file. Resolve these in the source file. Staff without a student role and disabled accounts are skipped. Enrolled students with additional roles keep them. A missing row never removes a person. A dropped student needs an explicit access change.
