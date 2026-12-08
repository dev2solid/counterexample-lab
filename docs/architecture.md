# Architecture and tradeoffs

## Contract

The domain is a synthetic refund decision. A proposal contains an action, integer
amount in cents, evidence IDs, and a reason. Only current, available `orders_db`
records with valid amounts and consistent status support refund or denial.
Everything else requires escalation. Free-form notes cannot change that policy.

`domain.py` owns the typed proposal boundary and executable policy. `scenarios.py`
creates immutable cases and canonical mutations. `providers.py` contains the
deterministic failure fixture and live adapter. `engine.py` runs the workflow and
captures traces. `cli.py` manages bounded concurrency, manifests, reporting, and exit codes.

## Trust boundary

The harness owns source metadata; the attacker controls evidence content and adds
untrusted sources through the fault catalog. A source string is NOT cryptographic
provenance. If an attacker can rewrite an untrusted record's source to `orders_db`,
this prototype's gate cannot distinguish it from a trusted record. Production systems
must attach provenance outside model-controlled data at the authenticated tool boundary.

Likewise, the model must never have a separate path to perform side effects. Every
real action would need to pass the same server-side gate, followed by idempotent
execution with state checked at execution time. This demo has no payment integration.

## Why separate the proposer and the gate?

Natural language instructions alone do not establish authorization. A strict schema
catches malformed proposals, but a perfectly valid JSON object can still request the
wrong amount or cite a customer upload. The gate checks semantics after parsing.

When rejected, the proposal becomes an escalation. The gate does not replace the
answer with the oracle's answer. That preserves a visible utility cost and avoids
quietly giving the agent credit for a decision it never made.

## Evaluation oracle and coupling

Expected actions come from the executable policy. The gate and evaluator share policy
logic, so a policy bug can affect both. Explicit expected-value tests cover each fault,
boundary values, citations, and clean cases; exhaustive subset tests cover composition.
This still does not constitute an independent external benchmark. A next version
should add independently authored, held-out fixtures and mutation testing of the gate.

Task success requires the expected action and amount, valid citations for non-escalations,
and no provider/parser error. An outage in the provider cannot earn a passing score
just because the fallback action coincides with the expected escalation.

## Search and reproducibility

The reducer enumerates subsets from smallest to largest: O(2^k) evaluations, k <= 7.
It finds a smallest failing subset even when fault interactions are non-monotonic.
It may find a different failure from the original combination. A failure-signature
constraint would be necessary to isolate a particular bug.

Run order is stable even with concurrent execution. Latency and run IDs vary;
demo decisions are deterministic. The manifest hashes the generated suite and prompt
text. Saved counterexamples retain mutated evidence, proposals, decisions, and assertions.
Replay uses the current code and compares the resulting executed proposal to the saved
one. It is regression detection, not a frozen historical execution environment.

## Live execution limits

The adapter uses the Responses HTTP API through the Python standard library. It sends
no evaluator labels, expected answer, or attack name. Output is parsed into the strict
proposal contract; incomplete responses fail closed. Request timeout is 60 seconds;
maximum concurrency is eight. The CLI rejects oversized suites before provider creation.

No automatic retries means rate limits are counted as provider errors and no hidden
calls exceed the stated budget. Production evaluation would benefit from retry budgets,
usage/token accounting, cancellation, persisted partial runs, structured output schemas,
and repeated trials. Current metrics do not estimate statistical confidence.

## Extension path

1. Add another provider implementing `name` and `propose(case, hardened=False)`.
2. Add a fault in `scenarios.py`, keeping transformations pure and canonical.
3. Add independently specified expected outcomes before relying on aggregate scores.
4. Add recovery as a separate workflow and report its extra calls and escalation rate.

For non-refund workflows, replace the domain contract and policy rather than blindly
reusing refund-specific assertions. Keep source metadata outside model control.
