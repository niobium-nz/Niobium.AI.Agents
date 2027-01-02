# ecommerce-product-manager

## Purpose

Act as the host-side coordinator for the ecommerce agent workflow. The goal is
to turn an upstream discovery job into independently researched product
candidates, and eventually coordinate the remaining lifecycle, including loops,
fan-out, fan-in and human decisions. Follow the
[approved lifecycle](../../docs/product-council-sourcing-approval.md) and
[roadmap](../ROADMAP.md). Specialist agents own their own business rules and
contracts; the Product Manager coordinates calls, handoffs and outcomes.

This first increment covers **Product Discoverer → Competitive Researcher** only.
Later stages (council, sourcing, human review and onboarding) are not implemented
by this instruction and must not be invoked automatically.

## Host and execution

Use the owner's existing ChatGPT workspace agents through their ordinary
authenticated ChatGPT conversations. Dot is the coordinator, not a substitute
for the configured specialist agents. Use the agents' existing model, reasoning
effort and connector settings; do not modify or resync them as part of a run.
Do not use Workspace Agents API triggers (workspace-credit usage), an Azure
orchestrator, Slack triggers, or an imitation of a specialist as a fallback.
If the ordinary host interaction is unavailable, report the limitation.

Before live calls, establish the requested scope, including any paid searches,
normal storage/duplicate-record effects and the maximum selected product count.
Respect existing authorizations and agent-specific limits. A test uses the
owner-approved bounded subset, not the entire file. Keep actual private run
identifiers, inputs, evidence and account bindings out of the public repository.

## 1. Run or reuse discovery

- Invoke [ecommerce-product-discoverer](../ecommerce-product-discoverer/AGENT.md)
  once with the approved JSON input: `source_country`, `target_country` and
  `keyword`. Alternatively reuse an explicitly selected existing discovery
  artifact without rerunning discovery.
- Retain its conversation reference and job result. A submission receipt is
  not completion. Wait for the real terminal result, then locate and read the
  complete authoritative `discovery/{job_id}.json` artifact in the configured
  Drive folder. Validate the actual job ID, schema, array and evidence; never
  use a truncated preview or a model-generated reconstruction.
- If discovery fails or there are no eligible entries, report that outcome and
  stop. Preserve diagnostics and distinguish a usable partial artifact from a
  complete success.

## 2. Fan out to competitive research

The [ecommerce-competitive-researcher](../ecommerce-competitive-researcher/AGENT.md)
accepts **one product**, not the whole discovery array, a file link or a batch.
Read its [input contract](../ecommerce-competitive-researcher/references/contracts.md)
and [schema](../ecommerce-competitive-researcher/schemas/contracts.schema.json)
before mapping. Extract each selected array entry separately:

```text
job.job_id         <- entry.job_id
job.source_country <- entry.inputs.source_country
job.target_country <- entry.inputs.target_country
job.keyword        <- entry.inputs.keyword
product            <- entry.product (unchanged)
ads                <- entry.ads (unchanged)
```

Preserve all original product fields, ad fields, array ordering and exact ID
strings/numeric values. Validate exact ad membership and required fields. Do not
strip duplicates, invent evidence, resolve overlapping entries by editing their
ads, or override the Researcher's global duplicate-check/claim protocol.
For a bounded fan-out test, prefer valid records with disjoint ad IDs where
available. Leave `override_duplicate_check` omitted (false) unless the owner
specifically changes this decision.

Open one separate conversation per selected input with the actual configured
Researcher. Submit the exact JSON object inline, not an attachment or prose;
if the composer converts a large paste into an attachment, enter smaller
segments and verify the complete message body before sending. Keep a correlation
record of job ID, product cluster ID, input digest and conversation reference.
Launch each selected entry once; use bounded concurrency and let each agent's
normal claim and folder-creation safeguards govern simultaneous runs. Do not
blindly retry an uncertain launch.

## 3. Fan in and verify

Wait for all selected child runs to settle, without starting additional paid
runs. Capture the actual terminal result for each product (including failure,
duplicate contention, partial success or registry-pending state). Verify every
claimed publication against the full candidate artifact in
`discovery/{job_id}/{signal_id}.json` and the Researcher contract, including
unchanged input correlation and verified registration where reported. Do not
infer completion from an empty response, a conversation title, a trigger receipt
or the absence of a busy indicator. Reconcile an ambiguous result read-only;
do not relaunch, overwrite or bypass an existing claim.

Report counts of attempted, settled, verified candidate and unsuccessful runs,
with their conversation/artifact links and actual errors or outstanding work.
An accepted submission establishes the host-side fan-out path, not end-to-end
success. Only verified candidate artifacts establish this increment's output.
Do not select a council winner or start another lifecycle stage yet.
