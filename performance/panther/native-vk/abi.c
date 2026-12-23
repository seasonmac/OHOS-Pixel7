#define _GNU_SOURCE
#include <errno.h>
#include <string.h>
#include <semaphore.h>
#include <stdlib.h>
#include <stdio.h>
#include <stdarg.h>
#include <stdint.h>
#include <pthread.h>
#include <unistd.h>
#include <sys/socket.h>
#include <sys/ioctl.h>
#include <linux/dma-heap.h>
#include <fcntl.h>
#include <dlfcn.h>
_Static_assert(sizeof(pthread_mutex_t)==40 && sizeof(pthread_cond_t)==48,"size");
int *__errno(void){return &errno;}
int __register_atfork(void(*a)(void),void(*b)(void),void(*c)(void),void*d){return pthread_atfork(a,b,c);}
char *__gnu_strerror_r(int e,char *p,size_t n){return strerror_r(e,p,n)?strerror(e):p;}
struct cmsghdr *__cmsg_nxthdr(struct msghdr*m,struct cmsghdr*c){return CMSG_NXTHDR(m,c);}
char *__strncpy_chk2(char*d,const char*s,size_t n,size_t dn,size_t sn){
 if(n>dn||(sn<n&&!memchr(s,0,sn)))abort(); return strncpy(d,s,n);
}
int panther_sem_init(sem_t **p,int shared,unsigned v){
 if(shared){errno=ENOTSUP;return -1;} *p=malloc(sizeof(sem_t)); if(!*p)return -1;
 int r=sem_init(*p,0,v);if(r){free(*p);*p=0;}return r;
}
int panther_sem_destroy(sem_t **p){int r=sem_destroy(*p);if(!r){free(*p);*p=0;}return r;}
int panther_sem_wait(sem_t **p){return sem_wait(*p);}
int panther_sem_trywait(sem_t **p){return sem_trywait(*p);}
int panther_sem_timedwait(sem_t **p,const struct timespec*t){return sem_timedwait(*p,t);}
int panther_sem_post(sem_t **p){return sem_post(*p);}
long panther_sysconf(int n){
 switch(n){case 0x27:case 0x28:return getpagesize();case 0x60:return sysconf(_SC_NPROCESSORS_CONF);
 case 0x61:return sysconf(_SC_NPROCESSORS_ONLN);case 0x62:return sysconf(_SC_PHYS_PAGES);case 0x63:return sysconf(_SC_AVPHYS_PAGES);
 default:fprintf(stderr,"sysconf %x\n",n);errno=EINVAL;return -1;}
}
int __android_log_print(int pri,const char*t,const char*f,...){va_list ap;va_start(ap,f);int r=vfprintf(stderr,f,ap);va_end(ap);fputc('\n',stderr);return r;}
int __android_log_write(int pri,const char*t,const char*m){return fprintf(stderr,"%s\n",m);}
int property_get(const char*name,char*buf,const char*def){return strlcpy(buf,def?def:"",92);}
int property_get_bool(const char*n,int def){return def;}
void *__system_property_find(const char*n){return NULL;}
int __system_property_set(const char*n,const char*v){return -1;}
void __system_property_read_callback(void*p,void(*cb)(void*,const char*,const char*,uint32_t),void*c){cb(c,"","",0);}
int pixel_gpu_flags_mali_protected_tls_cache(void){return 0;}
void *android_load_sphal_library(const char *name,int flags){return name&&!strcmp(name,"mapper.pixel.so")?dlopen("libpanther_abi.so",RTLD_NOW):NULL;}
void *AServiceManager_checkService(const char*name){return NULL;}
char *_ZN4aidl7android8hardware8graphics9allocator10IAllocator10descriptorE="android.hardware.graphics.allocator.IAllocator";
void _ZN7android4base14CachedPropertyC1EPKc(void*p,const char*n){}
const char *_ZN7android4base14CachedProperty3GetEPb(void*p,_Bool*c){if(c)*c=0;return "";}
uint64_t atrace_get_enabled_tags(void){return 0;}
#define TRACE(x) void atrace_##x##_body(void){}
TRACE(begin) TRACE(end) TRACE(async_begin) TRACE(async_end) TRACE(int64)
void *CreateDmabufHeapBufferAllocator(void){static int heap;return &heap;}
int DmabufHeapAlloc2(void *p,const char*name,size_t len,unsigned flags,size_t alignment){
 if(!name||(strcmp(name,"system")&&strcmp(name,"system-uncached")))return -EINVAL;
 char path[64];snprintf(path,sizeof(path),"/dev/dma_heap/%s",name);int fd=open(path,O_RDONLY|O_CLOEXEC);
 if(fd<0)return -errno;
 struct dma_heap_allocation_data a={.len=len,.fd_flags=O_RDWR|O_CLOEXEC};
 int result=ioctl(fd,DMA_HEAP_IOCTL_ALLOC,&a)<0?-errno:(int)a.fd;close(fd);return result;
}
#define UNSUPPORTED(x) long x(void){fprintf(stderr,"unsupported " #x "\n");return -ENOTSUP;}
UNSUPPORTED(AHardwareBuffer_allocate)
UNSUPPORTED(ANativeWindow_queryf)
UNSUPPORTED(ANativeWindow_setSharedBufferMode)

size_t _ZNSt3__h13__hash_memoryEPKvm(const unsigned char*p,size_t n){
 size_t h=14695981039346656037ULL;while(n--)h=(h^*p++)*1099511628211ULL;return h;
}
struct hstr {char *data;uint32_t len;uint8_t owned;};
void _ZN7android8hardware11hidl_stringC1EPKc(struct hstr*h,const char*s){h->data=strdup(s?s:"");h->len=h->data?strlen(h->data):0;h->owned=1;}
void _ZN7android8hardware11hidl_stringD1Ev(struct hstr*h){if(h->owned)free(h->data);}
int panther___open_2(const char *name,int flags){
 if((flags&O_CREAT)||((flags&O_TMPFILE)==O_TMPFILE)){errno=EINVAL;return -1;}
 return open(name,flags);
}

#include "egl/window_abi.h"
