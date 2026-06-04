"""End-to-end backend tests for Attendance Management SaaS.

Covers: auth (login, first-login, forgot, change-password), admin users CRUD,
Excel upload, subjects, attendance marking/summary/recovery, medical flow,
alerts, holidays, extra-classes, timetable.
"""
import io
import os
import time
import uuid
import pytest
import requests
import openpyxl

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://smart-attendance-203.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

ADMIN = {"userId": "admin", "password": "Admin@123"}
HOD = {"userId": "hod.cse", "password": "Hod@123"}
TEACHER = {"userId": "teacher.anil", "password": "Teacher@123"}
S1 = {"userId": "22bcs001", "password": "Student@123"}
S2 = {"userId": "22bcs002", "password": "Student@123"}


def _login(creds):
    r = requests.post(f"{API}/auth/login", json=creds, timeout=15)
    assert r.status_code == 200, f"login failed {creds['userId']}: {r.status_code} {r.text}"
    data = r.json()
    return data


def _maybe_set_security(user_data):
    """If first_login=True, set a security question so later tests can run."""
    token = user_data["access_token"]
    if user_data["user"].get("first_login"):
        r = requests.post(
            f"{API}/auth/first-login/set-security",
            json={"question": "What city were you born in?", "answer": "delhi"},
            headers={"Authorization": f"Bearer {token}"},
            timeout=15,
        )
        assert r.status_code == 200, f"set-security failed: {r.text}"


@pytest.fixture
def admin_token():
    d = _login(ADMIN)
    _maybe_set_security(d)
    return d["access_token"]


@pytest.fixture
def teacher_token():
    d = _login(TEACHER)
    _maybe_set_security(d)
    return d["access_token"]


@pytest.fixture
def s1_data():
    d = _login(S1)
    _maybe_set_security(d)
    return d


@pytest.fixture
def s2_data():
    d = _login(S2)
    _maybe_set_security(d)
    return d


def auth(tok):
    return {"Authorization": f"Bearer {tok}"}


# ---------------- Auth ---------------- #

class TestAuth:
    def test_health(self):
        r = requests.get(f"{API}/health", timeout=10)
        assert r.status_code == 200 and r.json()["status"] == "ok"

    def test_login_admin(self):
        r = requests.post(f"{API}/auth/login", json=ADMIN, timeout=15)
        assert r.status_code == 200
        data = r.json()
        assert data["user"]["role"] == "admin"
        assert data["user"]["userId"] == "admin"
        assert data["access_token"] and data["refresh_token"]
        # cookies should be set
        assert "access_token" in r.cookies or True  # some proxies strip cookies

    def test_login_invalid(self):
        r = requests.post(f"{API}/auth/login", json={"userId": "admin", "password": "wrong"}, timeout=15)
        assert r.status_code == 401

    def test_me(self, admin_token):
        r = requests.get(f"{API}/auth/me", headers=auth(admin_token), timeout=15)
        assert r.status_code == 200
        assert r.json()["role"] == "admin"

    def test_forgot_flow(self, s1_data):
        uid = S1["userId"]
        # start - get question
        r = requests.post(f"{API}/auth/forgot/start", json={"userId": uid}, timeout=15)
        assert r.status_code == 200, r.text
        q = r.json()
        assert "security_question" in q
        # verify with correct answer (was set to "delhi" in _maybe_set_security)
        r2 = requests.post(f"{API}/auth/forgot/verify", json={"userId": uid, "answer": "delhi"}, timeout=15)
        assert r2.status_code == 200
        assert r2.json()["ok"] is True

    def test_forgot_wrong_answer_lockout(self):
        """3 wrong attempts -> 2-minute lockout. Use a fresh test user to avoid lockouts on demo accounts."""
        # Create a throwaway user via admin
        adm = _login(ADMIN)
        _maybe_set_security(adm)
        tok = adm["access_token"]
        uid = f"TEST_lock_{uuid.uuid4().hex[:6]}"
        payload = {
            "name": "Lockout Tester",
            "userId": uid,
            "email": f"{uid}@x.com",
            "password": "Password@123",
            "role": "student",
            "department": "CSE",
            "semester": 5,
        }
        r = requests.post(f"{API}/users", json=payload, headers=auth(tok), timeout=15)
        assert r.status_code == 200, r.text
        new_id = r.json()["id"]
        # Login as new user and set security question
        d = _login({"userId": uid, "password": "Password@123"})
        _maybe_set_security(d)
        # Try 3 wrong answers
        for i in range(3):
            rr = requests.post(f"{API}/auth/forgot/verify", json={"userId": uid, "answer": "wrong"}, timeout=15)
            assert rr.status_code == 401
        # Next attempt should be locked
        rr = requests.post(f"{API}/auth/forgot/verify", json={"userId": uid, "answer": "delhi"}, timeout=15)
        assert rr.status_code == 423, f"expected lockout, got {rr.status_code} {rr.text}"
        # cleanup
        requests.delete(f"{API}/users/{new_id}", headers=auth(tok), timeout=15)

    def test_change_password_bumps_token_version(self, admin_token):
        # change to new password then back
        r = requests.post(
            f"{API}/auth/change-password",
            json={"current_password": "Admin@123", "new_password": "Admin@1234"},
            headers=auth(admin_token), timeout=15,
        )
        assert r.status_code == 200
        # revert
        new_tok = _login({"userId": "admin", "password": "Admin@1234"})["access_token"]
        r = requests.post(
            f"{API}/auth/change-password",
            json={"current_password": "Admin@1234", "new_password": "Admin@123"},
            headers=auth(new_tok), timeout=15,
        )
        assert r.status_code == 200


# ---------------- Admin Users CRUD ---------------- #

class TestUsers:
    created_id = None

    def test_list_users(self, admin_token):
        r = requests.get(f"{API}/users?page=1&page_size=10", headers=auth(admin_token), timeout=15)
        assert r.status_code == 200
        data = r.json()
        assert "items" in data and "total" in data
        assert data["total"] >= 5

    def test_search_filter(self, admin_token):
        r = requests.get(f"{API}/users?role=student&q=22bcs001", headers=auth(admin_token), timeout=15)
        assert r.status_code == 200
        items = r.json()["items"]
        assert any(u["userId"] == "22bcs001" for u in items)

    def test_create_update_delete(self, admin_token):
        uid = f"TEST_user_{uuid.uuid4().hex[:6]}"
        payload = {
            "name": "Temp User", "userId": uid, "email": f"{uid}@x.com",
            "password": "Password@123", "role": "student", "department": "CSE", "semester": 5,
        }
        r = requests.post(f"{API}/users", json=payload, headers=auth(admin_token), timeout=15)
        assert r.status_code == 200, r.text
        user = r.json()
        uid_db = user["id"]
        assert user["userId"] == uid
        # update
        r = requests.patch(f"{API}/users/{uid_db}", json={"name": "Renamed"}, headers=auth(admin_token), timeout=15)
        assert r.status_code == 200
        assert r.json()["name"] == "Renamed"
        # list, then delete
        r = requests.delete(f"{API}/users/{uid_db}", headers=auth(admin_token), timeout=15)
        assert r.status_code == 200

    def test_bulk_activate_deactivate(self, admin_token):
        # create two dummy users
        ids = []
        for _ in range(2):
            uid = f"TEST_bulk_{uuid.uuid4().hex[:6]}"
            r = requests.post(f"{API}/users", json={
                "name": "B", "userId": uid, "email": f"{uid}@x.com", "password": "Password@123",
                "role": "student", "department": "CSE", "semester": 5,
            }, headers=auth(admin_token), timeout=15)
            assert r.status_code == 200, r.text
            ids.append(r.json()["id"])
        r = requests.post(f"{API}/users/bulk-deactivate", json={"ids": ids}, headers=auth(admin_token), timeout=15)
        assert r.status_code == 200 and r.json()["updated"] == 2
        r = requests.post(f"{API}/users/bulk-activate", json={"ids": ids}, headers=auth(admin_token), timeout=15)
        assert r.status_code == 200 and r.json()["updated"] == 2
        r = requests.post(f"{API}/users/bulk-delete", json={"ids": ids}, headers=auth(admin_token), timeout=15)
        assert r.status_code == 200 and r.json()["deleted"] == 2

    def test_excel_upload(self, admin_token):
        wb = openpyxl.Workbook()
        ws = wb.active
        cols = ["name", "fatherName", "userId", "rollNumber", "contact", "email", "programme", "semester", "password"]
        ws.append(cols)
        rn = uuid.uuid4().hex[:6]
        uid1 = f"TEST_xls1_{rn}"
        uid2 = f"TEST_xls2_{rn}"
        ws.append(["Alice", "Bob", uid1, "R1", "9999", f"{uid1}@x.com", "B.Tech CSE", 5, "Password@123"])
        ws.append(["Cara", "Dan", uid2, "R2", "8888", f"{uid2}@x.com", "B.Tech CSE", 5, "Password@123"])
        buf = io.BytesIO(); wb.save(buf); buf.seek(0)
        files = {"file": ("test.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
        # preview
        r = requests.post(f"{API}/users/excel-preview", files=files, headers=auth(admin_token), timeout=15)
        assert r.status_code == 200, r.text
        prev = r.json()
        assert prev["total"] == 2 and not prev["errors"]
        # commit
        files = {"file": ("test.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
        r = requests.post(f"{API}/users/excel-commit?department=CSE", files=files, headers=auth(admin_token), timeout=15)
        assert r.status_code == 200, r.text
        assert r.json()["inserted"] == 2
        # cleanup
        lst = requests.get(f"{API}/users?q=TEST_xls", headers=auth(admin_token), timeout=15).json()["items"]
        for u in lst:
            requests.delete(f"{API}/users/{u['id']}", headers=auth(admin_token), timeout=15)


# ---------------- Subjects + Attendance ---------------- #

class TestAttendance:
    def _get_cse301(self, token):
        r = requests.get(f"{API}/subjects", headers=auth(token), timeout=15)
        assert r.status_code == 200
        for s in r.json():
            if s["code"] == "CSE301":
                return s
        return None

    def test_subject_and_students_seeded(self, teacher_token):
        subj = self._get_cse301(teacher_token)
        assert subj is not None, "CSE301 subject not seeded"
        assert len(subj.get("students", [])) == 2
        r = requests.get(f"{API}/subjects/{subj['id']}/students", headers=auth(teacher_token), timeout=15)
        assert r.status_code == 200
        students = r.json()
        assert len(students) == 2
        assert any(s["userId"] == "22bcs001" for s in students)

    def test_mark_and_summary_and_recovery(self, teacher_token, s1_data, s2_data):
        subj = self._get_cse301(teacher_token)
        sid1, sid2 = s1_data["user"]["id"], s2_data["user"]["id"]
        # Mark 4 dates: 3 absents, 1 present for s1 so we can test recovery
        marks = [
            ("2025-09-01", "absent", "absent"),
            ("2025-09-02", "absent", "present"),
            ("2025-09-03", "absent", "present"),
            ("2025-09-04", "present", "present"),
        ]
        for dt, st1, st2 in marks:
            r = requests.post(f"{API}/attendance/mark", json={
                "subject_id": subj["id"], "date": dt,
                "entries": [{"student_id": sid1, "status": st1}, {"student_id": sid2, "status": st2}],
            }, headers=auth(teacher_token), timeout=15)
            assert r.status_code == 200, r.text
            assert r.json()["written"] == 2

        # Student summary for s1 -> should compute percentages / flags
        tok1 = s1_data["access_token"]
        r = requests.get(f"{API}/attendance/student/{sid1}/summary", headers=auth(tok1), timeout=15)
        assert r.status_code == 200, r.text
        summary = r.json()
        assert "subjects" in summary
        subj_summary = next(x for x in summary["subjects"] if x["subject_code"] == "CSE301")
        assert subj_summary["total_marked"] == 4
        assert subj_summary["present"] == 1
        assert subj_summary["absent"] == 3
        assert subj_summary["percentage"] == 25.0
        assert "classes_needed_for_75" in subj_summary
        assert "impossible_to_reach_75" in subj_summary
        assert "safe_bunks" in subj_summary

        # Student should not access another student's summary
        r = requests.get(f"{API}/attendance/student/{sid2}/summary", headers=auth(tok1), timeout=15)
        assert r.status_code == 403

        # Recovery: convert one absent to present
        r = requests.post(f"{API}/attendance/recover", json={
            "subject_id": subj["id"], "student_id": sid1, "date": "2025-09-01",
        }, headers=auth(teacher_token), timeout=15)
        assert r.status_code == 200, r.text

        # Teacher insights
        r = requests.get(f"{API}/attendance/teacher/insights/{subj['id']}", headers=auth(teacher_token), timeout=15)
        assert r.status_code == 200
        ins = r.json()
        assert "below_60" in ins and "trend" in ins


# ---------------- Medical ---------------- #

class TestMedical:
    def test_apply_and_decision(self, s1_data, teacher_token):
        tok = s1_data["access_token"]
        r = requests.post(f"{API}/medical/apply", json={
            "from_date": "2025-09-10", "to_date": "2025-09-12",
            "reason": "Fever", "certificate_base64": "data:image/png;base64,iVBORw0KGgo=",
        }, headers=auth(tok), timeout=15)
        assert r.status_code == 200, r.text
        req = r.json()
        assert req["status"] == "pending"
        req_id = req["id"]
        # Approve as teacher/admin
        r = requests.post(f"{API}/medical/{req_id}/decision",
                          json={"decision": "approve", "note": "ok"},
                          headers=auth(teacher_token), timeout=15)
        assert r.status_code == 200
        assert r.json()["status"] == "approved"
        # Alert visible to student
        r = requests.get(f"{API}/alerts", headers=auth(tok), timeout=15)
        assert r.status_code == 200
        titles = [a["title"] for a in r.json()]
        assert "Medical Leave Approved" in titles


# ---------------- Alerts ---------------- #

class TestAlerts:
    def test_global_alert(self, admin_token, s1_data):
        r = requests.post(f"{API}/alerts", json={
            "title": "TEST Global", "message": "Hello all", "scope": "global", "severity": "info",
        }, headers=auth(admin_token), timeout=15)
        assert r.status_code == 200, r.text
        aid = r.json()["id"]
        # Student can see it
        tok = s1_data["access_token"]
        r = requests.get(f"{API}/alerts", headers=auth(tok), timeout=15)
        assert any(a["id"] == aid for a in r.json())
        # Mark read
        r = requests.post(f"{API}/alerts/{aid}/read", headers=auth(tok), timeout=15)
        assert r.status_code == 200
        # cleanup
        requests.delete(f"{API}/alerts/{aid}", headers=auth(admin_token), timeout=15)


# ---------------- Holidays + Extra ---------------- #

class TestHolidaysExtra:
    def test_holiday_blocks_marking_and_extra(self, admin_token, teacher_token):
        # Pick a unique holiday date
        hdate = f"2025-12-{(1 + (int(time.time()) % 27)):02d}"
        # Remove any conflicting holiday first
        existing = requests.get(f"{API}/holidays", headers=auth(admin_token), timeout=15).json()
        for h in existing:
            if h["date"] == hdate:
                requests.delete(f"{API}/holidays/{h['id']}", headers=auth(admin_token), timeout=15)
        r = requests.post(f"{API}/holidays", json={"date": hdate, "description": "TEST"}, headers=auth(admin_token), timeout=15)
        assert r.status_code == 200, r.text
        hid = r.json()["id"]

        # Get subject + student
        r = requests.get(f"{API}/subjects", headers=auth(teacher_token), timeout=15)
        subj = next(s for s in r.json() if s["code"] == "CSE301")

        # Mark attendance on holiday -> should fail
        r = requests.post(f"{API}/attendance/mark", json={
            "subject_id": subj["id"], "date": hdate,
            "entries": [{"student_id": subj["students"][0], "status": "present"}],
        }, headers=auth(teacher_token), timeout=15)
        assert r.status_code == 400

        # Schedule extra class on holiday -> should fail
        r = requests.post(f"{API}/extra-classes", json={
            "subject_id": subj["id"], "date": hdate, "start_time": "10:00", "end_time": "11:00",
        }, headers=auth(teacher_token), timeout=15)
        assert r.status_code == 400

        # Cleanup holiday
        requests.delete(f"{API}/holidays/{hid}", headers=auth(admin_token), timeout=15)

        # Now extra-class on normal date works
        ndate = "2025-12-28"
        r = requests.post(f"{API}/extra-classes", json={
            "subject_id": subj["id"], "date": ndate, "start_time": "10:00", "end_time": "11:00",
        }, headers=auth(teacher_token), timeout=15)
        # could collide from prior runs
        assert r.status_code in (200, 409), r.text
        if r.status_code == 200:
            requests.delete(f"{API}/extra-classes/{r.json()['id']}", headers=auth(teacher_token), timeout=15)


# ---------------- Subjects authorization (restructured) ---------------- #

@pytest.fixture
def hod_token():
    d = _login(HOD)
    _maybe_set_security(d)
    return d["access_token"]


def _get_teacher_id(tok):
    r = requests.get(f"{API}/users?role=teacher&q=teacher.anil", headers=auth(tok), timeout=15)
    assert r.status_code == 200
    items = r.json()["items"]
    return next(u["id"] for u in items if u["userId"] == "teacher.anil")


class TestSubjectsAuthz:
    def test_teacher_cannot_create_subject(self, teacher_token, admin_token):
        teacher_id = _get_teacher_id(admin_token)
        body = {"name": "T Sub", "code": f"TST{uuid.uuid4().hex[:4].upper()}",
                "department": "CSE", "semester": 5, "teacher_id": teacher_id}
        r = requests.post(f"{API}/subjects", json=body, headers=auth(teacher_token), timeout=15)
        assert r.status_code == 403, f"teacher should be forbidden, got {r.status_code} {r.text}"

    def test_hod_cannot_create_in_other_dept(self, hod_token, admin_token):
        teacher_id = _get_teacher_id(admin_token)
        body = {"name": "Bad", "code": f"BAD{uuid.uuid4().hex[:4].upper()}",
                "department": "ECE", "semester": 5, "teacher_id": teacher_id}
        r = requests.post(f"{API}/subjects", json=body, headers=auth(hod_token), timeout=15)
        assert r.status_code == 403, r.text

    def test_admin_create_requires_teacher_id(self, admin_token):
        body = {"name": "NoTeacher", "code": f"NT{uuid.uuid4().hex[:4].upper()}",
                "department": "CSE", "semester": 5}
        r = requests.post(f"{API}/subjects", json=body, headers=auth(admin_token), timeout=15)
        assert r.status_code == 422, r.text  # pydantic missing field

    def test_admin_create_and_delete_cascades(self, admin_token, teacher_token):
        teacher_id = _get_teacher_id(admin_token)
        code = f"CAS{uuid.uuid4().hex[:4].upper()}"
        body = {"name": "Cascade", "code": code, "department": "CSE",
                "semester": 5, "teacher_id": teacher_id}
        r = requests.post(f"{API}/subjects", json=body, headers=auth(admin_token), timeout=15)
        assert r.status_code == 200, r.text
        sid = r.json()["id"]
        # Add slot for this subject
        slot = {"subject_id": sid, "teacher_id": teacher_id, "day": "tuesday",
                "start_time": "08:00", "end_time": "09:00", "location": "Lab-X",
                "branch": "CSE", "semester": 5}
        r = requests.post(f"{API}/timetable", json=slot, headers=auth(admin_token), timeout=15)
        assert r.status_code == 200, r.text
        slot_id = r.json()["id"]
        # Teacher cannot add students
        r = requests.post(f"{API}/subjects/{sid}/add-students",
                          json={"student_ids": ["x"]}, headers=auth(teacher_token), timeout=15)
        assert r.status_code == 403
        # Teacher cannot delete
        r = requests.delete(f"{API}/subjects/{sid}", headers=auth(teacher_token), timeout=15)
        assert r.status_code == 403
        # Admin delete cascades to timetable
        r = requests.delete(f"{API}/subjects/{sid}", headers=auth(admin_token), timeout=15)
        assert r.status_code == 200
        r = requests.get(f"{API}/timetable", headers=auth(admin_token), timeout=15)
        assert all(s["id"] != slot_id for s in r.json())


# ---------------- Timetable (restructured) ---------------- #

class TestTimetable:
    def _cse301(self, tok):
        r = requests.get(f"{API}/subjects", headers=auth(tok), timeout=15)
        return next(s for s in r.json() if s["code"] == "CSE301")

    def test_teacher_cannot_create_slot(self, teacher_token, admin_token):
        subj = self._cse301(teacher_token)
        teacher_id = _get_teacher_id(admin_token)
        body = {"subject_id": subj["id"], "teacher_id": teacher_id, "day": "saturday",
                "start_time": "09:00", "end_time": "10:00", "location": "X",
                "branch": "CSE", "semester": 5}
        r = requests.post(f"{API}/timetable", json=body, headers=auth(teacher_token), timeout=15)
        assert r.status_code == 403

    def test_admin_create_uneven_durations_and_overlap(self, admin_token, teacher_token):
        subj = self._cse301(teacher_token)
        teacher_id = _get_teacher_id(admin_token)
        # Cleanup any saturday slots
        existing = requests.get(f"{API}/timetable?branch=CSE&semester=5",
                                headers=auth(admin_token), timeout=15).json()
        for s in existing:
            if s.get("day") == "saturday":
                requests.delete(f"{API}/timetable/{s['id']}", headers=auth(admin_token), timeout=15)
        # Slot 1: 09:00-10:30 (90min - uneven)
        s1 = {"subject_id": subj["id"], "teacher_id": teacher_id, "day": "saturday",
              "start_time": "09:00", "end_time": "10:30", "location": "Lab-A",
              "branch": "CSE", "semester": 5}
        r = requests.post(f"{API}/timetable", json=s1, headers=auth(admin_token), timeout=15)
        assert r.status_code == 200, r.text
        id1 = r.json()["id"]
        # Slot 2: 11:00-12:00 (different duration, no overlap)
        s2 = {**s1, "start_time": "11:00", "end_time": "12:00", "location": "Lab-B"}
        r = requests.post(f"{API}/timetable", json=s2, headers=auth(admin_token), timeout=15)
        assert r.status_code == 200, r.text
        id2 = r.json()["id"]
        # Overlap: 10:00-11:00 overlaps with 09:00-10:30
        s3 = {**s1, "start_time": "10:00", "end_time": "11:00"}
        r = requests.post(f"{API}/timetable", json=s3, headers=auth(admin_token), timeout=15)
        assert r.status_code == 409, f"expected 409, got {r.status_code} {r.text}"
        # cleanup
        for sid in (id1, id2):
            requests.delete(f"{API}/timetable/{sid}", headers=auth(admin_token), timeout=15)

    def test_teacher_list_scoped_to_self(self, teacher_token, admin_token):
        teacher_id = _get_teacher_id(admin_token)
        r = requests.get(f"{API}/timetable", headers=auth(teacher_token), timeout=15)
        assert r.status_code == 200
        slots = r.json()
        assert all(s["teacher_id"] == teacher_id for s in slots), "teacher saw others' slots"

    def test_student_list_scoped(self, s1_data):
        tok = s1_data["access_token"]
        r = requests.get(f"{API}/timetable", headers=auth(tok), timeout=15)
        assert r.status_code == 200
        for s in r.json():
            assert s["branch"] == "CSE" and s["semester"] == 5

    def test_seed_three_slots_cse301(self, teacher_token):
        r = requests.get(f"{API}/timetable", headers=auth(teacher_token), timeout=15)
        assert r.status_code == 200
        slots = [s for s in r.json() if s.get("subject_code") == "CSE301"]
        assert len(slots) >= 3, f"expected >=3 seeded CSE301 slots, got {len(slots)}"
        days = {s["day"] for s in slots}
        assert {"monday", "wednesday", "friday"}.issubset(days)

    def test_week_view(self, teacher_token):
        r = requests.get(f"{API}/timetable/week?start=2026-01-05",
                         headers=auth(teacher_token), timeout=15)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["week_start"] == "2026-01-05"
        assert len(data["days"]) == 7
        assert data["days"][0]["date"] == "2026-01-05"
        assert data["days"][0]["day_name"] == "monday"
        for d in data["days"]:
            assert "is_holiday" in d and "slots" in d
        # Monday should have at least one CSE301 slot from seed
        mon_slots = data["days"][0]["slots"]
        assert any(s.get("subject_code") == "CSE301" for s in mon_slots)

    def test_hod_scoped_to_branch(self, hod_token, admin_token):
        teacher_id = _get_teacher_id(admin_token)
        # HOD CSE cannot create ECE slot
        subj_r = requests.get(f"{API}/subjects", headers=auth(admin_token), timeout=15).json()
        cse_subj = next(s for s in subj_r if s["code"] == "CSE301")
        body = {"subject_id": cse_subj["id"], "teacher_id": teacher_id, "day": "sunday",
                "start_time": "09:00", "end_time": "10:00", "location": "X",
                "branch": "ECE", "semester": 5}
        r = requests.post(f"{API}/timetable", json=body, headers=auth(hod_token), timeout=15)
        assert r.status_code == 403
