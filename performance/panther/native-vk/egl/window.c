#include <stdlib.h>
#include <string.h>
#include <dlfcn.h>
#include <linux/dma-buf.h>
#include <sys/ioctl.h>
#ifndef PANTHER_TEST_FRAMES
#define PANTHER_TEST_FRAMES 32
#endif
#include <EGL/egl.h>
#include <GLES3/gl3.h>
#include <EGL/eglext.h>
#include <unistd.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdint.h>
#include <native_window/external_window.h>
#include <multimedia/image_framework/image/image_receiver_native.h>
#define RUN(x) do{int r=(x);if(r){printf("%s => %d\n",#x,r);return 1;}}while(0)
#if PANTHER_TEST_FRAMES > 32
#include <dirent.h>
static int fdcount(){
 DIR*d=opendir("/proc/self/fd");if(!d)return -1;int n=0;
 for(struct dirent* e;(e=readdir(d))!=NULL;)if(e->d_name[0]!='.')n++;
 closedir(d);return n-1;
}
#endif
int main(int argc,char**argv){
 setbuf(stdout,NULL);
 OH_ImageReceiverOptions *opt=NULL;
 OH_ImageReceiverNative *rx=NULL;
 RUN(OH_ImageReceiverOptions_Create(&opt));
 Image_Size sz={argc>1?1080:256,argc>1?2400:128};
 RUN(OH_ImageReceiverOptions_SetSize(opt,sz));
 RUN(OH_ImageReceiverOptions_SetCapacity(opt,4));
 RUN(OH_ImageReceiverNative_Create(opt,&rx));
 uint64_t id=0;
 RUN(OH_ImageReceiverNative_GetReceivingSurfaceId(rx,&id));
 printf("id=%llu\n",(unsigned long long)id);
 OHNativeWindow *win=NULL;
 RUN(OH_NativeWindow_CreateNativeWindowFromSurfaceId(id,&win));
 const char *name=getenv("PANTHER_TEST_FORMAT");
 if(!name)name="RGBA";
 int format;
 if(!strcmp(name,"RGBA"))format=NATIVEBUFFER_PIXEL_FMT_RGBA_8888;
 else if(!strcmp(name,"BGRA"))format=NATIVEBUFFER_PIXEL_FMT_BGRA_8888;
 else if(!strcmp(name,"RGBX"))format=NATIVEBUFFER_PIXEL_FMT_RGBX_8888;
 else if(!strcmp(name,"BGRX"))format=NATIVEBUFFER_PIXEL_FMT_BGRX_8888;
 else return 1;
 const bool bgr=name[0]=='B', opaque=name[3]=='X';
 RUN(OH_NativeWindow_NativeWindowHandleOpt(win,SET_FORMAT,format));
 int w=0,h=0,fmt=0;
 RUN(OH_NativeWindow_NativeWindowHandleOpt(win,GET_BUFFER_GEOMETRY,&h,&w));
 RUN(OH_NativeWindow_NativeWindowHandleOpt(win,GET_FORMAT,&fmt));
 printf("%dx%d fmt %d\n",w,h,fmt);

 if(fmt!=format)return 1;
 EGLDisplay d=eglGetDisplay(EGL_DEFAULT_DISPLAY);
 #define OK(expr) do{if(!(expr)){printf("failed %s egl=%x\n",#expr,eglGetError());return 2;}}while(0)
 OK(eglInitialize(d,NULL,NULL));
 EGLint attr[]={EGL_SURFACE_TYPE,EGL_WINDOW_BIT,EGL_RENDERABLE_TYPE,argc>2?EGL_OPENGL_ES2_BIT:EGL_OPENGL_ES3_BIT,EGL_RED_SIZE,8,EGL_GREEN_SIZE,8,EGL_BLUE_SIZE,8,EGL_ALPHA_SIZE,8,EGL_NONE};
 EGLConfig c;int n;
 OK(eglChooseConfig(d,attr,&c,1,&n)&&n);
 EGLint ca[]={EGL_CONTEXT_CLIENT_VERSION,argc>2?2:3,EGL_NONE};
 EGLContext ctx=eglCreateContext(d,c,0,ca);OK(ctx);
 EGLSurface surf=eglCreateWindowSurface(d,c,(EGLNativeWindowType)win,NULL);OK(surf);
 OK(eglMakeCurrent(d,surf,surf,ctx));
 void *abi=dlopen("libpanther_abi.so",RTLD_NOW);
 void *egl=dlopen("libpanther_egl.so",RTLD_NOW);
 OK(abi&&egl);
 void (*queues)(uint64_t*)=(void*)dlsym(abi,"pantherWindowQueues");
 uint64_t (*copies)(void)=(void*)dlsym(egl,"pantherWindowCopies");
 OK(queues&&copies);
 uint64_t before[2],after[2],initial=copies(),transitions=0;
 queues(before);
 printf("renderer=%s\n",glGetString(GL_RENDERER));
#if PANTHER_TEST_FRAMES > 32
 int warm=-1;
#endif
 for(int i=0;i<PANTHER_TEST_FRAMES;i++){
#if PANTHER_TEST_FRAMES > 32
 if(i==32)warm=fdcount();
 if(i%32==0)printf("fds at %d = %d\n",i,fdcount());
#endif
#ifdef RESIZE_TEST
 int width=(i/4)%2?2400:1080,height=(i/4)%2?1080:2400;
#ifndef LATE_RESIZE
 if(i%4==3)RUN(OH_NativeWindow_NativeWindowHandleOpt(win,SET_BUFFER_GEOMETRY,height,width));
#endif
 w=width;h=height;
 glViewport(0,0,w,h);
#endif
 glDisable(GL_SCISSOR_TEST);glClearColor(0,0,1,1.0f/3);glClear(GL_COLOR_BUFFER_BIT);
 glEnable(GL_SCISSOR_TEST);glScissor(0,0,w,h/2);
 glClearColor(i&1,!(i&1),0,2.0f/3);glClear(GL_COLOR_BUFFER_BIT);
#ifdef LATE_RESIZE
 if(i%4==3)RUN(OH_NativeWindow_NativeWindowHandleOpt(win,SET_BUFFER_GEOMETRY,height,width));
#endif
 PFNEGLSWAPBUFFERSWITHDAMAGEKHRPROC damage=(void*)eglGetProcAddress("eglSwapBuffersWithDamageKHR");
 EGLint rect[]={0,0,w,h};
 if(i%2 && damage){OK(damage(d,surf,rect,1));}else{OK(eglSwapBuffers(d,surf));}
 OK(glGetError()==0 && glIsEnabled(GL_SCISSOR_TEST));
 OH_ImageNative *image=NULL;
 RUN(OH_ImageReceiverNative_ReadNextImage(rx,&image));

 uint32_t types[16],*arr=types;size_t count=16;
 RUN(OH_ImageNative_GetComponentTypes(image,&arr,&count));
 OK(count);
 OH_NativeBuffer* buf=NULL;
 RUN(OH_ImageNative_GetByteBuffer(image,arr[0],&buf));
 OH_NativeBuffer_Config cfg;OH_NativeBuffer_GetConfig(buf,&cfg);
#ifdef RESIZE_TEST
 EGLint ew=0,eh=0;
 OK(eglQuerySurface(d,surf,EGL_WIDTH,&ew)&&eglQuerySurface(d,surf,EGL_HEIGHT,&eh));
 if(i%4==3)++transitions;
 int expectedW=i%4==3?h:w,expectedH=i%4==3?w:h;
 printf("frame=%d buffer=%dx%d surface=%dx%d expected=%dx%d\n",i,cfg.width,cfg.height,ew,eh,expectedW,expectedH);
 OK(cfg.width==expectedW && cfg.height==expectedH && ew==expectedW && eh==expectedH);
 OK(eglGetCurrentSurface(EGL_DRAW)==surf && eglGetCurrentSurface(EGL_READ)==surf);
 w=expectedW;h=expectedH;
#endif
 OK(cfg.format==format && cfg.width==w && cfg.height==h && cfg.stride>=4*w && cfg.stride%64==0);
 if(!i){printf("layout=%s pitch=%d\n",name,cfg.stride);printf("damage extension %d, pitch %d\n",!!damage,cfg.stride);
  OHNativeWindowBuffer* nb=OH_NativeWindow_CreateNativeWindowBufferFromNativeBuffer(buf);
  OK(nb);
  EGLImage imageGL=eglCreateImage(d,EGL_NO_CONTEXT,EGL_NATIVE_BUFFER_OHOS,(EGLClientBuffer)nb,NULL);
  OK(imageGL);
  void (*storage)(GLenum,void*)=(void*)eglGetProcAddress("glEGLImageTargetRenderbufferStorageOES");
  OK(storage);
  GLuint fbo,rb;glGenFramebuffers(1,&fbo);glBindFramebuffer(GL_FRAMEBUFFER,fbo);
  glGenRenderbuffers(1,&rb);glBindRenderbuffer(GL_RENDERBUFFER,rb);
  storage(GL_RENDERBUFFER,imageGL);
  glFramebufferRenderbuffer(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_RENDERBUFFER,rb);
  OK(glCheckFramebufferStatus(GL_FRAMEBUFFER)==GL_FRAMEBUFFER_COMPLETE);
  unsigned color=0;
  glReadPixels(2,1,1,1,GL_RGBA,GL_UNSIGNED_BYTE,&color);printf("view=%08x ",color);OK(color==(opaque?0xffff0000:0x55ff0000));
  glReadPixels(2,h-2,1,1,GL_RGBA,GL_UNSIGNED_BYTE,&color);printf("%08x\n",color);OK(color==(opaque?0xff00ff00:0xaa00ff00));
  glBindFramebuffer(GL_FRAMEBUFFER,0);glDeleteFramebuffers(1,&fbo);glDeleteRenderbuffers(1,&rb);
  OK(eglDestroyImage(d,imageGL));OH_NativeWindow_DestroyNativeWindowBuffer(nb);
  puts("EGLImage verified");
 }
 OHNativeWindowBuffer* check=OH_NativeWindow_CreateNativeWindowBufferFromNativeBuffer(buf);
 OK(check);
 BufferHandle *handle=OH_NativeWindow_GetBufferHandleFromNative(check);
 OK(handle);
 int fd=handle->fd;
 struct dma_buf_sync op={.flags=DMA_BUF_SYNC_READ|DMA_BUF_SYNC_START};
 OK(ioctl(fd,DMA_BUF_IOCTL_SYNC,&op)==0);
 void* ptr=NULL;RUN(OH_NativeBuffer_Map(buf,&ptr));
 for(int y=0;y<h;y++)for(int x=0;x<w;x++){
 unsigned got=*(unsigned*)((char*)ptr+cfg.stride*y+x*4);
 unsigned want=y<h/2?(bgr?0x550000ff:0x55ff0000):
    ((i&1)?(bgr?0xaaff0000:0xaa0000ff):0xaa00ff00);
 // X is padding. Its logical alpha was checked via EGLImage above.
 if(opaque){got&=0xffffff;want&=0xffffff;}
 if(got!=want){printf("bad %d (%d,%d) %x want %x pitch=%d\n",i,x,y,got,want,cfg.stride);return 5;}
 }
 RUN(OH_NativeBuffer_Unmap(buf));op.flags=DMA_BUF_SYNC_READ|DMA_BUF_SYNC_END;
 OK(ioctl(fd,DMA_BUF_IOCTL_SYNC,&op)==0);
 OH_NativeWindow_DestroyNativeWindowBuffer(check);
 RUN(OH_ImageNative_Release(image));
 }
#if PANTHER_TEST_FRAMES > 32
 int final=fdcount();
 printf("fds final %d\n",final);OK(warm>0&&final>0&&final<=warm+3);
#endif
 queues(after);
 printf("direct=%llu fenced=%llu blits=%llu\n",(unsigned long long)(after[0]-before[0]),
        (unsigned long long)(after[1]-before[1]),(unsigned long long)(copies()-initial));
 OK(after[0]-before[0]==PANTHER_TEST_FRAMES-transitions);
 OK(after[1]-before[1]==PANTHER_TEST_FRAMES-transitions);
 OK(copies()-initial==transitions);
 dlclose(abi);dlclose(egl);
 OK(eglMakeCurrent(d,0,0,0));OK(eglDestroySurface(d,surf));OK(eglDestroyContext(d,ctx));OK(eglTerminate(d));
 printf("verified %d windows\n",PANTHER_TEST_FRAMES);
 OH_NativeWindow_DestroyNativeWindow(win);
 RUN(OH_ImageReceiverNative_Release(rx));
 RUN(OH_ImageReceiverOptions_Release(opt));
 return 0;
}
