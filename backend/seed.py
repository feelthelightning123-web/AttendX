"""Seed demo accounts and create MongoDB indexes on startup."""
import os
import uuid
from datetime import datetime, timezone
from db import get_db
from auth_utils import hash_password


DEMO_ACCOUNTS = [
    {
        "role": "admin",
        "userId": os.environ.get("ADMIN_USERID", "admin"),
        "email": os.environ.get("ADMIN_EMAIL", "admin@college.edu"),
        "password": os.environ.get("ADMIN_PASSWORD", "Admin@123"),
        "name": "System Administrator",
        "department": "Office",
    },
    {
        "role": "hod",
        "userId": "hod.cse",
        "email": "hod.cse@college.edu",
        "password": "Hod@123",
        "name": "Dr. Priya Sharma",
        "department": "CSE",
    },
    {
        "role": "teacher",
        "userId": "teacher.anil",
        "email": "anil@college.edu",
        "password": "Teacher@123",
        "name": "Prof. Anil Kumar",
        "department": "CSE",
    },
    {
        "role": "student",
        "userId": "22bcs001",
        "email": "riya@college.edu",
        "password": "Student@123",
        "name": "Riya Mehta",
        "department": "CSE",
        "rollNumber": "22BCS001",
        "programme": "B.Tech CSE",
        "semester": 5,
        "fatherName": "Rajesh Mehta",
        "contact": "9876543210",
    },
    {
        "role": "student",
        "userId": "22bcs002",
        "email": "arjun@college.edu",
        "password": "Student@123",
        "name": "Arjun Verma",
        "department": "CSE",
        "rollNumber": "22BCS002",
        "programme": "B.Tech CSE",
        "semester": 5,
        "fatherName": "Sunil Verma",
        "contact": "9876500002",
    },
]


async def create_indexes():
    db = get_db()
    await db.users.create_index("userId", unique=True)
    await db.users.create_index("email", unique=True)
    await db.users.create_index("id", unique=True)
    await db.subjects.create_index("id", unique=True)
    await db.attendance.create_index("id", unique=True)
    await db.attendance.create_index([("subject_id", 1), ("student_id", 1), ("date", 1)])
    await db.alerts.create_index("id", unique=True)
    await db.alerts.create_index("created_at")
    await db.holidays.create_index("date")
    await db.timetable.create_index([("department", 1), ("semester", 1), ("day", 1)])


async def seed_accounts():
    db = get_db()
    now = datetime.now(timezone.utc).isoformat()
    for acc in DEMO_ACCOUNTS:
        existing = await db.users.find_one({"userId": acc["userId"]})
        if existing:
            continue
        doc = {
            "id": str(uuid.uuid4()),
            "userId": acc["userId"],
            "email": acc["email"].lower(),
            "name": acc["name"],
            "role": acc["role"],
            "department": acc.get("department", "General"),
            "fatherName": acc.get("fatherName"),
            "rollNumber": acc.get("rollNumber"),
            "contact": acc.get("contact"),
            "parentContact": acc.get("parentContact"),
            "programme": acc.get("programme"),
            "semester": acc.get("semester"),
            "password_hash": hash_password(acc["password"]),
            "first_login": True,
            "active": True,
            "token_version": 0,
            "failed_security_count": 0,
            "failed_security_streak_groups": 0,
            "locked_until": None,
            "created_at": now,
        }
        await db.users.insert_one(doc)

    # Seed one demo subject taught by the demo teacher with both demo students enrolled
    teacher = await db.users.find_one({"userId": "teacher.anil"}, {"_id": 0})
    s1 = await db.users.find_one({"userId": "22bcs001"}, {"_id": 0})
    s2 = await db.users.find_one({"userId": "22bcs002"}, {"_id": 0})
    if teacher and s1 and s2:
        existing_sub = await db.subjects.find_one({"code": "CSE301", "department": "CSE"})
        subject_id = existing_sub["id"] if existing_sub else str(uuid.uuid4())
        if not existing_sub:
            await db.subjects.insert_one({
                "id": subject_id,
                "name": "Database Systems",
                "code": "CSE301",
                "teacher_id": teacher["id"],
                "teacher_name": teacher["name"],
                "department": "CSE",
                "semester": 5,
                "students": [s1["id"], s2["id"]],
                "total_planned_classes": 40,
                "created_at": now,
            })
        # Seed sample timetable slots so teacher & students can see the schedule
        existing_slots = await db.timetable.count_documents({"subject_id": subject_id})
        if existing_slots == 0:
            sample_slots = [
                ("monday",    "09:00", "10:30", "Lab-204"),
                ("wednesday", "11:00", "12:00", "Room-305"),
                ("friday",    "14:00", "15:30", "Lab-204"),
            ]
            for day, st_, en_, loc in sample_slots:
                await db.timetable.insert_one({
                    "id": str(uuid.uuid4()),
                    "subject_id": subject_id,
                    "teacher_id": teacher["id"],
                    "teacher_name": teacher["name"],
                    "day": day,
                    "start_time": st_,
                    "end_time": en_,
                    "location": loc,
                    "branch": "CSE",
                    "semester": 5,
                    "department": "CSE",
                    "room": loc,
                    "created_at": now,
                    "created_by": "seed",
                })


async def startup():
    await create_indexes()
    await seed_accounts()
