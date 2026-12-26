import concurrent.futures, hashlib, json, pathlib, urllib.parse, urllib.request, zipfile, time

root = pathlib.Path(__file__).resolve().parent
game = root.parent / 'Meridian-Prism/.minecraft'
m = json.loads((game/'.meridian-updater/state.json').read_bytes())
def get(url):
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Zama47/Meridian-Prism/1.0'}),timeout=15) as response:
                return response.read()
        except OSError:
            if i==3: raise
            time.sleep(i+1)

mods = m['mods']
ids = [r['source'].split('/')[-1] for r in mods.values() if 'modrinth.com/' in r['source']]
versions = {}
for i in range(0,len(ids),40):
    for v in json.loads(get('https://api.modrinth.com/v2/versions?'+urllib.parse.urlencode({'ids':json.dumps(ids[i:i+40])}))):
        versions[v['id']] = v

def entry(name):
    row = mods[name]
    source = row['source']
    key = source.split('/')[-1]
    if 'curseforge.com/' in source:
        url = f'https://mediafilez.forgecdn.net/files/{key[:-3]}/{int(key[-3:])}/'+urllib.parse.quote(name)
    else:
        version = versions[key]
        assert version['project_id']==source.split('/')[-3]
        url, = [f['url'] for f in version['files'] if f['hashes']['sha512']==row['sha512'] and f['filename']==name]
        assert url.startswith('https://cdn.modrinth.com/')
    data = get(url)
    assert hashlib.sha512(data).hexdigest()==row['sha512'], name
    return dict(path='mods/'+name,hashes=dict(sha512=row['sha512'],sha1=hashlib.sha1(data).hexdigest()),downloads=[url],fileSize=len(data))

with concurrent.futures.ThreadPoolExecutor(8) as pool:
    files = list(pool.map(entry,[n for n in mods if 'mods/'+n not in m['files']]))
index = dict(formatVersion=1,game='minecraft',versionId=m['tag'],name='Meridian',files=files,dependencies={'minecraft':m['minecraft'],'neoforge':m['neoforge']})
with zipfile.ZipFile(root/'Meridian.mrpack','w',zipfile.ZIP_DEFLATED) as z:
    z.writestr('modrinth.index.json',json.dumps(index,indent=2))
    for path,h in m['files'].items():
        data=(game/path).read_bytes()
        assert hashlib.sha512(data).hexdigest()==h
        z.writestr('overrides/'+path,data)
    z.writestr('overrides/options.txt','lang:ru_ru\nresourcePacks:["vanilla","mod_resources","moonlight:merged_pack","file/Meridian-RU"]\n')
print(len(files),'downloads checked',len(m['files']),'overrides checked')
