"""Learning workspace API checks use synthetic schedules and temporary databases."""
from copy import deepcopy

import pytest

from app.extensions import db
from app.models import Note, StudyWorkspace, User
from app.services.study_service import MAX_WORKSPACE_BYTES, empty_workspace

@pytest.mark.parametrize("empty", [True, False])
def test_classroom_room_and_per_room_limits_match_mobile(user_client,workspace,empty):
    if empty:
        workspace["classrooms"]["rooms"]=[]
        workspace["favorites"]=[]
    else:
        room=workspace["classrooms"]["rooms"][0]
        room["events"]=[room["events"][0]]*2001
    assert user_client.put("/api/study",json=workspace).status_code==400
    assert user_client.get("/api/study").json==empty_workspace()


@pytest.fixture()
def workspace():
    course = {
        "key": "2026-2027-1:demo-code:demo-group",
        "code": "demo-code",
        "teachingGroupCode": "demo-group",
        "name": "仅用于测试的课程",
        "meetings": [{"key": "demo-meeting", "day": 1, "weeks": [1, 3, 5], "startPeriod": 1, "endPeriod": 2, "location": "示例教学楼 101"}],
        "pendingSchedules": [],
        "unscheduled": False,
    }
    return {
        "version": 1,
        "timetable": {
            "schemaVersion": 1,
            "school": "henu",
            "semester": "2026-2027-1",
            "firstMonday": "2026-08-31",
            "maxWeek": 18,
            "timezone": "Asia/Shanghai",
            "importedAt": "2026-10-13T08:00:00.000Z",
            "adapterVersion": "test-fixture-1",
            "revision": 1,
            "courses": [course],
            "overrides": [{"courseKey": course["key"], "meetingKey": "demo-meeting", "baseSnapshot": {"location": "示例教学楼 101"}, "patch": {"location": "示例教学楼 102"}}],
        },
        "classrooms": {
            "version": 1,
            "school": "henu",
            "campus": "金明校区",
            "semester": "2026-2027-1",
            "firstMonday": "2026-08-31",
            "maxWeek": 18,
            "exportedAt": "2026-10-03 21:46",
            "demo": True,
            "rooms": [{
                "id": "synthetic-room-101",
                "campus": "金明校区",
                "building": "示例教学楼",
                "name": "示例 101",
                "floor": 1,
                "code": "demo-101",
                "capacity": 50,
                "type": "普通教室",
                "events": [
                    {"day": 1, "weeks": [1, 2, 3], "start": 1, "end": 2, "session": "regular"},
                    {"day": 2, "weeks": [1, 3], "start": 1, "end": 2, "session": "noon"},
                ],
            }],
        },
        "favorites": ["synthetic-room-101"],
    }


@pytest.mark.parametrize("method", ["get", "put"])
def test_study_requires_authentication(client, method):
    response = getattr(client, method)("/api/study", json=empty_workspace() if method == "put" else None)
    assert response.status_code == 401
    assert "error" in response.json


def test_study_default_does_not_create_a_row(user_client):
    assert user_client.get("/api/study").json == empty_workspace()
    assert StudyWorkspace.query.count() == 0


def test_workspace_round_trip_and_clear(user_client, workspace):
    assert user_client.put("/api/study", json=workspace).json == workspace
    assert user_client.get("/api/study").json == workspace
    assert StudyWorkspace.query.count() == 1
    assert user_client.put("/api/study", json=empty_workspace()).json == empty_workspace()
    assert user_client.get("/api/study").json == empty_workspace()
    assert StudyWorkspace.query.count() == 1


def test_workspaces_are_isolated_and_survive_login(app, user_client, workspace):
    user_client.put("/api/study", json=workspace)
    other = app.test_client()
    other.post("/api/auth/register", json={"username": "second", "password": "second123"})
    assert other.get("/api/study").json == empty_workspace()
    other_state = empty_workspace()
    other_state["classrooms"] = deepcopy(workspace["classrooms"])
    other_state["classrooms"]["rooms"][0]["name"] = "另一个用户的教室"
    assert other.put("/api/study", json=other_state).status_code == 200
    assert user_client.get("/api/study").json == workspace
    assert other.get("/api/study").json == other_state
    assert StudyWorkspace.query.count() == 2
    user_client.post("/api/auth/logout")
    user_client.post("/api/auth/login", json={"username": "stu", "password": "abc123456"})
    assert user_client.get("/api/study").json == workspace


@pytest.mark.parametrize("body", [None, [], "not an object", {}, {"version": 1, "favorites": []}])
def test_invalid_initial_workspace_does_not_persist(user_client, body):
    response = user_client.put("/api/study", json=body)
    assert response.status_code == 400
    assert "error" in response.json
    assert StudyWorkspace.query.count() == 0


INVALID_FIELDS = [
    (("version",), True),
    (("classrooms", "campus"), "明伦校区"),
    (("classrooms", "firstMonday"), "2026-08-30"),
    (("classrooms", "maxWeek"), 19),
    (("classrooms", "exportedAt"), "2026-02-30 08:00"),
    (("classrooms", "exportedAt"), "2026-10-13 25:00"),
    (("classrooms", "demo"), "true"),
    (("classrooms", "rooms", 0, "floor"), True),
    (("classrooms", "rooms", 0, "capacity"), 50.5),
    (("classrooms", "rooms", 0, "campus"), "明伦校区"),
    (("classrooms", "rooms", 0, "events", 0, "weeks"), [2, 1]),
    (("classrooms", "rooms", 0, "events", 0, "weeks"), [1, 1]),
    (("classrooms", "rooms", 0, "events", 0, "weeks"), [19]),
    (("classrooms", "rooms", 0, "events", 0, "day"), 0),
    (("classrooms", "rooms", 0, "events", 0, "start"), 3),
    (("classrooms", "rooms", 0, "events", 0, "session"), "evening"),
    (("classrooms", "rooms", 0, "events", 1, "end"), 3),
    (("timetable", "importedAt"), "2026-13-01T00:00:00Z"),
    (("timetable", "school"), "other"),
    (("timetable", "schemaVersion"), True),
    (("timetable", "revision"), 0),
    (("timetable", "courses", 0, "unscheduled"), True),
    (("timetable", "courses", 0, "meetings", 0, "weeks"), [True]),
    (("timetable", "courses", 0, "meetings", 0, "endPeriod"), 0),
    (("timetable", "overrides", 0, "courseKey"), "someone-else"),
    (("timetable", "overrides", 0, "meetingKey"), "missing-meeting"),
    (("timetable", "overrides", 0, "baseSnapshot"), {}),
    (("timetable", "overrides", 0, "patch", "location"), 42),
    (("favorites",), ["missing-room"]),
    (("favorites",), ["synthetic-room-101", "synthetic-room-101"]),
]


@pytest.mark.parametrize("path,value", INVALID_FIELDS)
def test_invalid_update_preserves_previous_workspace(user_client, workspace, path, value):
    assert user_client.put("/api/study", json=workspace).status_code == 200
    changed = deepcopy(workspace)
    target = changed
    for part in path[:-1]:
        target = target[part]
    target[path[-1]] = value
    response = user_client.put("/api/study", json=changed)
    assert response.status_code == 400
    assert "error" in response.json
    assert user_client.get("/api/study").json == workspace


@pytest.mark.parametrize("where", ["metadata", "course", "meeting", "event", "room"])
def test_unknown_private_metadata_is_rejected(user_client, workspace, where):
    targets = {
        "metadata": workspace,
        "course": workspace["timetable"]["courses"][0],
        "meeting": workspace["timetable"]["courses"][0]["meetings"][0],
        "event": workspace["classrooms"]["rooms"][0]["events"][0],
        "room": workspace["classrooms"]["rooms"][0],
    }
    targets[where]["academicPassword"] = "not-to-be-persisted"
    assert user_client.put("/api/study", json=workspace).status_code == 400
    assert StudyWorkspace.query.count() == 0


@pytest.mark.parametrize("kind", ["course", "meeting", "override", "room"])
def test_duplicate_identifiers_are_rejected(user_client, workspace, kind):
    lists = {
        "course": workspace["timetable"]["courses"],
        "meeting": workspace["timetable"]["courses"][0]["meetings"],
        "override": workspace["timetable"]["overrides"],
        "room": workspace["classrooms"]["rooms"],
    }
    lists[kind].append(deepcopy(lists[kind][0]))
    assert user_client.put("/api/study", json=workspace).status_code == 400


def test_local_retained_course_with_school_baseline(user_client, workspace):
    course = workspace["timetable"]["courses"][0]
    baseline = deepcopy(course)
    baseline["name"] = "学校更新后的课程名"
    course.update(localOnly=True, schoolRecord=baseline)
    assert user_client.put("/api/study", json=workspace).status_code == 200
    assert user_client.get("/api/study").json == workspace
    course["schoolRecord"]["localOnly"] = True
    assert user_client.put("/api/study", json=workspace).status_code == 400


def test_unscheduled_course_and_course_name_override(user_client, workspace):
    course = workspace["timetable"]["courses"][0]
    course.update(meetings=[], unscheduled=True, pendingSchedules=["未知格式；待确认"])
    workspace["timetable"]["overrides"] = [{"courseKey": course["key"], "meetingKey": None, "baseSnapshot": {"name": course["name"], "note": ""}, "patch": {"name": "个人修改的课程", "note": "复习重点"}}]
    workspace["classrooms"]["rooms"][0]["capacity"] = None
    assert user_client.put("/api/study", json=workspace).status_code == 200
    assert user_client.get("/api/study").json == workspace


def test_effective_override_period_is_validated(user_client, workspace):
    workspace["timetable"]["overrides"][0].update(baseSnapshot={"startPeriod": 1}, patch={"startPeriod": 3})
    assert user_client.put("/api/study", json=workspace).status_code == 400


def test_collection_and_serialized_size_limits(user_client, workspace):
    original = deepcopy(workspace)
    workspace["classrooms"]["rooms"] = [deepcopy(workspace["classrooms"]["rooms"][0]) for _ in range(1001)]
    assert user_client.put("/api/study", json=workspace).status_code == 400
    workspace = deepcopy(original)
    workspace["classrooms"]["rooms"][0]["events"] *= 10001
    assert user_client.put("/api/study", json=workspace).status_code == 400
    workspace = deepcopy(original)
    workspace["timetable"]["courses"] *= 501
    assert user_client.put("/api/study", json=workspace).status_code == 400
    # Enough otherwise-valid strings to exceed the independent 512 KB timetable cap.
    workspace = deepcopy(original)
    workspace["timetable"]["courses"][0]["pendingSchedules"] = ["x" * 10000] * 53
    assert user_client.put("/api/study", json=workspace).status_code == 400
    assert user_client.put("/api/study", data=b" " * (MAX_WORKSPACE_BYTES + 1), content_type="application/json").status_code == 400


def test_upgrade_adds_workspace_table_without_changing_existing_notes(app, user_client):
    user = User.query.filter_by(username="stu").one()
    note = Note(user_id=user.id, title="升级前的笔记", content_md="保留正文")
    db.session.add(note)
    db.session.commit()
    note_id = note.id
    StudyWorkspace.__table__.drop(db.engine)
    result = app.test_cli_runner().invoke(args=["upgrade-db"])
    assert result.exit_code == 0
    assert db.session.get(Note, note_id).content_md == "保留正文"
    assert user_client.get("/api/study").json == empty_workspace()
    assert user_client.put("/api/study", json=empty_workspace()).status_code == 200


def test_malformed_json_has_json_error(user_client):
    response = user_client.put("/api/study", data="{", content_type="application/json")
    assert response.status_code == 400
    assert "error" in response.json
