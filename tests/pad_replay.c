// Replay the serial probe's sampled coordinates, without sending events to the computer.
#include "pad.h"
#include <stdio.h>
#include <assert.h>
#include <string.h>

int main(void) {
    pad_t pad={0};
    char line[256];
    int enter=0,leave=0,wheel=0,clicks=0;
    while(fgets(line,sizeof line,stdin)){
        int ms,number,id1,x1,y1,id2,x2,y2;
        int parsed=sscanf(line,"T %d count=%*d active=%d id%d=(%d,%d) id%d=(%d,%d)",
            &ms,&number,&id1,&x1,&y1,&id2,&x2,&y2);
        if(parsed<2||number>2||parsed!=2+number*3)continue;
        contacts_t f={.count=number};
        if(number)f.p[0]=(finger_t){id1,466-x1,466-y1};
        if(number==2)f.p[1]=(finger_t){id2,466-x2,466-y2};
        pad_action_t a=pad_step(&pad,f,ms);
        if(a.op==PAD_ENTER){enter++;printf("entry %d\n",ms);}
        if(a.op==PAD_EXIT){leave++;printf("exit %d\n",ms);}
        if(a.op==PAD_WHEEL)wheel++;
        if(a.op==PAD_CLICK)clicks++;
    }
    printf("entry=%d exit=%d wheel=%d unintended clicks=%d\n",enter,leave,wheel,clicks);
    assert(enter>0&&clicks==0);
}
