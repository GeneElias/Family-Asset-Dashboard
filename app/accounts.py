"""Identity hints from confirmed accounts only; never infer balances or products."""
import re
from fastapi import HTTPException

ALIASES={'招行':'招商银行','工行':'工商银行','中行':'中国银行','建行':'建设银行','农行':'农业银行'}
def bank_key(value):
    value=re.sub(r'\s+','',value or '')
    return ALIASES.get(value,value).casefold()
def tail(value):
    value=re.sub(r'\s+','',value or '')
    return value[-4:] if len(value)>=4 and value[-4:].isalnum() else ''
def profiles(holdings):
    result={}
    for row in holdings:
        key=(row['bank'],tail(row['account']),row['owner'])
        if all(key) and key not in result:result[key]={'id':row['id'],'bank':key[0],'account':key[1],'owner':key[2]}
    return list(result.values())
def enrich(candidate,known,selected=None):
    values=candidate.model_dump();account=tail(values.get('account'));bank=values.get('bank','');owner=values.get('owner','')
    if selected:
        if (account and account!=selected['account']) or (bank and bank_key(bank)!=bank_key(selected['bank'])) or (owner and owner!=selected['owner']):
            raise HTTPException(409,'截图中的账户信息与所选账户档案不一致，请重新选择账户或手动核对，未入账。')
        chosen=selected
    else:
        if not account:return candidate
        matches=[p for p in known if p['account']==account and (not bank or bank_key(p['bank'])==bank_key(bank)) and (not owner or p['owner']==owner)]
        if len(matches)!=1:return candidate
        chosen=matches[0]
    changed=bool(values.get('account') and values['account']!=chosen['account'])
    if account:values['account']=chosen['account']
    for key in ('bank','account','owner'):
        if not values.get(key):values[key]=chosen[key];changed=True
    if changed:
        prefix='账户档案补充（非截图识别，待确认）：金融机构/账户号码/归属人。'
        values['evidence']=(prefix+' '+values.get('evidence',''))[:500]
    return type(candidate).model_validate(values)
