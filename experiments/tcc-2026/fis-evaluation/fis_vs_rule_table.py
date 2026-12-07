#!/usr/bin/env python3
"""Compare the FIS with a rule table that uses the same facts without fuzzy logic.

The rule table is _rubric_candidate_prediction, in
desenvolvimento/analyze_family_ratings.py: a chain of ifs over the facts of a
family card (test context, status, whether the status is documented, whether
the body follows the schema, occurrences). It is imported unchanged.

The script answers three things and writes them to fis_vs_rule_table.json:

1. truth_table: for each situation the fuzzer tells apart, the FIS inputs,
   the FIS score and band, and the band of the rule table. The FIS score is
   computed by src/fuzzer/analysis/fuzzy_engine.py; the rule table runs on a
   minimal card built for that situation.
2. meilisearch: hits of the FIS, the rule table, the status-only baseline and
   the majority class against the Meilisearch reference, on the same cuts as
   meilisearch/supplementary_analysis.py, and the families where the FIS and
   the rule table disagree.
3. fis_scores: the distinct scores the FIS gives to the situations of the
   truth table, and the extra scores that only appear for input combinations
   the fuzzer never assigns.

Run with the project's environment (scikit-fuzzy):
    .venv/bin/python experiments/tcc-2026/fis-evaluation/fis_vs_rule_table.py
The output is deterministic.
"""

from __future__ import annotations

import importlib.util
import itertools
import json
from pathlib import Path

from skfuzzy import control as ctrl

from fuzzer.analysis import fuzzy_engine

HERE = Path(__file__).resolve().parent
MEILI = HERE / "meilisearch"
OUTPUT = HERE / "fis_vs_rule_table.json"


def card(
    context: str,
    status: int | None,
    *,
    documented: bool = False,
    schema_invalid: bool = False,
    occurrences: int = 1,
) -> dict:
    """Smallest family card the rule table can read."""
    return {
        "review_context": context,
        "observation_summary": {"status_code": status},
        "contract": {
            "observed_status_documented": documented,
            "response_schema_validity_counts": {"False": 1} if schema_invalid else {},
        },
        "occurrence_count": occurrences,
        "signature_count": 1,
        "endpoint": {"requires_authentication": True},
    }


# One row per situation the FIS tells apart. FIS inputs are
# (contradiction, evidence, access), as set by fuzzy_engine.py
# (_compute_behavior_contradiction, _compute_access_control_exposure) and
# run_postprocessor.py (evidence 1.0). A row with several cards is one FIS
# situation; the script checks that the rule table agrees on all of them.
SITUATIONS = [
    {
        "case": "Deveria ser rejeitado",
        "response": "5xx ou sem resposta",
        "fis_inputs": (1.0, 0.5, 0.0),
        "cards": [
            card("invalid_mutation", 500),
            card("invalid_mutation", None),
            card("invalid_credential", 500),
            card("missing_credential", None),
        ],
    },
    {
        "case": "Deveria ser rejeitado",
        "response": "rejeitado (3xx ou 4xx)",
        "fis_inputs": (0.15, 0.5, 0.0),
        "cards": [
            card("invalid_mutation", 400),
            card("invalid_mutation", 422, documented=True),
            card("invalid_credential", 403),
            card("missing_credential", 401, documented=True),
        ],
    },
    {
        "case": "Mutação inválida",
        "response": "2xx (aceita)",
        "fis_inputs": (0.7, 0.5, 0.0),
        "cards": [card("invalid_mutation", 200, documented=True)],
    },
    {
        "case": "Teste de credencial",
        "response": "2xx com credencial inválida",
        "fis_inputs": (0.7, 0.5, 0.6),
        "cards": [card("invalid_credential", 200, documented=True)],
    },
    {
        "case": "Teste de credencial",
        "response": "2xx sem credencial",
        "fis_inputs": (0.7, 0.5, 1.0),
        "cards": [card("missing_credential", 200, documented=True)],
    },
    {
        "case": "Válido",
        "response": "5xx ou sem resposta, 3 vezes ou mais",
        "fis_inputs": (1.0, 1.0, 0.0),
        "cards": [
            card("baseline", 500, occurrences=3),
            card("baseline", None, occurrences=3),
        ],
    },
    {
        "case": "Válido",
        "response": "5xx, menos de 3 vezes",
        "fis_inputs": (1.0, 0.5, 0.0),
        "cards": [card("baseline", 500), card("valid_mutation", 503, occurrences=2)],
    },
    {
        "case": "Válido",
        "response": "sem resposta, menos de 3 vezes",
        "fis_inputs": (1.0, 0.5, 0.0),
        "cards": [card("baseline", None), card("valid_mutation", None, occurrences=2)],
    },
    {
        "case": "Válido",
        "response": "2xx com corpo fora do esquema",
        "fis_inputs": (0.65, 0.5, 0.0),
        "cards": [card("baseline", 200, documented=True, schema_invalid=True)],
    },
    {
        "case": "Válido",
        "response": "400 não documentado, em operação com corpo",
        "fis_inputs": (0.6, 0.5, 0.0),
        "cards": [card("baseline", 400), card("valid_mutation", 400)],
    },
    {
        "case": "Válido",
        "response": "2xx não documentado",
        "fis_inputs": (0.25, 0.5, 0.0),
        "cards": [card("baseline", 201)],
    },
    {
        "case": "Válido",
        "response": "outros 3xx e 4xx",
        "fis_inputs": (0.2, 0.5, 0.0),
        "cards": [
            card("baseline", 404, documented=True),
            card("baseline", 409),
            card("valid_mutation", 302),
        ],
    },
    {
        "case": "Válido",
        "response": "2xx documentado e corpo conforme",
        "fis_inputs": (0.0, 0.5, 0.0),
        "cards": [card("baseline", 200, documented=True)],
    },
]

# Every value each input can take in the code, used to list the scores of
# combinations the fuzzer never assigns. 0.4 is the contradiction for status
# codes below 200 or above 599, which never occurred.
CONTRADICTION_VALUES = (0.0, 0.15, 0.2, 0.25, 0.4, 0.6, 0.65, 0.7, 1.0)
EVIDENCE_VALUES = (0.5, 1.0)
ACCESS_VALUES = (0.0, 0.6, 1.0)

CUT_LABELS = {
    "supported": "Todas as famílias sustentadas",
    "without_credential": "Sem credencial inválida",
    "medium": "MEDIUM na referência",
}
METHOD_LABELS = {
    "fis": "FIS",
    "rule_table": "Tabela de regras",
    "status_only": "Somente status",
    "majority_class": "Classe majoritária",
}


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_rule_table():
    path = HERE / "desenvolvimento/analyze_family_ratings.py"
    spec = importlib.util.spec_from_file_location("development_analysis", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return lambda family: module._rubric_candidate_prediction(family)["priority"]


def fis_score(system, contradiction: float, evidence: float, access: float) -> float:
    sim = ctrl.ControlSystemSimulation(system)
    sim.input["behavior_contradiction"] = contradiction
    sim.input["evidence_strength"] = evidence
    sim.input["access_control_exposure"] = access
    sim.compute()
    return round(float(sim.output["anomaly_score"]), 2)


def band(score: float) -> str:
    if score >= fuzzy_engine._HIGH_THRESHOLD:
        return "HIGH"
    return "MEDIUM" if score >= fuzzy_engine._MEDIUM_THRESHOLD else "LOW"


def truth_table(system, rule_table) -> list[dict]:
    rows = []
    for situation in SITUATIONS:
        bands = {rule_table(c) for c in situation["cards"]}
        if len(bands) != 1:
            raise SystemExit(f"rule table splits {situation['response']!r}: {bands}")
        contradiction, evidence, access = situation["fis_inputs"]
        score = fis_score(system, contradiction, evidence, access)
        rows.append(
            {
                "case": situation["case"],
                "response": situation["response"],
                "fis_inputs": {
                    "contradiction": contradiction,
                    "evidence": evidence,
                    "access": access,
                },
                "fis_score": score,
                "fis_band": band(score),
                "rule_table_band": bands.pop(),
            }
        )
    return rows


def compare_on_meilisearch(rule_table) -> dict:
    cards = {c["blind_id"]: c for c in load(MEILI / "blind_families.json")["families"]}
    reference = {r["blind_id"]: r for r in load(MEILI / "consensus.json")["reference"]}
    predictions = load(MEILI / "confirmatory_analysis.json")["predictions"]
    truth = {i: r["priority"] for i, r in reference.items()}
    # Meilisearch cards call signature_count semantic_signature_count; the rule
    # table only copies it into a field this script does not use.
    methods = {
        "fis": {i: p["v3"]["priority"] for i, p in predictions.items()},
        "rule_table": {
            i: rule_table({**c, "signature_count": c["semantic_signature_count"]})
            for i, c in cards.items()
        },
        "status_only": {
            i: p["status_only"]["priority"] for i, p in predictions.items()
        },
        "majority_class": dict.fromkeys(cards, "LOW"),
    }

    supported = sorted(i for i in cards if reference[i]["validity"] == "SUPPORTED")
    cuts = {
        "supported": supported,
        "without_credential": [
            i for i in supported if cards[i]["review_context"] != "invalid_credential"
        ],
        "medium": [i for i in supported if truth[i] == "MEDIUM"],
    }
    for path in sorted(MEILI.glob("human_rater_*.json")):
        human = load(path)
        name = human["rater"]
        label = f"Conferência humana = referência ({name})"
        CUT_LABELS[f"consensus_with_{name}"] = label
        ratings = {r["blind_id"]: r["priority"] for r in human["ratings"]}
        cuts[f"consensus_with_{name}"] = sorted(
            i for i, p in ratings.items() if p == truth[i]
        )

    return {
        "hits": {
            cut: {
                "families": len(ids),
                **{m: sum(g[i] == truth[i] for i in ids) for m, g in methods.items()},
            }
            for cut, ids in cuts.items()
        },
        "fis_and_rule_table_differ": [
            {
                "blind_id": i,
                "endpoint": f"{cards[i]['endpoint']['method']} "
                f"{cards[i]['endpoint']['path_template']}",
                "review_context": cards[i]["review_context"],
                "status_code": cards[i]["observation_summary"]["status_code"],
                "status_documented": cards[i]["contract"]["observed_status_documented"],
                "reference": truth[i],
                "fis": methods["fis"][i],
                "rule_table": methods["rule_table"][i],
            }
            for i in supported
            if methods["rule_table"][i] != methods["fis"][i]
        ],
    }


def fis_scores(system, rows: list[dict]) -> dict:
    produced = sorted({r["fis_score"] for r in rows})
    extra: dict[float, list[float]] = {}
    grid = itertools.product(CONTRADICTION_VALUES, EVIDENCE_VALUES, ACCESS_VALUES)
    for inputs in grid:
        score = fis_score(system, *inputs)
        if score not in produced and score not in extra:
            extra[score] = list(inputs)
    return {
        "produced_by_the_fuzzer": produced,
        "only_in_combinations_never_assigned": {
            str(score): {"example_inputs": inputs}
            for score, inputs in sorted(extra.items())
        },
    }


CONTEXT_LABELS = {
    "baseline": "caso-base",
    "valid_mutation": "mutação válida",
    "invalid_mutation": "mutação inválida",
    "invalid_credential": "credencial inválida",
    "missing_credential": "sem credencial",
}
WIDTH = 78


def num(value: float, decimals: int | None = None) -> str:
    """Decimal comma. Without decimals, keep the value's own precision."""
    if decimals is not None:
        text = f"{value:.{decimals}f}"
    elif value == 0:
        text = "0"
    else:
        text = f"{value:.2f}".rstrip("0")
        text += "0" if text.endswith(".") else ""
    return text.replace(".", ",")


def percent(part: int, whole: int) -> str:
    return f"{part} ({num(100 * part / whole, 1)}%)" if whole else str(part)


def table(headers: list[str], rows: list[list], right: set[int] = frozenset()) -> str:
    """Plain-text table with aligned columns."""
    cells = [headers, *[[str(c) for c in row] for row in rows]]
    widths = [max(len(r[i]) for r in cells) for i in range(len(headers))]

    def line(row: list[str]) -> str:
        return "  ".join(
            c.rjust(w) if i in right else c.ljust(w)
            for i, (c, w) in enumerate(zip(row, widths))
        ).rstrip()

    rule = "  ".join("─" * w for w in widths)
    return "\n".join([line(headers), rule, *(line(r) for r in cells[1:])])


def section(number: int, title: str) -> None:
    print(f"\n{number}. {title}\n{'─' * WIDTH}")


def report(result: dict) -> None:
    rows = result["truth_table"]
    meili = result["meilisearch"]
    hits = meili["hits"]
    differ = meili["fis_and_rule_table_differ"]
    scores = result["fis_scores"]

    print("═" * WIDTH)
    print(" FIS × tabela de regras sem lógica fuzzy")
    print("═" * WIDTH)
    print(
        "Pergunta: a melhora sobre o modelo inicial veio da lógica fuzzy ou das\n"
        "novas informações usadas nas entradas do FIS?\n"
        "\n"
        "Para separar as duas coisas, o FIS é comparado com uma tabela de regras\n"
        "que usa as mesmas informações (contexto do teste, status, documentação\n"
        "do status, conformidade do corpo e ocorrências), mas decide a faixa com\n"
        'uma sequência de "if", sem lógica fuzzy. Essa tabela é a função\n'
        "_rubric_candidate_prediction, em desenvolvimento/analyze_family_ratings.py."
    )

    section(1, "Tabela verdade: o que cada um decide em cada situação")
    print(
        "Entradas do FIS: C = contradição, E = força da evidência,\n"
        "A = exposição de acesso. O escore depende só delas: a mesma situação\n"
        "recebe o mesmo escore em qualquer campanha e em qualquer API.\n"
    )
    print(
        table(
            ["Caso", "Resposta", "C", "E", "A", "Escore", "FIS", "Tabela", ""],
            [
                [
                    r["case"],
                    r["response"],
                    num(r["fis_inputs"]["contradiction"]),
                    num(r["fis_inputs"]["evidence"]),
                    num(r["fis_inputs"]["access"]),
                    num(r["fis_score"], 2),
                    r["fis_band"],
                    r["rule_table_band"],
                    "" if r["rule_table_band"] == r["fis_band"] else "← difere",
                ]
                for r in rows
            ],
            right={2, 3, 4, 5},
        )
    )
    split = [r for r in rows if r["rule_table_band"] != r["fis_band"]]
    print(
        f"\nOs dois concordam em {len(rows) - len(split)} das {len(rows)} "
        "situações. Divergem em:"
    )
    for r in split:
        print(
            f"  • {r['case']}, {r['response']}: FIS {r['fis_band']}, "
            f"tabela de regras {r['rule_table_band']}."
        )

    section(2, "Acertos no Meilisearch, contra a referência")
    print(
        "Cada célula diz quantas famílias do recorte receberam a mesma faixa da\n"
        "referência. Classe majoritária = dar LOW a todas as famílias.\n"
    )
    print(
        table(
            ["Recorte", "Famílias", *METHOD_LABELS.values()],
            [
                [CUT_LABELS[cut], h["families"],
                 *(percent(h[m], h["families"]) for m in METHOD_LABELS)]
                for cut, h in hits.items()
            ],
            right={1, 2, 3, 4, 5},
        )
    )

    section(3, "Famílias do Meilisearch em que o FIS e a tabela de regras divergem")
    print(
        table(
            ["Operação", "Contexto", "Status", "Referência", "FIS", "Tabela"],
            [
                [
                    d["endpoint"],
                    CONTEXT_LABELS.get(d["review_context"], d["review_context"]),
                    f"{d['status_code']}"
                    + ("" if d["status_documented"] else " não documentado"),
                    d["reference"],
                    d["fis"],
                    d["rule_table"],
                ]
                for d in differ
            ],
        )
    )
    right_fis = sum(d["fis"] == d["reference"] for d in differ)
    print(
        f"\nNessas {len(differ)} famílias, o FIS coincidiu com a referência em "
        f"{right_fis} e a tabela de regras em {len(differ) - right_fis}."
    )

    section(4, "Escores que o FIS consegue produzir")
    produced = scores["produced_by_the_fuzzer"]
    extra = scores["only_in_combinations_never_assigned"]
    print(
        f"Nas {len(rows)} situações da tabela verdade, o FIS produz "
        f"{len(produced)} escores:\n  "
        + ", ".join(num(s, 2) for s in produced)
    )
    print(
        f"\nOutras combinações dos mesmos valores de entrada dariam mais "
        f"{len(extra)} escores,\nmas o fuzzer nunca as atribui. Um exemplo de "
        "cada:\n"
    )
    print(
        table(
            ["Escore", "C", "E", "A"],
            [
                [num(float(s), 2), *(num(v) for v in item["example_inputs"])]
                for s, item in extra.items()
            ],
            right={0, 1, 2, 3},
        )
    )
    print(
        "\nTodas têm A acima de 0 com C diferente de 0,7. O código só dá A acima\n"
        "de 0 quando um teste de credencial recebe 2xx, e aí C é sempre 0,7."
    )

    total = hits["supported"]
    print("\n" + "═" * WIDTH)
    print(" Resumo")
    print("═" * WIDTH)
    print(
        f"  • Famílias sustentadas do Meilisearch: {total['families']}.\n"
        f"  • O FIS acertou {percent(total['fis'], total['families'])}; "
        "a tabela de regras, "
        f"{percent(total['rule_table'], total['families'])}.\n"
        f"  • Os dois divergem em {len(differ)} famílias (seção 3) e em "
        f"{len(split)} das {len(rows)} situações (seção 1).\n"
        f"  • Somente status: {percent(total['status_only'], total['families'])}. "
        "Classe majoritária: "
        f"{percent(total['majority_class'], total['families'])}."
    )
    print(f"\nResultado completo gravado em {OUTPUT.relative_to(HERE.parents[2])}")


def main() -> None:
    system = fuzzy_engine.FuzzyEngine()._system
    rule_table = load_rule_table()
    rows = truth_table(system, rule_table)
    result = {
        "inputs_order": ["contradiction", "evidence", "access"],
        "truth_table": rows,
        "meilisearch": compare_on_meilisearch(rule_table),
        "fis_scores": fis_scores(system, rows),
    }
    OUTPUT.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    report(result)


if __name__ == "__main__":
    main()
