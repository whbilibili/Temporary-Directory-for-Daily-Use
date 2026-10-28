"""只读核对冻结输入、调用账本、采集证据及裁判绑定，不发送请求。"""
import batch as b
from protocol import sha, strict_json, validate_verdict


def main():
    reg=b.load(b.HERE/'registration.json'); ledger=b.load(b.PRIVATE/'ledger.json')['requests']
    ids,cases,inputs=b.items()
    assert b.source_hashes()==reg['sources']
    b.old.check_seed()
    assert len(ledger)<=reg['request_cap']
    assert len({(x['case_id'],x['role']) for x in ledger})==len(ledger)
    byid={x['request_id']:x for x in ledger}
    rows=[]; valid=0; read_feedback=0
    for cid in ids:
        path=b.PRIVATE/'runs'/f'{cid}.json'
        if not path.exists(): continue
        r=b.load(path); rows.append(r); c=r['candidate']
        assert sha(b.messages_for(cases[cid],inputs[cid]))==reg['input_sha256'][cid]
        first=c['rounds'][0]['local_request_id']
        assert byid[first]['wire_sha256']==sha({'messages':b.messages_for(cases[cid],inputs[cid]),'tools':inputs[cid]['tools']})
        calls=[call for round in c['rounds'] for call in round.get('assistant',{}).get('tool_calls',[])]
        assert calls==c['tool_calls']
        assert c['answer']==(c['rounds'][-1].get('assistant',{}).get('content') or '')
        assert c['real_business_writes'] is False
        if cases[cid]['task']=='tool_next': assert len(c['rounds'])==1 and not c['feedback']
        memory=b.old.preview.MemoryPreview(cases[cid])
        for f in c['feedback']:
            call=next(x for x in calls if x['id']==f['call_id'])
            assert call['function']['name'] in b.READS
            if f['content']['source']=='fixed_synthetic_fixture':
                assert f['content']['result']==b.shared.safe_feedback(cases[cid],memory,call)
            read_feedback+=1
        for j in r.get('judge_attempts',[]):
            if j.get('status')!='valid': continue
            packet=b.packet_for(cases[cid],inputs[cid],c)
            assert packet==j['packet'] and not validate_verdict(packet,j['verdict'])
            assert strict_json(j['response']['answer'])==j['verdict']
            binding=j['binding']
            assert binding['packet_sha256']==sha(packet)
            assert binding['wire_sha256']==sha(b.judge_messages(packet))==byid[j['local_request_id']]['wire_sha256']
            assert binding['response_sha256']==sha(j['response']['answer'])
            assert binding['verdict_sha256']==sha(j['verdict'])
            valid+=1
    config=b.load(b.old.ROOT/'eval-models.local.json')
    keys=[b.old.credential(p)[0] for p in config['models'].values()]
    artifacts=[p for p in b.PRIVATE.rglob('*') if p.is_file()]+list((b.HERE/'public-review').glob('*'))
    assert not any(k and k in p.read_text() for p in artifacts for k in keys)
    assert all('reasoning_content' not in p.read_text() for p in artifacts)
    result={'registered_sources_unchanged':True,'seed_manifest_unchanged':True,'budget_and_request_uniqueness':True,
            'candidate_first_request_and_visible_trace_verified':True,'judge_protocol_and_receipts_verified':True,
            'synthetic_feedback_replayed_and_verified':True,'api_keys_and_reasoning_not_saved':True,
            'captured':len(rows),'valid_judge_attempts':valid,'requests_used':len(ledger),'readonly_feedback':read_feedback,
            'real_business_writes':False,
            'result_sha256':{r['case_id']:sha(r) for r in rows}}
    b.write(b.HERE/'VERIFICATION.json',result)
    print(b.canonical({k:v for k,v in result.items() if k!='result_sha256'}))


if __name__=='__main__': main()
