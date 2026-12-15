#include <time.h>
static long micros(void){
    struct timespec ts;
    if(clock_gettime(CLOCK_MONOTONIC,&ts))exit(2);
    return ts.tv_sec*1000000L+ts.tv_nsec/1000;
}
static int thermal(void){
    const char *p[]={"/sys/class/thermal/thermal_zone2/temp","/sys/class/thermal/thermal_zone3/temp","/sys/class/thermal/thermal_zone4/temp","/sys/class/power_supply/maxfg/temp"};
    for(int i=0;i<4;i++){
        FILE *f=fopen(p[i],"r");int t=-1;
        if(f){if(fscanf(f,"%d",&t)!=1)t=-1;fclose(f);}
        if(t<=0||t>=(i==3?360:65000)){printf("LIMIT %d %d\n",i,t);return 0;}
    }
    return 1;
}
static uint32_t expected267(uint32_t i,uint32_t frame){
    uint32_t x=i%1080,y=i/1080;
    return 0xff000000u|((x+frame)&255u)|(((y+frame)&255u)<<8)|(((x^y^frame)&255u)<<16);
}
