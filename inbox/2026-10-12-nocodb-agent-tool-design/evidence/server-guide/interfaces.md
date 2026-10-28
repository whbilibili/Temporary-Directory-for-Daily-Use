# NocoDB MCP — interfaces, dashboards and documents

End-user surfaces. Interface page writes land on the draft; `publishInterface` makes every draft page live and cannot be undone here — unpublishing and public sharing are left to a human. Two dialects live here — dashboard widgets speak snake_case (`chart_type`) while interface page configs store the internal camelCase (`chartType`) — and the schema tools (`getInterfacePageConfigSchema`, `getWidgetConfigSchema`) are the authoritative shapes.

<!-- nocodb-guide v2 instance=0107401f91da corpus=e43ad11fdf19 sections=[access:666b44dc7888 account:db0c30c5e142 automation:78f5d304c0f4 interfaces:160a4816288b records:7998b298b32b schema:3e5715c7a63d views:ce176823300f] -->

Regenerate this bundle when the stamp above disagrees with the one in the
server's `initialize` instructions. Never hand-edit it.

## Goal → tool

| you want to | call |
| --- | --- |
| list the interfaces of a base | `listInterfaces` |
| read one interface | `getInterface` |
| snapshot every draft page live for end users — one-way here, so only when the user asked | `publishInterface` |
| learn the draft/publish model and the page layouts before authoring a config | `getInterfaceAuthoringInstructions` |
| get the exact `config` JSON Schema for a page layout | `getInterfacePageConfigSchema` |
| discover the column ids a page config must reference | `getInterfacePageMeta` |
| seed a complete page config from an existing table view | `buildInterfacePageConfigFromView` |
| list the pages of an interface | `listInterfacePages` |
| read one page with its draft `config` — always first before an update | `getInterfacePage` |
| get computed data for one widget of a dashboard page | `getInterfaceWidgetData` |
| create an interface (draft) | `createInterface` |
| change an interface title, description or visibility | `updateInterface` |
| delete an interface | `deleteInterface` |
| copy an interface with all pages (draft) | `duplicateInterface` |
| add a page to an interface | `createInterfacePage` |
| replace a page draft `config` (whole config — getInterfacePage first) | `updateInterfacePage` |
| delete a page (an interface keeps at least one) | `deleteInterfacePage` |
| copy a page within its interface | `duplicateInterfacePage` |
| revert a page draft to its last published state | `clearInterfacePageDraft` |
| list the dashboards of a base | `listDashboards` |
| read one dashboard, optionally with widgets | `getDashboard` |
| get computed data for every widget of a dashboard | `getDashboardData` |
| create a dashboard | `createDashboard` |
| change a dashboard | `updateDashboard` |
| delete a dashboard | `deleteDashboard` |
| list the widgets of a dashboard | `listWidgets` |
| read one widget — trust its live `problems` over the stored `error` flag | `getWidget` |
| get the exact `options` JSON Schema for a widget type (snake_case dialect) | `getWidgetConfigSchema` |
| get computed data for one widget | `getWidgetData` |
| add a widget to a dashboard (refused if it could only render nothing) | `createWidget` |
| replace a widget `options` wholesale (getWidget first) | `updateWidget` |
| delete a widget | `deleteWidget` |
| list document pages (children of `parentId`, or roots) | `listDocuments` |
| read a page as Markdown — its `version` is what updateDocument needs | `getDocument` |
| create a document page from Markdown (no GFM tables, task lists or strikethrough) | `createDocument` |
| replace a page title and/or whole content | `updateDocument` |
| targeted `oldStr` → `newStr` edits without resending the page | `patchDocument` |
| re-parent a page or change its sidebar order | `moveDocument` |
| delete a page and every sub-page under it | `deleteDocument` |
| publish a page as a public read-only link (idempotent) | `shareDocument` |
| revoke a page public link | `unshareDocument` |

## Invariants for this whole section

- **Interface page widget configs are camelCase; dashboard widget options are snake_case.**
  - Otherwise: a page config with `chart_type` is stored verbatim and the widget renders no data. The write is valid and returns a `warnings` entry naming the camelCase key — read the warnings on every page write.

## Error text that misleads

| you see | it means |
| --- | --- |
| `Field '<id>' not found` | under a record_review page this usually means the field is outside `allowed_field_ids`, not that it is missing from the table. Check the boundary before checking the schema. |

## Tools

### `publishInterface`

snapshot every draft page live for end users — one-way here, so only when the user asked

**Prove it landed:** `getInterfacePage` — on each page — `is_published` is true and `published_config` matches `config`. Pages marked keep-as-draft are skipped.

### `createInterface`

create an interface (draft)

**Prove it landed:** `getInterface` — with the returned id.

### `updateInterface`

change an interface title, description or visibility

**Prove it landed:** `getInterface` — and compare.

### `deleteInterface`

delete an interface

**Prove it landed:** `listInterfaces` — should no longer list it.

### `duplicateInterface`

copy an interface with all pages (draft)

**Prove it landed:** `listInterfacePages` — on the new interface.

### `createInterfacePage`

add a page to an interface

- **On a record_review page, `allowed_field_ids` must cover every field the page renders — or omit it.**
  - Otherwise: it is the projection boundary, not a hint: the server serves ONLY those columns. A rendered field outside it comes back empty, and a link field outside it fails to resolve. The write succeeds; the tool result carries a `warnings` entry naming the dropped ids — read it.

**Prove it landed:** `getInterfacePage` — with the returned id and compare `config`; check the create result `warnings` first.

### `updateInterfacePage`

replace a page draft `config` (whole config — getInterfacePage first)

**Prove it landed:** `getInterfacePage` — and compare `config`.

### `deleteInterfacePage`

delete a page (an interface keeps at least one)

**Prove it landed:** `listInterfacePages` — on the interface.

### `duplicateInterfacePage`

copy a page within its interface

**Prove it landed:** `listInterfacePages` — on the interface.

### `clearInterfacePageDraft`

revert a page draft to its last published state

**Prove it landed:** `getInterfacePage` — — `config` matches the published one.

### `createDashboard`

create a dashboard

**Prove it landed:** `getDashboard` — with the returned id.

### `updateDashboard`

change a dashboard

**Prove it landed:** `getDashboard` — and compare.

### `deleteDashboard`

delete a dashboard

**Prove it landed:** `listDashboards` — should no longer list it.

### `createWidget`

add a widget to a dashboard (refused if it could only render nothing)

**Prove it landed:** `getWidget` — with the returned id — `problems` should be empty.

### `updateWidget`

replace a widget `options` wholesale (getWidget first)

**Prove it landed:** `getWidget` — and check `problems`.

### `deleteWidget`

delete a widget

**Prove it landed:** `listWidgets` — on the dashboard.

### `createDocument`

create a document page from Markdown (no GFM tables, task lists or strikethrough)

**Prove it landed:** `getDocument` — with the returned id.

### `updateDocument`

replace a page title and/or whole content

**Prove it landed:** `getDocument` — and read `content_warnings` — anything Markdown cannot carry was dropped by the write.

### `patchDocument`

targeted `oldStr` → `newStr` edits without resending the page

**Prove it landed:** `getDocument` — and check the edited spans.

### `moveDocument`

re-parent a page or change its sidebar order

**Prove it landed:** `listDocuments` — under the new parent.

### `deleteDocument`

delete a page and every sub-page under it

**Prove it landed:** `listDocuments` — under the old parent.

### `shareDocument`

publish a page as a public read-only link (idempotent)

**Prove it landed:** `getDocument` — — the share link is on the page.

### `unshareDocument`

revoke a page public link

**Prove it landed:** `getDocument` — — no share link.

## Argument schemas

Not reproduced here. `listTools` with a category renders them exactly as the server validates them; this file only tells you which tool to ask for.

The deferred tools above live under `dashboards`, `docs`, `interfaces` — pass one of those as `category`.

