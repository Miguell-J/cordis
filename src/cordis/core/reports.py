"""Contract-aware report decisions; filesystem ingestion belongs to the application."""

from typing import Literal, cast

from .contracts import Contracts
from .dag import TaskDAG
from .errors import CoreError
from .evidence import add_contributor, require_evidence, require_independent
from .gates import BASE_GATES, require_passed
from .packages import validation_roles
from .state import (
    Actor,
    AgentResult,
    AuditReport,
    Json,
    Receipt,
    RunState,
    ValidationReport,
    timestamp,
)

type Verdict = Literal["pass", "fail", "needs-human"]


def blocking_findings(findings: list[dict[str, Json]]) -> bool:
    return any(
        str(f.get("severity", "")).lower() in {"high", "critical"} or f.get("blocking") is True
        for f in findings
    )


def same_run(run: RunState, run_id: str) -> None:
    if run_id != run["run_id"]:
        raise CoreError("RUN_MISMATCH", "Report belongs to a different run")


def require_revision(run: RunState, metadata: dict[str, Json]) -> None:
    for key in ("plan_revision", "work_revision"):
        value = metadata.get(key)
        if type(value) is not int or value != run[key]:
            raise CoreError(
                "REPORT_STALE", f"Report metadata.{key} must match current revision {run[key]}"
            )


def require_coverage(references: list[str], expected: list[str]) -> None:
    missing = sorted(set(expected) - set(references))
    if missing:
        raise CoreError(
            "EVIDENCE_SCOPE", f"Report must reference current artifacts: {', '.join(missing)}"
        )


def receipt(
    run: RunState,
    gate: str,
    actor: Actor,
    verdict: Verdict,
    references: list[str],
    report: str,
) -> None:
    run["gates"][gate] = Receipt(
        gate=gate,
        status=verdict,
        actor=actor.copy(),
        timestamp=timestamp(),
        plan_revision=run["plan_revision"],
        work_revision=None
        if gate == "plan_audit" or gate.startswith("human:")
        else run["work_revision"],
        evidence=sorted(set(references)),
        report=report,
    )


def inspect_report(
    contracts: Contracts,
    run: RunState,
    kind: str,
    document: object,
    actor: Actor,
) -> tuple[list[str], Verdict, list[str]]:
    """Return gates, verdict, references. Never accepts an arbitrary gate boolean."""
    if kind == "integration":
        contracts.validate("agent-result", document)
        result = cast(AgentResult, document)
        same_run(run, result["run_id"])
        require_revision(run, result.get("metadata", {}))
        if (
            run["state"] != "integration"
            or actor["role"] != "integrator"
            or result["agent_role"] != "integrator"
        ):
            raise CoreError(
                "REPORT_STAGE", "Integration requires the integration stage and integrator role"
            )
        if result["task_id"] != "integration":
            raise CoreError("REPORT_SCOPE", "Integration AgentResult uses task_id='integration'")
        if not TaskDAG(run["plan"]["tasks"]).complete(run["task_status"]):
            raise CoreError("TASKS_INCOMPLETE", "Integration requires successful tasks")
        references = sorted(set(result["evidence"] + result["artifacts"]))
        require_evidence(run, result["evidence"])
        require_evidence(run, result["artifacts"])
        require_coverage(result["evidence"], list(run["task_results"].values()))
        managed = run.get("execution")
        if managed is not None and result["status"] == "success":
            integration_id = result.get("metadata", {}).get("integration_id")
            operation = (
                managed["integrations"].get(integration_id)
                if isinstance(integration_id, str)
                else None
            )
            if (
                not operation
                or operation["phase"] != "success"
                or operation["plan_revision"] != run["plan_revision"]
                or operation["work_revision"] != run["work_revision"]
                or operation["evidence"] not in result["artifacts"]
            ):
                raise CoreError(
                    "INTEGRATION_EVIDENCE_REQUIRED",
                    "Managed integration requires its successful Git operation",
                )
        add_contributor(run, actor)
        verdict: Verdict = (
            "pass" if result["status"] == "success" and not result["unresolved"] else "fail"
        )
        if result["status"] == "needs-human":
            verdict = "needs-human"
        return ["integration"], verdict, references
    if kind == "validation":
        contracts.validate("validation-report", document)
        validation = cast(ValidationReport, document)
        validation_roles(run, validation, actor)
        same_run(run, validation["run_id"])
        require_revision(run, validation.get("metadata", {}))
        if run["state"] != "validation" or actor["role"] != validation["validator_role"]:
            raise CoreError(
                "REPORT_STAGE", "Validation requires matching validator role in validation stage"
            )
        if actor["role"] in {"worker", "integrator", "orchestrator", "human"}:
            raise CoreError(
                "AUTHORITY_DENIED", "Execution/orchestration roles cannot validate their work"
            )
        require_independent(run, actor)
        require_passed(run, ["integration"])
        require_evidence(run, validation["evidence"])
        require_coverage(validation["evidence"], [run["gates"]["integration"]["report"]])
        checks = validation["checks"]
        if not checks or any(not check.strip() for check in checks):
            raise CoreError("REPORT_SCOPE", "Validation must name the checks actually performed")
        verdict = validation["status"]
        if verdict == "pass" and (
            validation["blocking_issues"] or blocking_findings(validation["findings"])
        ):
            verdict = "fail"
        gates = [
            "validation",
            *(
                g
                for g in run["required_gates"]
                if g not in BASE_GATES and not g.startswith("human:") and g in checks
            ),
        ]
        return gates, verdict, validation["evidence"]
    if kind not in {"plan_audit", "global_audit"}:
        raise CoreError("REPORT_KIND", f"Unsupported report kind: {kind}")
    contracts.validate("audit-report", document)
    audit = cast(AuditReport, document)
    same_run(run, audit["run_id"])
    require_revision(run, audit.get("metadata", {}))
    if run["state"] != kind or actor["role"] != "auditor":
        raise CoreError("REPORT_STAGE", f"{kind} requires its stage and auditor role")
    require_independent(run, actor)
    if audit["stage"] != ("plan" if kind == "plan_audit" else "final"):
        raise CoreError("REPORT_STAGE", "Audit report stage does not match the requested gate")
    require_evidence(run, audit["evidence_reviewed"])
    required = [run["plan_ref"]]
    if kind == "global_audit":
        require_passed(run, [g for g in run["required_gates"] if g != "global_audit"])
        required.extend(
            r["report"]
            for g, r in run["gates"].items()
            if g != "global_audit" and r["work_revision"] is not None
        )
    require_coverage(audit["evidence_reviewed"], required)
    verdict = "pass" if audit["disposition"] == "approve" else "fail"
    if audit["disposition"] == "needs-human":
        verdict = "needs-human"
    if verdict == "pass" and (audit["blocking_issues"] or blocking_findings(audit["findings"])):
        verdict = "fail"
    return [kind], verdict, audit["evidence_reviewed"]
