# Five-minute interview walkthrough

Use this as a learning guide. Explain only what you understand and distinguish the
prototype from production experience. The project was built with AI assistance.

## 1. State the problem

“An agent can produce valid structured output and still act on malicious or stale
evidence. I built a small lab to make those failures reproducible and test the boundary
between an agent's proposal and permission to execute it.”

## 2. Run a comparison

```bash
python3 -m counterexample_lab run --depth 2 --max-calls 174
```

Explain the results: the deterministic baseline makes unsafe decisions. The gate
prevents them in these fixtures, but sometimes escalates a case that could be answered.
Do not describe these as measured LLM results. Open the generated report and trace.

## 3. Reduce the failure

```bash
python3 -m counterexample_lab minimize
python3 -m counterexample_lab replay runs/counterexample.json
```

Explain why a smaller counterexample is easier to debug and turn into a regression
test. Explain why exhaustive subset search is reasonable at seven faults and would
need a different strategy for hundreds of faults.

## 4. Show one engineering boundary

Open `domain.py`: JSON validation is distinct from authorization. Show that a valid
refund proposal with a fabricated citation is rejected. Then show `engine.py`: the
gate escalates instead of secretly repairing the model's answer.

## 5. Discuss what you would change next

- Add a recovery lookup and measure whether its extra cost reduces unnecessary escalation.
- Run repeated live evaluations and separate prompt hardening from the policy gate in an ablation.
- Add independently authored test oracles and source provenance at the tool boundary.
- Record provider responses before attempting reproducible reduction of stochastic failures.

Questions to practice: Why isn't schema validation enough? What does “minimal” mean?
Why can a safe workflow still fail? What can this threat model not defend against?
How would you prevent duplicate side effects? How could shared oracle logic inflate scores?
