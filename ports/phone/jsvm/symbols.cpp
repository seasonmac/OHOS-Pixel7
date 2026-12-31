#include <cstdio>
#include <dlfcn.h>
int main(){
 void *h=dlopen("libjsvm.so",RTLD_NOW);if(!h){puts(dlerror());return 1;}
 char name[256];int found=0,total=0;
 while(scanf("%255s",name)==1){
 ++total;Dl_info info{};
 auto p=dlsym(h,name);
 if(p&&dladdr(p,&info)&&info.dli_fname){printf("%s %s\n",name,info.dli_fname);++found;}
 }
 printf("resolved=%d total=%d\n",found,total);return found!=100||total!=100;
}
