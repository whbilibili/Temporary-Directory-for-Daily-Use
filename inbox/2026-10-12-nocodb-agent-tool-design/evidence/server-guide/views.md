# NocoDB MCP — views: filters, sorts, sharing, folders, colouring

How a table is presented. Writes are deferred under `views`, `filters`, `sorts`, `shared-views`, `form-fields`, `view-sections` and `row-colors`. Gallery and kanban views speak `options.cover_field_id`.

<!-- nocodb-guide v2 instance=0107401f91da corpus=e43ad11fdf19 sections=[access:666b44dc7888 account:db0c30c5e142 automation:78f5d304c0f4 interfaces:160a4816288b records:7998b298b32b schema:3e5715c7a63d views:ce176823300f] -->

Regenerate this bundle when the stamp above disagrees with the one in the
server's `initialize` instructions. Never hand-edit it.

## Goal → tool

| you want to | call |
| --- | --- |
| list the views of a table | `listViews` |
| read one view with its options | `getView` |
| create a grid, form, gallery, kanban, calendar, map, timeline or gantt view | `createView` |
| rename a view or change its options | `updateView` |
| delete a view | `deleteView` |
| read the filters of a view | `listFilters` |
| add one filter or filter group to a view | `createFilter` |
| change one filter | `updateFilter` |
| remove one filter | `deleteFilter` |
| replace the entire filter set of a view in one call | `replaceFilters` |
| read the sorts of a view | `listSorts` |
| add a sort to a view | `addSort` |
| change a sort direction or field | `updateSort` |
| remove a sort | `deleteSort` |
| see which views of a table have a public link | `listSharedViews` |
| create or reconfigure a view public share link (same URL on repeat calls) | `shareView` |
| revoke a view public link (a later shareView issues a new URL) | `unshareView` |
| read the "show on conditions" rules of a form view | `getFormFieldConditions` |
| replace the show-on conditions of one form field (`[]` = always shown) | `setFormFieldConditions` |
| see the view folders of a table and the views in each | `listViewFolders` |
| create a view folder (always appends; order cannot be set here) | `createViewFolder` |
| rename or reorder a view folder | `updateViewFolder` |
| delete a view folder (views move back to the top level) | `deleteViewFolder` |
| move a view into a folder, or to the top level with `folderId: null` | `moveViewToFolder` |
| read the row-colour mode of a view — read this before any colour write | `getRowColoring` |
| colour rows by one SingleSelect field using its option colours | `setRowColorBySelect` |
| add a condition colour rule (first match wins, by `order`) | `addRowColorCondition` |
| change a colour rule colour, order or cell target | `updateRowColorCondition` |
| remove one colour rule | `deleteRowColorCondition` |
| turn row colouring off — also how to switch between the two modes | `clearRowColoring` |
| read the date dependency rule of a table or one Gantt view (null when none) | `getDateDependency` |
| create or change the rule that shifts dependent records when one moves — fields left out keep their value | `setDateDependency` |
| remove a date dependency rule — dates already on records stay as they are | `deleteDateDependency` |

## Invariants for this whole section

- **Row colouring has two exclusive modes; clear before switching.**
  - Otherwise: `setRowColorBySelect` refuses a view on condition colouring and `addRowColorCondition` refuses one on select colouring. Call `clearRowColoring` first, then the write you wanted.

## Tools

### `createView`

create a grid, form, gallery, kanban, calendar, map, timeline or gantt view

**Prove it landed:** `getView` — with the returned id.

### `updateView`

rename a view or change its options

**Prove it landed:** `getView` — and compare.

### `deleteView`

delete a view

**Prove it landed:** `listViews` — should no longer list it.

### `createFilter`

add one filter or filter group to a view

**Prove it landed:** `listFilters` — on the view.

### `updateFilter`

change one filter

**Prove it landed:** `listFilters` — on the view.

### `deleteFilter`

remove one filter

**Prove it landed:** `listFilters` — on the view.

### `replaceFilters`

replace the entire filter set of a view in one call

**Prove it landed:** `listFilters` — on the view — the old set is gone.

### `addSort`

add a sort to a view

**Prove it landed:** `listSorts` — on the view.

### `updateSort`

change a sort direction or field

**Prove it landed:** `listSorts` — on the view.

### `deleteSort`

remove a sort

**Prove it landed:** `listSorts` — on the view.

### `shareView`

create or reconfigure a view public share link (same URL on repeat calls)

**Prove it landed:** `listSharedViews` — for the table.

### `unshareView`

revoke a view public link (a later shareView issues a new URL)

**Prove it landed:** `listSharedViews` — should no longer list it.

### `setFormFieldConditions`

replace the show-on conditions of one form field (`[]` = always shown)

**Prove it landed:** `getFormFieldConditions` — on the form view.

### `createViewFolder`

create a view folder (always appends; order cannot be set here)

**Prove it landed:** `listViewFolders` — on the table.

### `updateViewFolder`

rename or reorder a view folder

**Prove it landed:** `listViewFolders` — on the table.

### `deleteViewFolder`

delete a view folder (views move back to the top level)

**Prove it landed:** `listViewFolders` — on the table.

### `moveViewToFolder`

move a view into a folder, or to the top level with `folderId: null`

**Prove it landed:** `listViewFolders` — on the table.

### `setRowColorBySelect`

colour rows by one SingleSelect field using its option colours

**Prove it landed:** `getRowColoring` — — `mode` should be "select".

### `addRowColorCondition`

add a condition colour rule (first match wins, by `order`)

**Prove it landed:** `getRowColoring` — — `mode` should be "filter" with the rule listed.

### `updateRowColorCondition`

change a colour rule colour, order or cell target

**Prove it landed:** `getRowColoring` — .

### `deleteRowColorCondition`

remove one colour rule

**Prove it landed:** `getRowColoring` — .

### `clearRowColoring`

turn row colouring off — also how to switch between the two modes

**Prove it landed:** `getRowColoring` — — `mode` should be absent.

### `setDateDependency`

create or change the rule that shifts dependent records when one moves — fields left out keep their value

**Prove it landed:** `getDateDependency` — with the same `tableId` / `ganttViewId` — without `ganttViewId` it is the table default, not the view rule.

### `deleteDateDependency`

remove a date dependency rule — dates already on records stay as they are

**Prove it landed:** `getDateDependency` — with the same target should return null.

## Argument schemas

Not reproduced here. `listTools` with a category renders them exactly as the server validates them; this file only tells you which tool to ask for.

The deferred tools above live under `date-dependencies`, `filters`, `form-fields`, `row-colors`, `shared-views`, `sorts`, `view-sections`, `views` — pass one of those as `category`.

