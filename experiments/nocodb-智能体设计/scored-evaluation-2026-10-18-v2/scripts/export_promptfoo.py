"""仅导出离线起步配置，不调用API。完整agent runner须另接。"""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
rows=[json.loads(x) for x in (ROOT/'dataset/model-inputs.jsonl').read_text(encoding='utf-8').splitlines()]
out=ROOT/'promptfoo';out.mkdir(exist_ok=True)
tests=[{'description':r['case_id'],'vars':{'case_id':r['case_id'],'messages_json':json.dumps(r['messages'],ensure_ascii=False)},'metadata':{'stage':'offline_material_only','case_id':r['case_id']}} for r in rows]
config={'description':'离线材料校验；不是模型评测，不产生质量分','prompts':['{{messages_json}}'],'providers':['file://offline-provider.cjs'],'tests':tests}
(out/'promptfooconfig.json').write_text(json.dumps(config,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
(out/'offline-provider.cjs').write_text("module.exports=class OfflineProvider { id(){return 'offline-material-only';} async callApi(prompt){return {error:'未接入真实agent runner；仅有离线材料，禁止生成质量分数。', metadata:{evaluated:false}};} };\n",encoding='utf-8')
print(f'已导出{len(rows)}条输入和离线provider；未执行Promptfoo或候选API。')
