#include "quota_reset.h"
#include <assert.h>
#include <string.h>

static void expect(uint16_t minutes,const char *expected) {
    char tag[8];
    buddy_reset_tag(tag,minutes);
    assert(strcmp(tag,expected)==0);
}

int main(void) {
    expect(buddy_reset_minutes(10080,1),"");
    expect(buddy_reset_minutes(300,0),"");
    expect(buddy_reset_minutes(300,3),"5h");
    expect(buddy_reset_minutes(8460,2),"6d");
    expect(10080,"7d");
    expect(8640,"6d");
    expect(7201,"6d");
    expect(7200,"5d");
    expect(1440,"1d");
    expect(1439,"24h");
    expect(1380,"23h");
    expect(61,"2h");
    expect(60,"1h");
    expect(59,"59m");
    expect(1,"1m");
    expect(0,"");
    expect(UINT16_MAX,"46d");
    puts("Reset countdown: days, hours, minutes and old packets passed");
}
