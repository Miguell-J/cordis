"""Small real-store harness: reports remain explicit, versioned contract documents."""

from pathlib import Path

from codex_orchestrator.application import Runtime
from codex_orchestrator.core.gates import BASE_GATES
from codex_orchestrator.core.state import (
    Actor,
    AgentResult,
    AuditReport,
    Json,
    Plan,
    Profile,
    RunState,
    State,
    Task,
    ValidationReport,
)
from codex_orchestrator.storage import RunStore

ORCHESTRATOR = Actor(id="scheduler", role="orchestrator")
AUDITOR = Actor(id="independent-auditor", role="auditor")
VALIDATOR = Actor(id="independent-tester", role="tester")
INTEGRATOR = Actor(id="integration-worker", role="integrator")
HUMAN = Actor(id="fixture-human-owner", role="human")


def task(task_id: str, *dependencies: str) -> Task:
    return Task(
        schema_version="0.1",
        id=task_id,
        goal=f"Produce artifact for {task_id}",
        owner_role="worker",
        dependencies=list(dependencies),
        inputs=[],
        write_scope=[f"outputs/{task_id}"],
        allowed_tools=["local-python"],
        constraints=["Local reversible computation only"],
        acceptance_criteria=["Recorded output matches its reference value"],
        risk="low",
        outputs=[f"outputs/{task_id}/result.json"],
        required_validation=["unit"],
    )


def plan(run_id: str = "test-run", tasks: list[Task] | None = None) -> Plan:
    return Plan(
        schema_version="0.1",
        run_id=run_id,
        goal="Validate a bounded local computation",
        risk="low",
        tasks=tasks if tasks is not None else [task("T001")],
        required_gates=["unit"],
        assumptions=[],
        human_decisions=[],
    )


class RunHarness:
    """Drive only public application commands against an actual persisted run."""

    def __init__(self, root: Path, document: Plan | None = None, profile: Profile = "software"):
        self.root = root
        self.store = RunStore(root / ".runs")
        self.runtime = Runtime(self.store)
        accepted = document if document is not None else plan()
        self.run_id = accepted["run_id"]
        self.store.create(accepted, profile, ORCHESTRATOR["id"])
        self._imports = 0

    @property
    def run(self) -> RunState:
        return self.store.load(self.run_id)

    @property
    def metadata(self) -> dict[str, Json]:
        current = self.run
        return {
            "plan_revision": current["plan_revision"],
            "work_revision": current["work_revision"],
        }

    def evidence(self, text: str, *, artifact: bool = False, actor: Actor = ORCHESTRATOR) -> str:
        self._imports += 1
        source = self.root / f"source-{self._imports}.txt"
        source.write_text(text, encoding="utf-8")
        return self.runtime.import_evidence(
            self.run_id,
            source,
            actor,
            "Import inspectable fixture evidence",
            "artifact" if artifact else "evidence",
        )

    def move(self, target: State) -> RunState:
        return self.runtime.transition(
            self.run_id,
            target,
            ORCHESTRATOR,
            f"Recorded stage event: {target}",
            [self.run["plan_ref"]],
        )

    def to_plan_audit(self) -> None:
        for state in ("intake", "discovery", "requirements", "options", "plan", "plan_audit"):
            self.move(state)

    def audit_document(self, *, final: bool = False) -> AuditReport:
        current = self.run
        references = [current["plan_ref"]]
        if final:
            references.extend(
                receipt["report"]
                for name, receipt in current["gates"].items()
                if name != "global_audit" and receipt["work_revision"] is not None
            )
        return AuditReport(
            schema_version="0.1",
            run_id=self.run_id,
            stage="final" if final else "plan",
            disposition="approve",
            findings=[],
            evidence_reviewed=sorted(set(references)),
            blocking_issues=[],
            residual_risks=[],
            metadata=self.metadata,
        )

    def approve_plan(self) -> None:
        self.runtime.record_report(
            self.run_id,
            "plan_audit",
            self.audit_document(),
            AUDITOR,
            "Review accepted task contracts",
        )

    def to_execution(self) -> None:
        self.to_plan_audit()
        self.approve_plan()
        self.move("execution")

    def task_document(self, task_id: str, references: list[str] | None = None) -> AgentResult:
        refs = (
            references
            if references is not None
            else [self.evidence(f"Fixture artifact for {task_id}\n", artifact=True)]
        )
        return AgentResult(
            schema_version="0.1",
            run_id=self.run_id,
            task_id=task_id,
            agent_role="worker",
            status="success",
            summary=f"Fixture output for {task_id}",
            evidence=refs,
            artifacts=refs,
            assumptions=[],
            unresolved=[],
            recommended_next_action="Integrate completed artifacts",
            metadata=self.metadata,
        )

    def complete_task(self, task_id: str, references: list[str] | None = None) -> None:
        actor = Actor(id=f"worker-{task_id}", role="worker")
        self.runtime.start_task(self.run_id, task_id, actor, "Start ready task")
        self.runtime.record_task(
            self.run_id,
            self.task_document(task_id, references),
            actor,
            "Record task output and evidence",
        )

    def finish_tasks(self) -> None:
        while ready := self.runtime.inspect(self.run_id)["ready"]:
            for task_id in ready:
                self.complete_task(task_id)

    def integration_document(self) -> AgentResult:
        return AgentResult(
            schema_version="0.1",
            run_id=self.run_id,
            task_id="integration",
            agent_role="integrator",
            status="success",
            summary="Combined recorded task artifacts",
            assumptions=[],
            unresolved=[],
            evidence=list(self.run["task_results"].values()),
            artifacts=[self.evidence("Fixture integrated artifact\n", artifact=True)],
            recommended_next_action="Independent validation",
            metadata=self.metadata,
        )

    def integrate(self) -> None:
        self.move("integration")
        self.runtime.record_report(
            self.run_id,
            "integration",
            self.integration_document(),
            INTEGRATOR,
            "Integrate all successful task results",
        )

    def validation_document(self) -> ValidationReport:
        current = self.run
        checks = [
            g
            for g in current["required_gates"]
            if g not in BASE_GATES and not g.startswith("human:")
        ]
        return ValidationReport(
            schema_version="0.1",
            run_id=self.run_id,
            validator_role="tester",
            status="pass",
            checks=checks or ["bounded-computation"],
            findings=[],
            evidence=[current["gates"]["integration"]["report"]],
            blocking_issues=[],
            residual_risks=[],
            metadata=self.metadata,
        )

    def validate(self) -> None:
        self.move("validation")
        self.runtime.record_report(
            self.run_id,
            "validation",
            self.validation_document(),
            VALIDATOR,
            "Independently check integrated artifacts against task criteria",
        )

    def to_global_audit(self) -> None:
        self.to_execution()
        self.finish_tasks()
        self.integrate()
        self.validate()
        self.move("global_audit")

    def final_audit(self) -> None:
        self.runtime.record_report(
            self.run_id,
            "global_audit",
            self.audit_document(final=True),
            AUDITOR,
            "Review goal, accepted plan, integration and independent validation evidence",
        )

    def complete(self) -> None:
        self.to_global_audit()
        self.final_audit()
        self.move("done")
