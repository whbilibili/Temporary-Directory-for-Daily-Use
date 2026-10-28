# NocoDB MCP — account: workspaces, bases and links

Orientation before any base is known: who this credential is, which bases it can open, and the web URL to hand a person once something is built. The scope file already lists the reachable workspaces and bases, so the list tools below are only needed to refresh that picture mid-session — and a credential pinned to one base cannot call them at all, which the table marks.

<!-- nocodb-guide v2 instance=0107401f91da corpus=e43ad11fdf19 sections=[access:666b44dc7888 account:db0c30c5e142 automation:78f5d304c0f4 interfaces:160a4816288b records:7998b298b32b schema:3e5715c7a63d views:ce176823300f] -->

Regenerate this bundle when the stamp above disagrees with the one in the
server's `initialize` instructions. Never hand-edit it.

## Goal → tool

| you want to | call |
| --- | --- |
| know what user this credential acts as and what it is scoped to | `whoami` |
| refresh the list of workspaces this credential can reach | `listWorkspaces` |
| refresh the list of bases in one workspace | `listBases` |
| confirm a base id exists and is reachable before building in it | `getBase` |
| create a new base in a workspace | `createBase` |
| rename a base or change its icon colour — send back `getBase` output with only `title` / `meta.icon_color` changed | `updateBase` |
| get the web-app link for a table, view, interface, dashboard or record | `getAppUrl` |
| report a NocoDB bug or missing capability after a tool failed, or when the user asks to send feedback | `submitFeedback` |

## Invariants for this whole section

- **Unpinned: pass `baseId` to every base tool. Pinned: the argument does not exist.**
  - Otherwise: the two shapes are exclusive. On an unpinned credential `baseId` is a required argument and a call without it is rejected by the schema. On a pinned credential the argument is absent from the schema — the pin is the target — and passing one is rejected as an unknown key.

## Tools

### `createBase`

create a new base in a workspace

**Prove it landed:** `getBase` — with the returned id. A base this connection created is always reachable, whatever the scopes say.

### `updateBase`

rename a base or change its icon colour — send back `getBase` output with only `title` / `meta.icon_color` changed

**Prove it landed:** `getBase` — and compare `title` and `meta.icon_color`. Any other changed key is refused, not ignored.

### `submitFeedback`

report a NocoDB bug or missing capability after a tool failed, or when the user asks to send feedback

**Nothing to read back:** reports are not readable back: the returned feedbackId is the receipt

## Argument schemas

Not reproduced here. `listTools` with a category renders them exactly as the server validates them; this file only tells you which tool to ask for.

The deferred tools above live under `links`, `workspaces` — pass one of those as `category`.

