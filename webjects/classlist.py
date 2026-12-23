"""Review a Guelph classlist against one offering. No uploads are kept on disk."""
import csv
from io import StringIO
import hashlib
import json

from .directory import UID

COLUMNS = {"Student ID":"studentID", "First Name":"firstName", "Last Name":"lastName",
           "Section":"section", "E-mail":"email"}
REQUIRED = set(COLUMNS) | {"Course", "Term"}


def profile(user):
    return {key:user.get(key,"") for key in COLUMNS.values()}


def plan(course, source, roles):
    if not course.get("term"):
        raise ValueError("Set the course code and term before importing a classlist.")
    if type(source) is not str or not source or len(source.encode()) > 200000:
        raise ValueError("Choose a UTF-8 CSV file up to 200 KB.")
    rows = csv.DictReader(StringIO(source.lstrip("\ufeff"),newline=""), strict=True)
    try:
        headers = [h.strip() for h in rows.fieldnames or ()]
        if len(headers)!=len(set(headers)) or not REQUIRED.issubset(headers):
            raise ValueError("Use unique column names including " + ", ".join(sorted(REQUIRED)) + ".")
        rows.fieldnames = headers
        identities = {user.studentID:login for login in course.users
                      if (user:=course.users[login]).get("studentID")}
        seen = set()
        seen_ids = set()
        changes = []
        for record in rows:
            prefix = f"Line {rows.line_num} · "
            if len(changes)>=1500 or None in record or None in record.values():
                raise ValueError(prefix+"Check the column count and limit imports to 1,500 students.")
            fields = {k:v.strip() for k,v in record.items()}
            if (fields["Course"].upper(),fields["Term"].upper()) != (course.code,course.term):
                raise ValueError(prefix+"The course or term does not match this offering.")
            student = {key:fields[col] for col,key in COLUMNS.items()}
            student["email"] = student["email"].lower()
            login,_,domain = student["email"].partition("@")
            number = student["studentID"]
            if (domain!="uoguelph.ca" or not UID.fullmatch(login) or
                    not number.isascii() or not number.isdecimal() or len(number)>20):
                raise ValueError(prefix+"Check the student ID and @uoguelph.ca email.")
            if (not student["lastName"] or not student["firstName"] or
                    any(len(v)>128 or not v.isprintable() for v in student.values() if v)):
                raise ValueError(prefix+"Check names and section. Use up to 128 printable characters.")
            if login in seen or number in seen_ids:
                raise ValueError(prefix+"Duplicate login or student ID. Review the file before importing.")
            seen.add(login)
            seen_ids.add(number)
            if identities.get(number,login)!=login:
                raise ValueError(prefix+"Student ID belongs to a different login.")
            status = "Add"
            if login in course.users:
                user = course.users[login]
                if user.get("studentID",number)!=number:
                    raise ValueError(prefix+"Login belongs to a different student ID.")
                if not user.enabled:
                    status = "Skip disabled"
                elif "student" not in roles(user):
                    status = "Skip staff"
                elif profile(user)==student:
                    status = "Unchanged"
                else:
                    status = "Update profile"
            changes.append(dict(name=login,status=status,**student))
    except csv.Error as error:
        raise ValueError(f"Invalid CSV near line {rows.line_num}.") from error
    if not changes:
        raise ValueError("No students found in the file.")
    revision = hashlib.sha256(json.dumps([course._id,course.get("adminVersion",0),changes],
                                          sort_keys=True).encode()).hexdigest()
    return dict(rows=changes,revision=revision)


def apply(db,course,data,roles,account):
    review = plan(course,data.get("csv"),roles)
    if data.get("revision")!=review["revision"]:
        raise ValueError("The roster or file changed. Review the classlist again.")
    added = updated = 0
    for row in review["rows"]:
        login = row["name"]
        if row["status"]=="Add":
            account(db,course,login,"student")
            added += 1
        elif row["status"]=="Update profile":
            updated += 1
        else:
            continue
        user = course.users[login]
        for key in COLUMNS.values():
            user[key] = row[key]
    return f"{added} added, {updated} updated, {len(review['rows'])-added-updated} left unchanged"
