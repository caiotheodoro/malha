"""Third-party fresh-replication readiness packet: instructions, manifests and attestation intake.

    uv run python scripts/thirdparty_replication_readiness.py write
    uv run python scripts/thirdparty_replication_readiness.py check
    uv run python scripts/thirdparty_replication_readiness.py validate-environment --file ENV.json
    uv run python scripts/thirdparty_replication_readiness.py validate-attestation --file ATTEST.json \
        [--environment ENV.json] [--receipt RECEIPT.json] [--capture-dir RUN_DIR] [--out REPORT.json]

The committed packet is procedure and schema readiness only. Generating or
checking it clones nothing, runs no validation tier, builds no image, starts no
container, regenerates no world and executes no third-party command. A valid
attestation is still only a submitted statement until its artifacts are
independently checked; the intake classification is never `third_party_evidence`.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D270"
W19_INTEGRATED_HEAD = "12434422b230c4c2fd244ee0775c91ddc9e9e42e"
W19_LABEL = "wave-19 integrated head"
PUBLIC_REMOTE = "https://github.com/caiotheodoro/malha.git"
OUT_ROOT = ROOT / "results" / "repro" / "thirdparty_readiness"
SCHEMA_INDEX = "malha.thirdparty_replication_readiness_index/1"
SCHEMA_ENV = "malha.thirdparty_hardware_environment_manifest/1"
SCHEMA_ATTEST = "malha.thirdparty_replication_attestation/1"
ENV_SCHEMA_FILE = "HARDWARE_ENVIRONMENT_MANIFEST.schema.json"
ENV_TEMPLATE_FILE = "HARDWARE_ENVIRONMENT_MANIFEST.template.json"
ATTEST_SCHEMA_FILE = "EXTERNAL_ATTESTATION.schema.json"
ATTEST_TEMPLATE_FILE = "EXTERNAL_ATTESTATION.template.json"
INSTRUCTIONS_FILE = "INDEPENDENT_CLONE.md"
README_FILE = "README.md"
INDEX_FILE = "THIRD_PARTY_REPLICATION_READINESS.json"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


CAP = _load("thirdparty_capture_for_readiness", ROOT / "scripts" / "thirdparty_capture.py")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def git(*args: str) -> str | None:
    r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=False)
    return r.stdout.strip() if r.returncode == 0 else None


def json_text(obj) -> str:
    return json.dumps(obj, indent=1, sort_keys=False) + "\n"


# ---------------------------------------------------------------------------
# A small local reader for the JSON-Schema subset used below. The schema files
# are still ordinary JSON Schema for outside consumers; this checker implements
# the same subset without adding a dependency.
def _type_ok(v, t: str) -> bool:
    if t == "integer":
        return type(v) is int
    if t == "number":
        return type(v) in (int, float)
    return {"string": isinstance(v, str), "object": isinstance(v, dict),
            "array": isinstance(v, list), "boolean": isinstance(v, bool),
            "null": v is None}[t]


def schema_errors(v, s: dict, root: dict, at: str = "$") -> list[str]:
    if "$ref" in s:
        return schema_errors(v, root["$defs"][s["$ref"].rsplit("/", 1)[1]], root, at)
    errs = []
    unknown = {k for k in s if not k.startswith(("$", "x-"))} - {
        "type", "const", "enum", "pattern", "required", "properties", "additionalProperties",
        "items", "oneOf", "title", "description", "minimum", "maximum", "minItems", "maxItems"}
    if unknown:
        raise ValueError(f"schema keyword not supported here: {sorted(unknown)}")
    if "oneOf" in s:
        n = sum(not schema_errors(v, alt, root, at) for alt in s["oneOf"])
        if n != 1:
            errs.append(f"{at}: matches {n} of {len(s['oneOf'])} alternatives, not one")
    if "type" in s and not _type_ok(v, s["type"]):
        return errs + [f"{at}: not a {s['type']}"]
    if "const" in s and not (v == s["const"] and type(v) is type(s["const"])):
        errs.append(f"{at}: not the required value")
    if "enum" in s and v not in s["enum"]:
        errs.append(f"{at}: not one of the allowed values")
    if "pattern" in s and isinstance(v, str) and not re.search(s["pattern"], v):
        errs.append(f"{at}: does not match the pattern")
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if "minimum" in s and v < s["minimum"]:
            errs.append(f"{at}: below the minimum")
        if "maximum" in s and v > s["maximum"]:
            errs.append(f"{at}: above the maximum")
    if isinstance(v, dict):
        errs += [f"{at}: `{k}` is missing" for k in s.get("required", [])
                 if k not in v]
        props = s.get("properties", {})
        if s.get("additionalProperties") is False:
            errs += [f"{at}: `{k}` is not a declared field" for k in v if k not in props]
        for k, sub in props.items():
            if k in v:
                errs += schema_errors(v[k], sub, root, f"{at}.{k}")
    if isinstance(v, list):
        if "minItems" in s and len(v) < s["minItems"]:
            errs.append(f"{at}: too few items")
        if "maxItems" in s and len(v) > s["maxItems"]:
            errs.append(f"{at}: too many items")
        if "items" in s:
            for i, x in enumerate(v):
                errs += schema_errors(x, s["items"], root, f"{at}[{i}]")
    return errs


def _string_or_null():
    return {"oneOf": [{"type": "string", "pattern": r"\S"}, {"type": "null"}]}


def _hex40():
    return {"type": "string", "pattern": "^[0-9a-f]{40}$"}


def _hex64():
    return {"type": "string", "pattern": "^[0-9a-f]{64}$"}


def _hex64_or_null():
    return {"oneOf": [_hex64(), {"type": "null"}]}


def _utc():
    return {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$"}


def _operator_schema():
    return {
        "type": "object", "additionalProperties": False,
        "required": ["operator_id", "independent_of_repository_authors", "conflict_of_interest_disclosure"],
        "properties": {
            "operator_id": {"type": "string", "pattern": r"^[A-Za-z0-9][A-Za-z0-9_.-]{2,80}$"},
            "independent_of_repository_authors": {"const": True},
            "conflict_of_interest_disclosure": {"type": "string"},
        },
    }


def environment_schema() -> dict:
    true_field = {"const": True}
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://github.com/caiotheodoro/malha/results/repro/thirdparty_readiness/" + ENV_SCHEMA_FILE,
        "title": "malha third-party replication hardware/environment manifest",
        "x-decision": DECISION,
        "x-generated-by": "scripts/thirdparty_replication_readiness.py",
        "x-purpose": "a reviewed operator declaration; it is intake metadata, not reproduction evidence",
        "type": "object", "additionalProperties": False,
        "required": ["schema", "manifest_version", "operator", "machine", "software",
                     "execution_environment", "privacy", "capture"],
        "properties": {
            "schema": {"const": SCHEMA_ENV},
            "manifest_version": {"const": 1},
            "operator": _operator_schema(),
            "machine": {
                "type": "object", "additionalProperties": False,
                "required": ["os_name", "os_release", "machine_arch", "cpu_logical_count", "memory_total_bytes"],
                "properties": {
                    "os_name": {"type": "string", "pattern": r"\S"},
                    "os_release": {"type": "string", "pattern": r"\S"},
                    "machine_arch": {"type": "string", "pattern": r"\S"},
                    "cpu_logical_count": {"type": "integer", "minimum": 1},
                    "memory_total_bytes": {"oneOf": [{"type": "integer", "minimum": 1}, {"type": "null"}]},
                },
            },
            "software": {
                "type": "object", "additionalProperties": False,
                "required": ["git_version", "uv_version", "python_version", "docker_version", "tesseract_version"],
                "properties": {
                    "git_version": {"type": "string", "pattern": r"\S"},
                    "uv_version": {"type": "string", "pattern": r"\S"},
                    "python_version": {"type": "string", "pattern": r"^\d+\.\d+\.\d+"},
                    "docker_version": _string_or_null(),
                    "tesseract_version": _string_or_null(),
                },
            },
            "execution_environment": {
                "type": "object", "additionalProperties": False,
                "required": ["network_setup_use", "container_network_disabled", "cpus_requested",
                             "workers", "filesystem_free_bytes_at_start"],
                "properties": {
                    "network_setup_use": {"enum": ["none", "git_clone_only",
                                                   "git_clone_and_dependency_downloads",
                                                   "dependency_downloads_only", "other_disclosed"]},
                    "container_network_disabled": {"enum": ["yes", "no", "not_applicable"]},
                    "cpus_requested": {"type": "integer", "minimum": 1},
                    "workers": {"type": "integer", "minimum": 1},
                    "filesystem_free_bytes_at_start": {"type": "integer", "minimum": 0},
                },
            },
            "privacy": {
                "type": "object", "additionalProperties": False,
                "required": ["no_hostname", "no_username", "no_network_identity",
                             "no_absolute_home_paths", "no_secrets_or_tokens"],
                "properties": {"no_hostname": true_field, "no_username": true_field,
                               "no_network_identity": true_field,
                               "no_absolute_home_paths": true_field,
                               "no_secrets_or_tokens": true_field},
            },
            "capture": {
                "type": "object", "additionalProperties": False,
                "required": ["captured_at_utc", "capture_method", "capture_tool_sha256"],
                "properties": {
                    "captured_at_utc": _utc(),
                    "capture_method": {"enum": ["scripts/thirdparty_capture.py", "other_disclosed"]},
                    "capture_tool_sha256": _hex64_or_null(),
                },
            },
        },
        "x-cross-checks": [
            "the privacy fields must remain true",
            "no string may contain a home path, token-shaped secret, hostname or user identity",
            "the capture tool hash is compared with the repository file when intake supplies it",
        ],
    }


def attestation_schema() -> dict:
    command = {
        "type": "object", "additionalProperties": False,
        "required": ["argv", "exit_code", "log_sha256"],
        "properties": {
            "argv": {"type": "array", "minItems": 1, "items": {"type": "string", "pattern": r"\S"}},
            "exit_code": {"type": "integer", "minimum": 0, "maximum": 255},
            "log_sha256": _hex64(),
        },
    }
    evidence_file = {
        "type": "object", "additionalProperties": False,
        "required": ["name", "sha256", "bytes"],
        "properties": {
            "name": {"type": "string", "pattern": r"^[A-Za-z0-9_.-]+$"},
            "sha256": _hex64(),
            "bytes": {"type": "integer", "minimum": 0},
        },
    }
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://github.com/caiotheodoro/malha/results/repro/thirdparty_readiness/" + ATTEST_SCHEMA_FILE,
        "title": "malha external replication attestation",
        "x-decision": DECISION,
        "x-generated-by": "scripts/thirdparty_replication_readiness.py",
        "x-purpose": "the shape of an independent operator's signed statement; schema validity is not verification",
        "type": "object", "additionalProperties": False,
        "required": ["schema", "attestation_version", "attestation_id", "operator", "subject",
                     "execution", "artifacts", "quiet_interruption_evidence",
                     "independence_and_scope", "authentication"],
        "properties": {
            "schema": {"const": SCHEMA_ATTEST},
            "attestation_version": {"const": 1},
            "attestation_id": {"type": "string", "pattern": r"^[A-Za-z0-9][A-Za-z0-9_.:-]{7,120}$"},
            "operator": _operator_schema(),
            "subject": {
                "type": "object", "additionalProperties": False,
                "required": ["repository_url", "commit", "tree"],
                "properties": {
                    "repository_url": {"const": PUBLIC_REMOTE},
                    "commit": _hex40(),
                    "tree": _hex40(),
                },
            },
            "execution": {
                "type": "object", "additionalProperties": False,
                "required": ["mode", "pool_scope", "started_utc", "finished_utc", "outcome",
                             "commands", "no_step_rerun"],
                "properties": {
                    "mode": {"enum": ["container_pool_sample", "container_pool_full",
                                      "fresh_validation_extended", "fresh_validation_full",
                                      "other_disclosed"]},
                    "pool_scope": {"enum": ["sample", "full", "not_applicable"]},
                    "started_utc": _utc(),
                    "finished_utc": _utc(),
                    "outcome": {"enum": ["reproduced_sample", "reproduced_full", "mismatch",
                                         "refused_environment", "error", "interrupted",
                                         "green_receipt", "red_receipt", "other_disclosed"]},
                    "commands": {"type": "array", "minItems": 1, "items": command},
                    "no_step_rerun": {"const": True},
                },
            },
            "artifacts": {
                "type": "object", "additionalProperties": False,
                "required": ["receipt_name", "receipt_sha256", "environment_manifest_name",
                             "environment_manifest_sha256", "files"],
                "properties": {
                    "receipt_name": {"type": "string", "pattern": r"^[A-Za-z0-9_.-]+\.json$"},
                    "receipt_sha256": _hex64(),
                    "environment_manifest_name": {"type": "string", "pattern": r"^[A-Za-z0-9_.-]+\.json$"},
                    "environment_manifest_sha256": _hex64(),
                    "files": {"type": "array", "minItems": 5, "items": evidence_file},
                },
            },
            "quiet_interruption_evidence": {
                "type": "object", "additionalProperties": False,
                "required": ["capture_wrapper", "progress_journal_present", "process_lock_used",
                             "heartbeat_seconds", "terminal_event", "interrupted",
                             "no_partial_pass_claimed", "quiet_period_policy"],
                "properties": {
                    "capture_wrapper": {"enum": ["scripts/thirdparty_capture.py", "other_disclosed"]},
                    "progress_journal_present": {"const": True},
                    "process_lock_used": {"const": True},
                    "heartbeat_seconds": {"type": "integer", "minimum": 1},
                    "terminal_event": {"enum": ["run_finished", "run_interrupted", "run_error",
                                                "none_after_kill"]},
                    "interrupted": {"type": "boolean"},
                    "no_partial_pass_claimed": {"const": True},
                    "quiet_period_policy": {"type": "string", "pattern": r"\S"},
                },
            },
            "independence_and_scope": {
                "type": "object", "additionalProperties": False,
                "required": ["independent_operator", "sample_is_not_full_pool",
                             "not_tracked_until_intake", "no_registered_result_rescored",
                             "no_frozen_input_modified"],
                "properties": {
                    "independent_operator": {"const": True},
                    "sample_is_not_full_pool": {"const": True},
                    "not_tracked_until_intake": {"const": True},
                    "no_registered_result_rescored": {"const": True},
                    "no_frozen_input_modified": {"const": True},
                },
            },
            "authentication": {
                "type": "object", "additionalProperties": False,
                "required": ["method", "signed_at_utc", "signature_sha256"],
                "properties": {
                    "method": {"enum": ["none", "ssh_signature", "gpg_signature", "age_signature",
                                        "other_disclosed"]},
                    "signed_at_utc": _utc(),
                    "signature_sha256": _hex64_or_null(),
                },
            },
        },
        "x-cross-checks": [
            "schema validity is not verification and never promotes the statement to tracked evidence",
            "sample and full scopes cannot be exchanged",
            "an interrupted outcome has no terminal success row and can never be a partial pass",
            "the receipt, environment manifest, journal and command log hashes are compared when intake supplies files",
            "a signature hash is evidence only that a signature file was supplied, not that the signature verifies",
        ],
    }


# ---------------------------------------------------------------------------
# semantic validation
def strings_deep(v):
    if isinstance(v, str):
        yield v
    elif isinstance(v, list):
        for x in v:
            yield from strings_deep(x)
    elif isinstance(v, dict):
        for x in v.values():
            yield from strings_deep(x)


def privacy_problems(obj) -> list[str]:
    bad = []
    token = re.compile(r"(ghp_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)")
    for s in strings_deep(obj):
        if "/home/" in s or "/Users/" in s:
            bad.append("a field contains an absolute home path")
        if token.search(s):
            bad.append("a field contains a token-shaped string")
    return sorted(set(bad))


def parse_utc(s: str):
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError):
        return None


def environment_problems(obj) -> list[str]:
    bad = schema_errors(obj, environment_schema(), environment_schema())
    bad += privacy_problems(obj)
    if obj.get("capture", {}).get("capture_tool_sha256") is not None:
        actual = sha256_file(ROOT / "scripts" / "thirdparty_capture.py")
        if obj["capture"]["capture_tool_sha256"] != actual:
            bad.append("capture_tool_sha256 is not the hash of this tree's scripts/thirdparty_capture.py")
    return sorted(set(bad))


def attestation_problems(att: dict, *, environment_path: Path | None = None,
                         receipt_path: Path | None = None,
                         capture_dir: Path | None = None) -> list[str]:
    schema = attestation_schema()
    bad = schema_errors(att, schema, schema)
    bad += privacy_problems(att)
    ex = att.get("execution") or {}
    qi = att.get("quiet_interruption_evidence") or {}
    mode, scope, outcome = ex.get("mode"), ex.get("pool_scope"), ex.get("outcome")
    if mode == "container_pool_sample" and scope != "sample":
        bad.append("a container sample attestation does not carry pool_scope sample")
    if mode == "container_pool_full" and scope != "full":
        bad.append("a container full attestation does not carry pool_scope full")
    if mode in ("fresh_validation_extended", "fresh_validation_full") and scope != "not_applicable":
        bad.append("a validation attestation carries a pool scope")
    if scope == "sample" and outcome == "reproduced_full":
        bad.append("a sample execution claims a full-pool outcome")
    if scope == "full" and outcome == "reproduced_sample":
        bad.append("a full execution claims a sample outcome")
    subject = att.get("subject") or {}
    commit, tree = subject.get("commit"), subject.get("tree")
    if isinstance(commit, str) and re.fullmatch(r"[0-9a-f]{40}", commit):
        if git("cat-file", "-e", f"{commit}^{{commit}}") is None:
            bad.append("the attested commit is not in the intake clone")
        else:
            actual_tree = git("rev-parse", f"{commit}^{{tree}}")
            if isinstance(tree, str) and re.fullmatch(r"[0-9a-f]{40}", tree) and actual_tree != tree:
                bad.append("the attested tree is not the tree of the attested commit")
    start, finish = parse_utc(ex.get("started_utc", "")), parse_utc(ex.get("finished_utc", ""))
    if start and finish and finish < start:
        bad.append("finished_utc is before started_utc")
    auth = att.get("authentication") or {}
    if auth.get("method") == "none" and auth.get("signature_sha256") is not None:
        bad.append("an unauthenticated attestation carries a signature hash")
    if auth.get("method") not in (None, "none") and auth.get("signature_sha256") is None:
        bad.append("a signed attestation carries no signature hash")
    if outcome == "interrupted":
        if qi.get("interrupted") is not True:
            bad.append("an interrupted outcome is not marked interrupted")
        if qi.get("terminal_event") not in ("run_interrupted", "none_after_kill"):
            bad.append("an interrupted outcome carries a success-like terminal event")
    elif qi.get("interrupted") is True:
        bad.append("a non-interrupted outcome is marked interrupted")
    files = {f.get("name"): f for f in (att.get("artifacts") or {}).get("files", [])
             if isinstance(f, dict)}
    art = att.get("artifacts") or {}
    for name in ("command.log", "events.jsonl", "capture_environment.raw.json",
                 art.get("environment_manifest_name"), art.get("receipt_name")):
        if name and name not in files:
            bad.append(f"artifacts.files does not carry `{name}`")
    receipt_entry = files.get(art.get("receipt_name"))
    if receipt_entry and receipt_entry.get("sha256") != art.get("receipt_sha256"):
        bad.append("the receipt file row and receipt_sha256 differ")
    env_entry = files.get(art.get("environment_manifest_name"))
    if env_entry and env_entry.get("sha256") != art.get("environment_manifest_sha256"):
        bad.append("the environment-manifest file row and environment_manifest_sha256 differ")
    if environment_path is not None:
        data = Path(environment_path).read_bytes()
        if sha256_bytes(data) != art.get("environment_manifest_sha256"):
            bad.append("the supplied environment manifest bytes do not match the attestation hash")
        try:
            env_obj = json.loads(data)
            bad += ["supplied environment manifest: " + x
                    for x in environment_problems(env_obj)]
            if env_obj.get("operator") != att.get("operator"):
                bad.append("the supplied environment manifest and attestation name different operator blocks")
        except ValueError:
            bad.append("the supplied environment manifest is not JSON")
    if receipt_path is not None:
        data = Path(receipt_path).read_bytes()
        if sha256_bytes(data) != art.get("receipt_sha256"):
            bad.append("the supplied receipt bytes do not match the attestation hash")
        try:
            receipt = json.loads(data)
            receipt_commit = receipt.get("git_commit") or receipt.get("commit")
            if receipt_commit not in (None, (att.get("subject") or {}).get("commit")):
                bad.append("the supplied receipt names another commit")
            if receipt.get("outcome") not in (None, outcome):
                bad.append("the supplied receipt outcome differs from the attested outcome")
        except ValueError:
            bad.append("the supplied receipt is not JSON")
    if capture_dir is not None:
        scan = CAP.scan_run(Path(capture_dir))
        if scan.get("run_lock_held"):
            bad.append("the capture directory still has a held lock")
        if scan.get("journal_malformed_rows"):
            bad.append("the capture journal has malformed rows")
        scan_files = scan.get("files") or {}
        for name in ("command.log", "events.jsonl", "capture_environment.raw.json"):
            if name in files and name in scan_files and files[name].get("sha256") != scan_files[name].get("sha256"):
                bad.append(f"the capture directory's {name} does not match the attested hash")
        terminal = (scan.get("terminal_event") or {}).get("event")
        if outcome == "interrupted" and terminal not in ("run_interrupted", None):
            bad.append("the capture scan does not support the interrupted outcome")
        if outcome != "interrupted" and terminal != "run_finished":
            bad.append("the capture scan has no run_finished terminal row for a non-interrupted outcome")
    return sorted(set(bad))


def attestation_classification(att: dict, problems: list[str]) -> str:
    if problems:
        return "schema_invalid_attestation_not_evidence"
    method = (att.get("authentication") or {}).get("method")
    if method == "none":
        return "schema_valid_unauthenticated_attestation_not_verified_not_tracked"
    return "schema_valid_signed_attestation_signature_not_verified_not_tracked"


# ---------------------------------------------------------------------------
# deterministic packet rendering
def environment_template() -> dict:
    return {
        "schema": SCHEMA_ENV,
        "manifest_version": 1,
        "operator": {"operator_id": "REPLACE_WITH_PSEUDONYMOUS_OPERATOR_ID",
                     "independent_of_repository_authors": None,
                     "conflict_of_interest_disclosure": "REPLACE_WITH_NONE_OR_A_DISCLOSURE"},
        "machine": {"os_name": None, "os_release": None, "machine_arch": None,
                    "cpu_logical_count": None, "memory_total_bytes": None},
        "software": {"git_version": None, "uv_version": None, "python_version": None,
                     "docker_version": None, "tesseract_version": None},
        "execution_environment": {"network_setup_use": None, "container_network_disabled": None,
                                  "cpus_requested": None, "workers": None,
                                  "filesystem_free_bytes_at_start": None},
        "privacy": {"no_hostname": None, "no_username": None, "no_network_identity": None,
                    "no_absolute_home_paths": None, "no_secrets_or_tokens": None},
        "capture": {"captured_at_utc": None, "capture_method": "scripts/thirdparty_capture.py",
                    "capture_tool_sha256": None},
    }


def attestation_template() -> dict:
    return {
        "schema": SCHEMA_ATTEST,
        "attestation_version": 1,
        "attestation_id": "REPLACE_WITH_UNIQUE_ATTESTATION_ID",
        "operator": {"operator_id": "REPLACE_WITH_PSEUDONYMOUS_OPERATOR_ID",
                     "independent_of_repository_authors": None,
                     "conflict_of_interest_disclosure": "REPLACE_WITH_NONE_OR_A_DISCLOSURE"},
        "subject": {"repository_url": PUBLIC_REMOTE, "commit": None,
                    "tree": None},
        "execution": {"mode": "container_pool_sample", "pool_scope": "sample",
                      "started_utc": None, "finished_utc": None, "outcome": None,
                      "commands": [{"argv": ["REPLACE_WITH_COMMAND"], "exit_code": None,
                                    "log_sha256": None}], "no_step_rerun": None},
        "artifacts": {"receipt_name": "container_receipt.json", "receipt_sha256": None,
                      "environment_manifest_name": "operator-environment.json",
                      "environment_manifest_sha256": None, "files": []},
        "quiet_interruption_evidence": {"capture_wrapper": "scripts/thirdparty_capture.py",
                                        "progress_journal_present": None, "process_lock_used": None,
                                        "heartbeat_seconds": None, "terminal_event": None,
                                        "interrupted": None, "no_partial_pass_claimed": None,
                                        "quiet_period_policy": "heartbeats distinguish a live quiet run from an interruption"},
        "independence_and_scope": {"independent_operator": None, "sample_is_not_full_pool": None,
                                   "not_tracked_until_intake": None,
                                   "no_registered_result_rescored": None,
                                   "no_frozen_input_modified": None},
        "authentication": {"method": "none", "signed_at_utc": None, "signature_sha256": None},
    }


def independent_clone_md(tree: str) -> str:
    sample_capture = "results/generated/independent-capture/sample"
    full_capture = "results/generated/independent-capture/full"
    return f"""# Independent-clone replication operator procedure

Generated by `scripts/thirdparty_replication_readiness.py`; do not edit by hand.

This is a procedure for a future independent operator. Writing or checking this file
**did not clone the repository, install the environment, build an image, start a
container, regenerate a world, validate a tier, or produce third-party evidence**.
Do not cite it as an executed replication.

Replication target: `{W19_INTEGRATED_HEAD}` ({W19_LABEL}), tree `{tree}`.
The target checkout stays exactly that commit. The capture and intake programs are
post-target tooling, so they are used from a separate tooling checkout and their
hashes are declared; they are never copied into the target checkout. Copying them
into the target would make its untracked-file guard correctly refuse the container
run.

Public remote: `{PUBLIC_REMOTE}`

## 1. Make two independent clones: target and tooling

```sh
git clone {PUBLIC_REMOTE} malha-repro-target
git clone {PUBLIC_REMOTE} malha-readiness-tools
```

In the target clone, check out the exact replication target and prove it:

```sh
cd malha-repro-target
git fetch origin 'refs/tags/*:refs/tags/*'
git checkout --detach {W19_INTEGRATED_HEAD}
test "$(git rev-parse HEAD)" = {W19_INTEGRATED_HEAD}
test "$(git rev-parse 'HEAD^{{tree}}')" = {tree}
git status --short
```

In the tooling clone, choose an exact commit containing this packet. The example
uses this lane's public worker branch only as a discovery ref; a branch can move,
so record the exact tooling commit if you use it. If a later integrated ref contains
this packet, prefer that ref.

```sh
cd ../malha-readiness-tools
git fetch origin hillclimb/w20/malha-fresh-replication-thirdparty-readiness:refs/remotes/origin/hillclimb/w20/malha-fresh-replication-thirdparty-readiness
git checkout --detach origin/hillclimb/w20/malha-fresh-replication-thirdparty-readiness
git rev-parse HEAD
test -f scripts/thirdparty_capture.py
test -f scripts/thirdparty_replication_readiness.py
```

Return to the target clone for every reproduction command:

```sh
cd ../malha-repro-target
```

The target checkout must remain clean before the container harness will run. The
clone is independent because it is made from the public remote by the operator;
this repository makes no claim about who the operator is.

## 2. Record the machine before execution

From the target clone:

```sh
mkdir -p results/generated/independent-capture
python3 ../malha-readiness-tools/scripts/thirdparty_capture.py environment \\
  results/generated/independent-capture/operator-environment.raw.json
```

Compare that raw observation with
`results/repro/thirdparty_readiness/HARDWARE_ENVIRONMENT_MANIFEST.template.json`
in the tooling clone and complete a reviewed
`results/generated/independent-capture/operator-environment.json` in the target
clone. The capture records no hostname, user name or network identity; the final
manifest must keep those privacy fields true. Fill in the declarations the raw
capture cannot know: independence/conflicts, which setup steps used the network,
whether the container run had networking disabled, and the CPU and worker limits
chosen.

## 3. Prepare the exact-image container route

Still in the target clone:

```sh
bash scripts/bootstrap.sh --with-tesseract
uv run python scripts/repro_pool_env.py probe
uv run python scripts/repro_pool_container.py preflight
uv run python scripts/repro_pool_container.py build
```

The image build may use the network once. The reproduction container itself is run
with `--network none` by the harness. A refusal is a result to preserve, not an
error to edit away.

## 4. Capture one run, without merging reruns

Sample scope (never full-pool evidence):

```sh
python3 ../malha-readiness-tools/scripts/thirdparty_capture.py run \\
  {sample_capture} -- \\
  uv run python scripts/repro_pool_container.py run --cpus 2 --workers 2 \\
    --out {sample_capture}/container_receipt.json
python3 ../malha-readiness-tools/scripts/thirdparty_capture.py scan {sample_capture}
```

Full scope (regenerates every selected world; use only when intended):

```sh
python3 ../malha-readiness-tools/scripts/thirdparty_capture.py run \\
  {full_capture} -- \\
  uv run python scripts/repro_pool_container.py run --full --cpus 8 --workers 8 \\
    --out {full_capture}/container_receipt.json
python3 ../malha-readiness-tools/scripts/thirdparty_capture.py scan {full_capture}
```

The wrapper runs the command once in the caller's working directory, here the exact
target clone. `command.log` can be quiet for a long time; `events.jsonl` heartbeat
rows are the evidence that the capture process was alive during a quiet period. If
the wrapper or machine dies, a free `run.lock` and no terminal `run_finished` row
are interruption evidence. That state is never a partial pass. Do not delete or
edit interrupted run directories.

## 5. Complete and intake-check an attestation

Copy `results/repro/thirdparty_readiness/EXTERNAL_ATTESTATION.template.json` from
the tooling clone, fill every null, and hash the exact preserved files. The subject
commit and tree are the target values pinned above. Then, still from the target
clone, run the intake program from the tooling clone:

```sh
python3 ../malha-readiness-tools/scripts/thirdparty_replication_readiness.py \\
  validate-attestation \\
  --file results/generated/independent-capture/operator-attestation.json \\
  --environment results/generated/independent-capture/operator-environment.json \\
  --receipt {sample_capture}/container_receipt.json \\
  --capture-dir {sample_capture} \\
  --out results/generated/independent-capture/intake-report.json
```

A zero exit means only that the attestation and supplied files fit the schema and
cross-checks. The printed classification remains `not_verified_not_tracked`; it is
not third-party evidence until independently reviewed and preserved under a later
decision. A sample receipt is never full-pool reproduction, even inside a valid
attestation.

## 6. What not to do

- Do not copy the post-target capture or intake programs into the target checkout.
- Do not rerun a failed step inside the same capture directory; start a new directory
  and preserve both.
- Do not replace an interrupted or red outcome with a later green one.
- Do not put a hostname, user name, token, private key or absolute home path in the
  manifest or attestation.
- Do not describe GitHub-hosted evidence as third-party evidence; the operator must
  be independent of the repository authors and of the hosted runner control plane.
"""


def readme_text() -> str:
    return f"""# Third-party fresh-replication readiness packet

Generated by `scripts/thirdparty_replication_readiness.py`; do not edit by hand.

This packet deepens replication readiness for the exact {W19_LABEL}. It supplies:

- `{INSTRUCTIONS_FILE}` — an independent-clone operator procedure;
- `{ENV_SCHEMA_FILE}` and `{ENV_TEMPLATE_FILE}` — the hardware/environment manifest
  schema and fill-in template;
- `{ATTEST_SCHEMA_FILE}` and `{ATTEST_TEMPLATE_FILE}` — the external attestation
  schema and fill-in template.

It is **not execution evidence**. Generating or checking it ran no independent clone,
validation tier, docker build, container, pool regeneration or third-party command.
No external attestation exists in this repository at the time of writing. The intake
validator can only classify a future submission as schema-invalid, schema-valid but
unauthenticated/unverified/untracked, or schema-valid with an unverified signature;
it never emits an evidence-promoting classification.
"""


def build_files() -> dict[str, str]:
    tree = git("rev-parse", f"{W19_INTEGRATED_HEAD}^{{tree}}") or "0" * 40
    env_schema = environment_schema()
    att_schema = attestation_schema()
    files = {
        INSTRUCTIONS_FILE: independent_clone_md(tree),
        ENV_SCHEMA_FILE: json_text(env_schema),
        ENV_TEMPLATE_FILE: json_text(environment_template()),
        ATTEST_SCHEMA_FILE: json_text(att_schema),
        ATTEST_TEMPLATE_FILE: json_text(attestation_template()),
        README_FILE: readme_text(),
    }
    rows = {rel: {"sha256": sha256_bytes(text.encode()), "bytes": len(text.encode())}
            for rel, text in sorted(files.items())}
    index = {
        "schema": SCHEMA_INDEX,
        "decision": DECISION,
        "what": "independent-clone instructions, hardware/environment manifest schema, quiet/interruption capture wiring and external attestation schema for third-party replication readiness; preparation only",
        "reference": {"label": W19_LABEL + " (exact replication target)",
                      "commit": W19_INTEGRATED_HEAD, "tree": tree},
        "generator": {"path": "scripts/thirdparty_replication_readiness.py",
                      "sha256": sha256_file(ROOT / "scripts" / "thirdparty_replication_readiness.py")},
        "capture_wrapper": {"path": "scripts/thirdparty_capture.py",
                            "sha256": sha256_file(ROOT / "scripts" / "thirdparty_capture.py")},
        "execution_state": "readiness_only_not_executed",
        "files": rows,
        "evidence_boundary": {
            "generation_cloned_no_repository": True,
            "generation_ran_no_validation_tier": True,
            "generation_built_no_image": True,
            "generation_started_no_container": True,
            "generation_regenerated_no_world": True,
            "third_party_execution": False,
            "external_attestation_present": False,
            "schema_validity_is_not_verification": True,
        },
        "intake_classifications": [
            "schema_invalid_attestation_not_evidence",
            "schema_valid_unauthenticated_attestation_not_verified_not_tracked",
            "schema_valid_signed_attestation_signature_not_verified_not_tracked",
        ],
        "reading": [
            "The packet is readiness, not an executed replication.",
            "Quiet periods are handled by durable heartbeat journals; a missing terminal row is interruption evidence, never a partial pass.",
            "A future schema-valid attestation remains unverified and untracked until independent artifact review and a separate preservation decision.",
            "A sample receipt remains sample evidence even inside a valid attestation; it is never full-pool reproduction.",
        ],
    }
    files[INDEX_FILE] = json_text(index)
    return files


def artifact_problems(root: Path = OUT_ROOT) -> list[str]:
    expected = build_files()
    bad = []
    for rel, text in expected.items():
        path = root / rel
        if not path.is_file():
            bad.append(f"missing generated readiness file {rel}")
        elif path.read_text() != text:
            bad.append(f"stale generated readiness file {rel}")
    extra = sorted(p.name for p in root.iterdir() if p.is_file() and p.name not in expected) if root.is_dir() else []
    if extra:
        bad.append(f"unexpected files in the generated readiness packet: {extra}")
    if bad:
        return bad
    idx = json.loads((root / INDEX_FILE).read_text())
    if idx.get("execution_state") != "readiness_only_not_executed":
        bad.append("the readiness packet is not typed as readiness-only/not-executed")
    boundary = idx.get("evidence_boundary") or {}
    if boundary.get("third_party_execution") is not False or boundary.get("external_attestation_present") is not False:
        bad.append("the readiness packet overclaims third-party execution or an attestation")
    for key in ("generation_cloned_no_repository", "generation_ran_no_validation_tier",
                "generation_built_no_image", "generation_started_no_container",
                "generation_regenerated_no_world", "schema_validity_is_not_verification"):
        if boundary.get(key) is not True:
            bad.append(f"the readiness boundary does not record {key}")
    text = "".join((root / rel).read_text() for rel in expected)
    for forbidden in ("/home/", "/Users/", "third_party_evidence"):
        if forbidden in text:
            bad.append(f"the generated readiness packet contains forbidden text {forbidden!r}")
    return sorted(set(bad))


def cmd_write(a) -> int:
    files = build_files()
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    for rel, text in files.items():
        (OUT_ROOT / rel).write_text(text)
    print(f"thirdparty_replication_readiness: wrote {OUT_ROOT}; readiness only, no execution or attestation")
    return 0


def cmd_check(a) -> int:
    bad = artifact_problems()
    for b in bad:
        print(f"thirdparty_replication_readiness check: {b}", file=sys.stderr)
    if bad:
        return 1
    print("thirdparty_replication_readiness check: ok: deterministic readiness packet current; no execution or attestation claimed")
    return 0


def _load_json_arg(path: str, what: str):
    try:
        return json.loads(Path(path).read_text())
    except ValueError as exc:
        raise SystemExit(f"{what} is not JSON: {exc}")


def cmd_validate_environment(a) -> int:
    obj = _load_json_arg(a.file, "the environment manifest")
    bad = environment_problems(obj)
    for b in bad:
        print(f"environment manifest: {b}", file=sys.stderr)
    if bad:
        return 1
    print("environment manifest: schema-valid operator manifest; metadata only, not reproduction evidence")
    return 0


def cmd_validate_attestation(a) -> int:
    att = _load_json_arg(a.file, "the attestation")
    bad = attestation_problems(
        att,
        environment_path=Path(a.environment) if a.environment else None,
        receipt_path=Path(a.receipt) if a.receipt else None,
        capture_dir=Path(a.capture_dir) if a.capture_dir else None,
    )
    classification = attestation_classification(att, bad)
    report = {
        "schema": "malha.thirdparty_replication_attestation_intake/1",
        "attestation_file": Path(a.file).name,
        "attestation_sha256": sha256_file(Path(a.file)),
        "classification": classification,
        "problems": bad,
        "counts_as": {
            "schema_valid_attestation": not bad,
            "verified_third_party_execution": False,
            "tracked_repository_evidence": False,
            "full_pool_evidence_when_scope_is_sample": False,
        },
    }
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json_text(report))
    print(f"attestation intake: {classification}; never verified third-party evidence by schema alone")
    for b in bad:
        print(f"attestation intake: {b}", file=sys.stderr)
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("write")
    w.set_defaults(fn=cmd_write)
    c = sub.add_parser("check")
    c.set_defaults(fn=cmd_check)
    e = sub.add_parser("validate-environment")
    e.add_argument("--file", required=True)
    e.set_defaults(fn=cmd_validate_environment)
    v = sub.add_parser("validate-attestation")
    v.add_argument("--file", required=True)
    v.add_argument("--environment")
    v.add_argument("--receipt")
    v.add_argument("--capture-dir")
    v.add_argument("--out")
    v.set_defaults(fn=cmd_validate_attestation)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
