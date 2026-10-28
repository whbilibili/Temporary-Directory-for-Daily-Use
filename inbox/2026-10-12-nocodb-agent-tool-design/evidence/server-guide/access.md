# NocoDB MCP — access: members, permissions and row-level security

Who may see and do what, and who already did it. Member tools hand out base and workspace roles; permission grants sit on tables and fields; RLS policies filter rows; the audit tools read the change log. An explicit base role beats every inherited one outright — it is read first, not compared by rank. Grants and policies take subjects from `listBaseMembers`, whose `roles` is split by consumer because a grant accepts fewer roles than a policy does.

<!-- nocodb-guide v2 instance=0107401f91da corpus=e43ad11fdf19 sections=[access:666b44dc7888 account:db0c30c5e142 automation:78f5d304c0f4 interfaces:160a4816288b records:7998b298b32b schema:3e5715c7a63d views:ce176823300f] -->

Regenerate this bundle when the stamp above disagrees with the one in the
server's `initialize` instructions. Never hand-edit it.

## Goal → tool

| you want to | call |
| --- | --- |
| find the users, teams, agents and roles a grant or policy can name — and who holds which base role, explicit or inherited | `listBaseMembers` |
| give people a base role by email — unknown emails are invited and an email is sent | `addBaseMembers` |
| change one member's base role, or `inherit` to drop the explicit one | `updateBaseMember` |
| remove one member's explicit base role — team or workspace access still reaches them | `removeBaseMember` |
| give a team a role on a base — team ids come from the workspace team list | `addBaseTeam` |
| change a team's role on a base | `updateBaseTeam` |
| remove a team's base role — its members keep their own explicit or workspace access | `removeBaseTeam` |
| list the teams of a workspace — the ids `addBaseTeam` takes | `listWorkspaceTeams` |
| list the members of a workspace and their workspace role | `listWorkspaceMembers` |
| invite people to a workspace by email at one role — existing members are refused | `inviteWorkspaceMembers` |
| change one member's workspace role — it does not reach bases where they hold an explicit or team role, or private bases | `updateWorkspaceMember` |
| remove someone from a workspace along with their roles on every base in it | `removeWorkspaceMember` |
| see the explicit grants in a base — anything absent follows base roles | `listPermissions` |
| create or replace a grant on a table or field (role-based OR subject-based, never both) | `setPermission` |
| remove a grant so the entity falls back to base roles | `dropPermission` |
| list the RLS policies of a table | `listRlsPolicies` |
| read one policy with its subjects and conditions | `getRlsPolicy` |
| create a policy — scoped (subjects + conditions) or the table one default policy | `createRlsPolicy` |
| change a policy title, enabled state, order or default flag | `updateRlsPolicy` |
| replace all conditions of a policy (`[]` clears them) | `setRlsPolicyConditions` |
| replace who a scoped policy applies to (not valid on the default policy) | `setRlsPolicySubjects` |
| delete a policy — removing the last one restores unrestricted access | `deleteRlsPolicy` |
| read one record's change history — who changed which field, from what to what, and when | `listRecordAudits` |
| read the base-wide change log, narrowed by actor, event type or date range | `listBaseAudits` |

## Tools

### `addBaseMembers`

give people a base role by email — unknown emails are invited and an email is sent

**Prove it landed:** `listBaseMembers` — — each member shows `base_role` with `base_role_source: explicit`. Pass `idempotency_key` so a retry does not invite twice; invites count against a daily budget.

### `updateBaseMember`

change one member's base role, or `inherit` to drop the explicit one

**Prove it landed:** `listBaseMembers` — — check `base_role` and `base_role_source`. A reply with `changed: false` wrote nothing; read its `note`. To give an inherited-only member an explicit role that persists, prefer `addBaseMembers`, which creates the membership row.

### `removeBaseMember`

remove one member's explicit base role — team or workspace access still reaches them

**Prove it landed:** `listBaseMembers` — — the receipt's `still_has_access` / `base_role` say what they keep through a team or the workspace role.

### `addBaseTeam`

give a team a role on a base — team ids come from the workspace team list

**Prove it landed:** `listBaseMembers` — — the team appears under `teams` with its `base_role`.

### `updateBaseTeam`

change a team's role on a base

**Prove it landed:** `listBaseMembers` — and check `teams`.

### `removeBaseTeam`

remove a team's base role — its members keep their own explicit or workspace access

**Prove it landed:** `listBaseMembers` — — the team is gone from `teams`.

### `inviteWorkspaceMembers`

invite people to a workspace by email at one role — existing members are refused

**Prove it landed:** `listWorkspaceMembers` — — each invitee shows the `workspace_role` you sent. Pass `idempotency_key` so a retry does not invite twice.

### `updateWorkspaceMember`

change one member's workspace role — it does not reach bases where they hold an explicit or team role, or private bases

**Prove it landed:** `listWorkspaceMembers` — — check `workspace_role`; `changed: false` wrote nothing, read its `note`.

### `removeWorkspaceMember`

remove someone from a workspace along with their roles on every base in it

**Prove it landed:** `listWorkspaceMembers` — should no longer list them.

### `setPermission`

create or replace a grant on a table or field (role-based OR subject-based, never both)

**Prove it landed:** `listPermissions` — and find the entity — an absent row means no grant exists and the base roles apply.

### `dropPermission`

remove a grant so the entity falls back to base roles

**Prove it landed:** `listPermissions` — — the entity row is gone.

### `createRlsPolicy`

create a policy — scoped (subjects + conditions) or the table one default policy

- **A policy filters its own table only; protect a child table with its own policy.**
  - Otherwise: conditions cannot traverse a link field, so rows in a linked child table stay fully visible however tight the parent policy is — unless the value to filter on is denormalised onto the child.

**Prove it landed:** `getRlsPolicy` — with the returned id.

### `updateRlsPolicy`

change a policy title, enabled state, order or default flag

**Prove it landed:** `getRlsPolicy` — and compare.

### `setRlsPolicyConditions`

replace all conditions of a policy (`[]` clears them)

**Prove it landed:** `getRlsPolicy` — — `conditions` is the flattened root list; a policy with none grants every row only if it is the default.

### `setRlsPolicySubjects`

replace who a scoped policy applies to (not valid on the default policy)

**Prove it landed:** `getRlsPolicy` — and check `subjects`.

### `deleteRlsPolicy`

delete a policy — removing the last one restores unrestricted access

**Prove it landed:** `listRlsPolicies` — on the table.

## Argument schemas

Not reproduced here. `listTools` with a category renders them exactly as the server validates them; this file only tells you which tool to ask for.

The deferred tools above live under `audits`, `members`, `permissions`, `rls` — pass one of those as `category`.

