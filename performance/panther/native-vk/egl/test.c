#include <stdio.h>
#include <EGL/egl.h>
#include <GLES3/gl3.h>
#define OK(x) do{if(!(x)){printf("fail %s EGL=%x\n",#x,eglGetError());return 1;}}while(0)
int main(){
 setbuf(stdout,0);
 EGLDisplay d=eglGetDisplay(EGL_DEFAULT_DISPLAY);
 OK(d);int a,b,n;
 OK(eglInitialize(d,&a,&b));
 printf("EGL %d.%d %s\n%s\n",a,b,eglQueryString(d,EGL_VENDOR),eglQueryString(d,EGL_EXTENSIONS));
 EGLint attr[]={EGL_SURFACE_TYPE,EGL_PBUFFER_BIT,EGL_RENDERABLE_TYPE,EGL_OPENGL_ES3_BIT,EGL_RED_SIZE,8,EGL_GREEN_SIZE,8,EGL_BLUE_SIZE,8,EGL_ALPHA_SIZE,8,EGL_NONE};
 EGLConfig c;
 OK(eglChooseConfig(d,attr,&c,1,&n)&&n);
 EGLint ca[]={EGL_CONTEXT_CLIENT_VERSION,3,EGL_NONE};
 EGLContext ctx=eglCreateContext(d,c,0,ca); OK(ctx);
 puts("context");
 EGLint pa[]={EGL_WIDTH,128,EGL_HEIGHT,128,EGL_NONE};
 EGLSurface s=eglCreatePbufferSurface(d,c,pa); OK(s);
 puts("pbuffer");
 OK(eglMakeCurrent(d,s,s,ctx));
 printf("renderer=%s version=%s\n",glGetString(GL_RENDERER),glGetString(GL_VERSION));
 static unsigned pixels[128*128];
 for(int i=0;i<32;i++){
 glClearColor(i&1,0,!(i&1),1);glClear(GL_COLOR_BUFFER_BIT);
 glReadPixels(0,0,128,128,GL_RGBA,GL_UNSIGNED_BYTE,pixels);
 OK(glGetError()==0);
 for(int j=0;j<128*128;j++)if(pixels[j]!=((i&1)?0xff0000ff:0xffff0000))return 4;
 }
 OK(eglMakeCurrent(d,0,0,0));OK(eglDestroySurface(d,s));OK(eglDestroyContext(d,ctx));OK(eglTerminate(d));puts("verified 32");
}
