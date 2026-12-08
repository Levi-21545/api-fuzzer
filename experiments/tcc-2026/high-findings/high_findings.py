#!/usr/bin/env python3
"""Extract the evidence of the HIGH semantic IDs of the final collection.

Reads only the published package in experiments/tcc-2026/final/. The IDs are
the ones whose band is HIGH in final-analysis.json; the script checks that
there are exactly three. For each one it gathers, from the five campaigns:

1. identification: semantic ID, strict signature and case_id per campaign,
   plus the other cases grouped in the same strict signature;
2. the request as planned (credentials were already redacted by the
   collector);
3. the response: status, body (shortened when long) and time;
4. the analyzer's classification, the FIS inputs, the score and the band;
5. what the contract says: request body schema with $ref resolved, the
   documented statuses and the security requirement, plus a field-by-field
   check of the body that was sent.

It writes high_findings.json and prints a readable report. The output is
deterministic. Conclusions about the source code of the APIs are not here;
they are in README.md.

Run with the project's environment:
    .venv/bin/python experiments/tcc-2026/high-findings/high_findings.py
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import yaml

from fuzzer.model.endpoint import Endpoint
from fuzzer.model.http import HttpMethod

HERE = Path(__file__).resolve().parent
FINAL = HERE.parent / "final"
REPO = HERE.parents[2]
OUTPUT = HERE / "high_findings.json"

BODY_LIMIT = 400  # characters of a response body kept in the report and JSON
HTTP_METHODS = ("get", "post", "put", "patch", "delete")


# ── Loading ──────────────────────────────────────────────────────────────────


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def rel(path: Path) -> str:
    return path.resolve().relative_to(REPO).as_posix()


def high_ids(final_analysis: dict) -> list[tuple[str, str]]:
    """(api, semantic_id) of every semantic ID with a HIGH band, sorted."""
    found = [
        (api, sid)
        for api, summary in final_analysis.items()
        for sid, entry in summary["signatures"].items()
        if "HIGH" in entry["bands"]
    ]
    return sorted(found)


def load_contract(run_dir: Path) -> tuple[dict, dict]:
    """Contract used by the run, checked against the hash in its manifest."""
    inputs = load_json(run_dir / "run_manifest.json")["inputs"]
    path = (run_dir / inputs["schema"]).resolve()
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != inputs["schema_sha256"]:
        raise SystemExit(f"{rel(path)}: SHA-256 differs from the run manifest")
    spec = json.loads(data) if path.suffix == ".json" else yaml.safe_load(data)
    return spec, {"file": rel(path), "sha256": digest}


# ── Contract ─────────────────────────────────────────────────────────────────


def resolve(spec: dict, node):
    """Resolve local $ref and merge allOf, enough for the schemas used here."""
    if isinstance(node, dict) and "$ref" in node:
        target = spec
        for part in node["$ref"].removeprefix("#/").split("/"):
            target = target[part]
        return resolve(spec, target)
    if isinstance(node, dict) and "allOf" in node:
        merged = {"type": "object", "properties": {}, "required": []}
        for part in node["allOf"]:
            part = resolve(spec, part)
            merged["properties"].update(part.get("properties", {}))
            merged["required"] += part.get("required", [])
        return merged
    return node


CONSTRAINTS = ("type", "format", "minLength", "maxLength", "pattern", "readOnly")


def body_schema(spec: dict, operation: dict) -> dict | None:
    body = operation.get("requestBody")
    if not body:
        return None
    body = resolve(spec, body)
    media, content = next(iter(body["content"].items()))
    schema = resolve(spec, content["schema"])
    fields = {}
    for name, prop in schema.get("properties", {}).items():
        prop = resolve(spec, prop)
        fields[name] = {k: prop[k] for k in CONSTRAINTS if k in prop}
        if prop.get("type") == "array" and "items" in prop:
            item = resolve(spec, prop["items"])
            fields[name]["items"] = {
                "required": item.get("required", []),
                "properties": {
                    k: {c: v[c] for c in CONSTRAINTS if c in v}
                    for k, v in item.get("properties", {}).items()
                },
            }
    return {
        "media_type": media,
        "ref": content["schema"].get("$ref"),
        "required": schema.get("required", []),
        "fields": fields,
    }


def contract_pattern(pattern: str) -> re.Pattern:
    r"""Python re has no \p{L}; [^\W\d_] is the same class (Unicode letters)."""
    letters = r"[^\W\d_]"
    return re.compile(pattern.replace(r"[\p{L}]", letters).replace(r"\p{L}", letters))


JSON_TYPES = {
    "string": str,
    "boolean": bool,
    "integer": int,
    "object": dict,
    "array": list,
}


def check_body(schema: dict, payload: dict) -> list[dict]:
    """Compare each field of the body that was sent with the contract."""
    rows = []
    for name in sorted(set(schema["fields"]) | set(payload)):
        rule = schema["fields"].get(name, {})
        required = name in schema["required"]
        if name not in payload:
            rows.append(
                {
                    "field": name,
                    "required": required,
                    "sent": None,
                    "violations": ["ausente, mas obrigatório"] if required else [],
                }
            )
            continue
        value = payload[name]
        violations = []
        expected = JSON_TYPES.get(rule.get("type"))
        if not rule:
            violations.append("campo não declarado")
        elif expected and not (
            isinstance(value, expected)
            and not (expected is int and isinstance(value, bool))
        ):
            violations.append(f"tipo diferente de {rule['type']}")
        elif isinstance(value, str):
            if "minLength" in rule and len(value) < rule["minLength"]:
                violations.append(f"menor que minLength {rule['minLength']}")
            if "maxLength" in rule and len(value) > rule["maxLength"]:
                violations.append(f"maior que maxLength {rule['maxLength']}")
            if "pattern" in rule and not contract_pattern(rule["pattern"]).search(
                value
            ):
                violations.append("não casa com pattern")
        rows.append(
            {
                "field": name,
                "required": required,
                "sent": value,
                "violations": violations,
            }
        )
    return rows


def security_reading(spec: dict, operation: dict) -> dict:
    """Security as declared, as OpenAPI reads it and as the collector reads it."""
    declared = operation.get("security", spec.get("security"))
    source = "operação" if "security" in operation else "global"
    if declared is None:
        openapi = "sem requisito de segurança"
    elif declared == []:
        openapi = "lista vazia: operação pública"
    elif any(req == {} for req in declared):
        openapi = (
            "contém o requisito vazio {}: a requisição sem credencial "
            "satisfaz o requisito"
        )
    else:
        openapi = "exige credencial: " + ", ".join(
            sorted({name for req in declared for name in req})
        )
    probe = Endpoint(
        path="/",
        method=HttpMethod.GET,
        parameters=[],
        request_body=None,
        responses={},
        security=declared,
    ).requires_auth
    return {
        "declared": declared,
        "declared_in": source if declared is not None else None,
        "openapi_reading": openapi,
        "collector_requires_auth": probe,
        "collector_rule": "src/fuzzer/model/endpoint.py: requires_auth = "
        "security is not None and len(security) > 0",
    }


def empty_security_operations(spec: dict, plan: list[dict]) -> list[dict]:
    """Operations whose security list is [] or contains {}, and their probes."""
    probed = {e["endpoint_id"] for e in plan if e["case_kind"] == "auth_probe"}
    rows = []
    for path, ops in spec["paths"].items():
        for method, operation in ops.items():
            if method not in HTTP_METHODS or "security" not in operation:
                continue
            declared = operation["security"]
            if declared == [] or any(req == {} for req in declared):
                endpoint = f"{method.upper()} {path}"
                rows.append(
                    {
                        "endpoint": endpoint,
                        "security": declared,
                        "auth_probes_planned": endpoint in probed,
                    }
                )
    return sorted(rows, key=lambda r: r["endpoint"])


def contract_view(spec: dict, endpoint: str) -> dict:
    method, path = endpoint.split(" ", 1)
    operation = spec["paths"][path][method.lower()]
    params = [resolve(spec, p) for p in operation.get("parameters", [])]
    return {
        "operation_id": operation.get("operationId"),
        "documented_statuses": sorted(str(s) for s in operation.get("responses", {})),
        "parameters": [
            {
                "name": p["name"],
                "in": p["in"],
                "required": p.get("required", False),
                "description": p.get("description"),
            }
            for p in params
        ],
        "request_body": body_schema(spec, operation),
        "security": security_reading(spec, operation),
    }


# ── Response ─────────────────────────────────────────────────────────────────


def response_view(result: dict) -> dict:
    raw = result["raw_response"]
    view = {
        "status_code": result["status_code"],
        "response_size_bytes": result["response_size"],
        "url": result["url"],
    }
    if raw.startswith("�PNG"):
        # The collector stored the bytes decoded as text; non-UTF-8 bytes
        # became U+FFFD, so the image cannot be rebuilt from the artifact.
        view["body_kind"] = "png"
        view["body"] = None
        view["body_note"] = (
            "corpo binário com a assinatura PNG; o artefato guarda os bytes "
            f"decodificados como texto ({len(raw)} caracteres, "
            f"{result['response_size']} bytes recebidos) e não permite "
            "reconstruir a imagem"
        )
        return view
    try:
        view["body_kind"] = "json"
        view["body"] = json.loads(raw)
        view["body_note"] = None
    except json.JSONDecodeError:
        view["body_kind"] = "text"
        view["body"] = raw[:BODY_LIMIT]
        view["body_note"] = (
            f"cortado em {BODY_LIMIT} de {len(raw)} caracteres"
            if len(raw) > BODY_LIMIT
            else None
        )
    return view


# ── Evidence per finding ─────────────────────────────────────────────────────


def fis_view(finding: dict) -> dict:
    assessment = finding["severity_assessment"]
    return {
        "classification": finding["classification"],
        "description": finding["description"],
        "inputs": assessment["inputs"],
        "activated_rules": [r["id"] for r in assessment["activated_rules"]],
        "model_id": assessment["model_id"],
        "score": finding["severity_score"],
        "band": finding["severity"],
    }


def request_view(plan: dict) -> dict:
    return {
        "case_kind": plan["case_kind"],
        "auth_probe_kind": plan["auth_probe_kind"],
        "method": plan["method"],
        "path": plan["path"],
        "headers": plan["headers"],
        "payload": plan["payload"],
    }


def sibling_cases(group: dict, plan: dict, results: dict, findings: dict) -> list[dict]:
    rows = []
    for case_id in group["case_ids"]:
        entry = plan[case_id]
        rows.append(
            {
                "case_id": case_id,
                "case_kind": entry["case_kind"],
                "auth_probe_kind": entry["auth_probe_kind"],
                "mutations": [
                    {k: m[k] for k in ("operator", "path", "value", "expected_valid")}
                    for m in entry["mutations"]
                ],
                "status_code": results[case_id]["status_code"],
                "score": findings[case_id]["severity_score"],
                "band": findings[case_id]["severity"],
            }
        )
    return rows


def finding_evidence(api: str, sid: str, entry: dict) -> dict:
    campaigns = []
    first = None
    requests, responses = set(), set()
    for origin in entry["origins"]:
        run_dir = FINAL / api / origin["run_id"]
        plan = {
            e["case_id"]: e for e in load_json(run_dir / "data/execution_plan.json")
        }
        results = {r["case_id"]: r for r in load_json(run_dir / "data/results.json")}
        findings = {
            f["case_id"]: f
            for f in load_json(run_dir / "analysis/analysis_findings.json")
        }
        unique = load_json(run_dir / "analysis/findings_unique.json")
        group = next(
            g for g in unique if g["signature"]["id"] == origin["strict_signature"]
        )
        rep = group["representative"]
        if rep["finding"]["case_id"] != origin["case_id"]:
            raise SystemExit(f"{origin['run_id']}: representative differs from origin")
        result = results[origin["case_id"]]
        campaigns.append(
            {
                "run_id": origin["run_id"],
                "case_id": origin["case_id"],
                "strict_signature": origin["strict_signature"],
                "response_time_ms": result["response_time_ms"],
                "cases_in_signature": sibling_cases(group, plan, results, findings),
            }
        )
        requests.add(json.dumps(request_view(plan[origin["case_id"]]), sort_keys=True))
        responses.add(group["signature"]["components"]["normalized_response_sha256"])
        if first is None:
            first = {
                "run_dir": run_dir,
                "plan": plan[origin["case_id"]],
                "result": result,
                "finding": findings[origin["case_id"]],
                "components": group["signature"]["components"],
                "plan_entries": list(plan.values()),
            }

    spec, contract_file = load_contract(first["run_dir"])
    endpoint = first["components"]["endpoint_id"]
    contract = {"file": contract_file, **contract_view(spec, endpoint)}
    payload = first["plan"]["payload"]
    if contract["request_body"] and isinstance(payload, dict):
        contract["body_check"] = check_body(contract["request_body"], payload)
    if first["plan"]["case_kind"] == "auth_probe":
        contract["operations_with_empty_security"] = empty_security_operations(
            spec, first["plan_entries"]
        )

    times = [c["response_time_ms"] for c in campaigns]
    return {
        "api": api,
        "endpoint": endpoint,
        "semantic_id": sid,
        "strict_signature_components": first["components"],
        "present_in": entry["present_in"],
        "campaigns": campaigns,
        "request": request_view(first["plan"]),
        "request_identical_in_all_campaigns": len(requests) == 1,
        "response": response_view(first["result"]),
        "normalized_response_identical_in_all_campaigns": len(responses) == 1,
        "response_time_ms": {"min": min(times), "max": max(times)},
        "fis": fis_view(first["finding"]),
        "score_range_across_campaigns": entry["score_range"],
        "bands_across_campaigns": entry["bands"],
        "contract": contract,
    }


# ── Report ───────────────────────────────────────────────────────────────────

WIDTH = 78


def num(value: float, decimals: int = 2) -> str:
    return f"{value:.{decimals}f}".replace(".", ",")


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


def short(value, limit: int = 60) -> str:
    text = (
        json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value
    )
    return text if len(text) <= limit else text[: limit - 1] + "…"


def constraints(rule: dict) -> str:
    parts = [rule.get("type", "?") + (f"/{rule['format']}" if "format" in rule else "")]
    if "minLength" in rule or "maxLength" in rule:
        parts.append(f"tam. {rule.get('minLength', 0)}–{rule.get('maxLength', '∞')}")
    if "pattern" in rule:
        parts.append(rule["pattern"])
    return ", ".join(parts)


def describe_case(case: dict) -> str:
    if case["case_kind"] == "auth_probe":
        return f"teste de credencial ({case['auth_probe_kind']})"
    if not case["mutations"]:
        return "caso-base"
    return "; ".join(
        f"{m['operator']} em {'.'.join(map(str, m['path']))} = {short(m['value'], 20)}"
        for m in case["mutations"]
    )


def report_finding(number: int, f: dict) -> None:
    section(number, f"{f['api']} · {f['endpoint']}")
    comp = f["strict_signature_components"]
    print(f"ID semântico     {f['semantic_id']}")
    print(f"Classe · status  {comp['classification']} · {comp['status_code']}")
    print(f"Campanhas        {len(f['present_in'])}/5\n")
    print(
        table(
            ["Campanha", "case_id", "Assinatura estrita", "Tempo (ms)"],
            [
                [
                    c["run_id"],
                    c["case_id"],
                    c["strict_signature"][:16] + "…",
                    num(c["response_time_ms"]),
                ]
                for c in f["campaigns"]
            ],
            right={3},
        )
    )
    same = all(c["strict_signature"] == f["semantic_id"] for c in f["campaigns"])
    print(
        "\nAssinatura estrita igual ao ID semântico nas cinco campanhas: "
        + ("sim" if same else "não")
    )

    print("\nCasos agrupados na mesma assinatura (campanha 1):\n")
    print(
        table(
            ["case_id", "Contexto", "Status", "Escore", "Faixa"],
            [
                [
                    c["case_id"],
                    describe_case(c),
                    c["status_code"],
                    num(c["score"]),
                    c["band"],
                ]
                for c in f["campaigns"][0]["cases_in_signature"]
            ],
            right={2, 3},
        )
    )

    req = f["request"]
    print("\nRequisição (caso representativo):")
    print(f"  {req['method']} {req['path']}")
    print(f"  Cabeçalhos: {json.dumps(req['headers'], ensure_ascii=False)}")
    print(f"  Corpo:      {json.dumps(req['payload'], ensure_ascii=False)}")
    print(
        "  Idêntica nas cinco campanhas: "
        + ("sim" if f["request_identical_in_all_campaigns"] else "não")
    )

    resp = f["response"]
    print(
        f"\nResposta: {resp['status_code']}, {resp['response_size_bytes']} bytes, "
        f"{num(f['response_time_ms']['min'])} a {num(f['response_time_ms']['max'])} ms"
    )
    if resp["body_kind"] == "json":
        for key, value in resp["body"].items():
            print(f"  {key}: {short(value, 64)}")
    if resp["body_note"]:
        print(f"  Nota: {resp['body_note']}.")
    print(
        "  Resposta normalizada idêntica nas cinco campanhas: "
        + ("sim" if f["normalized_response_identical_in_all_campaigns"] else "não")
    )

    fis = f["fis"]
    inputs = fis["inputs"]
    print(f"\nAnalisador: {fis['classification']} — {fis['description']}")
    print(
        f"FIS: contradição {num(inputs['behavior_contradiction'], 1)}, "
        f"evidência {num(inputs['evidence_strength'], 1)}, "
        f"exposição de acesso {num(inputs['access_control_exposure'], 1)} "
        f"→ escore {num(fis['score'])}, {fis['band']} "
        f"(regras: {', '.join(fis['activated_rules'])})"
    )

    contract = f["contract"]
    print(
        f"\nContrato ({contract['file']['file']}, operationId "
        f"{contract['operation_id']}):"
    )
    print(f"  Status documentados: {', '.join(contract['documented_statuses'])}")
    sec = contract["security"]
    print(
        f"  Segurança declarada: {json.dumps(sec['declared'])}"
        + (f" (na {sec['declared_in']})" if sec["declared_in"] else "")
    )
    print(f"  Leitura OpenAPI:     {sec['openapi_reading']}")
    print(
        "  Regra do coletor:    "
        + (
            "protegida, recebe testes de credencial"
            if sec["collector_requires_auth"]
            else "não protegida"
        )
    )
    for p in contract["parameters"]:
        sent = p["name"] in req["headers"] if p["in"] == "header" else None
        print(
            f"  Parâmetro {p['in']} {p['name']} "
            f"({'obrigatório' if p['required'] else 'opcional'}): {p['description']}"
            + ("" if sent is None else f" Está no plano: {'sim' if sent else 'não'}.")
        )

    body = contract["request_body"]
    if body:
        print(
            f"\n  Corpo ({body['ref']}), obrigatórios: {', '.join(body['required'])}\n"
        )
        print(
            table(
                ["Campo", "Obrig.", "Restrições do contrato", "Enviado", "Resultado"],
                [
                    [
                        r["field"],
                        "sim" if r["required"] else "não",
                        constraints(body["fields"].get(r["field"], {})),
                        "—" if r["sent"] is None else short(r["sent"], 14),
                        "; ".join(r["violations"]) or "conforme",
                    ]
                    for r in contract["body_check"]
                ],
            )
        )
        for name, field in body["fields"].items():
            if "items" in field:
                items = field["items"]
                required = ", ".join(items["required"])
                props = "; ".join(
                    f"{k}: {constraints(v)}" for k, v in items["properties"].items()
                )
                print(f"\n  Itens de {name}: obrigatórios {required}; {props}")

    if "operations_with_empty_security" in contract:
        print("\n  Operações do contrato com segurança vazia:\n")
        print(
            table(
                ["Operação", "security", "Testes de credencial"],
                [
                    [
                        o["endpoint"],
                        json.dumps(o["security"]),
                        "sim" if o["auth_probes_planned"] else "não",
                    ]
                    for o in contract["operations_with_empty_security"]
                ],
            )
        )


def report(result: dict) -> None:
    print("═" * WIDTH)
    print(" Achados HIGH da coleta final")
    print("═" * WIDTH)
    print(
        "Fonte: experiments/tcc-2026/final/ (somente leitura). Os IDs são os de\n"
        "faixa HIGH em final-analysis.json. Os dados de cada campanha vêm de\n"
        "execution_plan.json, results.json, analysis_findings.json e\n"
        "findings_unique.json; o contrato, de contracts/, conferido pelo SHA-256\n"
        "gravado no manifesto da campanha."
    )
    for number, finding in enumerate(result["findings"], start=1):
        report_finding(number, finding)

    print("\n" + "═" * WIDTH)
    print(" Resumo")
    print("═" * WIDTH)
    print(
        table(
            ["API", "Operação", "Contexto", "Status", "Escore", "Faixa", "Campanhas"],
            [
                [
                    f["api"],
                    f["endpoint"],
                    describe_case(f["campaigns"][0]["cases_in_signature"][0]),
                    f["response"]["status_code"],
                    num(f["fis"]["score"]),
                    f["fis"]["band"],
                    f"{len(f['present_in'])}/5",
                ]
                for f in result["findings"]
            ],
            right={3, 4},
        )
    )
    print()
    for f in result["findings"]:
        contract = f["contract"]
        if "body_check" in contract:
            bad = [r["field"] for r in contract["body_check"] if r["violations"]]
            print(
                f"  • {f['endpoint']}: corpo enviado "
                + (
                    f"viola o contrato em {', '.join(bad)}."
                    if bad
                    else "conforme ao esquema publicado; o contrato documenta "
                    + ", ".join(contract["documented_statuses"])
                    + "."
                )
            )
        else:
            sec = contract["security"]
            print(
                f"  • {f['endpoint']}: security {json.dumps(sec['declared'])}; "
                f"{sec['openapi_reading']}; o coletor a trata como "
                + ("protegida." if sec["collector_requires_auth"] else "pública.")
            )
    print(f"\nResultado completo gravado em {rel(OUTPUT)}")


def main() -> None:
    final_analysis = load_json(FINAL / "final-analysis.json")
    ids = high_ids(final_analysis)
    if len(ids) != 3:
        raise SystemExit(f"expected 3 HIGH semantic IDs, found {len(ids)}")
    findings = [
        finding_evidence(api, sid, final_analysis[api]["signatures"][sid])
        for api, sid in ids
    ]
    findings.sort(key=lambda f: (f["api"] != "petclinic", f["endpoint"]))
    result = {
        "source": {
            "package": rel(FINAL),
            "selection": "IDs semânticos com faixa HIGH em final-analysis.json",
        },
        "findings": findings,
    }
    OUTPUT.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    report(result)


if __name__ == "__main__":
    main()
