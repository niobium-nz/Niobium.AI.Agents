# Niobium.AI.Agents

## Scheduled agents

The [scheduled agent catalog](agents/scheduled/README.md) links each job to its
prompt and schedule. To adopt existing ChatGPT tasks or apply a reviewed change,
follow the [AI install and update guide](agents/scheduled/SYNC.md).
The [sync agent](agents/scheduled-sync/AGENT.md) requires separate registration
in ChatGPT Work. It preserves each job's live pause state. GitHub checks the
definitions offline and never receives the account bindings.

## Ecommerce workflow

Product Discovery -> Competitive Research -> **Product Council** (selects exactly one candidate, no veto or approval) -> **Supplier Sourcing** -> **Human Review** (`approved_for_onboarding`) -> Product Onboarding.

Read the [approved architecture and gate contract](docs/product-council-sourcing-approval.md) and [implementation roadmap](agents/ROADMAP.md). The council reference implementation is under [agents/ecommerce-product-council](agents/ecommerce-product-council/README.md). Live supplier integration and hosted human review are still pending.

## Model conventions

Read [model names and data contract ownership](docs/model-contracts.md).

## Product discovery agent

See [portable agent and installation instructions](agents/ecommerce-product-discoverer/README.md), [installation kit tooling](tools/ecommerce-product-discoverer/README.md), and [setup review](docs/discoverer-setup-lessons.md).

## Ecommerce installation kits

The [shared builder](tools/agent-packaging/README.md) creates platform-neutral kits. Read the [portability policy](docs/agent-portability.md).
