"""Mac user LaunchAgent setup. Secret input stays in Terminal and a mode-600 .env."""
import argparse,getpass,json,os,plistlib,re,secrets,shlex,socket,sqlite3,subprocess,sys,time
from datetime import datetime,timezone
from pathlib import Path
from urllib.request import urlopen
from urllib.error import URLError

ROOT=Path(__file__).resolve().parents[2]
LABEL='com.qijia.asset-dashboard'
KEY=re.compile(r'^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=')

def read_config(path):
    result={}
    if path.exists():
        for line in path.read_text().splitlines():
            match=KEY.match(line.strip())
            if match:
                parts=shlex.split(line.strip()[match.end():],comments=True)
                if len(parts)<=1:result[match.group(1)]=parts[0] if parts else ''
    return result

def render_config(original,updates):
    lines=[];written=set()
    for line in original.splitlines():
        match=KEY.match(line.strip());key=match.group(1) if match else None
        if key in updates:
            if key not in written:lines.append(key+'='+shlex.quote(updates[key]));written.add(key)
        else:lines.append(line)
    lines.extend(k+'='+shlex.quote(v) for k,v in updates.items() if k not in written)
    return '\n'.join(lines).rstrip()+'\n'

def restore_if_fresh(root):
    source=root/'.mac-migration/family.sqlite3';target=root/'.runtime/family.sqlite3'
    if not source.exists():return 'none'
    if target.exists():return 'existing'
    target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with sqlite3.connect(f'file:{source}?mode=ro',uri=True) as c:
        if c.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise RuntimeError('迁移数据库校验失败，未覆盖本地数据')
        required={'holdings','snapshots','loans','loan_snapshots','settings'}
        if not required.issubset({r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}):raise RuntimeError('迁移文件不是栖家数据库')
        with sqlite3.connect(target) as dest:c.backup(dest)
    target.chmod(0o600)
    return 'restored'

def prompt(key,label,values,secret=False,default='',required=True):
    current=values.get(key,'');hint='（已设置，回车保持）' if current else (f'（默认 {default}）' if default else '')
    while True:
        value=(getpass.getpass if secret else input)(label+hint+'：').strip()
        value=value or current or default
        if not value and required:print('此项不能为空。');continue
        if '\n' in value or '\r' in value:print('请使用单行值。');continue
        values[key]=value;return value

def configure():
    print('密钥只在本机输入，不会发到 GitHub，也不会复制 Cloud 的代理凭据。')
    path=ROOT/'.env';values={}
    defaults=ROOT/'.mac-migration/config.json'
    if defaults.exists():
        allowed={'FEISHU_APP_ID','FEISHU_APP_TOKEN','FEISHU_TABLE_ID','DEEPSEEK_API_BASE','DEEPSEEK_MODEL'}
        values={k:v for k,v in json.loads(defaults.read_text()).items() if k in allowed and isinstance(v,str)}
    values.update(read_config(path));updates={}
    # Copy only explicitly configured settings into updates, preserving unrelated file contents.
    for key in ('APP_PASSWORD','APP_PORT','DEEPSEEK_API_KEY','DEEPSEEK_API_BASE','DEEPSEEK_MODEL','FEISHU_APP_ID','FEISHU_APP_SECRET','FEISHU_APP_TOKEN','FEISHU_TABLE_ID'):
        if key in values:updates[key]=values[key]
    while True:
        password=prompt('APP_PASSWORD','设置家庭登录口令',updates,secret=True)
        if len(password)<8:print('请至少设置 8 位。');updates.pop('APP_PASSWORD',None);continue
        if values.get('APP_PASSWORD')==password:break
        if getpass.getpass('再次输入家庭登录口令：')==password:break
        print('两次不一致，请重新输入。');updates.pop('APP_PASSWORD',None)
    prompt('DEEPSEEK_API_KEY','DeepSeek API Key',updates,secret=True)
    prompt('DEEPSEEK_MODEL','DeepSeek 模型',updates,default='deepseek-flash')
    updates['DEEPSEEK_API_BASE']=updates.get('DEEPSEEK_API_BASE') or 'https://api.deepseek.com'
    while True:
        value=prompt('APP_PORT','本机端口',updates,default='3000')
        if value.isdigit() and 1024<=int(value)<=65535:break
        print('端口需在 1024–65535 之间。');updates.pop('APP_PORT',None)
    if input('现在配置或更新飞书同步？[Y/n]：').strip().lower()!='n':
        for key,label,secret in [('FEISHU_APP_ID','飞书 App ID',False),('FEISHU_APP_SECRET','飞书 App Secret',True),('FEISHU_APP_TOKEN','多维表格 app_token',False),('FEISHU_TABLE_ID','数据表 table_id',False)]:prompt(key,label,updates,secret=secret)
    # Local Wi-Fi uses HTTP. Only enable secure cookies when a real HTTPS endpoint exists.
    updates['COOKIE_SECURE']='false'
    updates['APP_DATA_DIR']=str(ROOT/'.runtime')
    if path.exists():
        backup=ROOT/'.runtime'/('env-backup-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.parent.mkdir(mode=0o700,exist_ok=True);backup.write_text(path.read_text());backup.chmod(0o600)
    path.write_text(render_config(path.read_text() if path.exists() else '',updates));path.chmod(0o600)
    result=restore_if_fresh(ROOT)
    print({'restored':'已恢复迁移数据，旧 Cloud 登录会话不携带到 Mac。','existing':'本机已有数据库，已保留；没有覆盖。','none':'未发现迁移数据，新安装将使用空账本。'}[result])
    print('配置已保存。密钥内容未显示。')

def plist_data(root):
    return {'Label':LABEL,'ProgramArguments':['/bin/bash',str(root/'start.sh')],
            'WorkingDirectory':str(root),'RunAtLoad':True,'KeepAlive':{'SuccessfulExit':False},'ThrottleInterval':10,
            'EnvironmentVariables':{'PATH':'/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin'},
            'StandardOutPath':str(root/'.runtime/logs/server.log'),'StandardErrorPath':str(root/'.runtime/logs/server-error.log')}

def launchctl(*args,check=True):return subprocess.run(['/bin/launchctl',*args],check=check,capture_output=True,text=True)
def service():return f'gui/{os.getuid()}/{LABEL}'
def agent_path():return Path.home()/'Library/LaunchAgents'/f'{LABEL}.plist'
def port():return int(read_config(ROOT/'.env').get('APP_PORT','3000'))

def install():
    # Refuse to adopt another process already using the requested port.
    old=launchctl('print',service(),check=False)
    if old.returncode==0:
        launchctl('bootout',service())
        deadline=time.monotonic()+10
        while True:
            with socket.socket() as sock:busy=sock.connect_ex(('127.0.0.1',port()))==0
            if not busy:break
            if time.monotonic()>deadline:raise RuntimeError('旧服务尚未释放端口，请稍后重试；未停止其他进程。')
            time.sleep(.2)
    else:
        with socket.socket() as s:
            if s.connect_ex(('127.0.0.1',port()))==0:raise RuntimeError('端口已被其他进程占用。请在配置里换端口；未停止任何其他服务。')
    path=agent_path();path.parent.mkdir(parents=True,exist_ok=True)
    (ROOT/'.runtime/logs').mkdir(parents=True,exist_ok=True,mode=0o700)
    with path.open('wb') as f:plistlib.dump(plist_data(ROOT),f)
    path.chmod(0o600)
    launchctl('bootstrap',f'gui/{os.getuid()}',str(path))
    deadline=time.monotonic()+20
    while time.monotonic()<deadline:
        try:
            with urlopen(f'http://127.0.0.1:{port()}/healthz',timeout=2) as r:
                if json.load(r).get('status')=='ok':print('后台已启动，登录 Mac 后自动运行。');return
        except (OSError,URLError,ValueError):time.sleep(.5)
    raise RuntimeError('后台未通过健康检查，请查看 .runtime/logs/server-error.log（勿将密钥粘贴到聊天）')

def status():
    try:
        with urlopen(f'http://127.0.0.1:{port()}/healthz',timeout=3) as r:ok=json.load(r).get('status')=='ok'
    except (OSError,URLError,ValueError):ok=False
    print('服务状态：'+('正常' if ok else '未运行'))
    print(f'Mac 本机：http://127.0.0.1:{port()}')
    try:
        hostname=subprocess.check_output(['/usr/sbin/scutil','--get','LocalHostName'],text=True).strip()
        if re.fullmatch(r'[A-Za-z0-9-]+',hostname):print(f'推荐收藏（同一 Wi-Fi，需网络支持 mDNS）：http://{hostname}.local:{port()}')
    except (OSError,subprocess.CalledProcessError):pass
    try:
        route=subprocess.check_output(['/sbin/route','-n','get','default'],text=True)
        interface=re.search(r'interface:\s*(\S+)',route).group(1)
        address=subprocess.check_output(['/usr/sbin/ipconfig','getifaddr',interface],text=True).strip()
        if address:print(f'同一 Wi-Fi 下的手机：http://{address}:{port()}')
    except (OSError,subprocess.CalledProcessError,AttributeError):print('未能自动获取 Wi-Fi 地址；在 Mac 系统设置 → 网络中查看 IP。')
    print('使用刚才设置的家庭口令登录。Mac 休眠/合盖后服务会不可用；脚本没有修改休眠设置。')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['configure','install','stop','status']);args=parser.parse_args()
    if sys.platform!='darwin':raise SystemExit('请在实体 Mac 上运行此管理工具。')
    try:
        if args.action=='configure':configure()
        elif args.action=='install':install()
        elif args.action=='stop':
            r=launchctl('bootout',service(),check=False)
            if r.returncode:print('服务未运行，未停止其他进程。')
            else:print('后台服务已停止。再次安装可恢复登录自启动。')
        else:status()
    except (RuntimeError,OSError,ValueError,subprocess.CalledProcessError) as e:
        # Launchctl stderr may include configuration details; keep failure output narrow.
        if isinstance(e,subprocess.CalledProcessError):raise SystemExit('launchd 操作失败；请在登录 Mac 的当前用户终端运行，勿使用 sudo。')
        raise SystemExit(str(e))
