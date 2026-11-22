#!/usr/bin/env python3
"""E031: authored opportunities to visit one fictional reading room.

Standard library only, Python 3.10+. Integer minutes, half-open availability
intervals, inclusive ranges of possible reading starts. This is a consistency
check of declared inputs; it does not observe people, permission or desire.
"""

from dataclasses import dataclass, replace
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import platform


DAY_END = 24 * 60
Intervals = tuple[tuple[int, int], ...]


def minute(value: int, label: str) -> int:
    if type(value) is not int or not 0 <= value <= DAY_END:
        raise ValueError(f"{label} must be an integer minute in [0, 1440]")
    return value


def normalize(intervals: Intervals) -> Intervals:
    """A union of half-open intervals; adjacent intervals are continuous."""
    ordered = []
    for start, end in intervals:
        minute(start, "interval start")
        minute(end, "interval end")
        if start >= end:
            raise ValueError("availability intervals must have positive length")
        ordered.append((start, end))
    merged = []
    for start, end in sorted(ordered):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return tuple(merged)


def merge_starts(ranges: Intervals) -> Intervals:
    """Union of inclusive integer-minute ranges, which may contain one point."""
    merged = []
    for start, end in sorted(ranges):
        if merged and start <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return tuple(merged)


@dataclass(frozen=True)
class Reader:
    identifier: str
    label: str
    free: Intervals
    outbound: int
    inbound: int
    credential: Intervals
    notice: int | None

    def __post_init__(self):
        if not isinstance(self.identifier, str) or not self.identifier:
            raise ValueError("reader identifier must be nonempty")
        minute(self.outbound, "outbound duration")
        minute(self.inbound, "inbound duration")
        if self.notice is not None:
            minute(self.notice, "notice")
        object.__setattr__(self, "free", normalize(self.free))
        object.__setattr__(self, "credential", normalize(self.credential))


def feasible_starts(reader: Reader, room: Intervals, material: Intervals,
                    duration: int, notified: bool) -> Intervals:
    """Return all integer reading-start times admitted by the given route.

    Outbound and return transport is available at every minute. Any waiting
    itinerary can therefore delay its departure to start - outbound without
    losing feasibility. This simplification would not hold for fixed ferries.
    """
    room, material = normalize(room), normalize(material)
    minute(duration, "reading duration")
    if duration == 0:
        raise ValueError("reading duration must be positive")
    if type(notified) is not bool:
        raise ValueError("notified must be a boolean")
    if notified and reader.notice is None:
        return ()
    ranges = []
    for free, opening, available, credential in product(
            reader.free, room, material, reader.credential):
        lower = max(opening[0], available[0], credential[0],
                    free[0] + reader.outbound)
        if notified:
            lower = max(lower, reader.notice + reader.outbound)
        upper = min(opening[1] - duration, available[1] - duration,
                    credential[1] - duration,
                    free[1] - duration - reader.inbound)
        if lower <= upper:
            ranges.append((lower, upper))
    return merge_starts(tuple(ranges))


def points(ranges: Intervals) -> set[int]:
    return {t for start, end in ranges for t in range(start, end + 1)}


def covers(intervals: Intervals, start: int, end: int) -> bool:
    return any(a <= start and end <= b for a, b in intervals)


def brute_starts(reader: Reader, room: Intervals, material: Intervals,
                 duration: int, notified: bool, horizon: int) -> set[int]:
    """Independent small-world oracle: enumerate departure and reading time.

    This uses no lower/upper range formula and explicitly allows waiting.
    Inputs in the oracle family are already canonical single intervals.
    """
    found = set()
    for departure in range(horizon + 1):
        if notified and (reader.notice is None or departure < reader.notice):
            continue
        arrival = departure + reader.outbound
        for start in range(horizon + 1):
            end = start + duration
            home = end + reader.inbound
            if (arrival <= start and covers(reader.free, departure, home)
                    and covers(room, start, end)
                    and covers(material, start, end)
                    and covers(reader.credential, start, end)):
                found.add(start)
    return found


def clock(t: int) -> str:
    return f"{t // 60:02d}:{t % 60:02d}"


def show_intervals(intervals: Intervals) -> list[list[str]]:
    return [[clock(a), clock(b)] for a, b in intervals]


def opportunity(reader: Reader, room: Intervals, material: Intervals,
                duration: int, notified: bool) -> dict:
    ranges = feasible_starts(reader, room, material, duration, notified)
    first = ranges[0][0] if ranges else None
    witness = None if first is None else {
        "departure": clock(first - reader.outbound),
        "arrival": clock(first),
        "reading_start": clock(first),
        "reading_end": clock(first + duration),
        "home": clock(first + duration + reader.inbound),
    }
    return {
        "possible": bool(ranges),
        "reading_start_ranges_inclusive": show_intervals(ranges),
        "earliest_feasible_itinerary": witness,
    }


def scenarios() -> tuple[list[Reader], list[dict]]:
    full = ((480, 1260),)
    readers = [
        Reader("K", "岸辺", ((480, 720),), 15, 15, full, 480),
        Reader("F", "港", ((1050, 1260),), 15, 15, full, 480),
        Reader("T", "坂", ((540, 600),), 45, 45, full, 480),
        Reader("Q", "渡", ((540, 600),), 15, 15, ((600, 1260),), 480),
        Reader("N", "汐", ((480, 750),), 15, 15, full, 705),
    ]
    definitions = [
        ("baseline", ((540, 720),), {}, "昼の開室"),
        ("add_evening", ((540, 720), (1080, 1200)), {}, "夕方の開室を追加"),
        ("faster_route", ((540, 720),),
         {"T": {"outbound": 15, "inbound": 15}}, "坂の往復所要時間だけを変更"),
        ("earlier_credential", ((540, 720),),
         {"Q": {"credential": ((540, 1260),)}}, "渡の資格開始だけを変更"),
        ("earlier_notice", ((540, 720),),
         {"N": {"notice": 540}}, "汐への通知だけを早める"),
        ("combined", ((540, 720), (1080, 1200)),
         {"T": {"outbound": 15, "inbound": 15},
          "Q": {"credential": ((540, 1260),)},
          "N": {"notice": 540}}, "四つの追加・変更を併用"),
        ("evening_replacement", ((1080, 1260),), {}, "昼三時間を夕方三時間へ移す"),
    ]
    variants = [
        {"id": identifier, "label": label, "room": room,
         "overrides": overrides,
         "readers": [replace(r, **overrides.get(r.identifier, {})) for r in readers]}
        for identifier, room, overrides, label in definitions
    ]
    return readers, variants


def require(condition: bool, message: str):
    if not condition:
        raise RuntimeError(message)


def run_checks(readers: list[Reader], variants: list[dict]) -> dict:
    material, duration = ((480, 1260),), 30
    expected = {
        "baseline": (["K", "N"], ["K"]),
        "add_evening": (["K", "F", "N"], ["K", "F"]),
        "faster_route": (["K", "T", "N"], ["K", "T"]),
        "earlier_credential": (["K", "Q", "N"], ["K", "Q"]),
        "earlier_notice": (["K", "N"], ["K", "N"]),
        "combined": (["K", "F", "T", "Q", "N"], ["K", "F", "T", "Q", "N"]),
        "evening_replacement": (["F"], ["F"]),
    }
    for variant in variants:
        for index, notified in enumerate((False, True)):
            actual = [r.identifier for r in variant["readers"]
                      if feasible_starts(r, variant["room"], material, duration, notified)]
            require(actual == expected[variant["id"]][index],
                    f"unexpected coverage: {variant['id']} / {notified}")

    oracle_configurations = 0
    for free, room, credential, available, outbound, inbound, reading, notice in product(
            (((0, 6),), ((1, 5),)),
            (((1, 4),), ((3, 6),)),
            (((0, 6),), ((2, 5),), ()),
            (((0, 6),), ((2, 6),), ()),
            (0, 1, 2), (0, 1, 2), (1, 2), (None, 0, 2, 5)):
        person = Reader("oracle", "oracle", free, outbound, inbound, credential, notice)
        for notified in (False, True):
            analytical = points(feasible_starts(person, room, available, reading, notified))
            enumerated = brute_starts(person, room, available, reading, notified, 6)
            require(analytical == enumerated, "interval/oracle disagreement")
        oracle_configurations += 1
    require(oracle_configurations == 2592, "unexpected oracle family size")

    named = []

    def case(name, condition):
        require(condition, name)
        named.append(name)

    by_id = {r.identifier: r for r in readers}
    base_room = ((540, 720),)
    check = lambda r, room=base_room, mat=material, notified=True: feasible_starts(
        r, room, mat, duration, notified)
    n = by_id["N"]
    case("notice_at_11_15_admits_exact_last_start",
         check(replace(n, notice=675)) == ((690, 690),))
    witness = opportunity(replace(n, notice=675), base_room, material, duration, True)
    case("last_start_finishes_at_closure_and_returns_at_12_15",
         witness["earliest_feasible_itinerary"] == {
             "departure": "11:15", "arrival": "11:30", "reading_start": "11:30",
             "reading_end": "12:00", "home": "12:15"})
    case("notice_one_minute_later_misses_the_visit", not check(replace(n, notice=676)))
    case("absent_notice_preserves_structural_opportunity",
         bool(check(replace(n, notice=None), notified=False))
         and not check(replace(n, notice=None)))
    snapshot = 705
    case("all_instantaneous_gates_true_still_no_full_trip",
         covers(n.free, snapshot, snapshot + 1)
         and covers(base_room, snapshot, snapshot + 1)
         and covers(n.credential, snapshot, snapshot + 1)
         and covers(material, snapshot, snapshot + 1)
         and n.notice <= snapshot and not check(n))
    q = by_id["Q"]
    case("nonempty_conditions_at_different_times_do_not_make_a_visit",
         bool(q.free) and bool(q.credential) and bool(base_room)
         and q.notice is not None and not check(q, notified=False))
    k = by_id["K"]
    case("closed_room_blocks_both_stages",
         not check(k, room=()) and not check(k, room=(), notified=False))
    case("missing_material_blocks_both_stages",
         not check(k, mat=()) and not check(k, mat=(), notified=False))
    case("no_credential_blocks_both_stages",
         not check(replace(k, credential=()))
         and not check(replace(k, credential=()), notified=False))
    case("no_free_time_blocks_both_stages",
         not check(replace(k, free=())) and not check(replace(k, free=()), notified=False))
    case("adjacent_room_intervals_allow_continuous_reading",
         check(k, room=((540, 555), (555, 600))) == ((540, 570),))
    case("separated_short_openings_do_not_add_to_one_reading",
         not check(k, room=((540, 555), (560, 575))))
    case("adjacent_free_windows_are_one_continuous_window",
         check(replace(k, free=((480, 540), (540, 720)))) == check(k))
    case("a_one_way_visit_is_not_a_feasible_round_trip",
         not check(replace(k, free=((540, 585),))))
    case("room_time_total_and_count_can_match_but_people_differ",
         sum(b - a for a, b in variants[0]["room"])
         == sum(b - a for a, b in variants[-1]["room"]) == 180
         and len(expected["baseline"][1]) == len(expected["evening_replacement"][1]) == 1
         and set(expected["baseline"][1]).isdisjoint(expected["evening_replacement"][1]))

    inclusion_checks = 0
    for variant in variants:
        for r in variant["readers"]:
            structural = points(check(r, room=variant["room"], notified=False))
            notified = points(check(r, room=variant["room"], notified=True))
            require(notified <= structural, "notification created a structural itinerary")
    named.append("notified_opportunities_are_a_subset_for_all_35_reader_variants")
    for variant in variants[1:6]:
        for old, new in zip(readers, variant["readers"]):
            for notified in (False, True):
                require(points(check(old, notified=notified))
                        <= points(check(new, room=variant["room"], notified=notified)),
                        "an additive intervention removed opportunity")
                inclusion_checks += 1
    combined = variants[5]
    for variant in variants[1:5]:
        for old, new in zip(variant["readers"], combined["readers"]):
            for notified in (False, True):
                require(points(check(old, room=variant["room"], notified=notified))
                        <= points(check(new, room=combined["room"], notified=notified)),
                        "the combined intervention lost an individual improvement")
                inclusion_checks += 1

    invalid = [
        ("negative_outbound", lambda: replace(k, outbound=-1)),
        ("negative_return", lambda: replace(k, inbound=-1)),
        ("boolean_travel", lambda: replace(k, outbound=True)),
        ("zero_length_credential", lambda: replace(k, credential=((540, 540),))),
        ("reversed_free_window", lambda: replace(k, free=((600, 540),))),
        ("boolean_interval_endpoint", lambda: replace(k, free=((True, 600),))),
        ("beyond_day_interval", lambda: replace(k, free=((540, 1441),))),
        ("negative_notice", lambda: replace(k, notice=-1)),
        ("beyond_day_notice", lambda: replace(k, notice=1441)),
        ("boolean_notice", lambda: replace(k, notice=False)),
        ("zero_reading_duration", lambda: feasible_starts(k, base_room, material, 0, True)),
        ("boolean_reading_duration", lambda: feasible_starts(k, base_room, material, True, True)),
        ("reversed_room_interval", lambda: check(k, room=((720, 540),))),
        ("zero_length_material_interval", lambda: check(k, mat=((540, 540),))),
    ]
    rejected = []
    for name, call in invalid:
        try:
            call()
        except ValueError:
            rejected.append(name)
        else:
            raise RuntimeError(f"invalid input accepted: {name}")
    return {
        "status": "passed",
        "scenario_count": len(variants),
        "reader_variant_pairs": len(readers) * len(variants),
        "expected_coverage_comparisons": len(variants) * 2,
        "oracle_configurations": oracle_configurations,
        "oracle_stage_comparisons": oracle_configurations * 2,
        "named_checks_count": len(named),
        "named_checks": named,
        "additive_start_set_inclusion_checks": inclusion_checks,
        "rejected_invalid_inputs_count": len(rejected),
        "rejected_invalid_inputs": rejected,
    }


def main():
    readers, variants = scenarios()
    material, duration = ((480, 1260),), 30
    checks = run_checks(readers, variants)
    rendered = []
    for variant in variants:
        per_reader = {}
        for r in variant["readers"]:
            per_reader[r.identifier] = {
                "label": r.label,
                "structural": opportunity(r, variant["room"], material, duration, False),
                "notified": opportunity(r, variant["room"], material, duration, True),
            }
        rendered.append({
            "id": variant["id"], "label": variant["label"],
            "room_hours_half_open": show_intervals(variant["room"]),
            "reader_overrides_minutes": variant["overrides"],
            "structural_reader_ids": [identifier for identifier, r in per_reader.items()
                                      if r["structural"]["possible"]],
            "notified_reader_ids": [identifier for identifier, r in per_reader.items()
                                    if r["notified"]["possible"]],
            "readers": per_reader,
        })
    output = {
        "experiment": "E031 — 開いていた閲覧室",
        "authored_on": "2026-11-22",
        "python": platform.python_version(),
        "source_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "kind": "authored fictional finite model, not empirical data",
        "assumptions": [
            "I1 reached West Island on Day 3; this calculation covers Day 4 only.",
            "All times are integer minutes after Day 4 midnight; availability is half-open.",
            "Reading-start ranges are inclusive; ending at closure and returning at the free-window end are allowed.",
            "Transport is available at every minute with fixed outbound and return durations; no ferry timetable is modeled.",
            "The complete trip must fit one continuous free window; the complete reading interval must fit room, material and credential availability.",
            "A notice supplies the modeled location and hours; departure at its receipt is allowed without preparation delay.",
            "A None notice means no receipt through the declared route within the modeled day, not an unknown notice history.",
            "Structural opportunity ignores notice; notified opportunity uses only this declared notice route.",
            "No notified opportunity does not rule out accidental visits, oral messages, prior knowledge or unmodeled routes.",
            "Credential changes are stipulated valid in their comparison worlds; the code verifies no actual authority or consent.",
            "No seat capacity, competing visits, transport cost, route hazards, accessibility needs or reading ability is modeled.",
            "A witness is a possible itinerary, not a prediction or observed visit.",
            "The required thirty minutes reserve an access interval; they do not guarantee actual reading or comprehension.",
        ],
        "opportunity_scope": {
            "independent_person_counterfactuals": True,
            "no_capacity_model": True,
            "joint_schedule_proved": False,
        },
        "inputs": {
            "material": "I1", "material_available_half_open": show_intervals(material),
            "required_continuous_reading_minutes": duration,
            "base_readers": [{
                "id": r.identifier, "label": r.label,
                "free_half_open": show_intervals(r.free),
                "outbound_minutes": r.outbound, "return_minutes": r.inbound,
                "credential_half_open": show_intervals(r.credential),
                "notice": None if r.notice is None else clock(r.notice),
            } for r in readers],
        },
        "unobserved_for_all_readers": {
            "attendance": "unobserved", "actual_reading": "unobserved",
            "understanding": "unobserved", "desire": "unobserved",
        },
        "variants": rendered,
        "checks": checks,
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
