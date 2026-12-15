from pathlib import Path
import shutil
k=Path('src')
oh=Path('../openharmony/kernel/linux/linux-6.6')
assert 'SUBLEVEL = 162\n' in (k/'Makefile').read_text()
def change(name,old,new):
    f=k/name
    s=f.read_text()
    assert s.count(old)==1,(name,old)
    f.write_text(s.replace(old,new))
def fragment(name,start,end):
    s=(oh/name).read_text()
    i=s.index(start)
    return s[i:s.index(end,i)]
shutil.copytree(oh/'drivers/accesstokenid',k/'drivers/accesstokenid')
with (k/'drivers/Makefile').open('a') as f:
    f.write('\nobj-$(CONFIG_ACCESS_TOKENID) += accesstokenid/\n')
with (k/'drivers/Kconfig').open('a') as f:
    f.write('\nsource "drivers/accesstokenid/Kconfig"\nconfig BINDER_SENDER_INFO\n\tbool\n\tdefault y if ACCESS_TOKENID && ANDROID_BINDER_IPC\n')
old='\tANDROID_KABI_RESERVE(7);\n\tANDROID_KABI_RESERVE(8);'
change('include/linux/sched.h',old,'#ifdef CONFIG_ACCESS_TOKENID\n\tANDROID_KABI_USE(7, u64 token);\n\tANDROID_KABI_USE(8, u64 ftoken);\n#else\n'+old+'\n#endif')
u='include/uapi/linux/android/binder.h'
change(u,'#define BINDER_WRITE_READ',fragment(u,'struct binder_feature_set {','#define BINDER_WRITE_READ')+fragment(u,'#define BINDER_FEATURE_SET','/*\n * NOTE:')+'#define BINDER_WRITE_READ')
h='drivers/android/binder_internal.h'
for struct,fields in [('binder_thread','struct access_token tokens;\n\tu64 sender_pid_nr;'),('binder_transaction','u64 sender_tokenid;\n\tu64 first_tokenid;')]:
    s=(k/h).read_text()
    start=s.index('struct '+struct+' {')
    old=s[start:s.index('\n};',start)]
    change(h,old,old+'\n#ifdef CONFIG_ACCESS_TOKENID\n\t'+fields+'\n#endif')
b='drivers/android/binder.c'
mark='#include "binder_internal.h"'
change(b,mark,mark+'\n\n'+fragment(b,'#ifdef CONFIG_ACCESS_TOKENID','#define BINDER_CURRENT_FEATURE_SET')+next(l for l in (oh/b).read_text().splitlines() if l.startswith('#define BINDER_CURRENT_FEATURE_SET'))+'\n')
mark='\tt->sender_euid = task_euid(proc->tsk);'
change(b,mark,mark+'\n'+fragment(b,'#ifdef CONFIG_ACCESS_TOKENID\n\tt->sender_tokenid','#endif')+'#endif')
for anchor,value in [('\t\t\t\ttask_tgid_nr_ns(sender,\n\t\t\t\t\t\ttask_active_pid_ns(current));','task_tgid_nr(sender)'),('\t\t\ttrd->sender_pid = 0;','0')]:
    change(b,anchor,anchor+'\n#ifdef CONFIG_BINDER_SENDER_INFO\n\t\t\tbinder_inner_proc_lock(thread->proc);\n\t\t\tthread->sender_pid_nr = '+value+';\n\t\t\tbinder_inner_proc_unlock(thread->proc);\n#endif')
mark='\t\tt->buffer->allow_user_free = 1;'
change(b,mark,mark+'\n'+fragment(b,'#ifdef CONFIG_ACCESS_TOKENID\n\t\tbinder_inner_proc_lock(thread->proc);\n\t\tthread->tokens.sender_tokenid','\t\tbinder_inner_proc_unlock(thread->proc);').rstrip()+'\n\t\tbinder_inner_proc_unlock(thread->proc);\n#endif')
mark='\tcase BINDER_VERSION: {'
change(b,mark,fragment(b,'\tcase BINDER_FEATURE_SET: {','\tdefault:')+mark)
uid=next(l for l in (oh/'include/linux/uidgid.h').read_text().splitlines() if l.startswith('#define NWEBSPAWN_UID '))
change('drivers/accesstokenid/access_tokenid.c','#define MAX_NODE_NUM',uid+'\n#define MAX_NODE_NUM')
