# 官方工具目录（203项）

研究日期 2026-10-12。目录范围为当前凭据可发现工具，不是全产品能力。逐项完整输入、描述、annotation与未知项见 [JSON](official-tool-inventory.json) 或 [CSV](official-tool-inventory.csv)。直接工具只有适配器 TypeScript 声明；动态工具保留原始 JSON Schema，包含 default/enum/min/max/required/additionalProperties。未从名称补造约束。

标识符发现、权限交集、输出证据级别和恢复建议逐项保存在 JSON/CSV；下表用于快速定位。写操作均为定义研究，不是运行验证。

## access（4）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `getRlsPolicy` | read one policy with its subjects and conditions | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listBaseMembers` | find the users, teams, agents and roles a grant or policy can name — and who holds which base role, explicit or inherited | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listPermissions` | see the explicit grants in a base — anything absent follows base roles | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listRlsPolicies` | list the RLS policies of a table | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |

## account（5）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `getBase` | confirm a base id exists and is reachable before building in it | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listBases` | refresh the list of bases in one workspace | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listWorkspaces` | refresh the list of workspaces this credential can reach | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `submitFeedback` | report a NocoDB bug or missing capability after a tool failed, or when the user asks to send feedback | 外部反馈提交；非业务数据修改但存在外部副作用 | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `whoami` | know what user this credential acts as and what it is scoped to | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |

## attachments（1）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `uploadAttachment` | put files (http(s) or `data:` URLs) into an Attachment cell, or upload them to pass into createRecords / updateRecords | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## audits（2）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `listRecordAudits` | read one record's change history — who changed which field, from what to what, and when | 只读（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `listBaseAudits` | read the base-wide change log, narrowed by actor, event type or date range | 只读（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## automation（12）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `getExecution` | read one run with its node results | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getHook` | read one webhook in full | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getScript` | read one script | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getScriptAuthoringInstructions` | learn the script runtime globals and record API before writing source | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getWorkflow` | read one automation — its editable `draft` and the published graph. Always first before a write. | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getWorkflowAuthoringInstructions` | learn the draft graph shape, trigger/edge rules and expression syntax | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listAutomationFolders` | see the automation sidebar folders and their contents | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listExecutions` | list past runs of an automation | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listHooks` | list the webhooks of a table | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listScripts` | list the scripts of a base | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listWorkflowNodeTypes` | see which node types exist here, with their config keys and plan locks | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listWorkflows` | list the automations of a base | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |

## automation-sections（4）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `createAutomationFolder` | create an automation folder | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `updateAutomationFolder` | rename or reorder an automation folder | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `deleteAutomationFolder` | delete an automation folder (contents move to the top level) | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `moveAutomationToFolder` | move a workflow or script into a folder, or out with `folderId: null` | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## base-sections（4）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `createFolder` | create a sidebar folder to group tables, documents and dashboards | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `updateFolder` | rename or reorder a sidebar folder | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `deleteFolder` | delete a sidebar folder (its contents move back to the top level) | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `moveTableToFolder` | move a table into a folder, or back to the top level with `folderId: null` | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## comments（4）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `createComment` | comment on a record | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `updateComment` | edit a comment | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `deleteComment` | delete a comment | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `resolveComment` | toggle a comment resolved / unresolved | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## dashboards（6）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `createDashboard` | create a dashboard | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `updateDashboard` | change a dashboard | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `deleteDashboard` | delete a dashboard | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `createWidget` | add a widget to a dashboard (refused if it could only render nothing) | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `updateWidget` | replace a widget `options` wholesale (getWidget first) | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `deleteWidget` | delete a widget | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## data-io（2）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `exportExcel` | hand a person an .xlsx of a table or view — returns a 3-hour download link, not the rows | 只读（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `importCsv` | load CSV text as a new table or as rows appended to an existing one | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## date-dependencies（3）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `getDateDependency` | read the date dependency rule of a table or one Gantt view (null when none) | 只读（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `setDateDependency` | create or change the rule that shifts dependent records when one moves — fields left out keep their value | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `deleteDateDependency` | remove a date dependency rule — dates already on records stay as they are | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## discovery（1）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `generateSkillGuide` | Return a bundle of skill files describing this MCP surface as this credential actually sees it, to write under `.claude/skills/nocodb-mcp`; `SKILL.md` is the entry point. Carries what tool schemas structurally cannot: which tool answers which goal, the invariants that make a call succeed silently without doing anything, the read-back that proves a write landed, and what each error string really means. Call it once at the start of a session, or with `sections: ["scope"]` to refresh just the reachable workspaces and bases. | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |

## docs（7）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `updateDocument` | replace a page title and/or whole content | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `patchDocument` | targeted `oldStr` → `newStr` edits without resending the page | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `moveDocument` | re-parent a page or change its sidebar order | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `createDocument` | create a document page from Markdown (no GFM tables, task lists or strikethrough) | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `deleteDocument` | delete a page and every sub-page under it | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `shareDocument` | publish a page as a public read-only link (idempotent) | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `unshareDocument` | revoke a page public link | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## duplicates（4）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `duplicateTable` | copy a table with fields, views, data and webhooks (background job) | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `duplicateField` | copy a field within its table, cell values included | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `duplicateBase` | copy the whole base into the same workspace (background job) | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `duplicateView` | copy a view on the same table (immediate, no job) | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## fields（6）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `createField` | add a field to a table | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `updateField` | change a field title, type or options | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `deleteField` | delete a field | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `addFieldOptions` | add choices to a single/multi select field | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `removeFieldOptions` | remove choices from a single/multi select field | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `setDisplayField` | move the table's display value onto a field — the value shown wherever the row is referenced from a link, a picker or an expanded record | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## filters（4）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `createFilter` | add one filter or filter group to a view | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `updateFilter` | change one filter | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `replaceFilters` | replace the entire filter set of a view in one call | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `deleteFilter` | remove one filter | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## form-fields（1）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `setFormFieldConditions` | replace the show-on conditions of one form field (`[]` = always shown) | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## hooks（3）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `createHook` | create a webhook on a table | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `updateHook` | update a webhook — send only the fields to change; a `notification` you send replaces the stored one whole | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `deleteHook` | delete a webhook | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## interfaces（28）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `buildInterfacePageConfigFromView` | seed a complete page config from an existing table view | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getDashboard` | read one dashboard, optionally with widgets | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getDashboardData` | get computed data for every widget of a dashboard | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getDocument` | read a page as Markdown — its `version` is what updateDocument needs | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getInterface` | read one interface | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getInterfaceAuthoringInstructions` | learn the draft/publish model and the page layouts before authoring a config | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getInterfacePage` | read one page with its draft `config` — always first before an update | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getInterfacePageConfigSchema` | get the exact `config` JSON Schema for a page layout | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getInterfacePageMeta` | discover the column ids a page config must reference | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getInterfaceWidgetData` | get computed data for one widget of a dashboard page | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getWidget` | read one widget — trust its live `problems` over the stored `error` flag | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getWidgetConfigSchema` | get the exact `options` JSON Schema for a widget type (snake_case dialect) | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getWidgetData` | get computed data for one widget | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listDashboards` | list the dashboards of a base | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listDocuments` | list document pages (children of `parentId`, or roots) | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listInterfacePages` | list the pages of an interface | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listInterfaces` | list the interfaces of a base | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listWidgets` | list the widgets of a dashboard | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `createInterface` | create an interface (draft) | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `updateInterface` | change an interface title, description or visibility | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `duplicateInterface` | copy an interface with all pages (draft) | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `deleteInterface` | delete an interface | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `publishInterface` | snapshot every draft page live for end users — one-way here, so only when the user asked | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `createInterfacePage` | add a page to an interface | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `updateInterfacePage` | replace a page draft `config` (whole config — getInterfacePage first) | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `duplicateInterfacePage` | copy a page within its interface | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `clearInterfacePageDraft` | revert a page draft to its last published state | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `deleteInterfacePage` | delete a page (an interface keeps at least one) | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## links（1）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `getAppUrl` | get the web-app link for a table, view, interface, dashboard or record | 只读（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## members（11）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `addBaseMembers` | give people a base role by email — unknown emails are invited and an email is sent | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `updateBaseMember` | change one member's base role, or `inherit` to drop the explicit one | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `removeBaseMember` | remove one member's explicit base role — team or workspace access still reaches them | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `addBaseTeam` | give a team a role on a base — team ids come from the workspace team list | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `updateBaseTeam` | change a team's role on a base | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `removeBaseTeam` | remove a team's base role — its members keep their own explicit or workspace access | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `listWorkspaceTeams` | list the teams of a workspace — the ids `addBaseTeam` takes | 只读（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `listWorkspaceMembers` | list the members of a workspace and their workspace role | 只读（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `inviteWorkspaceMembers` | invite people to a workspace by email at one role — existing members are refused | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `updateWorkspaceMember` | change one member's workspace role — it does not reach bases where they hold an explicit or team role, or private bases | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `removeWorkspaceMember` | remove someone from a workspace along with their roles on every base in it | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## permissions（2）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `setPermission` | create or replace a grant on a table or field (role-based OR subject-based, never both) | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `dropPermission` | remove a grant so the entity falls back to base roles | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## record-templates（6）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `listRecordTemplates` | list the saved starter-record templates of a base or table | 只读（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `getRecordTemplate` | read one template with the `template_data` it writes | 只读（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `createRecordTemplate` | save a starter record (fields + linked records) for a table — writes no records | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `updateRecordTemplate` | change a template — `template_data` is replaced whole, so send the full payload | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `createRecordFromTemplate` | create a record from a template — 'create_new' links also create records in linked tables | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `deleteRecordTemplate` | delete a template — records already created from it are untouched | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## records（18）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `aggregate` | sum / avg / min / max over a field, optionally per filter group | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `countRecords` | count records matching a filter | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `createRecords` | insert records (up to 100 per call) | 写入（描述判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `deleteRecords` | delete records by id (up to 100 per call) | 写入（描述判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `exportCsv` | get a table or view as CSV text, honouring the view filters/sorts/field order | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getBaseInfo` | describe the base itself (title, sources, meta) | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getRecord` | read one record by id | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `groupByRecords` | count records per distinct value of one field ("per status") | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `linkRecords` | add links from records to records in the linked table — existing links are kept | 写入（描述判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listComments` | read the comment thread on a record | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listLinkedRecords` | page through the records behind one link field when there are more than a page | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `queryRecords` | read records with filters, sorts and a field projection | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `readAttachment` | read the bytes behind an Attachment cell | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `unlinkRecords` | remove specific links — links not named are kept | 写入（描述判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `updateRecords` | change field values on existing records (up to 100 per call) | 写入（描述判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `linkRecordsByDisplayValue` | add links by the linked records' titles instead of their ids — existing links are kept | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `upsertRecords` | insert-or-update by a business key (`fieldsToMergeOn`) instead of by record id — no query first | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `updateRecordsByCondition` | set the same values on every record matching a filter — not capped at 100, and the filter is required | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## rls（5）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `createRlsPolicy` | create a policy — scoped (subjects + conditions) or the table one default policy | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `updateRlsPolicy` | change a policy title, enabled state, order or default flag | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `deleteRlsPolicy` | delete a policy — removing the last one restores unrestricted access | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `setRlsPolicySubjects` | replace who a scoped policy applies to (not valid on the default policy) | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `setRlsPolicyConditions` | replace all conditions of a policy (`[]` clears them) | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## row-colors（5）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `setRowColorBySelect` | colour rows by one SingleSelect field using its option colours | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `addRowColorCondition` | add a condition colour rule (first match wins, by `order`) | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `updateRowColorCondition` | change a colour rule colour, order or cell target | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `deleteRowColorCondition` | remove one colour rule | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `clearRowColoring` | turn row colouring off — also how to switch between the two modes | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## schema（11）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `callTool` | Invoke a tool revealed by listTools. Arguments are validated against that tool's schema exactly as they would be on a direct call. | 取决于被调用工具；不能作为权限绕过入口 | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getBaseSchema` | read every table in the base with its fields and views in one call — the orientation read, in place of one getTableSchema per table | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getField` | read one field with its options | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getFieldOptionsSchema` | get the exact `options` JSON Schema for a field type before authoring one | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getJobStatus` | poll a background job started by a duplicate tool | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getTableSchema` | learn the fields and views of one table — field ids come from here | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getTablesList` | list the tables in a base | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getView` | read one view with its options | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listFields` | list the fields of a table | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listFolders` | see the base sidebar folders and what each contains | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listTools` | Reveal the write tools for one category. This server keeps its schema, automation and configuration tools out of the tool list to save context; read tools and record create/update/delete are always listed. Call this to get a category's tool names and argument schemas, then invoke one with callTool. | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |

## scripts（5）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `createScript` | create a script | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `updateScript` | change a script (partial — omitting `script` leaves the source alone) | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `duplicateScript` | copy a script (source and meta, but not its saved `config` values or folder) | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `deleteScript` | soft-delete a script to the base trash | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `restoreScript` | bring a script back from the trash | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## shared-views（2）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `shareView` | create or reconfigure a view public share link (same URL on repeat calls) | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `unshareView` | revoke a view public link (a later shareView issues a new URL) | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## sorts（3）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `addSort` | add a sort to a view | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `updateSort` | change a sort direction or field | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `deleteSort` | remove a sort | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## tables（3）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `createTable` | create a table, optionally with its fields in one call | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `updateTable` | rename a table, change its description, display field or meta | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `deleteTable` | delete a table | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## trash（3）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `listTrash` | see what was deleted in a base (records, tables, views, fields…) and until when it can be restored | 只读（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `restoreFromTrash` | put one trashed item back by its trash entry id (not the resource id) | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `restoreRecords` | undo deleteRecords by row id — NocoDB-managed sources only; external sources delete for good | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## view-sections（4）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `moveViewToFolder` | move a view into a folder, or to the top level with `folderId: null` | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `createViewFolder` | create a view folder (always appends; order cannot be set here) | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `updateViewFolder` | rename or reorder a view folder | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `deleteViewFolder` | delete a view folder (views move back to the top level) | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## views（10）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `getFormFieldConditions` | read the "show on conditions" rules of a form view | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `getRowColoring` | read the row-colour mode of a view — read this before any colour write | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listFilters` | read the filters of a view | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listSharedViews` | see which views of a table have a public link | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listSorts` | read the sorts of a view | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listViewFolders` | see the view folders of a table and the views in each | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `listViews` | list the views of a table | 只读（描述/用途判断） | [evidence/direct-tool-definitions.json](evidence/direct-tool-definitions.json)；JSON按name定位 |
| `createView` | create a grid, form, gallery, kanban, calendar, map, timeline or gantt view | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `updateView` | rename a view or change its options | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `deleteView` | delete a view | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## workflow-nodes（6）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `addWorkflowNode` | add one node to the draft without resending the graph | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `updateWorkflowNode` | change one node config in place | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `deleteWorkflowNode` | remove one node from the draft | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `connectWorkflowNodes` | add one edge between two draft nodes | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `disconnectWorkflowNodes` | remove the edge between two draft nodes | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `validateWorkflowNode` | run Test Node on one node — this EXECUTES it for real and stores the result | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## workflows（5）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `createWorkflow` | create an automation draft | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `updateWorkflow` | replace an automation title, description or whole draft graph | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `duplicateWorkflow` | copy an automation into the same base | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `deleteWorkflow` | delete an automation | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `publishWorkflow` | make the tested draft the live version — only when the user asked; every node must be tested first | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |

## workspaces（2）

| 工具 | 目的/触发场景 | 属性 | 证据 |
|---|---|---|---|
| `createBase` | create a new base in a workspace | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
| `updateBase` | rename a base or change its icon colour — send back `getBase` output with only `title` / `meta.icon_color` changed | 写入（动态 annotation） | [evidence/dynamic-tools.json](evidence/dynamic-tools.json)；JSON按name定位 |
