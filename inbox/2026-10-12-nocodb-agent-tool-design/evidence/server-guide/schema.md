# NocoDB MCP — schema: tables, fields, folders, duplicates

Structure. Writes here are deferred: call `listTools` with the category for the schema, then invoke through `callTool`. Field `options` are not modelled in the create/update tools — `getFieldOptionsSchema` gives the exact shape for a type before you author one by hand.

<!-- nocodb-guide v2 instance=0107401f91da corpus=e43ad11fdf19 sections=[access:666b44dc7888 account:db0c30c5e142 automation:78f5d304c0f4 interfaces:160a4816288b records:7998b298b32b schema:3e5715c7a63d views:ce176823300f] -->

Regenerate this bundle when the stamp above disagrees with the one in the
server's `initialize` instructions. Never hand-edit it.

## Goal → tool

| you want to | call |
| --- | --- |
| read every table in the base with its fields and views in one call — the orientation read, in place of one getTableSchema per table | `getBaseSchema` |
| create a table, optionally with its fields in one call | `createTable` |
| rename a table, change its description, display field or meta | `updateTable` |
| delete a table | `deleteTable` |
| list the fields of a table | `listFields` |
| read one field with its options | `getField` |
| get the exact `options` JSON Schema for a field type before authoring one | `getFieldOptionsSchema` |
| add a field to a table | `createField` |
| change a field title, type or options | `updateField` |
| delete a field | `deleteField` |
| add choices to a single/multi select field | `addFieldOptions` |
| remove choices from a single/multi select field | `removeFieldOptions` |
| move the table's display value onto a field — the value shown wherever the row is referenced from a link, a picker or an expanded record | `setDisplayField` |
| see the base sidebar folders and what each contains | `listFolders` |
| create a sidebar folder to group tables, documents and dashboards | `createFolder` |
| rename or reorder a sidebar folder | `updateFolder` |
| delete a sidebar folder (its contents move back to the top level) | `deleteFolder` |
| move a table into a folder, or back to the top level with `folderId: null` | `moveTableToFolder` |
| copy a table with fields, views, data and webhooks (background job) | `duplicateTable` |
| copy a field within its table, cell values included | `duplicateField` |
| copy a view on the same table (immediate, no job) | `duplicateView` |
| copy the whole base into the same workspace (background job) | `duplicateBase` |
| poll a background job started by a duplicate tool | `getJobStatus` |

## Tools

### `createTable`

create a table, optionally with its fields in one call

**Prove it landed:** `getTableSchema` — with the returned id — confirms every field landed with the type you meant.

### `updateTable`

rename a table, change its description, display field or meta

- **To put a table in a folder, call moveTableToFolder — updateTable has no folder parameter.**
  - Otherwise: updateTable accepts `tableId`, `title`, `description`, `display_field_id` and `meta` only. There is nothing to pass for a folder, so an agent that only looks here concludes folders cannot be set over MCP.

**Prove it landed:** `getTableSchema` — and compare the changed fields.

### `deleteTable`

delete a table

**Prove it landed:** `getTablesList` — should no longer list it.

### `createField`

add a field to a table

**Prove it landed:** `getField` — with the returned id.

### `updateField`

change a field title, type or options

**Prove it landed:** `getField` — and compare.

### `deleteField`

delete a field

**Prove it landed:** `listFields` — should no longer list it.

### `addFieldOptions`

add choices to a single/multi select field

**Prove it landed:** `getField` — and check `options.choices`.

### `removeFieldOptions`

remove choices from a single/multi select field

**Prove it landed:** `getField` — and check `options.choices`.

### `setDisplayField`

move the table's display value onto a field — the value shown wherever the row is referenced from a link, a picker or an expanded record

**Prove it landed:** `getTableSchema` — on the returned `table_id` — `display_field_id` is the field you named.

### `createFolder`

create a sidebar folder to group tables, documents and dashboards

**Prove it landed:** `listFolders` — — the new folder appears with empty `children`.

### `updateFolder`

rename or reorder a sidebar folder

**Prove it landed:** `listFolders` — .

### `deleteFolder`

delete a sidebar folder (its contents move back to the top level)

**Prove it landed:** `listFolders` — .

### `moveTableToFolder`

move a table into a folder, or back to the top level with `folderId: null`

**Prove it landed:** `listFolders` — — the table should appear under the target folder `children`.

### `duplicateTable`

copy a table with fields, views, data and webhooks (background job)

**Prove it landed:** `getJobStatus` — with the returned `job_id` until `completed`; then `getTableSchema` on `result.id`.

### `duplicateField`

copy a field within its table, cell values included

**Prove it landed:** `getField` — with the returned id.

### `duplicateView`

copy a view on the same table (immediate, no job)

**Prove it landed:** `getView` — with the returned id.

### `duplicateBase`

copy the whole base into the same workspace (background job)

**Prove it landed:** `getJobStatus` — until `completed`; the new base id is reported as `id` straight away, so a timeout still leaves you something to poll.

## Argument schemas

Not reproduced here. `listTools` with a category renders them exactly as the server validates them; this file only tells you which tool to ask for.

The deferred tools above live under `base-sections`, `duplicates`, `fields`, `tables` — pass one of those as `category`.

