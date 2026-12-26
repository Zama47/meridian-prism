from pathlib import Path
import os, sys, json, hashlib, subprocess, shutil, uuid, zipfile, time, re
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests
from minecraft_launcher_lib import command, runtime
from minecraft_launcher_lib._helper import parse_rule_list

base=Path(os.environ['LOCALAPPDATA'])/'MeridianLauncher'
game=base/'game'
prism=Path(os.environ['APPDATA'])/'PrismLauncher'
pack=Path(__file__).with_name('Meridian.mrpack')
version='neoforge-21.1.268'
hidden=subprocess.CREATE_NO_WINDOW
say=print

def ok(p,h):
    if not p.is_file(): return False
    with p.open('rb') as f:
        return hashlib.file_digest(f,{40:'sha1',64:'sha256',128:'sha512'}[len(h)]).hexdigest()==h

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
    if not ok(pack,'ae9707dc5f5a6090c85b7a9d4c75aeef6020c4da27cc26c55ac751a614109b1f'):
        raise ValueError('Повреждён пакет Meridian')
    with zipfile.ZipFile(pack) as z:
        idx=json.loads(z.read('modrinth.index.json'))
        old=prism/'instances/Meridian-Prism/.minecraft'
        batch('Моды Meridian',[(game/f['path'],f['downloads'][0],f['hashes']['sha512'],old/f['path']) for f in idx['files']])
        for name in z.namelist():
            if name.startswith('overrides/'):
                p=game/name[10:]
                if not p.exists() or (p.suffix=='.jar' and p.read_bytes()!=z.read(name)):
                    p.parent.mkdir(parents=True,exist_ok=True)
                    p.write_bytes(z.read(name))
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


