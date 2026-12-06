#!/usr/bin/env python3
"""Blind human check of the Meilisearch priority reference.

Shows the rubric and then, one at a time and in random order, the blind cards
of the 38 families that the reference supports and that are not
invalid-credential cases. The cards are the same data the GPT raters received,
with no FIS, analyzer or rater output. Every answer is saved at once to
human_rater_<name>.json; running the same command again resumes where it
stopped. Answers cannot be changed.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random
import re
import secrets
import sys

HERE = Path(__file__).resolve().parent
BLIND = HERE / "blind_families.json"
RUBRIC = HERE.parent / "rubric.md"
SELECTION = "reference SUPPORTED and review_context != invalid_credential"
VALIDITY = {"s": "SUPPORTED", "n": "NOT_SUPPORTED", "i": "INDETERMINATE"}
PRIORITY = {"l": "LOW", "m": "MEDIUM", "h": "HIGH"}


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def save(path: Path, data: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", "utf-8")
    tmp.replace(path)


def ask(prompt: str, parse):
    """Repeat the question until parse(answer) returns something other than None."""
    while True:
        value = parse(input(prompt).strip())
        if value is not None:
            return value
        print("  Resposta inválida.")


def percent(text: str) -> float | None:
    return int(text) / 100 if text.isdigit() and int(text) <= 100 else None


def items(text: str) -> list[str] | None:
    return [part.strip() for part in text.split(";") if part.strip()] or None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rater", required=True, help="nome curto: a-z, 0-9, _ ou -")
    parser.add_argument("--output", type=Path, help="padrão: human_rater_<nome>.json")
    parser.add_argument("--seed", type=int, help="ordem fixa (só ao começar)")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9_-]+", args.rater):
        parser.error("--rater aceita só a-z, 0-9, _ e -")
    path = args.output or HERE / f"human_rater_{args.rater}.json"

    blind = load(BLIND)
    cards = {card["blind_id"]: card for card in blind["families"]}
    targets = sorted(
        r["blind_id"]
        for r in load(HERE / "consensus.json")["reference"]
        if r["validity"] == "SUPPORTED"
        and cards[r["blind_id"]]["review_context"] != "invalid_credential"
    )
    hashes = {"blind_families_sha256": sha256(BLIND), "rubric_sha256": sha256(RUBRIC)}

    if path.exists():
        data = load(path)
        same = {k: data[k] for k in hashes} == hashes and sorted(
            data["order"]
        ) == targets
        if data["rater"] != args.rater or not same:
            sys.exit(f"{path} é de outro avaliador ou de outras fichas.")
        if data["finished_at"]:
            sys.exit(f"{path} já está concluído.")
        print(f"Retomando: {len(data['ratings'])} de {len(targets)} respondidas.")
    else:
        print(RUBRIC.read_text(encoding="utf-8"))
        print("Instruções que acompanham as fichas:", blind["instructions"], "\n")
        print("Ignore o formato JSON da rubrica: este programa grava as respostas.")
        ask("Digite 'sim' para começar: ", lambda t: t if t.lower() == "sim" else None)
        seed = secrets.randbelow(2**32) if args.seed is None else args.seed
        order = random.Random(seed).sample(targets, len(targets))
        data = {
            "schema_version": "meilisearch-human-check-v1",
            "rater": args.rater,
            "selection": SELECTION,
            "seed": seed,
            **hashes,
            "started_at": now(),
            "finished_at": None,
            "order": order,
            "ratings": [],
        }
        save(path, data)

    answered = {r["blind_id"] for r in data["ratings"]}
    for number, blind_id in enumerate(data["order"], 1):
        if blind_id in answered:
            continue
        print(f"\n===== Família {number} de {len(data['order'])}: {blind_id} =====")
        print(json.dumps(cards[blind_id], ensure_ascii=False, indent=2))
        validity = ask(
            "\nValidade: [s]ustentada, [n]ão sustentada ou [i]ndeterminada? ",
            lambda t: VALIDITY.get(t.lower()),
        )
        priority = None
        if validity == "SUPPORTED":
            priority = ask(
                "Prioridade: [l]ow, [m]edium ou [h]igh? ",
                lambda t: PRIORITY.get(t.lower()),
            )
        missing = []
        if validity == "INDETERMINATE":
            missing = ask("Evidência que falta (separe com ;): ", items)
        data["ratings"].append(
            {
                "blind_id": blind_id,
                "validity": validity,
                "priority": priority,
                "confidence": ask("Confiança, de 0 a 100: ", percent),
                "rationale": ask("Justificativa curta: ", lambda t: t or None),
                "missing_evidence": missing,
                "answered_at": now(),
            }
        )
        if len(data["ratings"]) == len(data["order"]):
            data["finished_at"] = now()
        save(path, data)
    print(f"\nConcluído. Respostas em {path}.")


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        sys.exit("\nInterrompido. Rode o mesmo comando para continuar.")
