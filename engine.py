from pathlib import Path
import os, sys, json, hashlib, subprocess, shutil, uuid, zipfile, time, re, tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests
from minecraft_launcher_lib import command, runtime
from minecraft_launcher_lib._helper import parse_rule_list

base=Path(os.environ['LOCALAPPDATA'])/'MeridianLauncher'
game=base/'game'
prism=Path(os.environ['APPDATA'])/'PrismLauncher'
pack_repo='Kwerd-u/meridian-modpack'
fallback_tag='v1.0.2-full'
version='neoforge-21.1.268'
hidden=subprocess.CREATE_NO_WINDOW
say=print
manifest_cache=base/'release.json'
archive_cache=base/'archive.zip'
state_file=game/'.meridian-updater'/'state.json'
default_options='resourcePacks:["file/Meridian-RU"]\r\nlang:ru_ru\r\n'
UA='Zama47/MeridianLauncher/2.0'
TAG=re.compile(r'v\d+\.\d+\.\d+-full\Z')
SHA512=re.compile(r'[0-9a-f]{128}\Z')
MANIFEST_ASSETS=('meridian-client-manifest.json','meridian-full-manifest.json')
MANAGED_ROOTS=('config','defaultconfigs','kubejs','mods','resourcepacks')

def ok(p,h):
    if not p.is_file(): return False
    with p.open('rb') as f:
        return hashlib.file_digest(f,{40:'sha1',64:'sha256',128:'sha512'}[len(h)]).hexdigest()==h

def sha512_bytes(data):
    return hashlib.sha512(data).hexdigest()

def sha512_file(p):
    h=hashlib.sha512()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()

def fetch(p,url,h,cache=None):
    if ok(p,h): return
    p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix(p.suffix+'.part')
    if cache and ok(cache,h):
        shutil.copyfile(cache,tmp)
    else:
        for i in range(4):
            try:
                with requests.get(url,stream=True,timeout=(10,30),headers={'User-Agent':'Zama47/MeridianLauncher/1.0'}) as r:
                    r.raise_for_status()
                    with tmp.open('wb') as out:
                        for chunk in r.iter_content(131072): out.write(chunk)
                if not ok(tmp,h): raise ValueError('Не совпала контрольная сумма')
                break
            except Exception as e:
                if i==3: raise RuntimeError(f'{p.name}: {e}') from e
                time.sleep(i+1)
    tmp.replace(p)

def batch(title,tasks):
    say(title)
    with ThreadPoolExecutor(8) as pool:
        jobs=[pool.submit(fetch,*args) for args in tasks]
        for i,j in enumerate(as_completed(jobs),1):
            j.result()
            if i%max(1,len(jobs)//100)==0 or i==len(jobs): say(f'{title}  ·  {i} / {len(jobs)}')

class OfflineError(RuntimeError):
    pass

def safe_rel(name):
    if not isinstance(name,str) or not name or '\\' in name or any(c in name for c in ':<>|?*"') or any(ord(c)<32 for c in name) or name.startswith('/'):
        raise ValueError(f'Некорректный путь в манифесте: {name!r}')
    parts=name.split('/')
    if any(p in ('','.','..') or p.endswith((' ','.')) for p in parts):
        raise ValueError(f'Некорректный путь в манифесте: {name!r}')
    if any(re.match(r'(?i)^(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)',p) for p in parts):
        raise ValueError(f'Недопустимый путь Windows: {name!r}')
    return name

def managed_name(name):
    safe_rel(name)
    if name=='icon.png': return True
    return name.split('/',1)[0] in MANAGED_ROOTS and '/' in name

def target(rel):
    safe_rel(rel)
    p=game.joinpath(*rel.split('/'))
    if not p.resolve().is_relative_to(game.resolve()):
        raise ValueError(f'Путь вне папки игры: {rel}')
    return p

def validate_manifest(m):
    if not isinstance(m,dict) or m.get('schema')!=1 or not TAG.fullmatch(str(m.get('tag',''))):
        raise ValueError('Некорректный манифест полного комплекта Meridian')
    if m.get('minecraft')!='1.21.1' or m.get('neoforge')!='21.1.268' or m.get('java')!=21:
        raise ValueError('Манифест сборки не подходит для Minecraft 1.21.1 / NeoForge 21.1.268 / Java 21')
    archive=m.get('archive')
    if not isinstance(archive,str) or '/' in archive or '\\' in archive or not archive.endswith('.zip') or not safe_rel(archive):
        raise ValueError('Некорректное имя архива в манифесте')
    if not SHA512.fullmatch(str(m.get('sha512',''))):
        raise ValueError('Некорректная SHA-512 архива в манифесте')
    files=m.get('files')
    if not isinstance(files,dict) or not files:
        raise ValueError('Пустой манифест полного комплекта Meridian')
    seen=set()
    for name,h in files.items():
        if not isinstance(name,str) or not SHA512.fullmatch(str(h)) or name.casefold() in seen or not managed_name(name):
            raise ValueError(f'Некорректный файл в манифесте: {name}')
        seen.add(name.casefold())
    return m

def parse_tag(tag):
    return tuple(map(int,tag[1:].split('-',1)[0].split('.')))

def _atomic_write_text(path,text):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix=path.name+'.',suffix='.tmp')
    try:
        with os.fdopen(fd,'w',encoding='utf-8',newline='') as f: f.write(text)
        os.replace(tmp,path)
    finally:
        Path(tmp).unlink(missing_ok=True)

def _copy_atomic(src,dst):
    dst.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=dst.parent,prefix=dst.name+'.',suffix='.tmp')
    os.close(fd)
    try:
        shutil.copyfile(src,tmp)
        os.replace(tmp,dst)
    finally:
        Path(tmp).unlink(missing_ok=True)

def _get_public(url,timeout=(10,30)):
    try:
        r=requests.get(url,headers={'User-Agent':UA,'Accept':'application/octet-stream'},timeout=timeout)
    except requests.RequestException as exc:
        raise OfflineError(f'GitHub недоступен: {exc}') from exc
    if r.status_code==404: return None
    try: r.raise_for_status()
    except requests.RequestException as exc: raise RuntimeError(f'GitHub вернул ошибку {r.status_code}') from exc
    return r

def _download(url,dest,expected=None,label=None,timeout=(15,90),retries=4):
    dest.parent.mkdir(parents=True,exist_ok=True)
    tmp=dest.with_name(dest.name+'.part')
    last=None
    for i in range(retries):
        try:
            with requests.get(url,headers={'User-Agent':UA,'Accept':'application/octet-stream'},stream=True,timeout=timeout) as r:
                r.raise_for_status()
                total=int(r.headers.get('content-length') or 0)
                done=0; last_pct=-1
                with tmp.open('wb') as out:
                    for chunk in r.iter_content(131072):
                        if not chunk: continue
                        out.write(chunk); done+=len(chunk)
                        if label and total:
                            pct=int(done*100/total)
                            if pct//10!=last_pct//10 or pct==100:
                                say(f'{label} · {pct}%'); last_pct=pct
            if expected and sha512_file(tmp)!=expected: raise ValueError('Не совпала контрольная сумма SHA-512')
            tmp.replace(dest)
            return dest
        except Exception as exc:
            last=exc; tmp.unlink(missing_ok=True)
            if i==retries-1:
                if isinstance(exc,requests.RequestException): raise OfflineError(f'Не удалось скачать {label or dest.name}: {exc}') from exc
                raise RuntimeError(f'{label or dest.name}: {exc}') from exc
            time.sleep(i+1)
    raise RuntimeError(str(last))

def latest_full_tag():
    try:
        r=requests.get(f'https://api.github.com/repos/{pack_repo}/releases?per_page=30',headers={'User-Agent':UA,'Accept':'application/vnd.github+json'},timeout=(10,30))
    except requests.RequestException:
        return None
    if r.status_code!=200: return None
    try: releases=r.json()
    except ValueError: return None
    for rel in releases:
        if not isinstance(rel,dict) or rel.get('draft'): continue
        tag=str(rel.get('tag_name',''))
        assets={a.get('name') for a in rel.get('assets',[]) if isinstance(a,dict)}
        if TAG.fullmatch(tag) and any(a in assets for a in MANIFEST_ASSETS):
            return tag
    return None

def _normalize_manifest(raw,kind):
    files=raw.get('files') if isinstance(raw,dict) else None
    if kind=='full':
        if not isinstance(files,dict): raise ValueError('Некорректный манифест полного комплекта Meridian')
        normalized={}
        for name,h in files.items():
            if not isinstance(name,str): raise ValueError('Некорректный путь в манифесте')
            if name.startswith('.minecraft/'):
                rel=name[11:]
                if managed_name(rel): normalized[rel]=h
            elif managed_name(name):
                normalized[name]=h
        raw=dict(raw); raw['files']=normalized; raw['_prefix']='.minecraft/'
    else:
        raw=dict(raw); raw['_prefix']=''
    return validate_manifest(raw)

def fetch_manifest():
    tag=None
    tag=latest_full_tag()
    candidates=[tag] if tag else []
    if fallback_tag not in candidates: candidates.append(fallback_tag)
    last_error=None
    for candidate in candidates:
        for asset in MANIFEST_ASSETS:
            url=f'https://github.com/{pack_repo}/releases/download/{candidate}/{asset}'
            try:
                r=_get_public(url)
            except OfflineError as exc:
                last_error=exc; continue
            if r is None: continue
            try: raw=r.json()
            except ValueError as exc:
                last_error=exc; continue
            try:
                m=_normalize_manifest(raw,'full' if asset=='meridian-full-manifest.json' else 'client')
                if m['tag']!=candidate: last_error=ValueError('Тег манифеста не совпадает с релизом'); continue
                return m
            except ValueError as exc:
                last_error=exc; continue
    if isinstance(last_error,OfflineError): raise last_error
    raise RuntimeError('Не удалось найти подходящий манифест Meridian в релизах Kwerd-u'+(f': {last_error}' if last_error else ''))

def cached_release():
    try:
        if not manifest_cache.is_file() or not archive_cache.is_file(): return None
        m=validate_manifest(json.loads(manifest_cache.read_text(encoding='utf-8')))
        if sha512_file(archive_cache)!=m['sha512']: return None
        return m['tag'],m
    except (OSError,ValueError): return None

def has_offline_archive():
    return cached_release() is not None

def sync_pack():
    try:
        m=fetch_manifest()
    except OfflineError:
        cached=cached_release()
        if cached:
            say(f'GitHub недоступен · используется сохранённая сборка {cached[0]}')
            return cached[1]
        raise
    base.mkdir(parents=True,exist_ok=True)
    if not (archive_cache.is_file() and sha512_file(archive_cache)==m['sha512']):
        url=f"https://github.com/{pack_repo}/releases/download/{m['tag']}/{m['archive']}"
        say(f'Загрузка сборки Meridian {m["tag"]}')
        _download(url,archive_cache,m['sha512'],label=f'Сборка Meridian {m["tag"]}')
    _atomic_write_text(manifest_cache,json.dumps(m,ensure_ascii=False))
    return m

def read_state():
    try:
        if state_file.is_file():
            return validate_manifest(json.loads(state_file.read_text(encoding='utf-8')))
    except (OSError,ValueError): pass
    return None

def write_state(m):
    _atomic_write_text(state_file,json.dumps(m,ensure_ascii=False))

def ensure_options():
    p=game/'options.txt'
    if not p.is_file(): _atomic_write_text(p,default_options)

def update_files(m):
    old_m=read_state()
    pack_version=parse_tag(m['tag'])
    if old_m:
        old_version=parse_tag(old_m['tag'])
        if pack_version<old_version or (pack_version==old_version and old_m!=m):
            raise RuntimeError(f'Отказ от понижения или подмены уже установленной версии {old_m["tag"]}.')
    expected=dict(m['files'])
    previous={} if old_m is None else dict(old_m['files'])
    obsolete={k for k in previous if k not in expected}
    removable=set(); preserved=[]
    for k in sorted(obsolete):
        p=target(k)
        if not p.is_file(): continue
        if sha512_file(p)==previous[k]: removable.add(k)
        else: preserved.append(k)
    if preserved:
        say('Сохранены изменённые пользователем файлы: '+', '.join(preserved))
    changed=[]
    for k,h in expected.items():
        p=target(k)
        if not (p.is_file() and sha512_file(p)==h): changed.append(k)
    if not changed and not removable:
        if old_m!=m: write_state(m)
        ensure_options()
        say(f'Сборка Meridian {m["tag"]} · файлы актуальны')
        return 0
    say(f'Сборка Meridian {m["tag"]} · обновление файлов: {len(changed)}')
    with tempfile.TemporaryDirectory(dir=base,prefix='stage-') as tmp:
        stage=Path(tmp)
        prefix=m.get('_prefix','')
        with zipfile.ZipFile(archive_cache) as z:
            infos=[i for i in z.infolist() if not i.is_dir()]
            names=[i.filename for i in infos]
            expected_members={prefix+k for k in m['files']}
            if len(names)!=len(set(names)) or (prefix=='' and set(names)!=expected_members) or (prefix!='' and not expected_members<=set(names)):
                raise RuntimeError('Состав архива сборки не совпадает с манифестом.')
            if sum(i.file_size for i in infos)>2*1024*1024*1024:
                raise RuntimeError('Архив сборки слишком большой.')
            for k in changed:
                data=z.read(prefix+k)
                if sha512_bytes(data)!=m['files'][k]:
                    raise RuntimeError(f'Не совпала контрольная сумма файла сборки: {k}')
                sp=stage.joinpath(*k.split('/'))
                sp.parent.mkdir(parents=True,exist_ok=True)
                sp.write_bytes(data)
        backup_root=game/'.meridian-updater'/'backups'/uuid.uuid4().hex
        backed=set(); written=[]
        try:
            for k in sorted(set(changed)|removable):
                p=target(k)
                if p.exists():
                    b=backup_root.joinpath(*k.split('/'))
                    b.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copy2(p,b); backed.add(k)
            for k in sorted(changed):
                _copy_atomic(stage.joinpath(*k.split('/')),target(k))
                written.append(k)
            for k in sorted(removable):
                p=target(k)
                if p.exists():
                    p.unlink(); written.append(k)
            ensure_options()
            write_state(m)
        except BaseException:
            for k in reversed(written):
                p=target(k)
                if k in backed: _copy_atomic(backup_root.joinpath(*k.split('/')),p)
                else: p.unlink(missing_ok=True)
            raise
    if removable:
        say(f'Обновлено файлов: {len(changed)}, удалено устаревших: {len(removable)}')
    else:
        say(f'Обновлено файлов: {len(changed)}')
    return len(changed)+len(removable)

def engine():
    game.mkdir(exist_ok=True,parents=True)
    java=prism/'java/java-runtime-delta/bin/java.exe'
    if not java.exists():
        java=base/'runtime/java-runtime-delta/windows-x64/java-runtime-delta/bin/java.exe'
        if not (base/'java.ready').exists() or not java.exists():
            say('Установка Java 21')
            runtime.install_jvm_runtime('java-runtime-delta',base,{'setProgress':lambda n:say(f'Java 21 · {n}')},max_workers=8)
            java=Path(runtime.get_executable_path('java-runtime-delta',base))
            (base/'java.ready').touch()
    v=game/'versions/1.21.1/1.21.1.json'
    h='467f556e32880aa59b8eb2d209e83d96202cf94a'
    fetch(v,f'https://piston-meta.mojang.com/v1/packages/{h}/1.21.1.json',h)
    data=json.loads(v.read_bytes())
    client=data['downloads']['client']
    fetch(v.with_suffix('.jar'),client['url'],client['sha1'],prism/'libraries/com/mojang/minecraft/1.21.1/minecraft-1.21.1-client.jar')
    index=data['assetIndex']
    a=Path('assets/indexes/17.json')
    fetch(game/a,index['url'],index['sha1'],prism/a)
    hashes={o['hash'] for o in json.loads((game/a).read_bytes())['objects'].values()}
    batch('Ресурсы Minecraft',[(game/'assets/objects'/h[:2]/h,'https://resources.download.minecraft.net/'+h[:2]+'/'+h,h,prism/'assets/objects'/h[:2]/h) for h in hashes])
    libs=[]
    for lib in data['libraries']:
        if 'rules' in lib and not parse_rule_list(lib['rules'],{}): continue
        art=lib['downloads']['artifact']
        p=Path('libraries')/art['path']
        libs.append((game/p,art['url'],art['sha1'],prism/p))
    batch('Библиотеки',libs)
    marker=base/'neo.ready'
    if not marker.exists() or not (game/'versions'/version/(version+'.json')).exists():
        say('Установка NeoForge 21.1.268')
        path='net/neoforged/neoforge/21.1.268/'+version+'-installer.jar'
        installer=base/'installer.jar'
        fetch(installer,'https://maven.neoforged.net/releases/'+path,'6e9da1f350ab34b303ebdec2d446389bd176632d84b61f7ba52eb5a80086c8ff',prism/'libraries'/path)
        with zipfile.ZipFile(installer) as z:
            mapping=data['downloads']['client_mappings']
            mp=Path('libraries/net/minecraft/client/1.21.1-20240808.144430/client-1.21.1-20240808.144430-mappings.txt')
            fetch(game/mp,mapping['url'],mapping['sha1'],prism/mp)
            from minecraft_launcher_lib._helper import get_library_path
            def libpath(name): return get_library_path(name, str(game))
            profile=json.loads(z.read('install_profile.json'))
            tasks={}
            for fn in ('install_profile.json','version.json'):
                for lib in json.loads(z.read(fn))['libraries']:
                    art=lib.get('downloads',{}).get('artifact',{})
                    if art.get('sha1') and art.get('url','').startswith('https:'):
                        p=Path('libraries')/art['path']
                        tasks[p]=(game/p,art['url'],art['sha1'],prism/p)
            batch('NeoForge',tasks.values())
            dest=game/'versions'/version
            dest.mkdir(exist_ok=True)
            (dest/(version+'.json')).write_bytes(z.read('version.json'))
            (base/'client.lzma').write_bytes(z.read('data/client.lzma'))
        variables={k:libpath(val['client'][1:-1]) for k,val in profile['data'].items() if val['client'].startswith('[')}
        variables.update(MINECRAFT_JAR=str(v.with_suffix('.jar')),BINPATCH=str(base/'client.lzma'))
        def resolve(s):
            if s.startswith('['):return libpath(s[1:-1])
            return s.format(**variables)
        with (base/'installer.log').open('w') as log:
            for step in profile['processors']:
                if 'client' not in step.get('sides',['client']) or 'DOWNLOAD_MOJMAPS' in step['args']:continue
                say('NeoForge · '+step['jar'].split(':')[1])
                with zipfile.ZipFile(libpath(step['jar'])) as jar:
                    main=re.search(rb'Main-Class: ([^\r\n]+)',jar.read('META-INF/MANIFEST.MF'))[1].decode()
                cp=os.pathsep.join(map(libpath,[step['jar']]+step['classpath']))
                subprocess.run([java,'-cp',cp,main,*map(resolve,step['args'])],cwd=base,stdout=log,stderr=subprocess.STDOUT,creationflags=hidden,check=True,timeout=600)
        if not Path(variables['PATCHED']).is_file():raise RuntimeError('Не собран клиент NeoForge')
        marker.touch()
    return java

def install(nick,skin):
    m=sync_pack()
    say(f'Проверка файлов Meridian {m["tag"]}')
    update_files(m)
    csl=game/'mods/CustomSkinLoader_ForgeV3-14.27.jar'
    skinroot=game/'CustomSkinLoader'
    if skin:
        say('Установка локального скина')
        fetch(csl,'https://cdn.modrinth.com/data/idMHQ4n2/versions/w01oabna/'+csl.name,'8a335bf99c33c718cbe6001e742a01b1cecf21ecdbe094f9f91a3ca5c6ec100bab675569f3d46dd605bc95a31b368d1ac6206bfd0992a53a3c2da98463d224ea',base/csl.name)
        folder=skinroot/'LocalSkin/skins'
        folder.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(skin,folder/(nick+'.png'))
        cfg=skinroot/'CustomSkinLoader.json'
        if not cfg.exists():
            cfg.write_text(json.dumps({'loadlist':[{'name':'LocalSkin','type':'Legacy','skin':'LocalSkin/skins/{USERNAME}.png','model':'auto'}],'enableLocalProfileCache':False}))
    elif csl.exists():
        csl.replace(base/csl.name)

def launch(java,nick,ram):
    uid=uuid.UUID(bytes=hashlib.md5(('OfflinePlayer:'+nick).encode()).digest(),version=3)
    args=command.get_minecraft_command(version,game,dict(username=nick,uuid=uid.hex,token='0',executablePath=str(java),jvmArguments=['-Xms1G',f'-Xmx{ram}G','-Dfile.encoding=UTF-8']))
    args=[s.replace('$'+'{clientid}','0').replace('$'+'{auth_xuid}','0') for s in args]
    argfile=base/'launch.args'
    argfile.write_text('\n'.join('"'+s.replace('\\','/').replace('"','\\"')+'"' for s in args[1:]),encoding='mbcs')
    say('Minecraft запущен · дождитесь главного меню')
    with (base/'client.log').open('w') as log:
        proc=subprocess.run([java,'@'+str(argfile)],cwd=game,stdout=log,stderr=subprocess.STDOUT,creationflags=hidden)
    if proc.returncode: raise RuntimeError(f'Minecraft завершился с кодом {proc.returncode}. См. client.log')
