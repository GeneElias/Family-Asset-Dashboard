"""Read-only integration checks. No screenshots, financial records or model prompts sent."""
import os
import httpx
from fastapi import HTTPException

FEISHU_FIELDS={name:(2 if name in ('原币金额','金额') else 1) for name in ('更新日期','金融机构','账户号码','资产类别','负债类别','归属人','币别','金额','到期日','流动性','业务ID','类型','产品','原币金额','资产日期','记录时间','上传时间','数据口径')}

def aligned_fields(payload):
    """Keep internal/legacy event data compatible with the workbook's visible headings."""
    data=dict(payload)
    for old,new in {'机构':'金融机构','账号尾号':'账户号码','币种':'币别','人民币估值':'金额'}.items():
        if new not in data and old in data:data[new]=data[old]
    data['币别']={'CNY':'人民币','USD':'美元','HKD':'港币','美金':'美元'}.get(data.get('币别'),data.get('币别',''))
    data.setdefault('更新日期',data.get('资产日期',''))
    if data.get('类型')=='资产':data.setdefault('资产类别',data.get('类别',''))
    else:data.setdefault('负债类别',data.get('产品') or data.get('类别',''))
    return {name:data.get(name,'') for name in FEISHU_FIELDS if name not in ('原币金额','金额') or data.get(name) is not None}


async def require_fields(call,url,headers):
    fields={};page=None
    for _ in range(30):
        params={'page_size':100}
        if page:params['page_token']=page
        payload=await call('GET',url,headers=headers,params=params)
        data=payload.get('data',{})
        for field in data.get('items',[]):fields[field.get('field_name')]=field.get('type')
        if not data.get('has_more'):break
        page=data.get('page_token')
        if not page:raise HTTPException(502,'飞书字段分页不完整，尚未写入任何记录')
    else:raise HTTPException(502,'飞书字段超出检查范围，尚未写入任何记录')
    missing=[name for name in FEISHU_FIELDS if name not in fields]
    wrong=[name for name,kind in FEISHU_FIELDS.items() if name in fields and fields[name]!=kind]
    if missing or wrong:
        parts=[]
        if missing:parts.append('缺少字段：'+'、'.join(missing))
        if wrong:parts.append('类型不匹配：'+'、'.join(wrong)+'（金额需数字，其余需文本）')
        raise HTTPException(422,'；'.join(parts)+'。未写入任何记录，请按接入指南调整专用快照表。')
    return len(FEISHU_FIELDS)

async def feishu_call(client,method,url,**kwargs):
    try:
        res=await client.request(method,url,**kwargs)
        try:payload=res.json()
        except ValueError:raise HTTPException(502,'飞书 HTTP '+str(res.status_code)+'，未返回有效 JSON')
        if isinstance(payload,dict) and payload.get('code')==99991672:
            raise HTTPException(502,'飞书应用缺少多维表格权限（99991672）。请在权限管理开通 bitable:app，并按飞书要求发布版本，然后授权应用访问目标表。')
        if res.status_code!=200:raise HTTPException(502,'飞书 HTTP '+str(res.status_code)+'（错误码 '+str(payload.get('code') if isinstance(payload,dict) else 'unknown')+'），请检查请求参数、目标表及权限')
        if not isinstance(payload,dict) or payload.get('code')!=0:
            raise HTTPException(502,'飞书错误码 '+str(payload.get('code') if isinstance(payload,dict) else 'unknown')+'，请检查应用授权与目标表')
        return payload
    except (httpx.HTTPError,ValueError):raise HTTPException(502,'飞书连接失败或返回格式异常，未能验证连接')

async def check_feishu():
    keys=('FEISHU_APP_ID','FEISHU_APP_SECRET','FEISHU_APP_TOKEN')
    missing=[k for k in keys if not os.getenv(k)]
    if missing:return {'status':'missing','message':'未配置：'+' / '.join(missing)}
    try:
        async with httpx.AsyncClient(timeout=15,follow_redirects=False) as client:
            async def call(method,url,**kwargs):return await feishu_call(client,method,url,**kwargs)
            base='https://open.feishu.cn/open-apis'
            auth=await call('POST',base+'/auth/v3/tenant_access_token/internal',json={'app_id':os.environ['FEISHU_APP_ID'],'app_secret':os.environ['FEISHU_APP_SECRET']})
            if not auth.get('tenant_access_token'):raise HTTPException(502,'飞书没有返回访问令牌')
            if not os.getenv('FEISHU_TABLE_ID'):
                tables=(await call('GET',base+'/bitable/v1/apps/'+os.environ['FEISHU_APP_TOKEN']+'/tables',headers={'Authorization':'Bearer '+auth['tenant_access_token']},params={'page_size':100})).get('data',{})
                choices=[str(t.get('name',''))+' / '+str(t.get('table_id','')) for t in tables.get('items',[])]
                return {'status':'warning','message':'已读取多维表格，请在环境中设置 FEISHU_TABLE_ID：'+'；'.join(choices)+(('；还有更多数据表，请在飞书中定位目标表') if tables.get('has_more') else '') if choices else '可访问多维表格，但没有可用数据表，请先创建专用快照表。'}
            root=base+'/bitable/v1/apps/'+os.environ['FEISHU_APP_TOKEN']+'/tables/'+os.environ['FEISHU_TABLE_ID']
            count=await require_fields(call,root+'/fields',{'Authorization':'Bearer '+auth['tenant_access_token']})
        return {'status':'ok','message':f'可读取目标表，{count} 个字段匹配。写入权限需首次实际同步验证。'}
    except HTTPException as e:return {'status':'error','message':e.detail}

async def check_model(prefix):
    if not os.getenv(prefix+'_API_KEY'):return {'status':'missing','message':'未配置 '+prefix+'_API_KEY'}
    base=os.getenv(prefix+'_API_BASE','https://api.deepseek.com').rstrip('/')
    if not base.startswith('https://'):return {'status':'error','message':'接口必须使用 HTTPS'}
    model=os.getenv(prefix+'_MODEL','deepseek-flash')
    try:
        async with httpx.AsyncClient(timeout=15,follow_redirects=False) as c:
            r=await c.get(base+'/models',headers={'Authorization':'Bearer '+os.environ[prefix+'_API_KEY']})
        if r.status_code!=200:return {'status':'error','message':f'模型列表接口 HTTP {r.status_code}，请检查密钥、接口与网络。部分兼容服务不支持模型列表，仍需实际调用验证。'}
        payload=r.json();listed={v.get('id') for v in payload.get('data',[]) if isinstance(v,dict)}
        if model not in listed:return {'status':'warning','message':'认证请求成功，但列表未包含所选模型；需核对模型名称及实际调用权限。'}
        return {'status':'ok','message':'模型列表可访问且包含所选模型；尚未验证图片能力、生成额度或识别效果。'}
    except (httpx.HTTPError,ValueError,AttributeError):return {'status':'error','message':'模型列表连接失败或返回格式异常，请检查网络及兼容接口。'}
