#!/usr/bin/env python3
"""E032: what two fictional ledgers jointly entail, and what they do not.

Python 3.10+, standard library only. The 162 histories are authored possible
worlds, not observations of people. Ledger views omit handover/read/understood.
"""

from collections import defaultdict
from dataclasses import dataclass, replace
from hashlib import sha256
from itertools import permutations, product
import json
from pathlib import Path
import platform


DAY = 4
ENTRY_TIME = 9 * 60 + 15
REQUEST_TIME = 9 * 60 + 20
NAMES = ("K", "N")
TICKETS = ("alpha", "beta")
ITEMS = ("I1", "I2")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def valid_identifier(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a nonempty string")


def valid_day(value):
    if type(value) is not int or value < 0:
        raise ValueError("day must be a nonnegative integer")


def valid_time(value):
    if type(value) is not int or not 0 <= value < 24 * 60:
        raise ValueError("time must be an integer minute within the day")


@dataclass(frozen=True)
class History:
    requested_item: str | None
    handed: bool
    read: bool
    understood: bool

    def __post_init__(self):
        if self.requested_item is not None and self.requested_item not in ITEMS:
            raise ValueError("unmodeled requested item")
        if any(type(flag) is not bool for flag in (self.handed, self.read, self.understood)):
            raise ValueError("history stages must be explicit booleans")
        if self.understood and not self.read:
            raise ValueError("understanding requires reading in this authored model")
        if self.read and not self.handed:
            raise ValueError("reading requires handover in this authored model")
        if self.requested_item is None and any((self.handed, self.read, self.understood)):
            raise ValueError("these stage histories require a requested item")


@dataclass(frozen=True)
class World:
    names_by_ticket: tuple[str, str]
    histories_by_ticket: tuple[History, History]

    def __post_init__(self):
        if len(self.names_by_ticket) != 2 or set(self.names_by_ticket) != set(NAMES):
            raise ValueError("the two names must map bijectively to the two tickets")
        if len(self.histories_by_ticket) != 2 or not all(
                isinstance(history, History) for history in self.histories_by_ticket):
            raise ValueError("exactly one valid local history per ticket is required")


def local_histories():
    states = [History(None, False, False, False)]
    for item in ITEMS:
        states.extend((
            History(item, False, False, False),
            History(item, True, False, False),
            History(item, True, True, False),
            History(item, True, True, True),
        ))
    return tuple(states)


def enumerate_worlds():
    return tuple(World(names, histories)
                 for names in permutations(NAMES)
                 for histories in product(local_histories(), repeat=2))


def entry_records(world):
    return [{"day": DAY, "ticket": ticket, "name": name, "entry_time": ENTRY_TIME}
            for ticket, name in zip(TICKETS, world.names_by_ticket)]


def request_records(world):
    return [{"day": DAY, "ticket": ticket, "item": history.requested_item,
             "request_time": REQUEST_TIME, "event": "requested"}
            for ticket, history in zip(TICKETS, world.histories_by_ticket)
            if history.requested_item is not None]


def named_requests(entries, requests):
    """Strict day+ticket join. Output states requests, never reading.

    One admission and at most one request per ticket/day are model contracts.
    A name also has one ticket/day. Repeated/conflicting keys are rejected,
    including identical duplicate rows; no arbitrary match is chosen.
    """
    by_ticket = {}
    seen_names = set()
    for row in entries:
        if not isinstance(row, dict) or set(row) != {"day", "ticket", "name", "entry_time"}:
            raise ValueError("invalid entry record schema")
        valid_day(row["day"])
        valid_time(row["entry_time"])
        valid_identifier(row["ticket"], "ticket")
        valid_identifier(row["name"], "name")
        key = (row["day"], row["ticket"])
        name_key = (row["day"], row["name"])
        if key in by_ticket or name_key in seen_names:
            raise ValueError("duplicate or contradictory admission mapping")
        by_ticket[key] = row
        seen_names.add(name_key)
    seen_requests = set()
    output = []
    for row in requests:
        if not isinstance(row, dict) or set(row) != {
                "day", "ticket", "item", "request_time", "event"}:
            raise ValueError("invalid request record schema")
        valid_day(row["day"])
        valid_time(row["request_time"])
        valid_identifier(row["ticket"], "ticket")
        if row["item"] not in ITEMS or row["event"] != "requested":
            raise ValueError("records must concern a modeled requested item")
        key = (row["day"], row["ticket"])
        if key in seen_requests:
            raise ValueError("duplicate or contradictory request key")
        if key not in by_ticket:
            raise ValueError("orphan request has no matching day and ticket")
        if row["request_time"] < by_ticket[key]["entry_time"]:
            raise ValueError("request precedes the modeled entry")
        seen_requests.add(key)
        output.append({"day": row["day"], "name": by_ticket[key]["name"],
                       "requested_item": row["item"], "event": "requested"})
    return sorted(output, key=lambda row: (row["day"], row["name"], row["requested_item"]))


def omit_names(entries):
    return [{key: value for key, value in row.items() if key != "name"} for row in entries]


def materialized_copy(world):
    """J was explicitly derived and retained before erasure, on fixed Day 4."""
    return [{"name": row["name"], "requested_item": row["requested_item"]}
            for row in named_requests(entry_records(world), request_records(world))]


def view_v(world):
    return {"admitted_count": 2}


def view_e(world):
    return {"admitted_count": 2, "E": entry_records(world)}


def view_l(world):
    return {"admitted_count": 2, "L": request_records(world)}


def view_el(world):
    return {"admitted_count": 2, "E": entry_records(world), "L": request_records(world)}


def view_redacted(world):
    return {"admitted_count": 2,
            "E_original_still_readable": entry_records(world),
            "L": request_records(world),
            "display_copy_without_names": omit_names(entry_records(world))}


def view_erased(world):
    return {"admitted_count": 2,
            "E_after_name_erasure": omit_names(entry_records(world)),
            "L": request_records(world)}


def view_erased_with_j(world):
    return {**view_erased(world), "J_materialized_before_erasure": materialized_copy(world)}


def canonical(value):
    """Ledgers are sets of validated rows; their physical order is not a fact."""
    if isinstance(value, dict):
        return {key: canonical(item) for key, item in sorted(value.items())}
    if isinstance(value, (tuple, list)):
        return sorted((canonical(item) for item in value), key=lambda item: json.dumps(
            item, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return value


def signature(value):
    return json.dumps(canonical(value), ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def partition(worlds, projection):
    groups = defaultdict(list)
    for world in worlds:
        groups[signature(projection(world))].append(world)
    return tuple(groups.values())


def compatible(worlds, projection, observed):
    target = signature(observed)
    return tuple(world for world in worlds if signature(projection(world)) == target)


def claims(world):
    history = world.histories_by_ticket[world.names_by_ticket.index("K")]
    item_matches = history.requested_item == "I1"
    return {
        "K_requested_I1": item_matches,
        "K_was_handed_I1": item_matches and history.handed,
        "K_read_I1": item_matches and history.read,
        "K_understood_I1": item_matches and history.understood,
    }


def entailed(worlds, predicate):
    if not worlds:
        raise ValueError("an impossible observation has no entailment status")
    values = {predicate(world) for world in worlds}
    if values == {True}:
        return "true"
    if values == {False}:
        return "false"
    return "unknown"


def claim_statuses(worlds):
    return {name: entailed(worlds, lambda world, name=name: claims(world)[name])
            for name in claims(worlds[0])}


def describe_world(world, identifiers):
    return {
        "world_id": identifiers[world],
        "authored_name_by_ticket": dict(zip(TICKETS, world.names_by_ticket)),
        "authored_hidden_histories": [
            {"ticket": ticket, "requested_item": history.requested_item,
             "handed": history.handed, "read": history.read, "understood": history.understood}
            for ticket, history in zip(TICKETS, world.histories_by_ticket)],
        "authored_truth": claims(world),
    }


def observation_report(worlds, projection, actual):
    observed = projection(actual)
    possible = compatible(worlds, projection, observed)
    return {"current_records_visible_to_this_observer": observed,
            "compatible_world_count": len(possible),
            "entailed_claims": claim_statuses(possible)}


def run_checks(worlds, witness, views, exchanges, deletions, same_item_edge):
    passed = []

    def check(name, condition):
        require(condition, name)
        passed.append(name)

    check("nine_valid_local_histories_and_162_distinct_worlds",
          len(local_histories()) == 9 and len(worlds) == len(set(worlds)) == 162)
    expected_classes = {"V": 1, "E_only": 2, "L_only": 9, "E_plus_L": 18}
    check("observer_partition_class_counts",
          {name: len(partition(worlds, projection)) for name, projection in views.items()}
          == expected_classes)
    expected_sizes = {"V": 162, "E_only": 81, "L_only": 32, "E_plus_L": 16}
    check("canonical_compatible_world_counts",
          {name: len(compatible(worlds, projection, projection(witness)))
           for name, projection in views.items()} == expected_sizes)
    unknown = {name: "unknown" for name in claims(witness)}
    check("only_joint_view_entails_the_canonical_named_request",
          all(claim_statuses(compatible(worlds, projection, projection(witness)))
              == ({**unknown, "K_requested_I1": "true"} if name == "E_plus_L" else unknown)
              for name, projection in views.items()))
    check("L_only_can_entail_named_requests_when_both_known_actors_request_I1",
          same_item_edge["L_only"]["compatible_world_count"] == 32
          and same_item_edge["L_only"]["entailed_claims"]["K_requested_I1"] == "true"
          and same_item_edge["N_requested_I1"] == "true"
          and same_item_edge["K_uses_alpha"] == "unknown")
    for name, projection, first, second, differing_claim in exchanges:
        check(name, signature(projection(first)) == signature(projection(second))
              and claims(first)[differing_claim] != claims(second)[differing_claim])
    check("reading_and_understanding_exchanges_keep_handover_fixed",
          all(first.histories_by_ticket[0].handed and second.histories_by_ticket[0].handed
              for name, projection, first, second, claim in exchanges
              if name in ("same_joined_ledgers_different_reading",
                          "same_joined_ledgers_same_reading_different_understanding")))
    check("understanding_exchange_also_keeps_reading_fixed",
          exchanges[-1][2].histories_by_ticket[0].read
          and exchanges[-1][3].histories_by_ticket[0].read)
    e, l = entry_records(witness), request_records(witness)
    expected_join = [
        {"day": DAY, "name": "K", "requested_item": "I1", "event": "requested"},
        {"day": DAY, "name": "N", "requested_item": "I2", "event": "requested"},
    ]
    check("join_outputs_only_named_requests", named_requests(e, l) == expected_join
          and all(set(row) == {"day", "name", "requested_item", "event"}
                  for row in named_requests(e, l)))
    check("join_and_view_signatures_ignore_row_order",
          all(named_requests(list(ee), list(ll)) == expected_join
              and signature({"E": list(ee), "L": list(ll)}) == signature({"E": e, "L": l})
              for ee, ll in product(permutations(e), permutations(l))))
    renaming = {"alpha": "renamed-7", "beta": "renamed-9"}

    def renamed(records):
        return [{**row, "ticket": renaming[row["ticket"]]} for row in records]

    check("uniform_bijective_ticket_renaming_preserves_all_162_joins",
          all(named_requests(renamed(entry_records(world)), renamed(request_records(world)))
              == named_requests(entry_records(world), request_records(world)) for world in worlds))
    check("uniform_ticket_renaming_preserves_joint_partition",
          len(partition(worlds, lambda world: {
              "E": renamed(entry_records(world)), "L": renamed(request_records(world))})) == 18)
    original_snapshot = describe_world(witness, {witness: "unchanged"})
    redacted = view_redacted(witness)
    check("display_redaction_keeps_original_readable_and_separate",
          redacted["E_original_still_readable"] == e
          and all("name" not in row for row in redacted["display_copy_without_names"])
          and all(source is not display for source, display in zip(
              redacted["E_original_still_readable"], redacted["display_copy_without_names"])))
    check("fresh_observer_after_erasure_loses_binding_unless_J_was_retained",
          deletions["erased_without_J"]["compatible_world_count"] == 32
          and deletions["erased_without_J"]["entailed_claims"] == unknown
          and deletions["erased_with_J"]["compatible_world_count"] == 16
          and deletions["erased_with_J"]["entailed_claims"]
              == {**unknown, "K_requested_I1": "true"})
    check("authorized_original_reader_still_derives_request_after_display_redaction",
          deletions["redacted_display_original_retained"]["compatible_world_count"] == 16
          and deletions["redacted_display_original_retained"]["entailed_claims"]
              == {**unknown, "K_requested_I1": "true"})
    check("name_erasure_does_not_mutate_authored_history",
          describe_world(witness, {witness: "unchanged"}) == original_snapshot
          and all("name" not in row for row in view_erased(witness)["E_after_name_erasure"]))
    full_possible = compatible(worlds, view_el, view_el(witness))
    check("false_is_distinct_from_unknown_under_one_request_contract",
          entailed(full_possible, lambda world:
                   world.histories_by_ticket[world.names_by_ticket.index("K")].requested_item == "I2")
          == "false")

    invalid = [
        ("understood_without_reading", lambda: History("I1", True, False, True)),
        ("read_without_handover", lambda: History("I1", False, True, False)),
        ("item_absent_with_stages", lambda: History(None, True, False, False)),
        ("nonboolean_stage", lambda: History("I1", 1, False, False)),
        ("unmodeled_item", lambda: History("I3", False, False, False)),
        ("nonbijective_world_names", lambda: replace(witness, names_by_ticket=("K", "K"))),
        ("duplicate_admission_key", lambda: named_requests(e + [dict(e[0])], l)),
        ("contradictory_ticket_to_name", lambda: named_requests(
            [e[0], {**e[1], "ticket": "alpha"}], l)),
        ("contradictory_name_to_ticket", lambda: named_requests(
            [e[0], {**e[1], "name": "K"}], l)),
        ("duplicate_request_key", lambda: named_requests(e, l + [dict(l[0])])),
        ("contradictory_requested_item", lambda: named_requests(
            e, l + [{**l[0], "item": "I2"}])),
        ("orphan_ticket", lambda: named_requests(e, [{**l[0], "ticket": "orphan"}])),
        ("same_ticket_different_day_is_orphan", lambda: named_requests(
            e, [{**l[0], "day": DAY + 1}])),
        ("invalid_negative_day", lambda: named_requests([{**e[0], "day": -1}], [])),
        ("boolean_day", lambda: named_requests([{**e[0], "day": True}], [])),
        ("out_of_day_time", lambda: named_requests([{**e[0], "entry_time": 1440}], [])),
        ("boolean_request_time", lambda: named_requests(e, [{**l[0], "request_time": True}])),
        ("request_before_entry", lambda: named_requests(e, [{**l[0], "request_time": 554}])),
        ("request_event_replaced_by_read", lambda: named_requests(e, [{**l[0], "event": "read"}])),
        ("empty_ticket", lambda: named_requests([{**e[0], "ticket": ""}], [])),
        ("empty_name", lambda: named_requests([{**e[0], "name": " "}], [])),
        ("hidden_reading_in_ledger_schema", lambda: named_requests(e, [{**l[0], "read": True}])),
        ("empty_possible_world_set", lambda: entailed((), lambda world: True)),
    ]
    rejected = []
    for name, operation in invalid:
        try:
            operation()
        except ValueError:
            rejected.append(name)
        else:
            raise RuntimeError(f"invalid input accepted: {name}")
    return {"status": "passed", "named_check_count": len(passed), "named_checks": passed,
            "invalid_input_count": len(rejected), "rejected_invalid_inputs": rejected}


def main():
    worlds = enumerate_worlds()
    identifiers = {world: f"W{index:03d}" for index, world in enumerate(worlds)}
    witness = World(("K", "N"), (History("I1", True, False, False),
                                     History("I2", True, False, False)))
    views = {"V": view_v, "E_only": view_e, "L_only": view_l, "E_plus_L": view_el}
    observations = {name: observation_report(worlds, projection, witness)
                    for name, projection in views.items()}
    other_requests = replace(witness, histories_by_ticket=(
        witness.histories_by_ticket[1], witness.histories_by_ticket[0]))
    swapped_names = replace(witness, names_by_ticket=("N", "K"))
    not_handed = replace(witness, histories_by_ticket=(
        History("I1", False, False, False), witness.histories_by_ticket[1]))
    read_uncomprehended = replace(witness, histories_by_ticket=(
        History("I1", True, True, False), witness.histories_by_ticket[1]))
    understood = replace(witness, histories_by_ticket=(
        History("I1", True, True, True), witness.histories_by_ticket[1]))
    exchanges = [
        ("same_entry_ledger_different_requests", view_e, witness, other_requests, "K_requested_I1"),
        ("same_request_ledger_swapped_names", view_l, witness, swapped_names, "K_requested_I1"),
        ("same_joined_ledgers_different_handover", view_el, witness, not_handed, "K_was_handed_I1"),
        ("same_joined_ledgers_different_reading", view_el, witness, read_uncomprehended, "K_read_I1"),
        ("same_joined_ledgers_same_reading_different_understanding", view_el,
         read_uncomprehended, understood, "K_understood_I1"),
    ]
    deletion_projections = {
        "original_E_plus_L": view_el,
        "redacted_display_original_retained": view_redacted,
        "erased_without_J": view_erased,
        "erased_with_J": view_erased_with_j,
    }
    deletions = {name: observation_report(worlds, projection, witness)
                 for name, projection in deletion_projections.items()}
    same_item_world = replace(witness, histories_by_ticket=(
        History("I1", True, False, False), History("I1", True, False, False)))
    same_item_possible = compatible(worlds, view_l, view_l(same_item_world))
    same_item_edge = {
        "authored_example_world": describe_world(same_item_world, identifiers),
        "L_only": observation_report(worlds, view_l, same_item_world),
        "N_requested_I1": entailed(same_item_possible, lambda world:
            world.histories_by_ticket[world.names_by_ticket.index("N")].requested_item == "I1"),
        "K_uses_alpha": entailed(same_item_possible, lambda world: world.names_by_ticket[0] == "K"),
        "scope": "The fixed known two-person roster and complete two-ticket request record imply both names requested I1, without identifying who held alpha.",
    }
    checks = run_checks(worlds, witness, views, exchanges, deletions, same_item_edge)
    output = {
        "experiment": "E032 — 二冊の台帳",
        "authored_on": "2026-11-28",
        "python": platform.python_version(),
        "source_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "kind": "finite authored possible worlds, not empirical observations",
        "universe": {
            "day": DAY, "time_unit": "integer minutes after midnight",
            "actors": {"K": "岸辺", "N": "汐"}, "tickets": list(TICKETS),
            "available_items": list(ITEMS),
            "entry_time": {"minute": ENTRY_TIME, "clock": "09:15"},
            "request_time_if_requesting": {"minute": REQUEST_TIME, "clock": "09:20"},
            "local_histories_per_ticket": 9, "bijections": 2,
            "world_count": len(worlds),
            "local_histories": [
                {"requested_item": h.requested_item, "handed": h.handed,
                 "read": h.read, "understood": h.understood} for h in local_histories()],
        },
        "assumptions": [
            "The two named actors are admitted in every world; outside actors and unmodeled paths are excluded from this finite universe.",
            "The E031 additive-world opportunity is stipulated background, not re-proved here; separate available copies remove a modeled capacity conflict.",
            "Handover, reading and understanding are authored hidden histories, never fields in these observer ledgers.",
            "The stage chain and one request per ticket/day are declared constraints, not conclusions from missing logs.",
            "All retained records are authentic and complete by construction; duplicate, contradictory or orphaned join keys are rejected.",
            "The exact join key is day plus ticket; a time match alone does not identify a person.",
            "The join derives who requested which item, not who received, read, understood, preferred or refused it.",
            "World counts express compatibility in a finite construction; worlds are not assigned probabilities.",
            "Observer views exclude clerk memory, CCTV, prior knowledge, auxiliary copies and all outside metadata unless J is explicitly retained.",
            "V retains neither E nor L; the constant admitted count may still be known. No claim of real-world anonymity is made.",
            "Deletion comparisons concern a fresh observer who can inspect only the specified currently retained stores.",
            "Display redaction leaves an original that its modeled authorized observer can still read.",
            "Name erasure removes the binding from retained E; it changes the observer view, not historical facts.",
            "J is an explicitly materialized pre-erasure copy of named request pairs; it is absent unless the case says it is retained.",
            "These results do not establish real-world anonymization or erasure effectiveness.",
        ],
        "retention_regimes": {
            "V": "ephemeral credential check; neither E nor L is retained",
            "E": "retain the named entry ledger",
            "E_plus_L": "retain named entry and ticket-keyed request ledgers",
        },
        "observer_views": {
            "V": "admitted count only",
            "E_only": "entry ledger only",
            "L_only": "limited access to L within the E+L retention regime",
            "E_plus_L": "both ledgers",
        },
        "partition_class_counts": {name: len(partition(worlds, projection))
                                   for name, projection in views.items()},
        "partition_class_size_histograms": {
            name: {str(size): sum(len(group) == size for group in partition(worlds, projection))
                   for size in sorted({len(group) for group in partition(worlds, projection)})}
            for name, projection in views.items()},
        "canonical_authored_world": describe_world(witness, identifiers),
        "canonical_observer_results": observations,
        "canonical_joined_requested_pairs": named_requests(entry_records(witness), request_records(witness)),
        "same_item_L_only_edge_case": same_item_edge,
        "exchange_counterexamples": [
            {"name": name, "identical_visible_records": projection(first),
             "first_world": describe_world(first, identifiers),
             "second_world": describe_world(second, identifiers),
             "claim_that_differs": claim}
            for name, projection, first, second, claim in exchanges],
        "deletion_comparison": deletions,
        "checks": checks,
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
