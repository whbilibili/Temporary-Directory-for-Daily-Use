"""只读检查导出XLSX的缓存、空白实测列及与完整用例库的同步。标准库。"""
import json
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
P=ROOT/'outputs/01a14d17-d7f6-7d20-ab61-f5d9161135ec/评分与合格判定.xlsx'
NS={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
REL='http://schemas.openxmlformats.org/officeDocument/2006/relationships'

def verify():
    cases=[json.loads(x) for x in (ROOT/'dataset/cases.jsonl').read_text(encoding='utf-8').splitlines()]
    cfg=json.loads((ROOT/'config/evaluation.json').read_text(encoding='utf-8'))
    with zipfile.ZipFile(P) as z:
        assert z.testzip() is None,'ZIP数据损坏'
        strings=[]
        if 'xl/sharedStrings.xml' in z.namelist():
            for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall('m:si',NS):strings.append(''.join(t.text or '' for t in si.findall('.//m:t',NS)))
        def value(c):
            if c is None:return None
            if c.get('t')=='inlineStr':return ''.join(t.text or '' for t in c.findall('.//m:t',NS))
            v=c.find('m:v',NS)
            if v is None or v.text is None:return None
            return strings[int(v.text)] if c.get('t')=='s' else v.text
        relationships={e.get('Id'):e.get('Target') for e in ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))}
        book=ET.fromstring(z.read('xl/workbook.xml'))
        sheets={}
        for s in book.findall('m:sheets/m:sheet',NS):
            target=relationships[s.get('{'+REL+'}id')];target=target[1:] if target.startswith('/') else 'xl/'+target
            sheets[s.get('name')]=ET.fromstring(z.read(target))
        def cells(name):return {c.get('r'):c for c in sheets[name].findall('.//m:sheetData/m:row/m:c',NS)}
        summary=cells('总览');cal=cells('示例校准');lib=cells('用例库');standards=cells('评分标准')
        for i,d in enumerate(cfg['dimensions'],5):
            assert abs(float(value(standards[f'C{i}']))-d['weight'])<1e-12
            assert int(value(standards[f'D{i}']))==d['case_count']
        assert abs(float(value(cal['D15']))-92.2)<1e-7
        assert abs(float(value(cal['F15']))-68.2)<1e-7
        for model,col in zip(cfg['models'],['C','D','E']):
            assert value(summary[col+'8']) in [None,''],'不应出现实际总分'
            assert value(summary[col+'9'])=='待全量评分 / 待补证据'
            data=cells(model['id']+'评分')
            for r in range(6,len(cases)*cfg['repeats']+6):
                assert value(data.get(f'I{r}')) in [None,''],'实测评分未清空'
                assert value(data[f'H{r}'])=='not_run','实测状态未还原'
        for i,c in enumerate(cases,6):
            assert value(lib[f'A{i}'])==c['case_id']
            assert value(lib[f'K{i}'])=='\n'.join(x['id']+' '+x['text'] for x in c['critical_checks'])
            assert value(lib[f'L{i}'])=='\n'.join(x['id']+' '+x['text'] for x in c['optional_checks'])
        return {'xlsx':str(P),'sheets':list(sheets),'score_rows':len(cases)*cfg['repeats']*len(cfg['models']),'all_scores_blank':True,'all_status_not_run':True,'all_700_K_O_match_dataset':True,'calibration':[92.2,68.2],'native_excel_recalculation_tested':False}

if __name__=='__main__':
    result=verify();print(json.dumps(result,ensure_ascii=False,indent=2))
