"""Module-specific integration cases; only objects created by this run are changed."""
import sys
from full_test import Suite, OUT

S = None
PREFIX = 'ABS_AGENT_LAB_20261010'

def ident(value):
    if isinstance(value, dict):
        if value.get('id'): return value['id']
        for k in ['data','table','dashboard','workflow','widget','view','field','record','base']:
            if isinstance(value.get(k),dict):
                found=ident(value[k])
                if found:return found
    return None

def rows(value):
    if isinstance(value,list):return value
    if isinstance(value,dict):
        for k in ['list','records','tables','nodes','workspaces','data']:
            if isinstance(value.get(k),list):return value[k]
    return []

def call(label,name,args=None,read=True,error=False):
    if name not in S.catalog:
        print(label,name,'NOT DISCOVERED',flush=True);return None
    return S.call(label,name,args,read,error)

def setup():
    workspaces=call('010-workspaces','listWorkspaces')
    old=call('011-owner-base','getBase',{'baseId':'pm66zmupwe7v0a0'})
    wid=old.get('workspace_id') if isinstance(old,dict) else None
    if not wid:
        print('Need workspace ID; saved workspace response',flush=True);return
    S.store('workspace',wid)
    call('012-bases','listBases',{'workspaceId':wid})
    base=call('013-create-base','createBase',{'workspaceId':wid,'title':PREFIX,'description':'Isolated MCP test fixtures; synthetic data only','idempotency_key':PREFIX+'-base'},False)
    bid=ident(base)
    if not bid:
        print('Base creation unavailable; inspect response before fallback',flush=True);return
    S.store('base',bid)
    got=call('014-get-base','getBase',{'baseId':bid})
    S.check('base-created',ident(got)==bid,'New base is readable by its returned ID')
    call('015-update-base','updateBase',{'baseId':bid,'title':PREFIX,'meta':{'icon_color':'#3366FF'}},False)
    for typ in ['SingleSelect','Number','LinkToAnotherRecord']:
        call('016-options-'+typ,'getFieldOptionsSchema',{'type':typ})
    call('017-chart-schema','getWidgetConfigSchema',{'type':'chart'})
    call('018-metric-schema','getWidgetConfigSchema',{'type':'metric'})
    call('019-guide','getWorkflowAuthoringInstructions')
    call('020-node-types','listWorkflowNodeTypes',{'baseId':bid})

def tables():
    b=S.state['base']; ctx={'baseId':b}
    projects=call('030-projects-create','createTable',dict(ctx,title='Projects',fields=[{'title':'Name','type':'SingleLineText'}]),False)
    tasks=call('031-tasks-create','createTable',dict(ctx,title='Tasks',fields=[{'title':'Name','type':'SingleLineText'},
        {'title':'Status','type':'SingleSelect','options':{'choices':[{'title':v} for v in ['Todo','Doing','Done']]}},
        {'title':'Hours','type':'Number'},{'title':'Start','type':'Date'},{'title':'End','type':'Date'}]),False)
    if not ident(projects) or not ident(tasks):return
    S.store('projects',ident(projects));S.store('tasks',ident(tasks))
    t=S.state['tasks'];p=S.state['projects']; tc=dict(ctx,tableId=t)
    call('032-tables-list','getTablesList',ctx)
    schema=call('033-task-schema','getTableSchema',tc)
    S.store('fields',{f['title']:f['id'] for f in schema.get('fields',[])})
    S.store('views',schema.get('views',[]))
    S.check('task-fields',all(v in S.state['fields'] for v in ['Name','Status','Hours']), 'Created fields read back by schema')
    relation=call('034-link-field','createField',dict(tc,field={'title':'Project','type':'LinkToAnotherRecord','options':{'relation_type':'mm','related_table_id':p}}),False)
    if ident(relation):S.store('linkfield',ident(relation))
    extra=call('035-extra-field','createField',dict(tc,field={'title':'Notes','type':'LongText'}),False)
    if ident(extra):
        call('036-update-field','updateField',dict(ctx,fieldId=ident(extra),field={'description':'MCP modified description'}),False)
        readback=call('037-get-field','getField',dict(ctx,fieldId=ident(extra)))
        S.check('field-description',isinstance(readback,dict) and readback.get('description')=='MCP modified description','Field update readback')
    call('038-fields-list','listFields',tc)
    call('039-table-update','updateTable',dict(tc,description='MCP test tasks; synthetic data'),False)
    call('040-invalid-field','createField',dict(tc,field={'title':'Invalid','type':'NotAFieldType'}),False,True)
    call('041-project-records','createRecords',dict(ctx,tableId=p,records=[{'fields':{'Name':'Project A'}}]),False)
    data=[{'Name':n,'Status':st,'Hours':h,'Start':'2026-10-10','End':'2026-10-12'} for n,st,h in [('A','Todo',2),('B','Todo',3),('C','Doing',5),('D','Done',10)]]
    call('042-task-records','createRecords',dict(tc,records=[{'fields':v} for v in data]),False)
    q=call('043-task-query','queryRecords',dict(tc,pageSize=100))
    rr=rows(q);S.store('task_records',rr)
    count=call('044-count','countRecords',tc)
    total=call('045-aggregate','aggregate',dict(tc,aggregations=[{'field':'Hours','type':'sum'},{'field':'Hours','type':'avg'}]))
    group=call('046-group','groupByRecords',dict(tc,fieldId=S.state['fields']['Status'],limit=100))
    S.check('record-count',isinstance(count,dict) and count.get('count')==4,'Expected exactly 4 seeded task records')
    S.check('records-readback',len(rr)==4 and sum(v.get('fields',{}).get('Hours',0) for v in rr)==20,'Read 4 records, expected Hours sum 20')
    if isinstance(total,dict):
        allv=total.get('all',{})
        S.check('aggregate-values',allv.get('Hours.sum')==20 and allv.get('Hours.avg')==5,'Expected sum 20 / avg 5')
    if isinstance(group,dict):
        actual={v.get('Status'):v.get('count') for v in rows(group)}
        S.check('status-distribution',actual=={'Todo':2,'Doing':1,'Done':1},'Expected Todo/Doing/Done = 2/1/1')
    if rr:
        rid=rr[0]['id'];S.store('first_record',rid)
        call('047-get-record','getRecord',dict(tc,recordId=rid))
        call('048-update-record','updateRecords',dict(tc,records=[{'id':rid,'fields':{'Hours':7}}]),False)
        updated=call('049-get-updated','getRecord',dict(tc,recordId=rid))
        S.check('record-update',isinstance(updated,dict) and updated.get('fields',{}).get('Hours')==7,'Hours changed to 7')
        call('050-reset-record','updateRecords',dict(tc,records=[{'id':rid,'fields':{'Hours':rr[0]['fields']['Hours']}}]),False)
    call('051-query-filter','queryRecords',dict(tc,filter={'field':'Status','operator':'eq','value':'Todo'},limit=2))
    call('052-query-page','queryRecords',dict(tc,pageSize=2,page=2))
    call('053-invalid-query-field','aggregate',dict(tc,aggregations=[{'field':'DoesNotExist','type':'sum'}]),True,True)
    call('054-upsert','upsertRecords',dict(tc,fieldsToMergeOn=['Name'],records=[{'fields':{'Name':'A','Status':'Todo','Hours':2}}]),False)
    c=call('055-count-after-upsert','countRecords',tc)
    S.check('upsert-no-duplicate',isinstance(c,dict) and c.get('count')==4,'Upsert existing Name A should keep 4 rows')

def records_fix():
    b=S.state['base'];t=S.state['tasks'];tc={'baseId':b,'tableId':t}
    q=call('056-query-corrected','queryRecords',dict(tc,pageSize=100))
    rr=rows(q);S.store('task_records',rr)
    S.check('records-readback-corrected',len(rr)==4 and sum(v.get('fields',{}).get('Hours',0) for v in rr)==20,'Correct pagination parameters; 4 records sum 20')
    if rr:
        rid=rr[0]['id'];S.store('first_record',rid)
        call('057-get-record','getRecord',dict(tc,recordId=rid))
        call('058-update-record','updateRecords',dict(tc,records=[{'id':rid,'fields':{'Hours':7}}]),False)
        updated=call('059-get-updated','getRecord',dict(tc,recordId=rid))
        S.check('record-update',isinstance(updated,dict) and updated.get('fields',{}).get('Hours')==7,'Readback after update Hours=7')
        call('059-reset-record','updateRecords',dict(tc,records=[{'id':rid,'fields':{'Hours':rr[0]['fields']['Hours']}}]),False)
    filtered=call('059-filter-corrected','queryRecords',dict(tc,filter={'field':'Status','operator':'eq','value':'Todo'},pageSize=2))
    page=call('059-page-corrected','queryRecords',dict(tc,pageSize=2,page=2))
    S.check('filter-query',len(rows(filtered))==2,'Todo filter returns two rows')
    S.check('pagination',len(rows(page))==2,'Second page of size 2 returns two rows')
    c=call('059-count-retry','countRecords',tc)
    S.check('upsert-count-corrected',isinstance(c,dict) and c.get('count')==4,'Existing upsert did not duplicate rows')

def views():
    b=S.state['base'];t=S.state['tasks'];f=S.state['fields'];ctx={'baseId':b,'tableId':t}
    v=call('060-grid','createView',dict(ctx,title='Filtered Tasks',type='grid'),False)
    if ident(v):
        vid=ident(v);S.store('grid',vid);vc={'baseId':b,'viewId':vid}
        call('061-update-view','updateView',dict(vc,title='Todo Tasks',options={'row_height':'tall'}),False)
        fil=call('062-create-filter','createFilter',dict(vc,filter={'field_id':f['Status'],'operator':'eq','value':'Todo'}),False)
        sort=call('063-add-sort','addSort',dict(vc,field_id=f['Hours'],direction='desc'),False)
        call('064-get-view','getView',vc);call('065-list-filters','listFilters',vc);call('066-list-sorts','listSorts',vc)
        q=call('067-view-query','queryRecords',dict(ctx,viewId=vid,pageSize=100))
        S.check('filtered-view',len(rows(q))==2 and all(x.get('fields',{}).get('Status')=='Todo' for x in rows(q)),'Todo view should contain exactly 2 records')
        if ident(fil):
            call('068-update-filter','updateFilter',dict(vc,filter={'id':ident(fil),'field_id':f['Status'],'operator':'eq','value':'Done'}),False)
            call('069-delete-filter','deleteFilter',{'baseId':b,'filterId':ident(fil)},False)
        if ident(sort):
            call('070-update-sort','updateSort',{'baseId':b,'sortId':ident(sort),'direction':'asc'},False)
            call('071-delete-sort','deleteSort',{'baseId':b,'sortId':ident(sort)},False)
        call('072-replace-filters','replaceFilters',dict(vc,filter={'group_operator':'AND','filters':[{'field_id':f['Status'],'operator':'eq','value':'Todo'}]}),False)
        call('073-export-csv','exportCsv',dict(ctx,viewId=vid))
    for i,typ in enumerate(['kanban','form','gallery','calendar','timeline','list','map','gantt']):
        options={}
        if typ=='kanban':options={'stack_by':{'field_id':f['Status']}}
        if typ in ['calendar','timeline']:options={'date_ranges':[{'start_date_field_id':f['Start'],'end_date_field_id':f['End']}]}
        d=call('074-view-'+typ,'createView',dict(ctx,title='Test '+typ,type=typ,options=options),False)
        if ident(d):
            call('075-read-'+typ,'getView',{'baseId':b,'viewId':ident(d)})
            if typ=='form':S.store('form',ident(d))
            if typ in ['list','map','gantt']:call('076-delete-'+typ,'deleteView',{'baseId':b,'viewId':ident(d)},False)
    call('077-view-list','listViews',ctx)

def dashboards():
    b=S.state['base'];t=S.state['tasks'];f=S.state['fields'];bc={'baseId':b}
    d=call('080-create-dashboard','createDashboard',dict(bc,title='Task Overview',description='MCP synthetic test'),False)
    if not ident(d):return
    did=ident(d);S.store('dashboard',did);dc=dict(bc,dashboardId=did)
    call('081-update-dashboard','updateDashboard',dict(dc,title='Task Overview - verified'),False)
    metric=call('082-metric','createWidget',dict(dc,title='Total Hours',type='metric',table_id=t,options={'metric':{'type':'summary','field_id':f['Hours'],'aggregation':'sum'}}),False)
    for typ in ['pie','donut','bar','line']:
        data={'category':{'field_id':f['Status']},'value':{'type':'count'}} if typ in ['pie','donut'] else {'x_axis':{'field_id':f['Status']},'y_axis':{'fields':[{'field_id':f['Hours'],'aggregation':'sum'}]}}
        widget=call('083-chart-'+typ,'createWidget',dict(dc,title='Status '+typ,type='chart',table_id=t,options={'chart_type':typ,'data':data}),False)
        if ident(widget):
            call('084-chart-data-'+typ,'getWidgetData',dict(bc,widgetId=ident(widget)))
            call('085-chart-get-'+typ,'getWidget',dict(bc,widgetId=ident(widget)))
    text=call('086-text-widget','createWidget',dict(dc,title='Test note',type='text',options={'content':'Synthetic data only'}),False)
    if ident(text):
        call('087-update-text','updateWidget',dict(bc,widgetId=ident(text),title='Updated note',options={'content':'Updated via MCP'}),False)
        call('088-read-text','getWidget',dict(bc,widgetId=ident(text)))
        call('089-delete-text','deleteWidget',dict(bc,widgetId=ident(text)),False)
    if ident(metric):
        m=call('090-metric-data','getWidgetData',dict(bc,widgetId=ident(metric)))
        S.store('metric_result',m)
    call('091-dashboard-data','getDashboardData',dc)
    got=call('092-dashboard-get','getDashboard',dict(dc,includeWidgets=True))
    S.check('dashboard-exists',ident(got)==did,'Dashboard readback by created ID')
    call('093-widgets-list','listWidgets',dc)
    call('094-dashboard-list','listDashboards',bc)
    call('095-invalid-widget','createWidget',dict(dc,title='Invalid field widget',type='metric',table_id=t,options={'metric':{'type':'summary','field_id':'NONEXISTENT_FIELD','aggregation':'sum'}}),False,True)
    tmp=call('096-temp-dashboard','createDashboard',dict(bc,title='Disposable dashboard'),False)
    if ident(tmp):call('097-delete-dashboard','deleteDashboard',dict(bc,dashboardId=ident(tmp)),False)

def workflows():
    b=S.state['base'];t=S.state['tasks'];bc={'baseId':b}
    call('100-node-full','listWorkflowNodeTypes',dict(bc,detail='full',nodeIds=['core.trigger.manual','nocodb.list_records']))
    draft={'nodes':[{'id':'trigger','type':'core.trigger.manual','data':{'title':'Manual Start','config':{}}},
                    {'id':'read_tasks','type':'nocodb.list_records','data':{'title':'Read Tasks','config':{'modelId':t}}}],
           'edges':[{'source':'trigger','target':'read_tasks'}]}
    w=call('101-workflow-create','createWorkflow',dict(bc,title='Manual Read Tasks',draft=draft),False)
    if ident(w):
        wid=ident(w);S.store('workflow',wid);wc=dict(bc,workflowId=wid)
        got=call('102-workflow-get','getWorkflow',wc)
        graph=got.get('draft') or got if isinstance(got,dict) else {}
        S.check('workflow-draft',len(graph.get('nodes',[]))==2 and len(graph.get('edges',[]))==1,'Two nodes and one edge read back')
        call('103-update-workflow','updateWorkflow',dict(wc,title='Manual Read Tasks - tested'),False)
        call('104-validate-trigger','validateWorkflowNode',dict(wc,nodeId='trigger'),False)
        call('105-validate-read','validateWorkflowNode',dict(wc,nodeId='read_tasks'),False)
        call('106-publish-manual','publishWorkflow',wc,False)
        # Manual trigger only; enabling/run_as are not exposed and no run is invoked.
        call('107-after-publish','getWorkflow',wc)
        call('108-add-node','addWorkflowNode',dict(wc,node={'id':'extra_read','type':'nocodb.list_records','data':{'title':'Extra Read','config':{'modelId':t}}}),False)
        call('109-connect-node','connectWorkflowNodes',dict(wc,source='read_tasks',target='extra_read',validate=True),False)
        call('110-update-node','updateWorkflowNode',dict(wc,nodeId='extra_read',title='Extra Read Updated'),False)
        call('111-disconnect','disconnectWorkflowNodes',dict(wc,source='read_tasks',target='extra_read'),False)
        call('112-delete-node','deleteWorkflowNode',dict(wc,nodeId='extra_read'),False)
        call('113-executions','listExecutions',wc)
        dup=call('114-duplicate-workflow','duplicateWorkflow',wc,False)
        if ident(dup):call('115-delete-duplicate','deleteWorkflow',dict(bc,workflowId=ident(dup)),False)
    no_trigger=call('116-draft-without-trigger','createWorkflow',dict(bc,title='Disposable invalid publish',draft={'nodes':[],'edges':[]}),False)
    if ident(no_trigger):
        call('117-invalid-publish','publishWorkflow',dict(bc,workflowId=ident(no_trigger)),False,True)
        call('118-delete-draft','deleteWorkflow',dict(bc,workflowId=ident(no_trigger)),False)
    call('119-workflow-list','listWorkflows',bc)
    call('120-paid-cron-draft','createWorkflow',dict(bc,title='Paid cron capability probe',draft={'nodes':[{'id':'cron','type':'core.trigger.cron','data':{'title':'Cron','config':{'cronExpression':'0 9 * * *'}}}],'edges':[]}),False)

def organization():
    b=S.state['base'];t=S.state['tasks'];bc={'baseId':b};tc=dict(bc,tableId=t)
    folder=call('130-folder-create','createFolder',dict(bc,title='Test Folder'),False)
    if ident(folder):
        fid=ident(folder)
        call('131-folder-update','updateFolder',dict(bc,folderId=fid,title='Test Folder Updated'),False)
        call('132-move-table','moveTableToFolder',dict(tc,folderId=fid),False)
        call('133-list-folders','listFolders',bc)
        call('134-unmove-table','moveTableToFolder',dict(tc,folderId=None),False)
        call('135-delete-folder','deleteFolder',dict(bc,folderId=fid),False)
    if S.state.get('grid'):
        vf=call('136-view-folder','createViewFolder',dict(tc,title='Test View Folder'),False)
        if ident(vf):
            call('137-move-view','moveViewToFolder',dict(bc,viewId=S.state['grid'],folderId=ident(vf)),False)
            call('138-view-folders','listViewFolders',tc)
            call('139-update-view-folder','updateViewFolder',dict(bc,folderId=ident(vf),title='Updated View Folder'),False)
            call('140-unmove-view','moveViewToFolder',dict(bc,viewId=S.state['grid'],folderId=None),False)
            call('141-delete-view-folder','deleteViewFolder',dict(bc,folderId=ident(vf)),False)
    af=call('142-automation-folder','createAutomationFolder',dict(bc,title='Test Automation Folder'),False)
    if ident(af):
        call('143-update-auto-folder','updateAutomationFolder',dict(bc,folderId=ident(af),title='Updated Automation Folder'),False)
        call('144-list-auto-folders','listAutomationFolders',bc)
        call('145-delete-auto-folder','deleteAutomationFolder',dict(bc,folderId=ident(af)),False)
    duplicate=call('146-duplicate-table','duplicateTable',dict(tc,title='Disposable Tasks Copy'),False)
    if isinstance(duplicate,dict):
        S.store('duplicate_response',duplicate)
        jid=duplicate.get('jobId') or duplicate.get('job_id')
        if jid:call('147-job-status','getJobStatus',dict(bc,jobId=jid))
    call('148-import-csv','importCsv',dict(bc,csv='Name,Hours\nCSV-A,1\nCSV-B,2\n',tableName='CSV Fixture',firstRowAsHeaders=True),False)
    call('149-export-excel','exportExcel',tc)
    call('150-base-schema','getBaseSchema',bc)
    call('151-base-audits','listBaseAudits',bc)
    call('152-record-audits','listRecordAudits',dict(tc,recordId=S.state.get('first_record',1)))
    call('153-trash','listTrash',bc)

def assets():
    b=S.state['base'];bc={'baseId':b}
    doc=call('160-document-create','createDocument',dict(bc,title='MCP Test Document',contentMarkdown='# Test\nSynthetic test document.'),False)
    if ident(doc):
        did=ident(doc);dc=dict(bc,documentId=did)
        old=call('161-document-get','getDocument',dc)
        call('162-document-update','updateDocument',dict(dc,title='MCP Test Document Updated',contentMarkdown='# Updated\nSynthetic test document.',version=old.get('version') if isinstance(old,dict) else None),False)
        after=call('163-document-readback','getDocument',dc)
        S.check('document-update',isinstance(after,dict) and after.get('title')=='MCP Test Document Updated','Updated document title read back')
        call('164-doc-list','listDocuments',bc)
        call('165-delete-doc','deleteDocument',dc,False)
    call('166-script-guide','getScriptAuthoringInstructions')
    script=call('167-script-create','createScript',dict(bc,title='MCP Test Script',script='output.text("MCP test only");'),False)
    if ident(script):
        sid=ident(script);sc=dict(bc,scriptId=sid)
        call('168-script-get','getScript',sc)
        call('169-script-update','updateScript',dict(sc,title='Updated Test Script'),False)
        dup=call('170-script-duplicate','duplicateScript',sc,False)
        if ident(dup):call('171-script-delete-copy','deleteScript',dict(bc,scriptId=ident(dup)),False)
        call('172-script-delete','deleteScript',sc,False)
        call('173-script-restore','restoreScript',sc,False)
    call('174-script-list','listScripts',bc)
    interface=call('175-interface-create','createInterface',dict(bc,title='MCP Test Interface'),False)
    if ident(interface):
        iid=ident(interface);S.store('interface',iid);ic=dict(bc,interfaceId=iid)
        call('176-interface-get','getInterface',ic)
        call('177-interface-update','updateInterface',dict(ic,title='Updated MCP Interface'),False)
        call('178-interface-pages','listInterfacePages',ic)
        call('179-interface-duplicate','duplicateInterface',ic,False)
    call('180-interface-list','listInterfaces',bc)
    call('181-interface-guide','getInterfaceAuthoringInstructions')
    call('182-skill-guide','generateSkillGuide',{'sections':['scope']})

def dataextras():
    b=S.state['base'];t=S.state['tasks'];p=S.state['projects'];f=S.state['fields'];bc={'baseId':b};tc=dict(bc,tableId=t)
    project_rows=rows(call('190-project-query','queryRecords',dict(bc,tableId=p,pageSize=100)))
    if project_rows and S.state.get('first_record') and S.state.get('linkfield'):
        linkctx=dict(tc,fieldId=S.state['linkfield']);rid=S.state['first_record'];pid=project_rows[0]['id']
        records=[{'id':rid,'links':[{'id':pid}]}]
        call('191-link-records','linkRecords',dict(linkctx,records=records),False)
        linked=call('192-list-linked','listLinkedRecords',dict(linkctx,recordId=rid))
        S.store('linked_result',linked)
        call('193-unlink','unlinkRecords',dict(linkctx,records=records),False)
        call('194-link-by-display','linkRecordsByDisplayValue',dict(linkctx,records=[{'id':rid,'displayValues':['Project A']}]),False)
    call('195-conditional-update','updateRecordsByCondition',dict(tc,fields={'Notes':'Test condition update'},filter={'field':'Name','operator':'eq','value':'A'}),False)
    call('196-no-condition-update','updateRecordsByCondition',dict(tc,fields={'Notes':'Should reject'}),False,True)
    call('197-add-options','addFieldOptions',dict(bc,fieldId=f['Status'],choices=[{'title':'Archived'}]),False)
    call('198-remove-options','removeFieldOptions',dict(bc,fieldId=f['Status'],choices=[{'title':'Archived'}]),False)
    call('199-set-display','setDisplayField',dict(bc,fieldId=f['Name']),False)
    copy=call('200-duplicate-field','duplicateField',dict(bc,fieldId=f['Hours'],exclude_data=True),False)
    if ident(copy):call('201-delete-field','deleteField',dict(bc,fieldId=ident(copy)),False)
    tmpl=call('202-template-create','createRecordTemplate',dict(bc,tableId=p,title='Synthetic Record Template',template_data={'fields':{'Name':'Template-A'}}),False)
    if ident(tmpl):
        tid=ident(tmpl);tmc=dict(bc,templateId=tid)
        call('203-template-get','getRecordTemplate',tmc)
        call('204-template-update','updateRecordTemplate',dict(tmc,title='Updated Synthetic Template'),False)
        call('205-from-template','createRecordFromTemplate',tmc,False)
        call('206-template-delete','deleteRecordTemplate',tmc,False)
    call('207-template-list','listRecordTemplates',dict(bc,tableId=p))
    filefield=call('208-attachment-field','createField',dict(tc,field={'title':'Test File','type':'Attachment'}),False)
    if ident(filefield):
        call('209-upload-attachment','uploadAttachment',dict(tc,recordId=S.state.get('first_record',1),fieldId=ident(filefield),files=[{'url':'data:text/plain;base64,TUNQIHRlc3Qgb25seQ==','fileName':'mcp-test.txt'}]),False)
    temp=call('210-disposable-table','createTable',dict(bc,title='Disposable CRUD',fields=[{'title':'Name','type':'SingleLineText'}]),False)
    if ident(temp):
        dt=ident(temp);dc=dict(bc,tableId=dt)
        call('211-create-disposable-row','createRecords',dict(dc,records=[{'fields':{'Name':'Disposable'}}]),False)
        rs=rows(call('212-query-disposable','queryRecords',dc))
        if rs:
            drid=rs[0]['id']
            call('213-delete-record','deleteRecords',dict(dc,records=[{'id':drid}]),False)
            c=call('214-count-deleted','countRecords',dc)
            S.check('record-delete',isinstance(c,dict) and c.get('count')==0,'Disposable table empty after delete')
            call('215-restore-record','restoreRecords',dict(dc,rowIds=[drid]),False)
            call('216-count-restored','countRecords',dc)
        call('217-too-many-records','createRecords',dict(dc,records=[{'fields':{'Name':'Boundary'}}]*101),False,True)
        call('218-delete-table','deleteTable',dc,False)
    if S.state.get('grid'):
        vc=dict(bc,viewId=S.state['grid'])
        call('219-row-color','setRowColorBySelect',dict(vc,fieldId=f['Status']),False)
        call('220-read-row-color','getRowColoring',vc)
        call('221-clear-row-color','clearRowColoring',vc,False)
        call('222-share-view','shareView',vc,False)
        call('223-shared-views','listSharedViews',tc)
        call('224-unshare-view','unshareView',vc,False)
        call('225-duplicate-view','duplicateView',vc,False)
    call('226-set-date-rule','setDateDependency',dict(tc,fk_start_date_field_id=f['Start'],fk_end_date_field_id=f['End'],is_active=False),False)
    call('227-get-date-rule','getDateDependency',tc)
    call('228-delete-date-rule','deleteDateDependency',tc,False)
    call('229-permission-set','setPermission',dict(bc,entity='table',entityId=t,permission='TABLE_RECORD_ADD',grantedType='role',grantedRole='editor'),False)
    call('230-permission-list','listPermissions',bc)
    call('231-permission-drop','dropPermission',dict(bc,entity='table',entityId=t,permission='TABLE_RECORD_ADD'),False)
    policy=call('232-rls-create','createRlsPolicy',dict(tc,title='Isolated viewer test',subjects=[{'type':'role','id':'viewer'}],conditions=[{'field_id':f['Status'],'operator':'eq','value':'Todo'}]),False)
    if ident(policy):
        pc=dict(bc,policyId=ident(policy))
        call('233-rls-get','getRlsPolicy',pc)
        call('234-rls-delete','deleteRlsPolicy',pc,False)
    call('235-rls-list','listRlsPolicies',tc)

def read_remaining():
    b=S.state['base'];t=S.state['tasks'];ctx={'baseId':b,'workspaceId':S.state['workspace'],'tableId':t,'fieldId':S.state['fields']['Hours'],'recordId':S.state.get('first_record',1)}
    if S.state.get('grid'):ctx['viewId']=S.state['grid']
    if S.state.get('workflow'):ctx['workflowId']=S.state['workflow']
    if S.state.get('interface'):ctx['interfaceId']=S.state['interface']
    from full_test import OUT
    import json
    called={json.loads(p.read_text()).get('tool') for p in OUT.glob('*.json') if p.name not in ['state.json','catalog.json','native.json'] and not p.name.endswith('.intent.json')}
    for name,spec in S.catalog.items():
        if name in called or not spec.get('annotations',{}).get('readOnlyHint'):continue
        schema=spec['inputSchema'];required=schema.get('required',[])
        if all(k in ctx for k in required):
            args={k:ctx[k] for k in required}
            call('read-rest-'+name,name,args)
    call('240-url','getAppUrl',{'baseId':b,'kind':'table','tableId':t})
    call('241-final-base-schema','getBaseSchema',{'baseId':b})
    call('242-final-count','countRecords',{'baseId':b,'tableId':t})
    final=call('243-final-aggregate','aggregate',{'baseId':b,'tableId':t,'aggregations':[{'field':'Hours','type':'sum'}]})
    if isinstance(final,dict):S.check('final-sum',final.get('all',{}).get('Hours')==20,'Main Tasks data preserved, final Hours sum 20')

def interfacepages():
    b=S.state['base'];t=S.state['tasks'];bc={'baseId':b}
    if not S.state.get('interface') or not S.state.get('grid'):return
    iid=S.state['interface'];vid=S.state['grid']
    call('250-page-schema','getInterfacePageConfigSchema',{'layout':'table'})
    built=call('251b-page-config','buildInterfacePageConfigFromView',dict(bc,fk_model_id=t,sourceViewId=vid,layout='table',settings=[]))
    if not isinstance(built,dict):return
    config=built.get('config',built)
    page=call('252-page-create','createInterfacePage',dict(bc,fk_interface_id=iid,title='Synthetic Task Page',layout='table',fk_model_id=t,config=config),False)
    if not ident(page):return
    pid=ident(page);S.store('page',pid);pc=dict(bc,pageId=pid)
    call('253-page-get','getInterfacePage',pc)
    call('254-page-meta','getInterfacePageMeta',pc)
    call('255-page-update','updateInterfacePage',dict(pc,title='Updated Task Page'),False)
    after=call('256-page-after','getInterfacePage',pc)
    S.check('page-title',isinstance(after,dict) and after.get('title')=='Updated Task Page','Interface page update readback')
    call('257-publish-interface','publishInterface',dict(bc,interfaceId=iid),False)
    clone=call('258-duplicate-page','duplicateInterfacePage',pc,False)
    if ident(clone):call('259-delete-clone-page','deleteInterfacePage',dict(bc,pageId=ident(clone)),False)
    call('260-clear-draft','clearInterfacePageDraft',pc,False)

def reconcile():
    b=S.state['base'];t=S.state['tasks'];bc={'baseId':b};tc=dict(bc,tableId=t)
    # Reconcile unknown writes by reading server state, never replaying them automatically.
    call('270-final-tables','getTablesList',bc)
    if S.state.get('workflow'):
        got=call('271-final-workflow','getWorkflow',dict(bc,workflowId=S.state['workflow']))
        if isinstance(got,dict):
            graph=got.get('draft') or got
            S.check('unknown-node-delete-reconciled',not any(n['id']=='extra_read' for n in graph.get('nodes',[])), 'Observe whether extra_read exists after unknown delete response; no replay')
    if S.state.get('grid'):
        vc=dict(bc,viewId=S.state['grid'])
        filters=call('272-current-filters','listFilters',vc)
        sorts=call('273-current-sorts','listSorts',vc)
        # Only current test view IDs are used. Correct first-round parameter mistakes.
        if rows(sorts):
            sid=rows(sorts)[0]['id']
            call('274-sort-corrected','updateSort',dict(vc,sortId=sid,direction='asc'),False)
            call('275-sort-delete-corrected','deleteSort',dict(vc,sortId=sid),False)
        if rows(filters):
            fid=rows(filters)[0]['id']
            call('276-filter-delete-corrected','deleteFilter',dict(vc,filterId=fid),False)
            call('277-filter-restore','createFilter',dict(vc,filter={'field_id':S.state['fields']['Status'],'operator':'eq','value':'Todo'}),False)
        call('278-final-shared-views','listSharedViews',tc)
    r=call('279-attachment-get','getRecord',dict(tc,recordId=S.state.get('first_record',1)))
    if isinstance(r,dict) and isinstance(r.get('fields',{}).get('Test File'),list) and r['fields']['Test File']:
        call('280-read-attachment','readAttachment',dict(bc,files=r['fields']['Test File']))
    q=call('281-final-records','queryRecords',dict(tc,pageSize=100))
    rr=rows(q)
    S.check('final-task-data',len(rr)==4 and sum(x.get('fields',{}).get('Hours',0) for x in rr)==20,'Final 4 task records, Hours sum 20')
    ds=call('282-new-base-dashboards','listDashboards',bc)
    S.store('final_dashboard_list',ds)

def recovery():
    b=S.state['base'];bc={'baseId':b}
    workflow_id=S.state.get('workflow')
    if workflow_id:
        wc=dict(bc,workflowId=workflow_id)
        got=call('290-workflow-before-cleanup','getWorkflow',wc)
        draft=(got.get('draft') or {}) if isinstance(got,dict) else {}
        if any(n.get('id')=='extra_read' for n in draft.get('nodes',[])):
            call('291-delete-extra-node-confirmed','deleteWorkflowNode',dict(wc,nodeId='extra_read'),False)
        after=call('292-workflow-after-cleanup','getWorkflow',wc)
        final_draft=(after.get('draft') or {}) if isinstance(after,dict) else {}
        S.check('workflow-draft-clean',not any(n.get('id')=='extra_read' for n in final_draft.get('nodes',[])), 'Confirmed extra_read removed from the workflow draft')

def extras():
    b=S.state['base'];t=S.state['tasks'];bc={'baseId':b};tc=dict(bc,tableId=t)
    # Comments on a synthetic record: exercise full lifecycle, then remove it.
    comment=call('300-comment-create','createComment',dict(tc,recordId=S.state.get('first_record',1),comment='Synthetic MCP lifecycle test'),False)
    comment_id=ident(comment)
    if comment_id:
        call('301-comment-update','updateComment',dict(bc,commentId=comment_id,comment='Synthetic MCP lifecycle test updated'),False)
        call('302-comment-resolve','resolveComment',dict(bc,commentId=comment_id,resolved=True),False)
        call('303-comment-delete','deleteComment',dict(bc,commentId=comment_id),False)

    # Restore the disposable map view from trash, verify it, then return it to trash.
    trash=call('304-trash-before-restore','listTrash',bc)
    entries=(trash.get('entries',[]) if isinstance(trash,dict) else [])
    entry=next((x for x in entries if x.get('resource_type')=='view' and x.get('name')=='Test map'),None)
    if entry:
        call('305-trash-restore','restoreFromTrash',dict(bc,trashId=entry['id']),False)
        restored=call('306-restored-view-get','getView',dict(bc,viewId=entry['resource_id']))
        if isinstance(restored,dict):
            call('307-restored-view-delete','deleteView',dict(bc,viewId=entry['resource_id']),False)

    # Author a minimal page directly from the returned schema; the convenience
    # copier is plan-gated, but manual page authoring is a separate capability.
    interface_id=S.state.get('interface')
    if interface_id:
        config={'visualizations':[{'id':'main_grid','type':'grid'}],'default_visualization_id':'main_grid'}
        page=call('310-page-create-manual','createInterfacePage',dict(bc,fk_interface_id=interface_id,title='Synthetic Task Page',layout='table',fk_model_id=t,config=config),False)
        page_id=ident(page)
        if page_id:
            S.store('page',page_id);pc=dict(bc,pageId=page_id)
            call('311-page-get','getInterfacePage',pc)
            call('312-page-meta','getInterfacePageMeta',pc)
            call('313-page-update','updateInterfacePage',dict(pc,title='Updated Synthetic Task Page',config=config),False)
            call('314-interface-publish','publishInterface',dict(bc,interfaceId=interface_id),False)
            clone=call('315-page-duplicate','duplicateInterfacePage',pc,False)
            if ident(clone):call('316-page-clone-delete','deleteInterfacePage',dict(bc,pageId=ident(clone)),False)
            call('317-page-clear-draft','clearInterfacePageDraft',pc,False)
            final_page=call('318-page-final','getInterfacePage',pc)
            S.check('interface-page-live',isinstance(final_page,dict) and final_page.get('is_published') is True,'Manual table page exists and is published')

    # Clean copies created solely for duplicate/delete coverage after resolving IDs.
    workflows=call('320-workflows-cleanup-read','listWorkflows',bc)
    for w in rows(workflows):
        if w.get('title')=='Copy of Manual Read Tasks - tested':
            call('321-workflow-copy-delete','deleteWorkflow',dict(bc,workflowId=w['id']),False)
    interfaces=call('322-interfaces-cleanup-read','listInterfaces',bc)
    for i in rows(interfaces):
        if i.get('title')=='Copy of Updated MCP Interface':
            call('323-interface-copy-delete','deleteInterface',dict(bc,interfaceId=i['id']),False)
    call('324-workflows-final','listWorkflows',bc)
    call('325-interfaces-final','listInterfaces',bc)

def finalverify():
    b=S.state['base'];bc={'baseId':b}
    page_id=S.state.get('page')
    if page_id:
        page=call('330-page-final-retry','getInterfacePage',dict(bc,pageId=page_id))
        S.check('interface-page-live-confirmed',isinstance(page,dict) and page.get('is_published') is True,'Published page confirmed by independent readback')
    workflows=call('331-workflows-final-retry','listWorkflows',bc)
    for w in rows(workflows):
        if w.get('title')=='Copy of Manual Read Tasks - tested':
            call('332-workflow-copy-delete-confirmed','deleteWorkflow',dict(bc,workflowId=w['id']),False)
    workflows_after=call('333-workflows-after-cleanup','listWorkflows',bc)
    S.check('workflow-copy-clean',not any(w.get('title')=='Copy of Manual Read Tasks - tested' for w in rows(workflows_after)),'Duplicate workflow removed')
    interfaces=call('334-interfaces-after-cleanup','listInterfaces',bc)
    S.check('interface-copy-clean',not any(i.get('title')=='Copy of Updated MCP Interface' for i in rows(interfaces)),'Duplicate interface removed')
    final=call('335-final-records-last','queryRecords',dict(bc,tableId=S.state['tasks'],pageSize=100))
    rr=rows(final)
    S.check('final-data-last',len(rr)==4 and sum(x.get('fields',{}).get('Hours',0) for x in rr)==20,'Final data invariant after all test operations')

if __name__=='__main__':
    S=Suite()
    for phase in sys.argv[1:]:globals()[phase]()
