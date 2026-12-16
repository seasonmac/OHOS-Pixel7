#include <cstdio>
#include <cstdint>
#include <cstdlib>
#include <unistd.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <cassert>
#include <cmath>
#include <ctime>
struct P{int type,status;int64_t ts;float xyz[3];unsigned r;};
int main(int argc,char **argv){
 setbuf(stdout,nullptr);
 const char *path=argv[1];
 int fds[2];
 assert(!socketpair(AF_UNIX,SOCK_SEQPACKET,0,fds));
 int pid=fork();
 if(!pid){
  close(fds[0]);dup2(fds[1],0);close(fds[1]);
  assert(!chdir(path));
  setenv("LD_LIBRARY_PATH",path,1);
  char file[512];snprintf(file,sizeof(file),"%s/bridge",path);execl("./linker64","linker64",file,(char*)0);_exit(4);
 }
 close(fds[1]);int fd=fds[0];
 alarm(18);
 int types[]={1,2,22,6};
 P p{};
 for(int round=0;round<2;round++){
  for(int t:types){P cmd{t,0,50000000};assert(send(fd,&cmd,sizeof(cmd),0)==sizeof(cmd));}
  int n[23]={};int64_t prev[23]={};
  for(int i=0;i<120;i++){
   assert(recv(fd,&p,sizeof(p),0)==sizeof(p));
   if(p.type<0){printf("ack %d %d\n",-p.type,p.status);assert(!p.status);continue;}
   assert(p.type<=22&&p.ts>prev[p.type]);prev[p.type]=p.ts;
   float *a=p.xyz; double norm=sqrt(a[0]*a[0]+a[1]*a[1]+a[2]*a[2]);
   if(n[p.type]++<2)printf("%d %ld %.4f %.4f %.4f norm %.4f\n",p.type,p.ts,a[0],a[1],a[2],norm);
  }
  for(int t:types){printf("count %d %d\n",t,n[t]);assert(n[t]>4);P cmd{t};assert(send(fd,&cmd,sizeof(cmd),0)==sizeof(cmd));}
  int left=4;
  while(left){assert(recv(fd,&p,sizeof(p),0)==sizeof(p));if(p.type<0){assert(!p.status);left--;}}
 }
 close(fd);int status;waitpid(pid,&status,0);assert(!status);puts("PASS");
}
