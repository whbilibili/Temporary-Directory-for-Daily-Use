# NocoDB MCP — records: read, write, link, comment, attach, import/export, templates, trash

The day-to-day surface. The reads and the five core writes (create/update/delete/link/unlink) are listed directly in `tools/list` when granted to this credential; the bulk writes, uploads, templates, Excel export and trash are deferred — fetch them through `listTools`. Start with `getTablesList` → `getTableSchema` to learn field ids; records are addressed as `{ id, fields }` and `getRecord` returns exactly the shape `updateRecords` accepts back. Results that fail silently have no error to flag them: check an `aggregate` or `groupByRecords` total against `countRecords` with the same filter, and treat a mismatch as a bug to report.

<!-- nocodb-guide v2 instance=0107401f91da corpus=c01f5a1d8576 sections=[access:666b44dc7888 account:db0c30c5e142 automation:78f5d304c0f4 interfaces:160a4816288b records:7998b298b32b schema:3e5715c7a63d views:ce176823300f] -->

Regenerate this bundle when the stamp above disagrees with the one in the
server's `initialize` instructions. Never hand-edit it.

## Goal → tool

| you want to | call |
| --- | --- |
| describe the base itself (title, sources, meta) | `getBaseInfo` |
| list the tables in a base | `getTablesList` |
| learn the fields and views of one table — field ids come from here | `getTableSchema` |
| read records with filters, sorts and a field projection | `queryRecords` |
| read one record by id | `getRecord` |
| count records matching a filter | `countRecords` |
| count records per distinct value of one field ("per status") | `groupByRecords` |
| sum / avg / min / max over a field, optionally per filter group | `aggregate` |
| page through the records behind one link field when there are more than a page | `listLinkedRecords` |
| read the bytes behind an Attachment cell | `readAttachment` |
| insert records (up to 100 per call) | `createRecords` |
| change field values on existing records (up to 100 per call) | `updateRecords` |
| delete records by id (up to 100 per call) | `deleteRecords` |
| add links from records to records in the linked table — existing links are kept | `linkRecords` |
| remove specific links — links not named are kept | `unlinkRecords` |
| insert-or-update by a business key (`fieldsToMergeOn`) instead of by record id — no query first | `upsertRecords` |
| set the same values on every record matching a filter — not capped at 100, and the filter is required | `updateRecordsByCondition` |
| add links by the linked records' titles instead of their ids — existing links are kept | `linkRecordsByDisplayValue` |
| put files (http(s) or `data:` URLs) into an Attachment cell, or upload them to pass into createRecords / updateRecords | `uploadAttachment` |
| read the comment thread on a record | `listComments` |
| comment on a record | `createComment` |
| edit a comment | `updateComment` |
| toggle a comment resolved / unresolved | `resolveComment` |
| delete a comment | `deleteComment` |
| get a table or view as CSV text, honouring the view filters/sorts/field order | `exportCsv` |
| load CSV text as a new table or as rows appended to an existing one | `importCsv` |
| hand a person an .xlsx of a table or view — returns a 3-hour download link, not the rows | `exportExcel` |
| list the saved starter-record templates of a base or table | `listRecordTemplates` |
| read one template with the `template_data` it writes | `getRecordTemplate` |
| save a starter record (fields + linked records) for a table — writes no records | `createRecordTemplate` |
| change a template — `template_data` is replaced whole, so send the full payload | `updateRecordTemplate` |
| create a record from a template — 'create_new' links also create records in linked tables | `createRecordFromTemplate` |
| delete a template — records already created from it are untouched | `deleteRecordTemplate` |
| see what was deleted in a base (records, tables, views, fields…) and until when it can be restored | `listTrash` |
| put one trashed item back by its trash entry id (not the resource id) | `restoreFromTrash` |
| undo deleteRecords by row id — NocoDB-managed sources only; external sources delete for good | `restoreRecords` |

## Invariants for this whole section

- **Every link object is `{ id }`, lowercase, for every relation type.**
  - Otherwise: there is no `Id` spelling and no per-relation shape; a wrong key is rejected by the strict schema, not silently dropped. The cap is 100 links per record per call. In createRecords / updateRecords a bare link value is a primary key too, never a title; upsertRecords matches bare link values as titles, so pass `{ id }` there to link by primary key. To link by title use `linkRecordsByDisplayValue`.

## Tools

### `createRecords`

insert records (up to 100 per call)

**Prove it landed:** `getRecord` — with each returned id, or `queryRecords` filtered on a value you just wrote.

### `updateRecords`

change field values on existing records (up to 100 per call)

- **To change a link field through updateRecords, send the complete list you want.**
  - Otherwise: a link field is replaced, not appended to — `[]` clears it, and `null` is ignored, so "set to null" leaves the links exactly as they were. To add or remove one link use `linkRecords` / `unlinkRecords`.

**Prove it landed:** `getRecord` — and compare the fields you changed; for a link field, `listLinkedRecords`.

### `deleteRecords`

delete records by id (up to 100 per call)

**Prove it landed:** `getRecord` — should now report the record as not found.

### `linkRecords`

add links from records to records in the linked table — existing links are kept

**Prove it landed:** `listLinkedRecords` — on the same record and link field. The tool answers per record; an `error` on one entry does not fail the others, so read the summary.

### `unlinkRecords`

remove specific links — links not named are kept

**Prove it landed:** `listLinkedRecords` — on the same record and link field.

### `upsertRecords`

insert-or-update by a business key (`fieldsToMergeOn`) instead of by record id — no query first

**Prove it landed:** `queryRecords` — filtered on the merge-field values — each returned record carries `status: inserted | updated`, and a matched record had those fields overwritten.

### `updateRecordsByCondition`

set the same values on every record matching a filter — not capped at 100, and the filter is required

**Prove it landed:** `countRecords` — with the same condition plus the new value — it should equal the count the tool returned. The reply is only a count, so preview with `queryRecords` on the condition before writing.

### `linkRecordsByDisplayValue`

add links by the linked records' titles instead of their ids — existing links are kept

**Prove it landed:** `listLinkedRecords` — on the same record and link field. Titles under `unmatched` linked nothing; `ambiguous` entries linked nothing either — retry them with `linkRecords` and one of the candidate ids.

### `uploadAttachment`

put files (http(s) or `data:` URLs) into an Attachment cell, or upload them to pass into createRecords / updateRecords

**Prove it landed:** `getRecord` — — the Attachment field holds the new files appended to what was there. Without a record, the reply is the stored file list to write into a cell yourself.

### `createComment`

comment on a record

**Prove it landed:** `listComments` — on the same record.

### `updateComment`

edit a comment

**Prove it landed:** `listComments` — on the same record.

### `resolveComment`

toggle a comment resolved / unresolved

**Prove it landed:** `listComments` — and check `resolved`.

### `deleteComment`

delete a comment

**Prove it landed:** `listComments` — on the same record.

### `importCsv`

load CSV text as a new table or as rows appended to an existing one

**Prove it landed:** `countRecords` — before and after — the tool reports rows written, and the count should move by that much.

### `createRecordTemplate`

save a starter record (fields + linked records) for a table — writes no records

**Prove it landed:** `getRecordTemplate` — with the returned id.

### `updateRecordTemplate`

change a template — `template_data` is replaced whole, so send the full payload

**Prove it landed:** `getRecordTemplate` — and compare `template_data`.

### `createRecordFromTemplate`

create a record from a template — 'create_new' links also create records in linked tables

**Prove it landed:** `getRecord` — with the returned id, then `listLinkedRecords` on each link field — a link whose field no longer resolves is skipped without an error.

### `deleteRecordTemplate`

delete a template — records already created from it are untouched

**Prove it landed:** `listRecordTemplates` — should no longer list it.

### `restoreFromTrash`

put one trashed item back by its trash entry id (not the resource id)

**Prove it landed:** `listTrash` — should no longer list the entry; then read the resource itself (`getRecord`, `getTableSchema`, `getView`…).

### `restoreRecords`

undo deleteRecords by row id — NocoDB-managed sources only; external sources delete for good

**Prove it landed:** `getRecord` — with each id. With neither `force` nor `partial` a conflict refuses the whole call; `partial` leaves conflicting rows in the trash, so check every id.

## Argument schemas

Not reproduced here. `listTools` with a category renders them exactly as the server validates them; this file only tells you which tool to ask for.

The deferred tools above live under `attachments`, `comments`, `data-io`, `record-templates`, `records`, `trash` — pass one of those as `category`.
