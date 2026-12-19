#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <ctype.h>

// Decode little-endian 16-byte readsb replay records. Emit observed route
// endpoints per callsign, never interpolated positions or passenger data.
typedef struct { int time,y,x; } Sample;
typedef struct {
    Sample *points; int size,capacity;
    char code[9]; int first,last,lat,lon,x,y,count;
} Track;
static Track tracks[1<<19];
static uint32_t keys[1<<19];
static FILE *out;
static void flush(Track *t, unsigned hex){
    if(t->count>=3 && t->last-t->first>=30){
        fprintf(out,"%s,%06X,%d,%d,%d,%d,%d,%d,",t->code,hex,t->first,t->last,t->lat,t->lon,t->x,t->y);
        for(int j=0;j<t->size;j++){
            Sample p=t->points[j];
            fprintf(out,"%d:%d:%d ",p.time,p.y/100,p.x/100);
        }
        if(t->size && t->points[t->size-1].time<t->last)
            fprintf(out,"%d:%d:%d",t->last,t->x/100,t->y/100);
        fputc('\n',out);
    }
    t->size=0;
    t->count=0;
}
int start(const char *path){
    memset(keys,0,sizeof(keys));memset(tracks,0,sizeof(tracks));
    out=fopen(path,"wb");return out!=NULL;
}
int ingest(const int32_t *p,int bytes){
    if(bytes<32 || bytes%16 || p[0]<=0 || p[0]>=bytes/16 || p[4*p[0]]!=0xe7f7c9d)return 0;
    int now=0;
    for(int i=p[0]*4;i<bytes/4;i+=4){
        if(p[i]==0xe7f7c9d){
            now=(int)((((uint64_t)(uint32_t)p[i+1]<<32)+(uint32_t)p[i+2])/1000);
            continue;
        }
        unsigned h=p[i]&0xffffff;
        if(!h || p[i]&0x1000000)continue;
        int k=(h*2654435761u)>>13;
        int initial=k;
        while(keys[k] && keys[k]!=h){
            k=(k+1)&0x7ffff;
            if(k==initial)return 0;
        }
        keys[k]=h;
        Track *t=&tracks[k];
        if(p[i+1]>=1073741824){
            char c[9]={0};memcpy(c,p+i+2,8);
            for(int j=0;j<8;j++)if(c[j]==' ')c[j]=0;
            if(strcmp(t->code,c)){
                flush(t,h);
                int valid=isupper((unsigned char)c[0]) && isupper((unsigned char)c[1]) && isupper((unsigned char)c[2]) && isdigit((unsigned char)c[3]);
                for(int j=4;j<8 && c[j];j++)if(!isalnum((unsigned char)c[j]))valid=0;
                strcpy(t->code,valid?c:"");
            }
            continue;
        }
        if(!t->code[0] || !now)continue;
        if(t->count && now-t->last>2700)flush(t,h);
        if(!t->count){t->first=now;t->lat=p[i+1];t->lon=p[i+2];}
        if(!t->size || now-t->points[t->size-1].time>=60){
            if(t->size==t->capacity){
                if(t->capacity>=2048)return 0;
                t->capacity=t->capacity?2*t->capacity:8;
                Sample *tmp=realloc(t->points,t->capacity*sizeof(Sample));
                if(!tmp)return 0;
                t->points=tmp;
            }
            t->points[t->size++]=(Sample){now,p[i+1],p[i+2]};
        }
        t->count++; t->last=now;t->x=p[i+1];t->y=p[i+2];
    }
    return now;
}
void finish(void){
    for(int i=0;i<(1<<19);i++)if(keys[i]){flush(&tracks[i],keys[i]);free(tracks[i].points);}
    fclose(out);
}
