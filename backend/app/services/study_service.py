"""Validate the shared learning-workspace contract before any database write.

Timetable fields follow PersonalTimetable from wait-for-you (MIT). Classroom
data can be imported or selected from the dated packaged occupancy snapshot.
Personal school timetables are supplied by the user.
"""
import json
import re
from datetime import datetime

from app.services.api_utils import ApiError

MAX_WORKSPACE_BYTES = 4 * 1024 * 1024
MAX_TIMETABLE_BYTES = 512 * 1024
SEMESTER = "2026-2027-1"
FIRST_MONDAY = "2026-08-31"
MAX_WEEK = 18
_STAMP = re.compile(
    r"^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:\d{2})?)?$"
)


def empty_workspace():
    return {"version": 1, "timetable": None, "classrooms": None, "favorites": []}


def _require(condition, name):
    if not condition:
        raise ApiError(f"学习工作区格式有误：{name}")


def _object(value, required, optional=(), name="对象"):
    _require(isinstance(value, dict), name)
    _require(set(required).issubset(value) and set(value).issubset(set(required) | set(optional)), name)


def _integer(value, low, high):
    return type(value) is int and low <= value <= high


def _text(value, maximum, empty=True):
    if not isinstance(value, str) or (not empty and not value.strip()):
        return False
    try:
        # JavaScript string limits count UTF-16 code units, including emoji.
        return len(value.encode("utf-16-le")) // 2 <= maximum
    except UnicodeError:
        return False


def _timestamp(value, maximum):
    if not _text(value, maximum, False) or not _STAMP.fullmatch(value):
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
        return True
    except ValueError:
        return False


def _within_size(value, maximum, name):
    try:
        encoded = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError):
        raise ApiError(f"学习工作区格式有误：{name}")
    _require(len(encoded) <= maximum, name)


def _weeks(value):
    return (
        isinstance(value, list)
        and 0 < len(value) <= MAX_WEEK
        and all(_integer(n, 1, MAX_WEEK) for n in value)
        and all(value[i] > value[i - 1] for i in range(1, len(value)))
    )


def _meeting(meeting):
    _object(meeting, ("key", "day", "weeks", "startPeriod", "endPeriod", "location"), name="课程安排字段")
    _require(_text(meeting["key"], 400, False), "课程安排 ID")
    _require(_integer(meeting["day"], 1, 7), "课程星期")
    _require(_weeks(meeting["weeks"]), "课程周次必须递增且不重复")
    _require(
        _integer(meeting["startPeriod"], 1, 13)
        and _integer(meeting["endPeriod"], meeting["startPeriod"], 13),
        "课程节次",
    )
    _require(_text(meeting["location"], 240), "课程地点")


def _course(course, allow_school_record=True):
    _object(
        course,
        ("key", "code", "teachingGroupCode", "name", "meetings", "pendingSchedules", "unscheduled"),
        ("localOnly", "schoolRecord") if allow_school_record else (),
        "课程字段",
    )
    for key, maximum in (("key", 400), ("code", 64), ("teachingGroupCode", 128), ("name", 120)):
        _require(_text(course[key], maximum, False), f"课程 {key}")
    _require(isinstance(course["meetings"], list) and len(course["meetings"]) <= 2000, "课程安排列表")
    _require(type(course["unscheduled"]) is bool and course["unscheduled"] == (not course["meetings"]), "未排课状态")
    _require(
        isinstance(course["pendingSchedules"], list)
        and all(_text(s, 10000, False) for s in course["pendingSchedules"]),
        "待确认安排",
    )
    keys = set()
    for meeting in course["meetings"]:
        _meeting(meeting)
        _require(meeting["key"] not in keys, "课程安排 ID 重复")
        keys.add(meeting["key"])
    if "localOnly" in course:
        _require(type(course["localOnly"]) is bool, "本地课程状态")
    count = len(course["meetings"])
    if course.get("localOnly") is True:
        _require("schoolRecord" in course, "缺少学校原始课程")
        baseline = course["schoolRecord"]
        if baseline is not None:
            _require(isinstance(baseline, dict) and baseline.get("key") == course["key"], "学校原始课程 ID")
            count += _course(baseline, allow_school_record=False)
    else:
        _require("schoolRecord" not in course, "学校原始课程字段")
    return count


def _edit_field(key, value):
    if key in ("name", "location", "note"):
        return _text(value, {"name": 120, "location": 240, "note": 1000}[key], key != "name")
    if key == "day":
        return _integer(value, 1, 7)
    if key == "weeks":
        return _weeks(value)
    if key in ("startPeriod", "endPeriod"):
        return _integer(value, 1, 13)
    return False


def validate_timetable(value):
    _within_size(value, MAX_TIMETABLE_BYTES, "个人课表不能超过 512 KB")
    _object(
        value,
        ("schemaVersion", "school", "semester", "firstMonday", "maxWeek", "timezone", "importedAt", "adapterVersion", "revision", "courses", "overrides"),
        name="个人课表元数据",
    )
    _require(
        type(value["schemaVersion"]) is int and value["schemaVersion"] == 1
        and value["school"] == "henu" and value["semester"] == SEMESTER
        and value["firstMonday"] == FIRST_MONDAY
        and type(value["maxWeek"]) is int and value["maxWeek"] == MAX_WEEK
        and value["timezone"] == "Asia/Shanghai",
        "当前支持河南大学 2026-2027 第 1 学期课表",
    )
    _require(_timestamp(value["importedAt"], 64), "课表导入时间")
    _require(_text(value["adapterVersion"], 64, False), "课表适配器版本")
    _require(_integer(value["revision"], 1, 2147483647), "课表修订版本")
    _require(isinstance(value["courses"], list) and len(value["courses"]) <= 500, "课程最多 500 门")
    _require(isinstance(value["overrides"], list) and len(value["overrides"]) <= 2500, "课程修改最多 2500 项")
    courses = {}
    meeting_count = 0
    for course in value["courses"]:
        meeting_count += _course(course)
        _require(course["key"] not in courses, "课程 ID 重复")
        courses[course["key"]] = course
    _require(meeting_count <= 2000, "课程安排最多 2000 项")
    override_keys = set()
    for override in value["overrides"]:
        _object(override, ("courseKey", "meetingKey", "baseSnapshot", "patch"), name="课程修改字段")
        _require(_text(override["courseKey"], 400, False) and override["courseKey"] in courses, "修改的课程不存在")
        course = courses[override["courseKey"]]
        meeting_key = override["meetingKey"]
        _require(meeting_key is None or _text(meeting_key, 400, False), "修改的课程安排 ID")
        meeting = None
        if meeting_key is not None:
            meeting = next((m for m in course["meetings"] if m["key"] == meeting_key), None)
            _require(meeting is not None, "修改的课程安排不存在")
        key = (override["courseKey"], meeting_key)
        _require(key not in override_keys, "课程修改重复")
        override_keys.add(key)
        allowed = {"name", "note"} if meeting_key is None else {"location", "note", "day", "weeks", "startPeriod", "endPeriod"}
        patch, snapshot = override["patch"], override["baseSnapshot"]
        _object(patch, (), allowed, "课程修改内容")
        _object(snapshot, (), allowed, "课程修改原始值")
        _require(bool(patch) and set(patch).issubset(snapshot), "课程修改必须保留原始值")
        _require(all(_edit_field(k, v) for k, v in patch.items()) and all(_edit_field(k, v) for k, v in snapshot.items()), "课程修改值")
        if meeting is not None:
            effective = {**meeting, **patch}
            _require(effective["endPeriod"] >= effective["startPeriod"], "修改后的课程节次")
    return value


def validate_classrooms(value):
    _object(
        value,
        ("version", "school", "campus", "semester", "firstMonday", "maxWeek", "exportedAt", "rooms"),
        ("demo",),
        "教室占用表元数据",
    )
    _require(
        type(value["version"]) is int and value["version"] == 1
        and value["school"] == "henu" and value["campus"] in ("金明校区", "明伦校区", "开封校区")
        and value["semester"] == SEMESTER and value["firstMonday"] == FIRST_MONDAY
        and type(value["maxWeek"]) is int and value["maxWeek"] == MAX_WEEK,
        "当前支持河南大学开封校区 2026-2027 第 1 学期教室占用表",
    )
    _require(_timestamp(value["exportedAt"], 40), "教室表导出时间")
    if "demo" in value:
        _require(type(value["demo"]) is bool, "示例数据标记")
    _require(isinstance(value["rooms"], list) and 0 < len(value["rooms"]) <= 1000, "教室为 1 至 1000 间")
    room_ids, event_count = set(), 0
    for room in value["rooms"]:
        _object(room, ("id", "campus", "building", "name", "floor", "events"), ("code", "capacity", "type"), "教室字段")
        _require(_text(room["id"], 200, False) and room["id"] not in room_ids, "教室 ID 无效或重复")
        room_ids.add(room["id"])
        _require(room["campus"] in ("金明校区", "明伦校区") and (value["campus"] == "开封校区" or room["campus"] == value["campus"]), "教室校区与数据范围不符")
        _require(_text(room["building"], 100, False) and _text(room["name"], 100, False), "教学楼和教室名称")
        _require(_integer(room["floor"], 1, 99), "教室楼层")
        if "capacity" in room:
            _require(room["capacity"] is None or _integer(room["capacity"], 0, 10000), "教室容量")
        for key in ("code", "type"):
            if key in room:
                _require(_text(room[key], 100), f"教室 {key}")
        _require(isinstance(room["events"], list) and len(room["events"]) <= 2000, "单间教室占用安排最多 2000 项")
        event_count += len(room["events"])
        _require(event_count <= 20000, "教室占用安排最多 20000 项")
        for event in room["events"]:
            _object(event, ("day", "weeks", "start", "end", "session"), name="教室占用安排字段")
            _require(_integer(event["day"], 1, 7) and _weeks(event["weeks"]), "教室占用星期与周次")
            _require(event["session"] in ("regular", "noon"), "教室占用时段")
            maximum = 2 if event["session"] == "noon" else 13
            _require(_integer(event["start"], 1, maximum) and _integer(event["end"], event["start"], maximum), "教室占用节次")
    return room_ids


def validate_workspace(value):
    _within_size(value, MAX_WORKSPACE_BYTES, "学习工作区不能超过 4 MB")
    _object(value, ("version", "timetable", "classrooms", "favorites"), name="工作区字段")
    _require(type(value["version"]) is int and value["version"] == 1, "工作区版本")
    if value["timetable"] is not None:
        validate_timetable(value["timetable"])
    room_ids = validate_classrooms(value["classrooms"]) if value["classrooms"] is not None else set()
    favorites = value["favorites"]
    _require(isinstance(favorites, list) and len(favorites) <= 1000, "收藏教室列表")
    _require(all(_text(room_id, 200, False) and room_id in room_ids for room_id in favorites), "收藏教室不存在")
    _require(len(set(favorites)) == len(favorites), "收藏教室重复")
    return value
