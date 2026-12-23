#include <stdint.h>
#include <time.h>
#include <stdio.h>
#include <unistd.h>
#include <math.h>
#include <ohaudio/native_audiostreambuilder.h>
#include <ohaudio/native_audiorenderer.h>
#define TRY(x) do {int err=(x); if(err){printf("%s failed %d\n",#x,err);return 1;}}while(0)
static OH_AudioData_Callback_Result writeTone(OH_AudioRenderer*r,void*d,void*p,int32_t bytes){
 static int n=0;
 int16_t *b=p;
 for(int i=0;i<bytes/4;i++,n++){
  int phase=n%48000;
  int16_t v=42*sin(6.28318530718*660*n/48000)*fmin(1.,fmin(phase,48000-phase)/1200.);
  b[2*i]=(n<48000||n>=96000)?v:0;
  b[2*i+1]=n>=48000?v:0;
 }
 return 0;
}
int main(){
 OH_AudioStreamBuilder*b=NULL;OH_AudioRenderer*r=NULL;
 TRY(OH_AudioStreamBuilder_Create(&b,AUDIOSTREAM_TYPE_RENDERER));
 TRY(OH_AudioStreamBuilder_SetSamplingRate(b,48000));
 TRY(OH_AudioStreamBuilder_SetChannelCount(b,2));
 TRY(OH_AudioStreamBuilder_SetSampleFormat(b,AUDIOSTREAM_SAMPLE_S16LE));
 TRY(OH_AudioStreamBuilder_SetRendererInfo(b,AUDIOSTREAM_USAGE_MUSIC));
 TRY(OH_AudioStreamBuilder_SetRendererWriteDataCallback(b,writeTone,NULL));
 TRY(OH_AudioStreamBuilder_GenerateRenderer(b,&r));OH_AudioStreamBuilder_Destroy(b);
 TRY(OH_AudioRenderer_Start(r));
 for(int n=0;n<48;n++){usleep(500000);int64_t frames=0,pos=0,t=0;
 int e=OH_AudioRenderer_GetTimestamp(r,CLOCK_MONOTONIC,&pos,&t);
 TRY(OH_AudioRenderer_GetFramesWritten(r,&frames));
 uint32_t cnt=0; TRY(OH_AudioRenderer_GetUnderflowCount(r,&cnt)); printf("underflow=%u ",cnt);printf("written=%lld position=%lld timestamp_ret=%d\n",(long long)frames,(long long)pos,e);fflush(stdout);}
 TRY(OH_AudioRenderer_Stop(r));TRY(OH_AudioRenderer_Release(r));
}
