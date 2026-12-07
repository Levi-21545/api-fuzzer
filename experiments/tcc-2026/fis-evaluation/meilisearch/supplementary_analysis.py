#!/usr/bin/env python3
"""Recompute the numbers the examining board quoted about this evaluation.

Reads the published files in this folder, recomputes every number quoted in
the board's e-mail of 05/12/2026, checks each one and writes
supplementary_analysis.json. Blind human checks (human_rater_*.json), when
present, are compared on the 38 supported families without invalid
credentials. Standard library only; the output is deterministic.
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUBRIC = HERE.parent / "rubric.md"
RATERS = ("rater_a", "rater_b", "rater_c")

# Values quoted in the e-mail. Rater agreement is counted over the 122
# families the reference supports; it is the only reading that gives 120/36/119.
EMAIL = {
    "supported": 122,
    "supported fis": 120,
    "supported status_only": 4,
    "supported all_low": 116,
    "group invalid_credential 403 undocumented": 84,
    "group invalid_mutation 400 undocumented": 32,
    "without_credential": 38,
    "without_credential fis": 36,
    "without_credential status_only": 4,
    "medium": 6,
    "medium fis": 4,
    "rater_a agrees with fis": 120,
    "rater_b agrees with fis": 36,
    "rater_c agrees with fis": 119,
    "rater_b MEDIUM": 89,
    "unanimously supported": 120,
    "same priority among unanimously supported": 35,
}


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def hits(ids, guess: dict, truth: dict) -> int:
    """Families where both priorities are equal; null never agrees."""
    return sum(guess[i] is not None and guess[i] == truth[i] for i in ids)


def counts(values) -> dict[str, int]:
    return dict(Counter(map(str, values)))


def build(base: Path) -> dict:
    blind = base / "blind_families.json"
    cards = {card["blind_id"]: card for card in load(blind)["families"]}
    reference = {r["blind_id"]: r for r in load(base / "consensus.json")["reference"]}
    predictions = load(base / "confirmatory_analysis.json")["predictions"]
    votes = {
        name: {r["blind_id"]: r for r in load(base / f"{name}.json")} for name in RATERS
    }
    if any(set(d) != set(cards) for d in (reference, predictions, *votes.values())):
        raise ValueError("input files do not cover the same families")

    truth = {i: r["priority"] for i, r in reference.items()}
    methods = {
        "fis": {i: p["v3"]["priority"] for i, p in predictions.items()},
        "status_only": {
            i: p["status_only"]["priority"] for i, p in predictions.items()
        },
        "all_low": dict.fromkeys(cards, "LOW"),
    }
    gpt = {name: {i: r["priority"] for i, r in v.items()} for name, v in votes.items()}

    def compare(ids) -> dict:
        return {
            "families": len(ids),
            **{m: hits(ids, g, truth) for m, g in methods.items()},
        }

    supported = sorted(i for i in cards if reference[i]["validity"] == "SUPPORTED")
    without_credential = [
        i for i in supported if cards[i]["review_context"] != "invalid_credential"
    ]
    medium = [i for i in supported if truth[i] == "MEDIUM"]

    groups: dict[str, list[str]] = {}
    for i in supported:
        card = cards[i]
        documented = card["contract"]["observed_status_documented"]
        key = (
            f"{card['review_context']} {card['observation_summary']['status_code']} "
            f"{'documented' if documented else 'undocumented'}"
        )
        groups.setdefault(key, []).append(i)

    unanimous = [
        i for i in cards if all(v[i]["validity"] == "SUPPORTED" for v in votes.values())
    ]
    same_priority = sum(len({g[i] for g in gpt.values()}) == 1 for i in unanimous)

    humans = {}
    inputs = [
        blind,
        RUBRIC,
        base / "consensus.json",
        base / "confirmatory_analysis.json",
    ]
    inputs += [base / f"{name}.json" for name in RATERS]
    for path in sorted(base.glob("human_rater_*.json")):
        data = load(path)
        if not data.get("finished_at"):
            print(f"{path.name}: unfinished, skipped")
            continue
        if (data["blind_families_sha256"], data["rubric_sha256"]) != (
            sha256(blind),
            sha256(RUBRIC),
        ):
            raise ValueError(f"{path.name}: rated other cards or another rubric")
        ratings = {r["blind_id"]: r["priority"] for r in data["ratings"]}
        if len(data["ratings"]) != len(ratings) or set(ratings) != set(
            without_credential
        ):
            raise ValueError(f"{path.name}: must rate each of the 38 families once")
        humans[data["rater"]] = ratings
        inputs.append(path)

    others = {"reference": truth, **methods, **gpt, **humans}
    result = {
        "inputs_sha256": {path.name: sha256(path) for path in inputs},
        "supported": compare(supported),
        "groups": {k: compare(v) for k, v in groups.items()},
        "without_credential": compare(without_credential),
        "medium": {
            **compare(medium),
            "fis_wrong": [
                {
                    "blind_id": i,
                    "endpoint": f"{cards[i]['endpoint']['method']} "
                    f"{cards[i]['endpoint']['path_template']}",
                    "review_context": cards[i]["review_context"],
                    "status_code": cards[i]["observation_summary"]["status_code"],
                    "fis": methods["fis"][i],
                    "status_only": methods["status_only"][i],
                }
                for i in medium
                if methods["fis"][i] != truth[i]
            ],
        },
        "raters": {
            name: {
                "agrees_with_fis": hits(supported, g, methods["fis"]),
                "priorities": counts(g[i] for i in supported),
            }
            for name, g in gpt.items()
        },
        "unanimously_supported": len(unanimous),
        "same_priority_among_unanimously_supported": same_priority,
        "human_check": {
            name: {
                "priorities": counts(h.values()),
                "agrees_with": {
                    other: hits(without_credential, h, g)
                    for other, g in others.items()
                    if other != name
                },
                # Hits against the reference where the human agrees with it or not.
                "agrees_with_reference": compare(
                    [i for i in without_credential if h[i] == truth[i]]
                ),
                "disagrees_with_reference": compare(
                    [i for i in without_credential if h[i] != truth[i]]
                ),
            }
            for name, h in humans.items()
        },
    }

    computed = {
        "supported": len(supported),
        "without_credential": len(without_credential),
        "medium": len(medium),
        "unanimously supported": len(unanimous),
        "same priority among unanimously supported": same_priority,
        **{f"group {k}": len(v) for k, v in groups.items()},
        **{
            f"{section} {m}": result[section][m]
            for section in ("supported", "without_credential", "medium")
            for m in methods
        },
        **{
            f"{n} agrees with fis": r["agrees_with_fis"]
            for n, r in result["raters"].items()
        },
        "rater_b MEDIUM": result["raters"]["rater_b"]["priorities"].get("MEDIUM", 0),
    }
    result["email_check"] = {
        key: {"email": value, "computed": computed.get(key)}
        for key, value in EMAIL.items()
    }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, default=HERE, help="input/output folder")
    base = parser.parse_args().dir.resolve()
    result = build(base)
    (base / "supplementary_analysis.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    # Totals only: per-family details stay in the JSON, away from human raters.
    for key, check in result["email_check"].items():
        email, computed = check["email"], check["computed"]
        flag = "ok" if email == computed else "MISMATCH"
        print(f"{flag:<8} {key:<45} e-mail {email:>3}  computed {computed}")
    for name, entry in result["human_check"].items():
        print(f"human {name}: {entry['agrees_with']}")
        print(f"  where it agrees with the reference: {entry['agrees_with_reference']}")
        print(f"  where it does not: {entry['disagrees_with_reference']}")


if __name__ == "__main__":
    main()
