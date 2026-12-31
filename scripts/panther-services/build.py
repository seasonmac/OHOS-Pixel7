"""Run in out/panther with an isolated work directory directly below it."""
from pathlib import Path as P
import hashlib
import os
import re
import shutil
import subprocess
import sys

work = P(sys.argv[1]).resolve()
if (work.parent != P.cwd() or not work.is_dir()
        or not re.fullmatch(r"fix(?:1706|1806)\.[A-Za-z0-9]+", work.name)):
    raise SystemExit("Use mktemp -d in out/panther as described in README.md")
w = work.name
root = P('../..')
port = work
src = work/'src'
# The two profiles share the W85 controller and the 0018 Wi-Fi adaptation.
runtime = w.startswith('fix1806.')
selected = ('0018-', '0019-', '0020-', '0021-', '0022-', '0023-') if runtime else (
    '0015-', '0016-', '0017-', '0018-')
copied = set()
applied = []
for line in (port/'patches/series').read_text().splitlines():
    project, patch = line.split()
    if not patch.startswith(selected):
        continue
    applied.append(patch[:5])
    file = port/'patches'/patch
    for path in re.findall(r'^--- a/(.*)$',file.read_text(),re.M):
        dst = src/project/path
        dst.parent.mkdir(parents=True,exist_ok=True)
        if dst not in copied:
            shutil.copy(root/project/path,dst)
            copied.add(dst)
    subprocess.run(['git','apply','--no-index',file],cwd=src/project,check=True)
if tuple(applied) != selected:
    raise SystemExit("Missing or out-of-order patches")
env = dict(os.environ)
env['PATH'] = str((root/'prebuilts/python/linux-x86/current/bin').resolve())+':'+env['PATH']
def build(file):
    subprocess.run([root/'prebuilts/build-tools/linux-x86/bin/ninja','-j8','-k0','-f',work/file],check=True,env=env)
tools = P('toolchain.ninja').read_text()
rules = re.findall(r'^rule (?:cxx|cc|link|solink|alink)\n(?:  .*\n)+',tools,re.M)
assert len(rules)==5
main = 'pool build_toolchain_link_pool\n  depth = 2\nbuilddir = '+w+'/sys\n'+''.join(rules)
def read(n):
    return next(P('obj/foundation').glob(n)).read_text()
def write(n,s):
    global main
    path=work/(n+'.ninja')
    path.write_text(s)
    main+='subninja '+str(path.relative_to(P.cwd()))+'\n'
wifi='communication/wifi/wifi/services/wifi_standard/wifi_framework/wifi_manage/'
def compile_unit(cc,unit):
    obj,rule,old=re.search(r'^build (\S+/'+unit+r'\.o): (cxx|cc) (\S+)',cc,re.M).groups()
    dest=w+'/'+unit+'.o'
    override=w+'/src/foundation/'+wifi
    flags=cc.split('build ')[0].replace('include_dirs = ',f'include_dirs = -I{override} -I{P(old).parent} ')
    write(unit,flags+f'build {dest}: {rule} '+old.replace('../../',w+'/src/')+'\n')
    return obj,dest
def link(ld,units,static=False):
    rule='alink' if static else ('link' if ': link ' in ld else 'solink')
    line=next(l for l in ld.splitlines() if ': '+rule+' ' in l)
    name=line.split()[1].rstrip(':')
    inputs=line.split(': '+rule+' ')[1].split(' |')[0]
    for obj,dest in units:
        assert obj in inputs.split(),obj
        inputs=inputs.replace(obj,dest)
    args=ld.split(line,1)[1].split('\nbuild ')[0]
    args=re.sub(r'  output_dir = .*','  output_dir = '+w+'/bin',args).replace('cache-dir=thinlto-cache','cache-dir='+w+'/cache')
    dest=w+'/bin/'+P(name).name
    flags=ld.split('build ')[0]
    write(P(name).name,flags+'build '+dest+('' if static else (' exe.unstripped/' if rule=='link' else ' lib.unstripped/')+dest)+': '+rule+' '+inputs+args+'\n')
    return name,dest
if runtime:
    for path, units in [
        ('base/startup/init/ueventd/ueventd',['ueventd_main']),
        ('base/usb/usb_manager/services/usbservice',['usb_service']),
        ('drivers/peripheral/battery/interfaces/hdi_service/libbattery_interface_service_2.0',['power_supply_provider']),
        ('foundation/communication/dsoftbus/core/frame/softbus_server',['auth_deviceprofile','lnn_decision_db','lnn_boot_event_monitor','lnn_ohos_account','lnn_init_monitor'])]:
        n=P('obj/'+path+'.ninja').read_text()
        link(n,[compile_unit(n,u) for u in units])
else:
    for path,unit in [('multimedia/media_library/frameworks/innerkitsimpl/medialibrary_data_extension/medialibrary_data_extension','background_cloud_file_processor'),('filemanagement/storage_service/services/storage_daemon/storage_common_utils','memory_reclaim_manager'),('bundlemanager/bundle_framework/interfaces/inner_api/bundlemgr_extension/bundlemgr_extension','bms_extension_data_mgr')]:
        n=read(path+'.ninja')
        link(n,[compile_unit(n,unit)])
assert hashlib.sha256(P('codex-w85/libwifi_manager_service.z.so').read_bytes()).hexdigest()=='5cbfcd6f63e73c65b97bd5fd84deb76a08489fa6305de2e566043f6a788d195d'
common=read(wifi+'wifi_common/wifi_common_service.ninja')
archives=[link(common,[compile_unit(common,u) for u in (['wifi_netlink'] if runtime else []) + ['wifi_chr_adapter','wifi_sensor_scene','wifi_internal_event_dispatcher']],True)]
for path,unit in [('wifi_sta/wifi_sta_service','sta_state_machine'),('wifi_self_cure/wifi_self_cure','self_cure_state_machine')]:
    cc=read(wifi+path+'.ninja')
    archives.append(link(cc,[compile_unit(cc,unit)],True))
stat=read(wifi+'wifi_manager_service_static.ninja')
ld=P('codex-w85/trial.ninja').read_text()
ld=ld[ld.index('root_out_dir = codex-w85'):]
ld=ld.replace('codex-w85/lib.unstripped/', './lib.unstripped/').replace('codex-w85/cache', w+'/cache').replace('root_out_dir = codex-w85', 'root_out_dir = .')
link(ld,archives+[compile_unit(stat,x) for x in (['wifi_sta_manager'] if runtime else []) + ['wifi_service_manager','wifi_service_scheduler','wifi_manager']])
(work/'system.ninja').write_text(main)
build('system.ninja')
