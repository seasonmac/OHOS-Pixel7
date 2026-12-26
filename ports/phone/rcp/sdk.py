from pathlib import Path
p=next(Path("sdk/23/ets/build-tools/ets-loader/lib").rglob("ark_utils.js"))
s=p.read_text()
key="const c=a.moduleRequest;return r.test(c.trim())?"
value='const c=a.moduleRequest;if(c==="@hms.collaboration.rcp")return "@hms:collaboration.rcp";return r.test(c.trim())?'
if value not in s:
 assert s.count(key)==1
 p.write_text(s.replace(key,value))
