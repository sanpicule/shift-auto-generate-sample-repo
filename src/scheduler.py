from __future__ import annotations

import argparse
import calendar
import csv
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from ortools.sat.python import cp_model


SHIFT_OFF = "OFF"
SHIFT_DAY = "DAY"
SHIFT_NIGHT = "NIGHT"
SHIFT_AFTER_NIGHT = "AFTER_NIGHT"
SHIFT_SUB_OFF = "SUB_OFF"
SHIFTS = [SHIFT_OFF, SHIFT_DAY, SHIFT_NIGHT, SHIFT_AFTER_NIGHT, SHIFT_SUB_OFF]
REST_SHIFTS = {SHIFT_OFF, SHIFT_SUB_OFF}
WORK_SHIFTS = {SHIFT_DAY, SHIFT_NIGHT, SHIFT_AFTER_NIGHT}
SHIFT_LABELS = {
    SHIFT_OFF: "休",
    SHIFT_DAY: "日",
    SHIFT_NIGHT: "直",
    SHIFT_AFTER_NIGHT: "明",
    SHIFT_SUB_OFF: "代",
}
WEEKDAY_LABELS = ["月", "火", "水", "木", "金", "土", "日"]
OUTPUT_DIR = Path("outputs")


@dataclass(frozen=True)
class ShiftType:
    code: str
    name: str
    time: str | None = None
    required_nurses: int = 0


@dataclass(frozen=True)
class StaffProfile:
    staff_id: str
    staff_type: str
    allowed_shifts: tuple[str, ...]
    max_consecutive_days: int
    notes: str = ""
    max_monthly_shifts: dict[str, int] = field(default_factory=dict)
    requires_specific_dates: bool = False


@dataclass(frozen=True)
class ShiftRequest:
    staff_id: str
    date: str
    requested_shift: str
    note: str = ""


@dataclass(frozen=True)
class SchedulingConfig:
    hospital_name: str
    department: str
    shift_types: dict[str, ShiftType]
    staff_profiles: tuple[StaffProfile, ...]
    mandatory_consecutive_holidays_per_month: int
    reward_shift: str
    create_after_requests: bool
    shift_requests: tuple[ShiftRequest, ...]


DEFAULT_CONFIG = SchedulingConfig(
    hospital_name="卓麻会",
    department="病棟",
    shift_types={
        SHIFT_DAY: ShiftType(SHIFT_DAY, "日勤", "08:30-17:00", required_nurses=3),
        SHIFT_NIGHT: ShiftType(SHIFT_NIGHT, "当直", "16:30-09:00", required_nurses=2),
        SHIFT_AFTER_NIGHT: ShiftType(SHIFT_AFTER_NIGHT, "明け"),
        SHIFT_OFF: ShiftType(SHIFT_OFF, "休み"),
        SHIFT_SUB_OFF: ShiftType(SHIFT_SUB_OFF, "代休"),
    },
    staff_profiles=(
        StaffProfile("A", "常勤", (SHIFT_DAY, SHIFT_OFF), max_consecutive_days=4, notes="日勤のみの勤務"),
        StaffProfile(
            "B",
            "常勤",
            (SHIFT_NIGHT, SHIFT_AFTER_NIGHT, SHIFT_OFF),
            max_consecutive_days=6,
            notes="当直のみ。当明け当明け当明けの6連勤可能",
        ),
        StaffProfile("C", "常勤", tuple(SHIFTS), max_consecutive_days=4, notes="すべての勤務可能"),
        StaffProfile("D", "常勤", tuple(SHIFTS), max_consecutive_days=4, notes="すべての勤務可能"),
        StaffProfile("E", "常勤", tuple(SHIFTS), max_consecutive_days=4, notes="すべての勤務可能"),
        StaffProfile("F", "常勤", tuple(SHIFTS), max_consecutive_days=4, notes="すべての勤務可能"),
        StaffProfile(
            "G",
            "非常勤",
            (SHIFT_NIGHT, SHIFT_AFTER_NIGHT, SHIFT_OFF),
            max_consecutive_days=4,
            max_monthly_shifts={SHIFT_NIGHT: 2},
            requires_specific_dates=True,
            notes="当直月2回程度日にち指定",
        ),
    ),
    mandatory_consecutive_holidays_per_month=1,
    reward_shift=SHIFT_SUB_OFF,
    create_after_requests=True,
    shift_requests=(
        ShiftRequest(
            staff_id="G",
            date="YYYY-MM-DD",
            requested_shift=SHIFT_NIGHT,
            note="非常勤Gの指定日（システム実行時にここを埋める）",
        ),
    ),
)


def parse_request(request_text: str, year: int, month: int) -> ShiftRequest:
    parts = request_text.split(":")
    if len(parts) != 3:
        raise ValueError("Request must be STAFF_ID:YYYY-MM-DD:SHIFT or STAFF_ID:DD:SHIFT.")

    staff_id, raw_date, shift_code = parts
    if shift_code not in SHIFTS:
        raise ValueError(f"Unsupported shift in request: {shift_code}")

    if len(raw_date) == 2 and raw_date.isdigit():
        date = f"{year}-{month:02d}-{int(raw_date):02d}"
    else:
        date = raw_date
    return ShiftRequest(staff_id=staff_id, date=date, requested_shift=shift_code)


def resolve_requests(config: SchedulingConfig, year: int, month: int, request_texts: list[str]) -> tuple[ShiftRequest, ...]:
    requests = []
    prefix = f"{year}-{month:02d}-"

    for request in config.shift_requests:
        if request.date.startswith(prefix):
            requests.append(request)

    for request_text in request_texts:
        requests.append(parse_request(request_text, year, month))

    return tuple(requests)


def count_required_holiday_staff(config: SchedulingConfig) -> int:
    return len(config.staff_profiles)


def diagnose_infeasibility(config: SchedulingConfig, year: int, month: int, requests: tuple[ShiftRequest, ...]) -> list[str]:
    days_in_month = calendar.monthrange(year, month)[1]
    day_required = config.shift_types[SHIFT_DAY].required_nurses
    night_required = config.shift_types[SHIFT_NIGHT].required_nurses

    minimum_assignments = days_in_month * (day_required + night_required) + (days_in_month - 1) * night_required
    minimum_holiday_days = 2 * config.mandatory_consecutive_holidays_per_month * count_required_holiday_staff(config)
    maximum_assignments = days_in_month * len(config.staff_profiles) - minimum_holiday_days

    diagnostics = []
    if minimum_assignments > maximum_assignments:
        diagnostics.append(
            "月内で最低限必要な勤務数がスタッフ総日数を超えています "
            f"(必要 {minimum_assignments} 枠, 連休ルール考慮後の上限 {maximum_assignments} 枠)。"
        )

    if day_required + night_required + night_required >= len(config.staff_profiles):
        diagnostics.append(
            "2日目以降は DAY + NIGHT + 前日NIGHT由来のAFTER_NIGHT で "
            f"{day_required + night_required + night_required} 名が必要で、スタッフ総数 {len(config.staff_profiles)} 名では休み要員を確保できません。"
        )

    g_profile = next((staff for staff in config.staff_profiles if staff.staff_id == "G"), None)
    g_requests = [request for request in requests if request.staff_id == "G" and request.requested_shift == SHIFT_NIGHT]
    if g_profile and g_profile.requires_specific_dates and not g_requests:
        diagnostics.append("G は日にち指定の NIGHT 希望が必要ですが、今月の具体的な希望日がありません。")

    return diagnostics


def build_schedule(
    config: SchedulingConfig,
    year: int = 2026,
    month: int = 4,
    requests: tuple[ShiftRequest, ...] = (),
) -> dict[str, list[str]]:
    days_in_month = calendar.monthrange(year, month)[1]
    weekdays = [calendar.weekday(year, month, day) for day in range(1, days_in_month + 1)]
    weekday_days = [index for index, weekday in enumerate(weekdays) if weekday < 5]
    saturday_days = [index for index, weekday in enumerate(weekdays) if weekday == 5]
    sunday_days = [index for index, weekday in enumerate(weekdays) if weekday == 6]
    staff_by_id = {staff.staff_id: staff for staff in config.staff_profiles}

    model = cp_model.CpModel()
    shifts: dict[tuple[str, int, str], cp_model.IntVar] = {}

    for staff in config.staff_profiles:
        for day in range(days_in_month):
            for shift in SHIFTS:
                shifts[(staff.staff_id, day, shift)] = model.NewBoolVar(f"shift_{staff.staff_id}_{day + 1}_{shift}")

    request_map: dict[tuple[str, int], str] = {}
    specific_dates_by_staff: dict[str, set[int]] = {}
    for request in requests:
        if request.staff_id not in staff_by_id:
            raise ValueError(f"Unknown staff_id in request: {request.staff_id}")
        request_date = datetime.strptime(request.date, "%Y-%m-%d")
        if request_date.year != year or request_date.month != month:
            raise ValueError(f"Request {request.staff_id}:{request.date}:{request.requested_shift} is outside the target month.")
        day_index = request_date.day - 1
        request_map[(request.staff_id, day_index)] = request.requested_shift
        specific_dates_by_staff.setdefault(request.staff_id, set()).add(day_index)

    for staff in config.staff_profiles:
        allowed = set(staff.allowed_shifts)
        for day in range(days_in_month):
            model.Add(sum(shifts[(staff.staff_id, day, shift)] for shift in SHIFTS) == 1)
            for shift in SHIFTS:
                if shift not in allowed:
                    model.Add(shifts[(staff.staff_id, day, shift)] == 0)

            if weekdays[day] >= 5:
                model.Add(shifts[(staff.staff_id, day, SHIFT_SUB_OFF)] == 0)

            if (staff.staff_id, day) in request_map:
                requested_shift = request_map[(staff.staff_id, day)]
                model.Add(shifts[(staff.staff_id, day, requested_shift)] == 1)

        model.Add(shifts[(staff.staff_id, 0, SHIFT_AFTER_NIGHT)] == 0)

        for day in range(days_in_month - 1):
            model.Add(shifts[(staff.staff_id, day, SHIFT_NIGHT)] == shifts[(staff.staff_id, day + 1, SHIFT_AFTER_NIGHT)])

        if staff.staff_id != "B":
            for day in range(days_in_month - 2):
                model.Add(shifts[(staff.staff_id, day, SHIFT_NIGHT)] <= shifts[(staff.staff_id, day + 2, SHIFT_OFF)])

        max_consecutive = staff.max_consecutive_days
        for start_day in range(days_in_month - max_consecutive):
            model.Add(
                sum(
                    shifts[(staff.staff_id, day, SHIFT_DAY)]
                    + shifts[(staff.staff_id, day, SHIFT_NIGHT)]
                    + shifts[(staff.staff_id, day, SHIFT_AFTER_NIGHT)]
                    for day in range(start_day, start_day + max_consecutive + 1)
                )
                <= max_consecutive
            )

        sub_off_count = sum(shifts[(staff.staff_id, day, SHIFT_SUB_OFF)] for day in weekday_days)
        qualifying_weekend_work = (
            sum(shifts[(staff.staff_id, day, SHIFT_NIGHT)] for day in saturday_days)
            + sum(shifts[(staff.staff_id, day, SHIFT_NIGHT)] for day in sunday_days)
            + sum(shifts[(staff.staff_id, day, SHIFT_DAY)] for day in sunday_days)
        )
        model.Add(sub_off_count == qualifying_weekend_work)

        if config.mandatory_consecutive_holidays_per_month > 0:
            consecutive_holiday_flags = []
            for day in range(days_in_month - 1):
                holiday_pair = model.NewBoolVar(f"holiday_pair_{staff.staff_id}_{day + 1}")
                current_rest = shifts[(staff.staff_id, day, SHIFT_OFF)] + shifts[(staff.staff_id, day, SHIFT_SUB_OFF)]
                next_rest = shifts[(staff.staff_id, day + 1, SHIFT_OFF)] + shifts[(staff.staff_id, day + 1, SHIFT_SUB_OFF)]
                model.Add(holiday_pair <= current_rest)
                model.Add(holiday_pair <= next_rest)
                model.Add(holiday_pair >= current_rest + next_rest - 1)
                consecutive_holiday_flags.append(holiday_pair)
            model.Add(sum(consecutive_holiday_flags) >= config.mandatory_consecutive_holidays_per_month)

        for shift_code, limit in staff.max_monthly_shifts.items():
            model.Add(sum(shifts[(staff.staff_id, day, shift_code)] for day in range(days_in_month)) <= limit)

        if staff.requires_specific_dates:
            requested_night_days = specific_dates_by_staff.get(staff.staff_id, set())
            for day in range(days_in_month):
                if day not in requested_night_days:
                    model.Add(shifts[(staff.staff_id, day, SHIFT_NIGHT)] == 0)

    for day in range(days_in_month):
        model.Add(
            sum(shifts[(staff.staff_id, day, SHIFT_DAY)] for staff in config.staff_profiles)
            == config.shift_types[SHIFT_DAY].required_nurses
        )
        model.Add(
            sum(shifts[(staff.staff_id, day, SHIFT_NIGHT)] for staff in config.staff_profiles)
            == config.shift_types[SHIFT_NIGHT].required_nurses
        )

    sunday_off_counts: dict[str, cp_model.IntVar] = {}
    max_sunday_off = model.NewIntVar(0, len(sunday_days), "max_sunday_off")
    min_sunday_off = model.NewIntVar(0, len(sunday_days), "min_sunday_off")
    total_day_night_counts: dict[str, cp_model.IntVar] = {}
    max_day_night = model.NewIntVar(0, days_in_month * 2, "max_day_night")
    min_day_night = model.NewIntVar(0, days_in_month * 2, "min_day_night")

    for staff in config.staff_profiles:
        sunday_off = model.NewIntVar(0, len(sunday_days), f"sunday_off_{staff.staff_id}")
        model.Add(sunday_off == sum(shifts[(staff.staff_id, day, SHIFT_OFF)] for day in sunday_days))
        sunday_off_counts[staff.staff_id] = sunday_off
        model.Add(sunday_off <= max_sunday_off)
        model.Add(sunday_off >= min_sunday_off)

        total_day_night = model.NewIntVar(0, days_in_month * 2, f"day_night_{staff.staff_id}")
        model.Add(
            total_day_night
            == sum(
                shifts[(staff.staff_id, day, SHIFT_DAY)] + shifts[(staff.staff_id, day, SHIFT_NIGHT)]
                for day in range(days_in_month)
            )
        )
        total_day_night_counts[staff.staff_id] = total_day_night
        model.Add(total_day_night <= max_day_night)
        model.Add(total_day_night >= min_day_night)

    model.Minimize((max_sunday_off - min_sunday_off) * 100 + (max_day_night - min_day_night) * 10)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 30
    solver.parameters.num_search_workers = 8

    status = solver.Solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        diagnostics = diagnose_infeasibility(config, year, month, requests)
        detail = "\n".join(f"- {message}" for message in diagnostics) if diagnostics else "- 追加診断はありません。"
        raise RuntimeError(
            f"Shift generation failed for {year}-{month:02d}: solver status={solver.StatusName(status)}\n"
            "Likely causes:\n"
            f"{detail}"
        )

    schedule: dict[str, list[str]] = {}
    for staff in config.staff_profiles:
        assignments = []
        for day in range(days_in_month):
            assigned_shift = next(
                shift for shift in SHIFTS if solver.Value(shifts[(staff.staff_id, day, shift)]) == 1
            )
            assignments.append(assigned_shift)
        schedule[staff.staff_id] = assignments

    return schedule


def print_schedule(schedule: dict[str, list[str]], config: SchedulingConfig, year: int, month: int) -> None:
    days_in_month = calendar.monthrange(year, month)[1]
    headers = ["Staff"] + [
        f"{day}({WEEKDAY_LABELS[calendar.weekday(year, month, day)]})" for day in range(1, days_in_month + 1)
    ]
    print(f"{config.hospital_name} {config.department} Shift Schedule: {year}-{month:02d}")
    print("Legend:\t休=OFF\t日=DAY\t直=NIGHT\t明=AFTER_NIGHT\t代=SUB_OFF")
    print("\t".join(headers))

    for staff in config.staff_profiles:
        labels = [SHIFT_LABELS[shift] for shift in schedule[staff.staff_id]]
        print("\t".join([staff.staff_id] + labels))


def export_schedule_to_csv(schedule: dict[str, list[str]], config: SchedulingConfig, year: int, month: int) -> Path:
    days_in_month = calendar.monthrange(year, month)[1]
    headers = ["Staff"] + [
        f"{day}({WEEKDAY_LABELS[calendar.weekday(year, month, day)]})" for day in range(1, days_in_month + 1)
    ]
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_path = OUTPUT_DIR / f"schedule_{year}_{month:02d}_{timestamp}.csv"

    with output_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow([config.hospital_name, config.department, f"{year}-{month:02d}"])
        writer.writerow(headers)
        for staff in config.staff_profiles:
            labels = [SHIFT_LABELS[shift] for shift in schedule[staff.staff_id]]
            writer.writerow([staff.staff_id, *labels])

    return output_path


def validate_schedule(
    schedule: dict[str, list[str]],
    config: SchedulingConfig,
    year: int,
    month: int,
    requests: tuple[ShiftRequest, ...],
) -> None:
    days_in_month = calendar.monthrange(year, month)[1]
    weekdays = [calendar.weekday(year, month, day) for day in range(1, days_in_month + 1)]
    staff_by_id = {staff.staff_id: staff for staff in config.staff_profiles}
    request_map: dict[tuple[str, int], str] = {}
    for request in requests:
        request_date = datetime.strptime(request.date, "%Y-%m-%d")
        request_map[(request.staff_id, request_date.day - 1)] = request.requested_shift

    for staff_id, assignments in schedule.items():
        staff = staff_by_id[staff_id]
        allowed = set(staff.allowed_shifts)
        if len(assignments) != days_in_month:
            raise ValueError(f"{staff_id} has an invalid number of assignments.")

        for day, shift in enumerate(assignments):
            if shift not in allowed:
                raise ValueError(f"{staff_id} has disallowed shift {shift} on day {day + 1}.")
            if weekdays[day] >= 5 and shift == SHIFT_SUB_OFF:
                raise ValueError(f"{staff_id} has SUB_OFF on a weekend at day {day + 1}.")
            if shift == SHIFT_AFTER_NIGHT and (day == 0 or assignments[day - 1] != SHIFT_NIGHT):
                raise ValueError(f"{staff_id} has AFTER_NIGHT without previous NIGHT on day {day + 1}.")
            if shift == SHIFT_NIGHT and day < days_in_month - 1 and assignments[day + 1] != SHIFT_AFTER_NIGHT:
                raise ValueError(f"{staff_id} is missing AFTER_NIGHT after NIGHT on day {day + 1}.")
            if staff_id != "B" and shift == SHIFT_NIGHT and day < days_in_month - 2 and assignments[day + 2] != SHIFT_OFF:
                raise ValueError(f"{staff_id} is missing OFF two days after NIGHT on day {day + 1}.")

            if (staff_id, day) in request_map and shift != request_map[(staff_id, day)]:
                raise ValueError(f"{staff_id} does not satisfy the request on day {day + 1}.")

        max_consecutive = staff.max_consecutive_days
        for start_day in range(days_in_month - max_consecutive):
            working_days = sum(1 for shift in assignments[start_day : start_day + max_consecutive + 1] if shift in WORK_SHIFTS)
            if working_days > max_consecutive:
                raise ValueError(f"{staff_id} exceeds max_consecutive_days={max_consecutive}.")

        sub_off_count = sum(1 for day, shift in enumerate(assignments) if weekdays[day] < 5 and shift == SHIFT_SUB_OFF)
        qualifying_weekend_work = sum(
            1
            for day, shift in enumerate(assignments)
            if (weekdays[day] == 5 and shift == SHIFT_NIGHT)
            or (weekdays[day] == 6 and shift in (SHIFT_DAY, SHIFT_NIGHT))
        )
        if sub_off_count != qualifying_weekend_work:
            raise ValueError(f"{staff_id} has inconsistent SUB_OFF count.")

        if config.mandatory_consecutive_holidays_per_month > 0:
            consecutive_holidays = sum(
                1
                for day in range(days_in_month - 1)
                if assignments[day] in REST_SHIFTS and assignments[day + 1] in REST_SHIFTS
            )
            if consecutive_holidays < config.mandatory_consecutive_holidays_per_month:
                raise ValueError(f"{staff_id} is missing consecutive holidays.")

        for shift_code, limit in staff.max_monthly_shifts.items():
            if sum(1 for shift in assignments if shift == shift_code) > limit:
                raise ValueError(f"{staff_id} exceeds the monthly limit for {shift_code}.")

        if staff.requires_specific_dates:
            allowed_night_days = {
                datetime.strptime(request.date, "%Y-%m-%d").day - 1
                for request in requests
                if request.staff_id == staff_id and request.requested_shift == SHIFT_NIGHT
            }
            for day, shift in enumerate(assignments):
                if shift == SHIFT_NIGHT and day not in allowed_night_days:
                    raise ValueError(f"{staff_id} has NIGHT on a non-requested date.")

    for day in range(days_in_month):
        day_count = sum(1 for assignments in schedule.values() if assignments[day] == SHIFT_DAY)
        night_count = sum(1 for assignments in schedule.values() if assignments[day] == SHIFT_NIGHT)
        if day_count != config.shift_types[SHIFT_DAY].required_nurses:
            raise ValueError(f"Day {day + 1} has an invalid DAY count.")
        if night_count != config.shift_types[SHIFT_NIGHT].required_nurses:
            raise ValueError(f"Day {day + 1} has an invalid NIGHT count.")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate a monthly nurse shift schedule with Google OR-Tools.")
    parser.add_argument("year", nargs="?", type=int, default=2026)
    parser.add_argument("month", nargs="?", type=int, default=4)
    parser.add_argument(
        "--request",
        action="append",
        default=[],
        help="Add a shift request in the form STAFF_ID:YYYY-MM-DD:SHIFT or STAFF_ID:DD:SHIFT.",
    )
    return parser.parse_args()


def main() -> None:
    load_dotenv()
    args = parse_args()
    requests = resolve_requests(DEFAULT_CONFIG, args.year, args.month, args.request)
    try:
        schedule = build_schedule(DEFAULT_CONFIG, args.year, args.month, requests)
    except RuntimeError as error:
        raise SystemExit(str(error))
    validate_schedule(schedule, DEFAULT_CONFIG, args.year, args.month, requests)
    print_schedule(schedule, DEFAULT_CONFIG, args.year, args.month)
    output_path = export_schedule_to_csv(schedule, DEFAULT_CONFIG, args.year, args.month)
    print(f"\nCSV saved to: {output_path}")


if __name__ == "__main__":
    main()
