"""Import current ABS inputs without asserting research or application completion."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.core import Store,ROOT,STAGES

def main():
 s=Store();name='ABS · 应用搭建 Agent'
 if any(p['name']==name for p in s.list()):print('ABS 已存在，不重复导入');return
 p=s.create(name,'完整应用初稿覆盖表格、工作流、仪表盘；首轮先验证表格搭建与实际修改。程序准确性是硬门槛，业务质量由人工治理。');pid=p['id'];base=ROOT.parent
 for stage,path in [('discover',base/'research/2026-10-16-4d-ai价值分析/4D-AI价值分析报告.md'),('define',base/'research/2026-10-16-ABS-Agent-MVP-PRD/AgentPRD-V1.0-MVP.md'),('define',base/'research/2026-10-16-ABS-Agent-MVP-PRD/appendices/04-表格修改与分阶段验收.md')]:
  if path.is_file():s.import_document(pid,stage,path)
 notes={
 'discover':['质效产品经理需减少重复配置和建模返工；先验证表格创建与实际修改是否可准确落地。','已导入4D分析报告。报告转述一次1064秒手工总耗时和2表、2+5样例；本轮没有检查原始录像或NocoDB元数据，不能推广为平均值。','Agent减少重复配置是待验证假设；不能预填ROI、节省比例或用户采用结果。','产品目标含表格、工作流、仪表盘；首轮仅表格验证。下一步人工审阅原证据边界，定义首轮可比任务和准确性标准。'],
 'define':['完整应用初稿=成功创建的表格、工作流、仪表盘。用户明确首轮只验证表格搭建和修改，且业务质量允许人工治理、程序准确性必须保证。','核心场景是需求澄清、方案审阅确认、创建表格、修改实际表格、回读验收、停止恢复及部分失败处理。','当前首轮聚焦项目与缺陷两表、字段/枚举/关联/视图、合成样例和受控修改。工作流、仪表盘属于后续完整应用目标，不删除。','原PRD及范围修正附录已作为来源快照导入。详细FR与契约请按需读取资料，当前文档是索引摘要，不代表需求已获人工批准。','确认配置的创建与修改必须准确落地；无重复、无越界、无虚报。需要真实平台与工具验证。人工质量评审与程序准确性分开，交付无硬性日期。']}
 for sid,body in notes.items():
  text='# '+STAGES[sid]['name']+' · ABS 已有材料摘要\n\n> 用户提供资料与本次对话整理，待人工审阅，不代表真实系统已验收。\n'
  for h,b in zip(STAGES[sid]['headings'],body):text+='\n## '+h+'\n\n'+b+'\n'
  a=s.artifact(pid,sid);s.save(pid,sid,text,a['hash'],s.get(pid)['revision'])
 decisions=[('define','应用初稿包括完整表格、工作流和仪表盘','本对话用户明确纠正定义；首轮只验证表格搭建与修改'),('acceptance','程序准确性为硬门槛，业务质量可人工治理','用户明确要求；不能把人工业务接受替代程序准确性'),('delivery','交付时间无硬性要求','按完整闭环及准确性门槛推进')]
 for sid,title,reason in decisions:s.add_decision(pid,sid,title,reason,'用户本对话已确认',s.get(pid)['revision'])
 for sid,title,done in [('discover','审阅业务问题与手工基线证据边界','区分用户提供记录与本轮实测，明确首轮验证任务和待补证据'),('research','整理首轮用户研究与待验证问题','提供研究计划和资料缺口，不编造访谈或样本'),('define','复核表格创建和实际修改的产品边界','PRD与范围修正一致，工作流及仪表盘保留为完整应用后续目标'),('design','核验真实平台与企业工具接入条件','取得版本、权限、读写及停止恢复的实际证据；不把设计当已有能力')]:s.add_task(pid,sid,title,done,s.get(pid)['revision'])
 s.handoff(pid);print(pid)
if __name__=='__main__':main()
