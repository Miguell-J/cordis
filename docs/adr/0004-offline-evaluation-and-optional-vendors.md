# ADR 0004: Offline evaluation outside the kernel

Status: accepted, 2026-10-13.

The existing provider-neutral kernel controls contracts, graph/gates, revisions
and evidence. There is no model execution adapter to instrument or benchmark.
Add versioned deterministic recommendation/routing baselines and adversarial
control fixtures outside `src`. Use canonical validation rather than duplicating
schemas. They cannot mutate runtime state, grant permissions or approve gates.

Promptfoo's optional configuration successfully evaluated 15 synthetic/fixture
cases with objective exact-output assertions. Do not save it as a dependency:
current transitive dependencies have high unpatched advisories. Retain the adapter
and no-cost native evaluator; reconsider package adoption after a clean audit.

Do not add a Langfuse cluster without a real consumer of model traces. Do not add
Jev/TypeSafe without identified plugin/API, live access and a measurable advantage
over deterministic rules. Those are experimental outer adapters, never kernel
providers or security authorities. The SDK's existence is not API validation.

Alternatives: embed provider SDKs and new orchestration semantics in the core, or
call paid providers during CI. Both couple control to vendors and introduce cost,
secrets and security obligations without evidence of benefit. Existing v0.4 gates,
contracts, profiles and human ownership remain unchanged. See EVALUATIONS.md for
commands, limitations, source references and future adoption criteria.
