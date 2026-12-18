# Privacy in the Workflow preview

The package contains a Codex skill. It has no telemetry, bundled server,
background process or persistent local memory store. A draft stays in the
conversation and is subject to the host's data handling and retention settings.

The skill can ask Codex to inspect Git status and task-relevant files. Use it
only in a workspace approved for your Codex environment. Review summaries
before sharing them. Keep credentials, customer data and private source out
of the summary.

Optional memory calls use your existing MCP connection. The server can receive
project identifiers, queries and, for approved saves, a summary and associated
request metadata. Its operator controls access, logging, retention and deletion.
Ask the operator about those policies before connecting. A personal memory
scope does not guarantee private session metadata. Keep distinct identities
and connections for personal and work projects.

To stop using the skill, disable the plugin in Codex. Disabling it leaves
previously saved data in place. Use your provider's controls to delete it.
