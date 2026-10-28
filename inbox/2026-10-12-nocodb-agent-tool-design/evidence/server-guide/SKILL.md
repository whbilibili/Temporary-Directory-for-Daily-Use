---
name: nocodb-mcp
description: "How to use the NocoDB MCP server correctly with this credential: which tool answers which goal, the read-back that proves a write landed, the calls that succeed without doing anything, and what each error really means. Use before calling NocoDB MCP tools for records, tables, fields, views, workflows, interfaces, dashboards, members, permissions or row-level security."
---

# NocoDB MCP

A guide to this MCP server as one credential sees it. Each file below covers one area: goal → tool, the traps, and the read-back for every write.

<!-- nocodb-guide v2 instance=0107401f91da corpus=e43ad11fdf19 sections=[access:666b44dc7888 account:db0c30c5e142 automation:78f5d304c0f4 interfaces:160a4816288b records:7998b298b32b schema:3e5715c7a63d views:ce176823300f] -->

Regenerate this bundle when the stamp above disagrees with the one in the
server's `initialize` instructions. Never hand-edit it.

## Start here

1. Read `scope.md` for the workspaces and bases this credential can reach. It changes without the credential changing, so refresh it each session with `generateSkillGuide` and `sections: ["scope"]`.
2. Open only the file that matches the task.
3. Argument schemas are not in these files: `listTools` with a category returns them exactly as the server validates them.

## Files

| file | covers | reachable by this credential |
| --- | --- | --- |
| [account.md](account.md) | account: workspaces, bases and links | yes |
| [records.md](records.md) | records: read, write, link, comment, attach, import/export, templates, trash | yes |
| [schema.md](schema.md) | schema: tables, fields, folders, duplicates | yes |
| [views.md](views.md) | views: filters, sorts, sharing, folders, colouring | yes |
| [automation.md](automation.md) | automation: workflows, webhooks, scripts, folders | yes |
| [interfaces.md](interfaces.md) | interfaces, dashboards and documents | yes |
| [access.md](access.md) | access: members, permissions and row-level security | yes |

