#include <stdint.h>
#include <stdlib.h>

// IMA ADPCM, low nibble first. Reset the predictor at every 20 ms boundary.
void buddy_encode(const int16_t *pcm,uint8_t *dst) {
    static const int step_table[]={
        7,8,9,10,11,12,13,14,16,17,19,21,23,25,28,31,34,37,41,45,50,55,60,66,73,
        80,88,97,107,118,130,143,157,173,190,209,230,253,279,307,337,371,408,449,
        494,544,598,658,724,796,876,963,1060,1166,1282,1411,1552,1707,1878,2066,
        2272,2499,2749,3024,3327,3660,4026,4428,4871,5358,5894,6484,7132,7845,
        8630,9493,10442,11487,12635,13899,15289,16818,18500,20350,22385,24623,
        27086,29794,32767};
    static const int adjust[]={-1,-1,-1,-1,2,4,6,8};
    int pred=pcm[0], idx=0;
    while(idx<88 && step_table[idx]<abs(pcm[1]-pred))idx++;
    dst[0]=pred; dst[1]=(uint16_t)pred>>8; dst[2]=idx;
    for(int i=1;i<320;i++){
        int diff=pcm[i]-pred, code=diff<0?8:0, step=step_table[idx], delta=step>>3;
        diff=abs(diff);
        for(int bit=4;bit;bit>>=1,step>>=1){
            if(diff>=step){code|=bit;diff-=step;delta+=step;}
        }
        pred+=code&8?-delta:delta;
        pred=pred<-32768?-32768:pred>32767?32767:pred;
        idx+=adjust[code&7];idx=idx<0?0:idx>88?88:idx;
        int byte=3+(i-1)/2;
        if(i&1)dst[byte]=code;
        else dst[byte]|=code<<4;
    }
}
