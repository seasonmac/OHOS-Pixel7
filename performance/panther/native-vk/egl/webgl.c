// Single-use, loopback-only redirect and JS smoke test, no request logging.
#include <sys/time.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <signal.h>
#ifdef WEBGL_RESUME
#include <time.h>
static const char page[] =
#include "page.inc"
;
#endif
int main(void){
    signal(SIGPIPE,SIG_IGN);
    alarm(45);
    int s=socket(AF_INET,SOCK_STREAM,0),one=1;
    struct sockaddr_in a={.sin_family=AF_INET,.sin_port=htons(18391),.sin_addr.s_addr=htonl(INADDR_LOOPBACK)};
#ifdef WEBGL_RESUME
    a.sin_port=0; // Restored tabs must not enter another run.
#endif
    if(s<0||setsockopt(s,SOL_SOCKET,SO_REUSEADDR,&one,sizeof(one))||bind(s,(void*)&a,sizeof(a))||listen(s,5))return 2;
    setbuf(stdout,NULL);
#ifdef WEBGL_RESUME
    socklen_t size=sizeof(a);
    if(getsockname(s,(struct sockaddr *)&a,&size))return 2;
    printf("port %u\n",ntohs(a.sin_port));
#endif
    puts("ready");
    int step=0;
    for(int i=0;i<20;i++){
        int c=accept(s,NULL,NULL);
        if(c<0)return 3;
        struct timeval tv={.tv_sec=2};
        setsockopt(c,SOL_SOCKET,SO_RCVTIMEO,&tv,sizeof(tv));
        char buf[4096]={0};
        if(read(c,buf,sizeof(buf)-1)>0){
            const char *body="",*head="404 Not Found";
            if(!strncmp(buf,"GET /start ",11)){
                head="302 Found\r\nLocation: /portal";step=1;puts("redirect");
            }else if(step==1&&!strncmp(buf,"GET /portal ",12)){
                head="200 OK";step=2;puts("html");
#ifdef WEBGL_RESUME
                body=page;
#else
                body="<!doctype html><meta charset=utf-8><title>Panther WebGL</title>\n<canvas width=\"256\" height=\"256\"></canvas><h1>Starting</h1>\n<script>\nfunction finish(value){\n document.querySelector('h1').textContent=value;\n fetch('/result?'+encodeURIComponent(value));\n}\ntry {\n const canvas=document.querySelector('canvas');\n const gl=canvas.getContext('webgl2')||canvas.getContext('webgl');\n if(!gl) finish(\"NO_CONTEXT\");\n else {\n const ext=gl.getExtension(\"WEBGL_debug_renderer_info\");\n const renderer=gl.getParameter(ext?ext.UNMASKED_RENDERER_WEBGL:gl.RENDERER);\n const bytes=new Uint8Array(4*256*256);\n const program=gl.createProgram();\n function attach(type,source){\n  const shader=gl.createShader(type);\n  gl.shaderSource(shader,source);gl.compileShader(shader);\n  if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS))throw new Error('shader');\n  gl.attachShader(program,shader);\n }\n attach(gl.VERTEX_SHADER,'attribute vec2 p;void main(){gl_Position=vec4(p,0.,1.);}');\n attach(gl.FRAGMENT_SHADER,'precision highp float;uniform float frame;void main(){float c=mod(floor(gl_FragCoord.x/16.)+floor(gl_FragCoord.y/16.)+frame,2.);gl_FragColor=vec4(c,1.-c,0.,1.);}');\n gl.linkProgram(program);\n if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw new Error('link');\n gl.useProgram(program);\n const buffer=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,buffer);\n gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,3,-1,-1,3]),gl.STATIC_DRAW);\n const a=gl.getAttribLocation(program,'p');gl.enableVertexAttribArray(a);gl.vertexAttribPointer(a,2,gl.FLOAT,false,0,0);\n const loc=gl.getUniformLocation(program,'frame');\n let count=0;\n function tick(){\n  gl.clearColor(count&1,1-(count&1),0,1);\n  gl.clear(gl.COLOR_BUFFER_BIT);gl.uniform1f(loc,count);gl.drawArrays(gl.TRIANGLES,0,3);\n  gl.readPixels(0,0,256,256,gl.RGBA,gl.UNSIGNED_BYTE,bytes);\n  if(gl.getError())return finish('GL_ERROR');\n  for(let i=0;i<bytes.length;i+=4){\n   const bit=((i>>6)+(i>>14)+count)&1;\n   if(bytes[i]!==255*bit||bytes[i+1]!==255*(1-bit)||bytes[i+2]!==0||bytes[i+3]!==255)return finish('BAD_PIXELS');\n  }\n  if(++count<32)requestAnimationFrame(tick);\n  else finish(\"PASS_SHADER_32 \"+renderer+\" \"+gl.getParameter(gl.VERSION));\n }\n tick();\n }\n} catch(e){finish(\"ERROR \"+e.name)}\n</script>\n";
#endif
#ifdef WEBGL_RESUME
            }else if(step==2&&!strncmp(buf,"GET /sample?",12)){
                char *end=strchr(buf+12,' ');
                if(end&&end-buf<2048){
                    *end=0;
                    if(strspn(buf+12,"0123456789,")==strlen(buf+12)){
                        struct timespec t;
                        clock_gettime(CLOCK_BOOTTIME,&t);
                        printf("sample %lld %s\n",(long long)t.tv_sec*1000+t.tv_nsec/1000000,buf+12);
                        head="200 OK";
                    }
                }
#endif
            }else if(step==2&&!strncmp(buf,"GET /result?",12)){
                char *end=strchr(buf+12,' ');
                if(end&&end-buf<320){
                    *end=0;printf("RESULT %s\n",buf+12);
                    head="200 OK";step=3;
                }
            }
            dprintf(c,"HTTP/1.1 %s\r\nContent-Type: text/html\r\nContent-Length: %zu\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n%s",head,strlen(body),body);
        }
        close(c);
        if(step==3){puts("PASS JS");return 0;}
    }
    return 4;
}
