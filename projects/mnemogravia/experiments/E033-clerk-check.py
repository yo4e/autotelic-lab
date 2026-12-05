"""E033. Two request histories, two clerks and one opportunity to speak."""
import json
from itertools import product
from typing import NamedTuple


# The surviving Day 4 papers are complete for the fields shown, and fixed
# across all worlds. Both entered at 09:15 and requested items at 09:20.
PAPERS = (("E", 4, "alpha", "09:15"), ("E", 4, "beta", "09:15"),
          ("L", 4, "alpha", "09:20", "requested", "I1"),
          ("L", 4, "beta", "09:20", "requested", "I2"))
OTHER = {"K": "N", "N": "K"}


class Case(NamedTuple):
    requester: str
    accurate: bool
    order: str
    speak_if_able: bool


class Run(NamedTuple):
    case: Case
    final_recall: str | None
    at_handover: str | None
    heard: str | None
    trace: tuple


def report(name):
    return None if name is None else f"{name} requested I1"


def simulate(case):
    recall = case.requester if case.accurate else OTHER[case.requester]
    at_handover = heard = None
    trace = [("start", recall, heard)]
    for event in case.order:
        if event == "F":
            recall = None
        else:  # S, the single handover. The apprentice retains the wording.
            at_handover = recall
            heard = report(recall) if case.speak_if_able else None
        trace.append((event, recall, heard))
    return Run(case, recall, at_handover, heard, tuple(trace))


def apprentice(run):
    return PAPERS, run.heard


def veteran_at_end(run):
    return PAPERS, run.final_recall


def status(values):
    values = set(values)
    if not values:
        raise ValueError("The declared observation has no compatible history.")
    return "unknown" if len(values) == 2 else ("true" if values == {True} else "false")


def infer(pool, view, observed):
    matches = [run for run in pool if view(run) == observed]
    return {"compatible": len(matches),
            "K_requested_I1": status(r.case.requester == "K" for r in matches),
            "apprentice_heard_K_requested_I1": status(r.heard == report("K") for r in matches),
            "veteran_recalled_a_name_at_S": status(r.at_handover is not None for r in matches)}


def main():
    runs = [simulate(Case(*attrs)) for attrs in
            product(("K", "N"), (True, False), ("SF", "FS"), (True, False))]
    reliable = [r for r in runs if r.case.accurate]
    willing = [r for r in reliable if r.case.speak_if_able]
    sf, fs = [simulate(Case("K", True, order, True)) for order in ("SF", "FS")]
    silent_while_able = simulate(Case("K", True, "SF", False))
    mistaken = simulate(Case("N", False, "SF", True))
    public = {}
    for sample in (sf, fs):
        order = sample.case.order
        public[order] = infer([r for r in willing if r.case.order == order],
                              apprentice, apprentice(sample))
    silence = {
        "order_unknown_policy_unknown": infer(reliable, apprentice, (PAPERS, None)),
        "order_unknown_speak_if_able_known": infer(willing, apprentice, (PAPERS, None)),
        "SF_known_policy_unknown": infer([r for r in reliable if r.case.order == "SF"],
                                        apprentice, (PAPERS, None))}
    testimony = {"accurate_initial_recall": infer(reliable, apprentice, (PAPERS, report("K"))),
                 "accurate_or_swapped_recall": infer(runs, apprentice, (PAPERS, report("K")))}
    veteran = {r.case.order: infer([w for w in willing if w.case.order == r.case.order],
                                   veteran_at_end, veteran_at_end(r)) for r in (sf, fs)}
    checks = {
        "all_16_distinct_cases": len({r.case for r in runs}) == 16,
        "paper_and_veteran_endpoint_same_after_both_orders":
            veteran_at_end(sf) == veteran_at_end(fs) == (PAPERS, None),
        "apprentice_keeps_report_only_if_spoken_before_loss":
            sf.heard == report("K") and fs.heard is None and sf.trace[1][2] == sf.trace[2][2],
        "public_orders_with_accurate_willing_veteran":
            [(public[o]["compatible"], public[o]["K_requested_I1"]) for o in ("SF", "FS")]
            == [(1, "true"), (2, "unknown")],
        "final_veteran_cannot_identify_requester_in_either_public_order":
            all(v["K_requested_I1"] == "unknown" and v["compatible"] == 2 for v in veteran.values()),
        "same_silence_with_and_without_recall_at_handover":
            apprentice(silent_while_able) == apprentice(fs)
            and silent_while_able.at_handover == "K" and fs.at_handover is None,
        "silence_depends_on_observer_knowledge":
            [(v["compatible"], v["veteran_recalled_a_name_at_S"]) for v in silence.values()]
            == [(6, "unknown"), (2, "false"), (2, "true")],
        "same_words_opposite_requester": apprentice(sf) == apprentice(mistaken)
            and sf.case.requester != mistaken.case.requester,
        "heard_wording_certain_in_both_reliability_families":
            all(v["apprentice_heard_K_requested_I1"] == "true" for v in testimony.values())
            and [(v["compatible"], v["K_requested_I1"]) for v in testimony.values()]
            == [(1, "true"), (2, "unknown")]}
    for name, passed in checks.items():
        if not passed:
            raise RuntimeError(name)
    print(json.dumps({
        "experiment": "E033", "names": {"K": "岸辺", "N": "汐"}, "surviving_papers": PAPERS,
        "scope": ["Two E032 mappings on fixed Day 4. The second person requested I2.",
                  "The name binding was erased. No joined copy J survives. Both clerks may inspect the papers.",
                  "F clears only the veteran's recall of the I1 requester. No spontaneous recovery.",
                  "S allows one verbatim report from current recall. The apprentice keeps exactly the wording.",
                  "The veteran's endpoint observation contains current recall and papers only.",
                  "The apprentice's observation contains heard wording and papers only. Known schedules, policies and accuracy restrict the candidate pool as labeled.",
                  "Accuracy is stipulated in the principal runs. The sensitivity family also allows an initially swapped name.",
                  "Case counts count authored alternatives without probabilities. Actual reading is outside the model."],
        "trace_columns": ["event", "veteran_currently_recalls_I1_requester", "apprentice_retained_wording"],
        "author_traces": [{"case": r.case._asdict(), "states": r.trace}
                          for r in (sf, fs, silent_while_able, mistaken)],
        "public_order_accurate_speak_if_able": public, "veteran_at_end_in_public_order": veteran,
        "apprentice_hears_silence_accurate_initial_recall": silence,
        "apprentice_hears_K_requested_I1": testimony, "passed_checks": list(checks)
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
