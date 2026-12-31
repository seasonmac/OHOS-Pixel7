#include <stdbool.h>
#include <string.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <pthread.h>
#include <poll.h>
#include <unistd.h>
#include <errno.h>
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES3/gl3.h>
#include <native_window/external_window.h>
#include <native_buffer/native_buffer.h>
#include "window_bridge.h"
typedef struct Link {
 PantherWindow *direct;
 EGLSurface surface;
 OHNativeWindow *win;
 int width,height;
 struct Link *next;
 EGLSurface active;
 EGLConfig config;
 EGLint attrs[16];
} Link;
static pthread_mutex_t mutex=PTHREAD_MUTEX_INITIALIZER;
static Link *windows;
static atomic_ulong copies;
uint64_t pantherWindowCopies(void){return copies;}
static EGLImageKHR import(EGLDisplay d,BufferHandle *b){
 if(!b || b->fd<0 || b->width<=0 || b->height<=0 || b->stride<=0 ||
    b->size<=0 || (b->usage & (1ULL<<11)) ||
    b->stride<4LL*b->width || (int64_t)b->stride*b->height>b->size)return NULL;
 EGLint fourcc=windowLayout(b->format).drm;
 if(!fourcc)return NULL;
 EGLint attr[]={EGL_WIDTH,b->width,EGL_HEIGHT,b->height,EGL_LINUX_DRM_FOURCC_EXT,fourcc,
  EGL_DMA_BUF_PLANE0_FD_EXT,b->fd,EGL_DMA_BUF_PLANE0_OFFSET_EXT,0,EGL_DMA_BUF_PLANE0_PITCH_EXT,b->stride,EGL_DMA_BUF_PLANE0_MODIFIER_LO_EXT,0,EGL_DMA_BUF_PLANE0_MODIFIER_HI_EXT,0,EGL_NONE};
 PFNEGLCREATEIMAGEKHRPROC create=(PFNEGLCREATEIMAGEKHRPROC)eglGetProcAddress("eglCreateImageKHR");
 return create?create(d,EGL_NO_CONTEXT,EGL_LINUX_DMA_BUF_EXT,NULL,attr):NULL;
}
EGLSurface eglCreateWindowSurface(EGLDisplay d,EGLConfig config,EGLNativeWindowType native,const EGLint* attrs){
 OHNativeWindow* w=(OHNativeWindow*)native;
 int h=0,width=0;
 if(!w||OH_NativeWindow_NativeWindowHandleOpt(w,GET_BUFFER_GEOMETRY,&h,&width)||width<=0||h<=0)return NULL;
 uint64_t usage=0;
 if(OH_NativeWindow_NativeWindowHandleOpt(w,GET_USAGE,&usage) || (usage & (1ULL<<11)) ||
    OH_NativeWindow_NativeWindowHandleOpt(w,SET_USAGE,usage|NATIVEBUFFER_USAGE_HW_RENDER|NATIVEBUFFER_USAGE_HW_TEXTURE))return NULL;
 const EGLint *original=attrs;
 EGLint a[16]={EGL_WIDTH,width,EGL_HEIGHT,h,EGL_NONE};
 int n=4;
 for(;attrs && *attrs!=EGL_NONE;attrs+=2){
  if(attrs[0]==EGL_PROTECTED_CONTENT_EXT && attrs[1])return NULL;
  if(attrs[0]==EGL_GL_COLORSPACE_KHR){a[n++]=attrs[0];a[n++]=attrs[1];if(n>12)return NULL;}
 }
 a[n]=EGL_NONE;
 Link *l=calloc(1,sizeof(*l));if(!l)return NULL;
 if(OH_NativeWindow_NativeObjectReference(w)){free(l);return NULL;}
 int format=0;
 EGLSurface s=EGL_NO_SURFACE;
 if(!OH_NativeWindow_NativeWindowHandleOpt(w,GET_FORMAT,&format)&&windowLayout(format).drm){
  PFNEGLCREATEWINDOWSURFACEPROC create=(void*)eglGetProcAddress("eglCreateWindowSurface");
  PantherWindow *direct=calloc(1,sizeof(*direct));
  if(!direct||!create){free(direct);free(l);OH_NativeWindow_NativeObjectUnreference(w);return NULL;}
  direct->layout=windowLayout(format);direct->window=w;direct->refs=1;direct->extent=windowExtent(width,h);
  s=create(d,config,(EGLNativeWindowType)direct,original);
  if(!s){dropWindow(direct);free(l);return NULL;}
  l->direct=direct;
 }else{
  s=eglCreatePbufferSurface(d,config,a);
  if(!s){OH_NativeWindow_NativeObjectUnreference(w);free(l);return NULL;}
 }
 l->surface=l->active=s;l->win=w;l->width=width;l->height=h;l->config=config;
 memcpy(l->attrs,a,sizeof(a));
 pthread_mutex_lock(&mutex);l->next=windows;windows=l;pthread_mutex_unlock(&mutex);
 return s;
}
// Keep the original pbuffer as a stable public EGL handle. At most one
// additional backing is retained, and returning to the original size reuses it.
static EGLSurface backing(EGLSurface s){
 pthread_mutex_lock(&mutex);
 for(Link *p=windows;p;p=p->next)if(p->surface==s){s=p->active;break;}
 pthread_mutex_unlock(&mutex);
 return s;
}
#define DRIVER(type,name) ((type)eglGetProcAddress(name))
EGLSurface eglGetCurrentSurface(EGLint which){
 EGLSurface s=DRIVER(PFNEGLGETCURRENTSURFACEPROC,"eglGetCurrentSurface")(which);
 pthread_mutex_lock(&mutex);
 for(Link *p=windows;p;p=p->next)if(p->active==s){s=p->surface;break;}
 pthread_mutex_unlock(&mutex);
 return s;
}
EGLBoolean eglMakeCurrent(EGLDisplay d,EGLSurface draw,EGLSurface read,EGLContext c){
 return DRIVER(PFNEGLMAKECURRENTPROC,"eglMakeCurrent")(d,backing(draw),backing(read),c);
}
EGLBoolean eglQuerySurface(EGLDisplay d,EGLSurface s,EGLint attr,EGLint* value){
 return DRIVER(PFNEGLQUERYSURFACEPROC,"eglQuerySurface")(d,backing(s),attr,value);
}
EGLBoolean eglSurfaceAttrib(EGLDisplay d,EGLSurface s,EGLint attr,EGLint value){
 return DRIVER(PFNEGLSURFACEATTRIBPROC,"eglSurfaceAttrib")(d,backing(s),attr,value);
}
static bool resizeWindow(EGLDisplay d,const Link *target,int width,int height){
 if(target->width==width && target->height==height)return true;
 EGLint attrs[16];memcpy(attrs,target->attrs,sizeof(attrs));
 EGLSurface next=target->surface;
 if(attrs[1]!=width || attrs[3]!=height){
  attrs[1]=width;attrs[3]=height;
  next=eglCreatePbufferSurface(d,target->config,attrs);
  if(!next)return false;
 }
 PFNEGLDESTROYSURFACEPROC destroy=DRIVER(PFNEGLDESTROYSURFACEPROC,"eglDestroySurface");
 pthread_mutex_lock(&mutex);
 Link *p=windows;
 while(p && p->surface!=target->surface)p=p->next;
 bool ok=p && p->active==target->active && DRIVER(PFNEGLMAKECURRENTPROC,"eglMakeCurrent")(
   d,next,next,eglGetCurrentContext());
 if(ok){p->active=next;p->width=width;p->height=height;}
 pthread_mutex_unlock(&mutex);
 EGLSurface unused=ok?target->active:next;
 if(unused!=target->surface)destroy(d,unused);
 return ok;
}
EGLBoolean eglDestroySurface(EGLDisplay d,EGLSurface s){
 PFNEGLDESTROYSURFACEPROC destroy=(PFNEGLDESTROYSURFACEPROC)eglGetProcAddress("eglDestroySurface");
 EGLSurface active=backing(s);
 if(!destroy||!destroy(d,s))return EGL_FALSE;
 if(active!=s)destroy(d,active);
 pthread_mutex_lock(&mutex);
 Link **p=&windows;while(*p&&(*p)->surface!=s)p=&(*p)->next;
 Link *old=*p;if(old)*p=old->next;
 pthread_mutex_unlock(&mutex);
 if(old){if(old->direct)dropWindow(old->direct);else OH_NativeWindow_NativeObjectUnreference(old->win);free(old);}
 return EGL_TRUE;
}
// NativeWindow consumes the sync_file. Keep a synchronous path for displays
// without native fences and for descriptor exhaustion.
static int finishFrame(EGLDisplay d){
 const char *extensions=eglQueryString(d,EGL_EXTENSIONS);
 if(extensions && strstr(extensions,"EGL_ANDROID_native_fence_sync")){
  PFNEGLCREATESYNCKHRPROC create=(void*)eglGetProcAddress("eglCreateSyncKHR");
  PFNEGLDESTROYSYNCKHRPROC destroy=(void*)eglGetProcAddress("eglDestroySyncKHR");
  PFNEGLDUPNATIVEFENCEFDANDROIDPROC exportFd=(void*)eglGetProcAddress("eglDupNativeFenceFDANDROID");
  if(create && destroy && exportFd){
   EGLSyncKHR sync=create(d,EGL_SYNC_NATIVE_FENCE_ANDROID,NULL);
   if(sync!=EGL_NO_SYNC_KHR){
    glFlush();
    int fd=exportFd(d,sync);
    destroy(d,sync);
    if(fd>=0)return fd;
   }
  }
 }
 glFinish();
 return -1;
}
static bool blit(EGLDisplay d,BufferHandle* b,int w,int h,int *releaseFd){
 EGLImageKHR img=import(d,b);
 if(!img){fprintf(stderr,"image failed %x\n",eglGetError());return false;}
 void (*storage)(GLenum,void*)=(void*)eglGetProcAddress("glEGLImageTargetRenderbufferStorageOES");
 GLint draw,read,rb;GLuint fbo=0,r=0;
 glGetIntegerv(GL_DRAW_FRAMEBUFFER_BINDING,&draw);glGetIntegerv(GL_READ_FRAMEBUFFER_BINDING,&read);
 glGetIntegerv(GL_RENDERBUFFER_BINDING,&rb);GLboolean scissor=glIsEnabled(GL_SCISSOR_TEST);
 glGenRenderbuffers(1,&r);glBindRenderbuffer(GL_RENDERBUFFER,r);if(storage)storage(GL_RENDERBUFFER,img);
 glGenFramebuffers(1,&fbo);glBindFramebuffer(GL_DRAW_FRAMEBUFFER,fbo);
 glFramebufferRenderbuffer(GL_DRAW_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_RENDERBUFFER,r);
 bool ok=storage && glCheckFramebufferStatus(GL_DRAW_FRAMEBUFFER)==GL_FRAMEBUFFER_COMPLETE;
 if(ok){
  glBindFramebuffer(GL_READ_FRAMEBUFFER,0);glDisable(GL_SCISSOR_TEST);
  ++copies;
  glBlitFramebuffer(0,0,w,h,0,b->height,b->width,0,GL_COLOR_BUFFER_BIT,GL_NEAREST);
  *releaseFd=finishFrame(d);
  if(scissor)glEnable(GL_SCISSOR_TEST);
 }
 glBindFramebuffer(GL_READ_FRAMEBUFFER,read);glBindFramebuffer(GL_DRAW_FRAMEBUFFER,draw);
 glBindRenderbuffer(GL_RENDERBUFFER,rb);glDeleteFramebuffers(1,&fbo);glDeleteRenderbuffers(1,&r);
 ((PFNEGLDESTROYIMAGEKHRPROC)eglGetProcAddress("eglDestroyImageKHR"))(d,img);
 return ok;
}
EGLBoolean eglSwapBuffers(EGLDisplay d,EGLSurface s){
 pthread_mutex_lock(&mutex);
 Link *p=windows;while(p&&p->surface!=s)p=p->next;
 Link target={0};if(p){target=*p;if(p->direct)atomic_fetch_add(&p->direct->refs,1);else OH_NativeWindow_NativeObjectReference(target.win);}
 pthread_mutex_unlock(&mutex);
 if(!target.win)return ((PFNEGLSWAPBUFFERSPROC)eglGetProcAddress("eglSwapBuffers"))(d,s);
 OHNativeWindow *w=target.win;
 int fd=-1; OHNativeWindowBuffer *buf=NULL;
 bool ok=false;
 if(eglGetCurrentSurface(EGL_DRAW)!=s)goto done;
 PFNEGLSWAPBUFFERSPROC swap=(void*)eglGetProcAddress("eglSwapBuffers");
 if(target.direct){
  int width=0,height=0;
  if(!swap||OH_NativeWindow_NativeWindowHandleOpt(w,GET_BUFFER_GEOMETRY,&height,&width)||width<=0||height<=0)goto done;
  uint64_t old=target.direct->extent;
  if(old==windowExtent(width,height)){ok=swap(d,s);goto done;}
  target.width=old>>32;target.height=(uint32_t)old;
 }
 if(eglGetCurrentSurface(EGL_READ)!=s)goto done;
 if(OH_NativeWindow_NativeWindowRequestBuffer(w,&buf,&fd))goto done;
 if(fd>=0){struct pollfd f={fd,POLLIN,0};int rc=poll(&f,1,1000);close(fd);if(rc<=0||!(f.revents&POLLIN))goto cancel;}
 BufferHandle *handle=OH_NativeWindow_GetBufferHandleFromNative(buf);
 if(!blit(d,handle,target.width,target.height,&fd))goto cancel;
 int width=handle->width,height=handle->height;
#ifdef TRACE_FENCE
 fprintf(stderr,"egl release fd=%d\n",fd);
#endif
 if(OH_NativeWindow_NativeWindowFlushBuffer(w,buf,fd,(Region){0}))goto cancel;
 if(target.direct){
  target.direct->replacing=true;
  ok=swap(d,s);
  target.direct->replacing=false;
  if(ok)target.direct->extent=windowExtent(width,height);
 }else ok=resizeWindow(d,&target,width,height);
 goto done;
cancel:
 OH_NativeWindow_NativeWindowAbortBuffer(w,buf);
done:
 if(!ok)PANEL_ERROR("swap",target.width,target.height,target.direct?1:0);
 if(target.direct)dropWindow(target.direct);else OH_NativeWindow_NativeObjectUnreference(w);
 return ok;
}
EGLBoolean eglSwapBuffersWithDamageKHR(EGLDisplay d,EGLSurface s,const EGLint* rects,EGLint n){return eglSwapBuffers(d,s);}
EGLBoolean eglSwapBuffersWithDamageEXT(EGLDisplay d,EGLSurface s,const EGLint* rects,EGLint n){return eglSwapBuffers(d,s);}
EGLImageKHR eglCreateImageKHR(EGLDisplay d,EGLContext c,EGLenum target,EGLClientBuffer buffer,const EGLint *attrs){
 if(target==EGL_NATIVE_BUFFER_OHOS||target==EGL_NATIVE_BUFFER_ANDROID){
  if(!buffer||c!=EGL_NO_CONTEXT)return EGL_NO_IMAGE_KHR;
  return import(d,OH_NativeWindow_GetBufferHandleFromNative((OHNativeWindowBuffer*)buffer));
 }
 PFNEGLCREATEIMAGEKHRPROC fn=(PFNEGLCREATEIMAGEKHRPROC)eglGetProcAddress("eglCreateImageKHR");
 return fn?fn(d,c,target,buffer,attrs):EGL_NO_IMAGE_KHR;
}
EGLImage eglCreateImage(EGLDisplay d,EGLContext c,EGLenum target,EGLClientBuffer buffer,const EGLAttrib *attrs){
 if(target==EGL_NATIVE_BUFFER_OHOS||target==EGL_NATIVE_BUFFER_ANDROID)
  return eglCreateImageKHR(d,c,target,buffer,NULL);
 PFNEGLCREATEIMAGEPROC fn=(PFNEGLCREATEIMAGEPROC)eglGetProcAddress("eglCreateImage");
 return fn?fn(d,c,target,buffer,attrs):EGL_NO_IMAGE;
}
