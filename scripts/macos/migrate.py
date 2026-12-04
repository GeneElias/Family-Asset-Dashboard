"""Relocate one Mac installation, retaining the original as rollback backup."""
import argparse,hashlib,importlib.util,json,os,plistlib,shutil,socket,sqlite3,subprocess,sys,time,uuid
from pathlib import Path

TABLES=('holdings','snapshots','loans','loan_snapshots')

def manager(root):
    spec=importlib.util.spec_from_file_location('family_service_'+uuid.uuid4().hex,root/'scripts/macos/manage.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

def paths(source,target):
    source=source.expanduser().resolve();target=target.expanduser().resolve()
    if source==target or source in target.parents or target in source.parents:raise RuntimeError('新旧目录不能相同或互相包含，未迁移。')
    if target.exists():raise RuntimeError('目标目录已存在，未覆盖。请选择空的新目录。')
    if not (source/'app/main.py').is_file() or not (source/'scripts/macos/manage.py').is_file():raise RuntimeError('来源不是原来的栖家安装目录。')
    return source,target

def release(payload,manifest):
    entries=json.loads(manifest.read_text())
    if 'app/main.py' not in entries or 'scripts/macos/manage.py' not in entries:raise RuntimeError('迁移包缺少必要代码。')
    for name,digest in entries.items():
        rel=Path(name)
        if rel.is_absolute() or '..' in rel.parts or any(x in ('.env','.runtime','.mac-migration','.git','.venv') for x in rel.parts):raise RuntimeError('迁移包含非法路径。')
        file=payload/rel
        if file.is_symlink() or not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest()!=digest:raise RuntimeError('迁移包校验失败，未迁移。')
    return entries

def counts(database):
    with sqlite3.connect(database.resolve().as_uri()+'?mode=ro',uri=True) as c:
        if c.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise RuntimeError('数据库校验失败。')
        return {t:c.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in TABLES}

def in_use(port):
    with socket.socket() as s:return s.connect_ex(('127.0.0.1',port))==0

def stop(owner):
    owner.launchctl('bootout',owner.service())
    deadline=time.monotonic()+12
    while in_use(owner.port()):
        if time.monotonic()>deadline:raise RuntimeError('原服务尚未退出，迁移已中止。')
        time.sleep(.2)

def prepare_environment(target):
    print('正在为新路径重建 Python 环境，原环境保留。',flush=True)
    subprocess.run([sys._base_executable,'-m','venv',str(target/'.venv')],check=True)
    subprocess.run([str(target/'.venv/bin/python'),'-m','pip','install','--no-cache-dir','-r',str(target/'requirements-lock.txt')],cwd=target,check=True)

def relocate_config(owner,text,source,target):
    config=owner.read_config(source/'.env');changes={'APP_DATA_DIR':str(target/'.runtime')}
    for key in ('OCR_TESSDATA_DIR','APP_SEED_FILE','APP_SEED_LOANS_FILE'):
        value=config.get(key)
        if not value:continue
        path=Path(value).expanduser()
        if not path.is_absolute():path=source/path
        try:changes[key]=str(target/path.resolve().relative_to(source))
        except ValueError:pass  # Intentionally external paths are not moved blindly.
    return owner.render_config(text,changes)

def migrate(source,target,payload,manifest):
    source,target=paths(source,target);entries=release(payload,manifest);owner=manager(source)
    config=owner.read_config(source/'.env')
    data=Path(config.get('APP_DATA_DIR') or source/'.runtime').expanduser()
    if not data.is_absolute():data=source/data
    data=data.resolve();database=data/'family.sqlite3'
    if database.exists():counts(database)
    agent=owner.agent_path();saved_plist=agent.read_bytes() if agent.exists() else None
    registered=owner.launchctl('print',owner.service(),check=False).returncode==0
    if registered:
        if saved_plist is None or Path(plistlib.loads(saved_plist).get('WorkingDirectory','')).resolve()!=source:raise RuntimeError('后台指向另一个安装目录，请选择正在运行的那个目录。')
    elif in_use(owner.port()):raise RuntimeError('端口被手动启动的服务占用，请先关闭原来的终端服务再迁移；未停止其他进程。')
    stopped=False;new_manager=None
    target.parent.mkdir(parents=True,exist_ok=True)
    target.mkdir(mode=0o700)
    try:
        shutil.copytree(source,target,dirs_exist_ok=True,ignore=shutil.ignore_patterns('.venv','.runtime','.git','.mac-migration','__pycache__','*.pyc','*.zip'))
        for name in entries:
            dst=target/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(payload/name,dst)
        prepare_environment(target)
        if registered:stopped=True;stop(owner)
        expected=counts(database) if database.exists() else None
        runtime=target/'.runtime';runtime.mkdir(mode=0o700,exist_ok=True)
        if data.exists():
            shutil.copytree(data,runtime,dirs_exist_ok=True,ignore=shutil.ignore_patterns('family.sqlite3','family.sqlite3-wal','family.sqlite3-shm','logs','update-backups','feishu-backups'))
        original_ocr=source/'.runtime/ocr'
        if data!=source/'.runtime' and original_ocr.exists():shutil.copytree(original_ocr,runtime/'ocr',dirs_exist_ok=True)
        if database.exists():
            with sqlite3.connect(database.resolve().as_uri()+'?mode=ro',uri=True) as old,sqlite3.connect(runtime/'family.sqlite3') as new:old.backup(new)
            if counts(runtime/'family.sqlite3')!=expected:raise RuntimeError('迁移后的记录数不一致。')
        env=target/'.env';env.write_text(relocate_config(owner,(source/'.env').read_text(),source,target));env.chmod(0o600)
        new_manager=manager(target);new_manager.install()
        if Path(plistlib.loads(new_manager.agent_path().read_bytes())['WorkingDirectory']).resolve()!=target:raise RuntimeError('后台路径校验未通过。')
    except Exception:
        if new_manager is not None:
            new_manager.launchctl('bootout',new_manager.service(),check=False)
            deadline=time.monotonic()+10
            while in_use(new_manager.port()) and time.monotonic()<deadline:time.sleep(.2)
        if saved_plist is not None:agent.write_bytes(saved_plist);agent.chmod(0o600)
        elif agent.exists():agent.unlink()
        if registered and stopped:
            try:owner.install()
            except Exception:print('原目录已保留，但原后台恢复失败；请在原目录重新运行安装脚本。')
        failed=target.with_name('.'+target.name+'-failed-'+uuid.uuid4().hex[:8])
        target.rename(failed)
        raise RuntimeError('迁移未通过验证；原目录及配置保留。未完成的新目录留在 '+str(failed))
    print('迁移完成，新安装目录：'+str(target))
    print('旧目录留作回退备份，不再用于后台启动：'+str(source))
    print('确认新位置正常后可手动删除旧目录；请勿再运行旧目录的安装脚本。')
    new_manager.status()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',required=True,type=Path);p.add_argument('--target',type=Path,default=Path.home()/'Program/FamilyAssetDashboard');p.add_argument('--payload',required=True,type=Path);p.add_argument('--manifest',required=True,type=Path);a=p.parse_args()
    if sys.platform!='darwin':raise SystemExit('请在原来运行栖家的 MacBook 上执行迁移。')
    try:migrate(a.source,a.target,a.payload,a.manifest)
    except (OSError,ValueError,RuntimeError,subprocess.CalledProcessError) as e:
        if isinstance(e,subprocess.CalledProcessError):raise SystemExit('依赖安装或系统后台操作失败，原目录未删除。')
        raise SystemExit(str(e))
