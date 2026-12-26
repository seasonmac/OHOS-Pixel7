#include <initializer_list>
#include <ark_runtime/jsvm.h>
#include <cstdio>
#include <cstring>
#include <dlfcn.h>
#define CHECK(x) do {printf("%s\n",#x);auto rc=OH_JSVM_##x;if(rc!=JSVM_OK){printf("failed %s %d\n",#x,rc);return __LINE__;}}while(0)
static JSVM_Value answer(JSVM_Env e,JSVM_CallbackInfo){JSVM_Value a=nullptr;OH_JSVM_CreateInt32(e,40,&a);return a;}
extern "C" int probe(){
 JSVM_InitOptions init{};CHECK(Init(&init));
 for(int i=0;i<3;i++){
 JSVM_VM v;JSVM_CreateVMOptions opt{};JSVM_VMScope vs;JSVM_Env e;JSVM_EnvScope es;JSVM_HandleScope hs;
 CHECK(CreateVM(&opt,&v));CHECK(OpenVMScope(v,&vs));CHECK(CreateEnv(v,0,nullptr,&e));CHECK(OpenEnvScope(e,&es));CHECK(OpenHandleScope(e,&hs));
 JSVM_Value text,fn,global,result;JSVM_Script script;bool rejected=false;
 JSVM_CallbackStruct cb{answer,nullptr};CHECK(CreateFunction(e,"nativeAnswer",12,&cb,&fn));
 CHECK(GetGlobal(e,&global));CHECK(SetNamedProperty(e,global,"nativeAnswer",fn));
 const char *code="(()=>nativeAnswer()+[1,1].reduce((x,y)=>x+y))()";
 CHECK(CreateStringUtf8(e,code,strlen(code),&text));CHECK(CompileScript(e,text,nullptr,0,false,&rejected,&script));CHECK(RunScript(e,script,&result));
 int32_t n=0;CHECK(GetValueInt32(e,result,&n));if(n!=42)return 99;
 CHECK(CloseHandleScope(e,hs));CHECK(CloseEnvScope(e,es));CHECK(DestroyEnv(e));CHECK(CloseVMScope(v,vs));CHECK(DestroyVM(v));
 printf("round=%d result=%d destroyed\n",i+1,n);
 }
 return 0;
}
#ifndef HAP
#include <signal.h>
#include <ucontext.h>
#include <unistd.h>
static void crash(int,siginfo_t* si,void* p){auto &ctx=((ucontext_t*)p)->uc_mcontext;for(auto ptr:{ctx.pc,ctx.regs[30]}){Dl_info d{};dladdr((void*)ptr,&d);printf("addr=%p %s + %lx %s\n",si->si_addr,d.dli_fname,(long)ptr-(long)d.dli_fbase,d.dli_sname);} _exit(139);}
int main(){struct sigaction sa{};sa.sa_flags=SA_SIGINFO;sa.sa_sigaction=crash;sigaction(SIGSEGV,&sa,nullptr);setbuf(stdout,nullptr);return probe();}
#endif
