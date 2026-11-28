"""Build a viewer package from any set of runs, outside the final protocol."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

from .bundle import copy_run, write_json
from .documents import signatures_csv
from .protocol import (
    InvalidCampaign,
    analyzer_git_revision,
    check_campaign,
    discover_apis,
    read_json,
    validate_run,
)
from .summary import require_scientific_parity, summarize


def find_runs(sources: list[Path]) -> list[Path]:
    """Accept run directories or directories that contain runs."""
    runs = []
    for source in sources:
        if (source / "run_manifest.json").is_file():
            runs.append(source.resolve())
        else:
            manifests = source.rglob("run_manifest.json")
            runs += [path.parent.resolve() for path in manifests]
    runs = sorted(set(runs))
    if not runs:
        raise InvalidCampaign("no run_manifest.json found in the given directories")
    return runs


def validate(runs_by_api: dict[str, list[Path]], commit: str) -> dict[str, Any]:
    return {
        api: check_campaign(
            api,
            [validate_run(path, api, commit, final_protocol=False) for path in paths],
            final_protocol=False,
        )
        for api, paths in runs_by_api.items()
    }


def build_package(destination: Path, sources: list[Path]) -> dict[str, Any]:
    """Validate the runs, copy them and write the files the viewer reads.

    Runs are grouped by `target_id`. All of them must come from one clean
    fuzzer commit; runs of the same API must share contract, target image,
    source tree and configuration, and have distinct run numbers.
    """
    if destination.exists():
        raise InvalidCampaign(f"package directory already exists: {destination}")
    runs_by_api: dict[str, list[Path]] = defaultdict(list)
    manifests = {}
    for path in find_runs(sources):
        manifest = read_json(path / "run_manifest.json")
        manifests[path] = manifest
        runs_by_api[str(manifest.get("target_id"))].append(path)
    for api, paths in runs_by_api.items():
        if len({path.name for path in paths}) != len(paths):
            raise InvalidCampaign(f"{api}: two runs share the same run_id")
    commits = {
        str((manifest.get("fuzzer") or {}).get("git", {}).get("commit"))
        for manifest in manifests.values()
    }
    if len(commits) != 1:
        raise InvalidCampaign(f"runs come from different fuzzer commits: {commits}")
    commit = commits.pop()

    validated = validate(runs_by_api, commit)
    summaries = {api: summarize(api, runs) for api, runs in validated.items()}

    destination.mkdir(parents=True)
    provenance_runs = [
        copy_run(path, destination, api, manifests[path])
        for api, paths in runs_by_api.items()
        for path in paths
    ]
    # Validate the copy itself so the package stands on its own files.
    copied = validate(discover_apis(destination), commit)
    require_scientific_parity(
        summaries, {api: summarize(api, runs) for api, runs in copied.items()}
    )

    apis = sorted(summaries)
    write_json(
        destination / "provenance-index.json",
        {
            "campaign_commit": commit,
            "analyzer_commit": analyzer_git_revision() or "não versionado",
            "runs": provenance_runs,
        },
    )
    ordered = {api: summaries[api] for api in apis}
    write_json(destination / "final-analysis.json", ordered)
    (destination / "assinaturas.csv").write_text(
        signatures_csv(destination, summaries, apis), encoding="utf-8"
    )
    return summaries
