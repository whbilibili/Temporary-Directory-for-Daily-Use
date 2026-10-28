# NocoDB MCP — automation: workflows, webhooks, scripts, folders

Things that run. Workflow writes land on the draft; `publishWorkflow` makes a fully tested draft live, and only when the user asked for it. Enabling and run-as are deliberately left to a human in the UI. Read `getWorkflowAuthoringInstructions` / `getScriptAuthoringInstructions` before authoring; they carry the graph and runtime rules this file does not repeat.

<!-- nocodb-guide v2 instance=0107401f91da corpus=e43ad11fdf19 sections=[access:666b44dc7888 account:db0c30c5e142 automation:78f5d304c0f4 interfaces:160a4816288b records:7998b298b32b schema:3e5715c7a63d views:ce176823300f] -->

Regenerate this bundle when the stamp above disagrees with the one in the
server's `initialize` instructions. Never hand-edit it.

## Goal → tool

| you want to | call |
| --- | --- |
| list the automations of a base | `listWorkflows` |
| read one automation — its editable `draft` and the published graph. Always first before a write. | `getWorkflow` |
| learn the draft graph shape, trigger/edge rules and expression syntax | `getWorkflowAuthoringInstructions` |
| see which node types exist here, with their config keys and plan locks | `listWorkflowNodeTypes` |
| create an automation draft | `createWorkflow` |
| replace an automation title, description or whole draft graph | `updateWorkflow` |
| delete an automation | `deleteWorkflow` |
| copy an automation into the same base | `duplicateWorkflow` |
| add one node to the draft without resending the graph | `addWorkflowNode` |
| change one node config in place | `updateWorkflowNode` |
| remove one node from the draft | `deleteWorkflowNode` |
| add one edge between two draft nodes | `connectWorkflowNodes` |
| remove the edge between two draft nodes | `disconnectWorkflowNodes` |
| run Test Node on one node — this EXECUTES it for real and stores the result | `validateWorkflowNode` |
| make the tested draft the live version — only when the user asked; every node must be tested first | `publishWorkflow` |
| list past runs of an automation | `listExecutions` |
| read one run with its node results | `getExecution` |
| list the webhooks of a table | `listHooks` |
| read one webhook in full | `getHook` |
| create a webhook on a table | `createHook` |
| update a webhook — send only the fields to change; a `notification` you send replaces the stored one whole | `updateHook` |
| delete a webhook | `deleteHook` |
| list the scripts of a base | `listScripts` |
| read one script | `getScript` |
| learn the script runtime globals and record API before writing source | `getScriptAuthoringInstructions` |
| create a script | `createScript` |
| change a script (partial — omitting `script` leaves the source alone) | `updateScript` |
| soft-delete a script to the base trash | `deleteScript` |
| bring a script back from the trash | `restoreScript` |
| copy a script (source and meta, but not its saved `config` values or folder) | `duplicateScript` |
| see the automation sidebar folders and their contents | `listAutomationFolders` |
| create an automation folder | `createAutomationFolder` |
| rename or reorder an automation folder | `updateAutomationFolder` |
| delete an automation folder (contents move to the top level) | `deleteAutomationFolder` |
| move a workflow or script into a folder, or out with `folderId: null` | `moveAutomationToFolder` |

## Tools

### `createWorkflow`

create an automation draft

**Prove it landed:** `getWorkflow` — with the returned id — check `draft`.

### `updateWorkflow`

replace an automation title, description or whole draft graph

**Prove it landed:** `getWorkflow` — and compare `draft` — the write is last-write-wins.

### `deleteWorkflow`

delete an automation

**Prove it landed:** `listWorkflows` — should no longer list it.

### `duplicateWorkflow`

copy an automation into the same base

**Prove it landed:** `getWorkflow` — with the returned id.

### `addWorkflowNode`

add one node to the draft without resending the graph

**Prove it landed:** `getWorkflow` — — the node appears in `draft.nodes`.

### `updateWorkflowNode`

change one node config in place

**Prove it landed:** `getWorkflow` — and compare the node.

### `deleteWorkflowNode`

remove one node from the draft

**Prove it landed:** `getWorkflow` — — gone from `draft.nodes`.

### `connectWorkflowNodes`

add one edge between two draft nodes

**Prove it landed:** `getWorkflow` — — present in `draft.edges`.

### `disconnectWorkflowNodes`

remove the edge between two draft nodes

**Prove it landed:** `getWorkflow` — — gone from `draft.edges`.

### `validateWorkflowNode`

run Test Node on one node — this EXECUTES it for real and stores the result

**Prove it landed:** `getWorkflow` — — the node carries its test result.

### `publishWorkflow`

make the tested draft the live version — only when the user asked; every node must be tested first

**Prove it landed:** `getWorkflow` — — `draft` is now null and the published `nodes`/`edges` carry the graph. A refusal names the untested nodes; a `needsRun: true` node needs a human to run it in the editor, and pending runs need `cancelPendingExecutions` set either way.

### `createHook`

create a webhook on a table

**Prove it landed:** `getHook` — with the returned id.

### `updateHook`

update a webhook — send only the fields to change; a `notification` you send replaces the stored one whole

**Prove it landed:** `getHook` — and compare.

### `deleteHook`

delete a webhook

**Prove it landed:** `listHooks` — on the table.

### `createScript`

create a script

**Prove it landed:** `getScript` — with the returned id.

### `updateScript`

change a script (partial — omitting `script` leaves the source alone)

**Prove it landed:** `getScript` — and compare.

### `deleteScript`

soft-delete a script to the base trash

**Prove it landed:** `listScripts` — should no longer list it.

### `restoreScript`

bring a script back from the trash

**Prove it landed:** `getScript` — with the id the response returns — it may have been renamed "Restored <title>".

### `duplicateScript`

copy a script (source and meta, but not its saved `config` values or folder)

**Prove it landed:** `getScript` — with the returned id.

### `createAutomationFolder`

create an automation folder

**Prove it landed:** `listAutomationFolders` — .

### `updateAutomationFolder`

rename or reorder an automation folder

**Prove it landed:** `listAutomationFolders` — .

### `deleteAutomationFolder`

delete an automation folder (contents move to the top level)

**Prove it landed:** `listAutomationFolders` — .

### `moveAutomationToFolder`

move a workflow or script into a folder, or out with `folderId: null`

**Prove it landed:** `listAutomationFolders` — .

## Not built on this server

These never register, on any credential. Widening the connection changes nothing — do not go looking for them.

- **agents** — AI agents register only through `registerProvisioningTools`, which is parked. No credential can reach them over MCP today.

## Argument schemas

Not reproduced here. `listTools` with a category renders them exactly as the server validates them; this file only tells you which tool to ask for.

The deferred tools above live under `automation-sections`, `hooks`, `scripts`, `workflow-nodes`, `workflows` — pass one of those as `category`.

