from pathlib import Path
import re,zipfile,json
with zipfile.ZipFile('test.hap') as z:
 assert b'@hms:collaboration.rcp' in z.read('ets/modules.abc')
 assert not any(n.endswith(('.so','rcp.abc')) for n in z.namelist())
 assert [x['name'] for x in json.loads(z.read('module.json'))['module']['requestPermissions']]==['ohos.permission.INTERNET']
read=Path('readback.log').read_text()
assert read.split()[:3]==['true']*3
assert '/system/etc/abc ' not in read
assert Path('image.log').read_text().split()[-1] in read
assert '3464ace5c544a5bf88fd54220bb9312548fd988a221609a95c2e0ab0e447ea88' in read
for row in Path('SHA256SUMS').read_text().splitlines():assert row.split()[0] in read
expect=set('session GET+headers+JSON POST+UTF8 range206 binaryJSON interceptor PUT HEAD DELETE timeout 404 cancel reuse close'.split())
pids=set()
for i in range(1,4):
 text=Path('boot'+str(i)+'.log').read_text()
 pids.add(re.search('pid=(\\d+)',text)[1])
 assert set(re.findall(r'PantherRCP: PASS (\S+)',text))==expect
 for item in ['Module:collaboration.rcp','libhttp.z.so','cap=true','TLS status=200','PantherRCP: DONE']:assert item in text,(i,item)
assert len(pids)==3
print('Verified image, HAP import, 3 PIDs, 42 checks and 3 HTTPS responses.')
