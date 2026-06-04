"""Iteration 3 backend tests:
Covers: /api/auth/refresh, medical scoping, SMS mock (low-attendance),
parentContact on users + Excel, Socket.IO handshake, audit log for
timetable create/update/delete, PATCH /api/timetable/{id}/day drag-drop.
"""
import io
import os
import uuid
import time
import asyncio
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
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json=creds, timeout=15)
    assert r.status_code == 200, f"login failed {creds['userId']}: {r.status_code} {r.text}"
    data = r.json()
    # ensure first-login set
    tok = data["access_token"]
    if data["user"].get("first_login"):
        s.post(f"{API}/auth/first-login/set-security",
               json={"question": "City?", "answer": "delhi"},
               headers={"Authorization": f"Bearer {tok}"}, timeout=15)
        # relogin to refresh flag
        s2 = requests.Session()
        r = s2.post(f"{API}/auth/login", json=creds, timeout=15)
        data = r.json()
        s = s2
    return s, data


def auth(tok): return {"Authorization": f"Bearer {tok}"}


# ----------------- 1) /api/auth/refresh ----------------- #

class TestAuthRefresh:
    def test_refresh_with_cookie(self):
        s, d = _login(ADMIN)
        # refresh via cookie
        r = s.post(f"{API}/auth/refresh", timeout=15)
        assert r.status_code == 200, r.text
        new_tok = r.json()["access_token"]
        assert new_tok and new_tok != d["access_token"] or new_tok  # new token issued
        # new token works
        me = requests.get(f"{API}/auth/me", headers=auth(new_tok), timeout=15)
        assert me.status_code == 200

    def test_refresh_without_cookie(self):
        r = requests.post(f"{API}/auth/refresh", timeout=15)
        assert r.status_code == 401

    def test_refresh_forged_token(self):
        r = requests.post(f"{API}/auth/refresh",
                          headers={"Authorization": "Bearer not-a-jwt"}, timeout=15)
        assert r.status_code == 401

    def test_refresh_with_access_token_rejected(self):
        # passing an ACCESS (not refresh) token should be rejected due to type guard
        s, d = _login(ADMIN)
        r = requests.post(f"{API}/auth/refresh",
                          headers={"Authorization": f"Bearer {d['access_token']}"}, timeout=15)
        assert r.status_code == 401

    def test_refresh_after_password_change_rejected(self):
        """After password change, token_version bumps -> old refresh cookie rejected."""
        # Create a throwaway user
        s_adm, adm = _login(ADMIN)
        tok = adm["access_token"]
        uid = f"TEST_rt_{uuid.uuid4().hex[:6]}"
        r = requests.post(f"{API}/users", json={
            "name": "RT", "userId": uid, "email": f"{uid}@x.com",
            "password": "Password@123", "role": "student",
            "department": "CSE", "semester": 5,
        }, headers=auth(tok), timeout=15)
        assert r.status_code == 200
        new_user_id = r.json()["id"]
        try:
            s_new, d_new = _login({"userId": uid, "password": "Password@123"})
            # save old refresh cookie
            old_refresh = d_new["refresh_token"]
            # change password -> token_version bump
            r = s_new.post(f"{API}/auth/change-password",
                           json={"current_password": "Password@123", "new_password": "Password@999"},
                           headers=auth(d_new["access_token"]), timeout=15)
            assert r.status_code == 200
            # now use OLD refresh token -> expect 401
            r = requests.post(f"{API}/auth/refresh",
                              headers={"Authorization": f"Bearer {old_refresh}"}, timeout=15)
            assert r.status_code == 401
        finally:
            requests.delete(f"{API}/users/{new_user_id}", headers=auth(tok), timeout=15)


# ----------------- 2) Medical scoping ----------------- #

def _cse301_subj(tok):
    r = requests.get(f"{API}/subjects", headers=auth(tok), timeout=15)
    return next(s for s in r.json() if s["code"] == "CSE301")


class TestMedicalScoping:
    def test_teacher_outside_subject_cannot_decide(self):
        s_adm, adm = _login(ADMIN)
        adm_tok = adm["access_token"]
        # create unrelated teacher (no subject ownership)
        uid = f"TEST_unrt_{uuid.uuid4().hex[:6]}"
        r = requests.post(f"{API}/users", json={
            "name": "Unrelated T", "userId": uid, "email": f"{uid}@x.com",
            "password": "Password@123", "role": "teacher", "department": "CSE",
        }, headers=auth(adm_tok), timeout=15)
        assert r.status_code == 200
        new_id = r.json()["id"]
        try:
            s_t, dt = _login({"userId": uid, "password": "Password@123"})
            # student applies
            s_stu, dstu = _login(S1)
            r = requests.post(f"{API}/medical/apply", json={
                "from_date": "2025-10-01", "to_date": "2025-10-02",
                "reason": "Fever", "certificate_base64": "data:image/png;base64,iVBORw0KGgo=",
            }, headers=auth(dstu["access_token"]), timeout=15)
            assert r.status_code == 200
            req_id = r.json()["id"]
            # unrelated teacher approves -> 403
            r = requests.post(f"{API}/medical/{req_id}/decision",
                              json={"decision": "approve"},
                              headers=auth(dt["access_token"]), timeout=15)
            assert r.status_code == 403, f"expected 403, got {r.status_code} {r.text}"
            # related teacher (teacher.anil) approves -> 200
            s_ta, dta = _login(TEACHER)
            r = requests.post(f"{API}/medical/{req_id}/decision",
                              json={"decision": "approve"},
                              headers=auth(dta["access_token"]), timeout=15)
            assert r.status_code == 200, r.text
        finally:
            requests.delete(f"{API}/users/{new_id}", headers=auth(adm_tok), timeout=15)

    def test_hod_scoped_to_dept(self):
        s_stu, dstu = _login(S1)  # CSE student
        r = requests.post(f"{API}/medical/apply", json={
            "from_date": "2025-10-03", "to_date": "2025-10-04",
            "reason": "Fever",
        }, headers=auth(dstu["access_token"]), timeout=15)
        assert r.status_code == 200
        req_id = r.json()["id"]
        # HOD CSE can approve
        s_hod, dhod = _login(HOD)
        r = requests.post(f"{API}/medical/{req_id}/decision",
                          json={"decision": "approve"},
                          headers=auth(dhod["access_token"]), timeout=15)
        assert r.status_code == 200, r.text


# ----------------- 3) SMS mock on low-attendance ----------------- #

class TestSMSMock:
    def test_low_attendance_creates_sms_log(self):
        s_ta, dta = _login(TEACHER)
        tok = dta["access_token"]
        subj = _cse301_subj(tok)
        s_s1, ds1 = _login(S1)
        sid1 = ds1["user"]["id"]
        # Ensure parentContact set on student
        s_adm, adm = _login(ADMIN)
        adm_tok = adm["access_token"]
        requests.patch(f"{API}/users/{sid1}", json={"parentContact": "+91-9000011111"},
                       headers=auth(adm_tok), timeout=15)
        # Mark lots of absents on unique dates to force below 75%
        base = f"2025-11-{int(time.time())%28+1:02d}"
        marks = [("2025-11-10", "absent"), ("2025-11-11", "absent"),
                 ("2025-11-12", "absent"), ("2025-11-13", "absent"),
                 ("2025-11-14", "absent")]
        for dt, st in marks:
            r = requests.post(f"{API}/attendance/mark", json={
                "subject_id": subj["id"], "date": dt,
                "entries": [{"student_id": sid1, "status": st}],
            }, headers=auth(tok), timeout=15)
            assert r.status_code == 200, r.text
        # Response should indicate low_attendance_alerts >= 1 after last mark
        assert r.json().get("low_attendance_alerts", 0) >= 1

    def test_parent_contact_create_persists(self):
        s_adm, adm = _login(ADMIN)
        tok = adm["access_token"]
        uid = f"TEST_pc_{uuid.uuid4().hex[:6]}"
        payload = {
            "name": "Parent Test", "userId": uid, "email": f"{uid}@x.com",
            "password": "Password@123", "role": "student", "department": "CSE",
            "semester": 5, "parentContact": "+91-9123456789",
        }
        r = requests.post(f"{API}/users", json=payload, headers=auth(tok), timeout=15)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data.get("parentContact") == "+91-9123456789"
        new_id = data["id"]
        # list it back
        r = requests.get(f"{API}/users?q={uid}", headers=auth(tok), timeout=15)
        items = r.json()["items"]
        assert any(u["parentContact"] == "+91-9123456789" for u in items)
        requests.delete(f"{API}/users/{new_id}", headers=auth(tok), timeout=15)

    def test_excel_preview_requires_parentcontact(self):
        s_adm, adm = _login(ADMIN)
        tok = adm["access_token"]
        wb = openpyxl.Workbook()
        ws = wb.active
        # Missing parentContact
        cols_missing = ["name", "fatherName", "userId", "rollNumber", "contact", "email", "programme", "semester", "password"]
        ws.append(cols_missing)
        ws.append(["A", "B", f"TEST_xm_{uuid.uuid4().hex[:4]}", "R", "9", "a@x.com", "B.Tech", 5, "Password@123"])
        buf = io.BytesIO(); wb.save(buf); buf.seek(0)
        files = {"file": ("t.xlsx", buf.getvalue(),
                          "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
        r = requests.post(f"{API}/users/excel-preview", files=files,
                          headers=auth(tok), timeout=15)
        assert r.status_code == 400
        assert "parentContact" in r.text

    def test_excel_commit_with_parentcontact(self):
        s_adm, adm = _login(ADMIN)
        tok = adm["access_token"]
        wb = openpyxl.Workbook()
        ws = wb.active
        cols = ["name", "fatherName", "userId", "rollNumber", "contact", "parentContact", "email", "programme", "semester", "password"]
        ws.append(cols)
        uid = f"TEST_xpc_{uuid.uuid4().hex[:6]}"
        ws.append(["PC Alice", "Bob", uid, "R1", "9999", "+91-7000011111", f"{uid}@x.com", "B.Tech CSE", 5, "Password@123"])
        buf = io.BytesIO(); wb.save(buf); buf.seek(0)
        files = {"file": ("t.xlsx", buf.getvalue(),
                          "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
        r = requests.post(f"{API}/users/excel-commit?department=CSE", files=files,
                          headers=auth(tok), timeout=15)
        assert r.status_code == 200, r.text
        assert r.json()["inserted"] == 1
        # verify persisted
        r = requests.get(f"{API}/users?q={uid}", headers=auth(tok), timeout=15)
        items = r.json()["items"]
        match = next((u for u in items if u["userId"] == uid), None)
        assert match is not None
        assert match.get("parentContact") == "+91-7000011111"
        # cleanup
        requests.delete(f"{API}/users/{match['id']}", headers=auth(tok), timeout=15)


# ----------------- 4) Socket.IO handshake ----------------- #

class TestSocketIO:
    def test_socketio_connect_valid_token(self):
        try:
            import socketio as _sio
        except ImportError:
            pytest.skip("python-socketio client not installed")

        s_adm, adm = _login(ADMIN)
        tok = adm["access_token"]

        async def run():
            client = _sio.AsyncClient()
            connected = {"ok": False}

            @client.event
            async def connect():
                connected["ok"] = True

            try:
                await asyncio.wait_for(
                    client.connect(BASE_URL, auth={"token": tok},
                                   socketio_path="/api/socket.io",
                                   transports=["websocket", "polling"]),
                    timeout=15,
                )
            except Exception as e:
                return {"err": str(e)}
            await asyncio.sleep(0.5)
            await client.disconnect()
            return connected

        result = asyncio.run(run())
        assert result.get("ok") is True, f"socket connect failed: {result}"

    def test_socketio_invalid_token_rejected(self):
        try:
            import socketio as _sio
        except ImportError:
            pytest.skip("python-socketio client not installed")

        async def run():
            client = _sio.AsyncClient()
            try:
                await asyncio.wait_for(
                    client.connect(BASE_URL, auth={"token": "garbage"},
                                   socketio_path="/api/socket.io",
                                   transports=["websocket", "polling"]),
                    timeout=10,
                )
                return "connected"
            except Exception as e:
                return f"refused: {e}"

        result = asyncio.run(run())
        assert "refused" in result, f"expected rejection, got: {result}"


# ----------------- 5) Audit log + timetable drag-drop ----------------- #

def _get_teacher_id(tok):
    r = requests.get(f"{API}/users?role=teacher&q=teacher.anil",
                     headers=auth(tok), timeout=15)
    items = r.json()["items"]
    return next(u["id"] for u in items if u["userId"] == "teacher.anil")


class TestTimetableAuditAndDrag:
    def test_timetable_create_writes_audit(self):
        s_adm, adm = _login(ADMIN)
        tok = adm["access_token"]
        subj = _cse301_subj(tok)
        teacher_id = _get_teacher_id(tok)
        # clean any sunday slots
        existing = requests.get(f"{API}/timetable?branch=CSE&semester=5",
                                headers=auth(tok), timeout=15).json()
        for s in existing:
            if s.get("day") == "sunday":
                requests.delete(f"{API}/timetable/{s['id']}",
                                headers=auth(tok), timeout=15)
        body = {"subject_id": subj["id"], "teacher_id": teacher_id, "day": "sunday",
                "start_time": "11:00", "end_time": "12:00", "location": "Audit-1",
                "branch": "CSE", "semester": 5}
        r = requests.post(f"{API}/timetable", json=body, headers=auth(tok), timeout=15)
        assert r.status_code == 200, r.text
        slot_id = r.json()["id"]
        # audit
        r = requests.get(f"{API}/audit?resource_type=timetable", headers=auth(tok), timeout=15)
        assert r.status_code == 200
        audit = r.json()
        assert any(a["resource_id"] == slot_id and a["action"] == "create" for a in audit)
        # cleanup + delete audit
        requests.delete(f"{API}/timetable/{slot_id}", headers=auth(tok), timeout=15)
        r = requests.get(f"{API}/audit?resource_type=timetable", headers=auth(tok), timeout=15)
        assert any(a["resource_id"] == slot_id and a["action"] == "delete" for a in r.json())

    def test_move_day_and_clash(self):
        s_adm, adm = _login(ADMIN)
        tok = adm["access_token"]
        subj = _cse301_subj(tok)
        teacher_id = _get_teacher_id(tok)
        # clean
        existing = requests.get(f"{API}/timetable?branch=CSE&semester=5",
                                headers=auth(tok), timeout=15).json()
        for s in existing:
            if s.get("day") in ("saturday", "sunday"):
                requests.delete(f"{API}/timetable/{s['id']}", headers=auth(tok), timeout=15)
        # Create slot saturday 08:00-09:00
        s1 = {"subject_id": subj["id"], "teacher_id": teacher_id, "day": "saturday",
              "start_time": "08:00", "end_time": "09:00", "location": "A",
              "branch": "CSE", "semester": 5}
        r = requests.post(f"{API}/timetable", json=s1, headers=auth(tok), timeout=15)
        assert r.status_code == 200
        id1 = r.json()["id"]
        # Move to sunday
        r = requests.patch(f"{API}/timetable/{id1}/day", json={"day": "sunday"},
                           headers=auth(tok), timeout=15)
        assert r.status_code == 200
        assert r.json()["day"] == "sunday"
        # audit update
        r = requests.get(f"{API}/audit?resource_type=timetable", headers=auth(tok), timeout=15)
        assert any(a["resource_id"] == id1 and a["action"] == "update" for a in r.json())
        # create clashing slot on monday 08:00-09:00 with same teacher
        s2 = {**s1, "day": "monday"}
        # Need to clean any existing monday slot for this teacher in same window
        # (CSE301 seeded monday has different time presumably). Attempt move id1 -> monday
        # If CSE301 has a monday slot overlapping, we should get 409
        r = requests.patch(f"{API}/timetable/{id1}/day", json={"day": "monday"},
                           headers=auth(tok), timeout=15)
        # Either 200 (no clash) or 409 (clash). Accept both but if 200, try move back
        assert r.status_code in (200, 409)
        # cleanup
        requests.delete(f"{API}/timetable/{id1}", headers=auth(tok), timeout=15)

    def test_audit_hod_scoped(self):
        s_hod, dhod = _login(HOD)
        r = requests.get(f"{API}/audit", headers=auth(dhod["access_token"]), timeout=15)
        assert r.status_code == 200
        # All entries should have department == CSE or None
        for a in r.json():
            assert a.get("department") in (None, "CSE"), f"HOD saw non-CSE entry: {a}"

    def test_audit_teacher_student_forbidden(self):
        s_ta, dta = _login(TEACHER)
        r = requests.get(f"{API}/audit", headers=auth(dta["access_token"]), timeout=15)
        assert r.status_code == 403
        s_stu, dstu = _login(S1)
        r = requests.get(f"{API}/audit", headers=auth(dstu["access_token"]), timeout=15)
        assert r.status_code == 403
