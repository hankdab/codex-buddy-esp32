"""Local Weather.app observations only. BLE carries a scene number, never a place."""
import asyncio
import json
import re
from pathlib import Path

HELPER=Path(__file__).resolve().parents[1]/'.cache/buddy-weather'
NAMES=('无背景','晴天','多云','雨天','雪天','大风')
OFF,SUN,CLOUD,RAIN,SNOW,WIND=range(len(NAMES))

def condition(text):
    s=text.lower()
    if not s or re.search(r'警报|预警|警告|极端天气|預警|警報|概率|機率|可能|明天|预计|未加载|--|%|tomorrow|alert|warning|chance|not loaded',s):
        return OFF
    if re.search(r'雪|冰雹|冰粒|snow|sleet|hail|flurr|blizzard',s):return SNOW
    if re.search(r'雨|雷暴|rain|shower|drizzle|thunder',s):return RAIN
    if re.search(r'大风|強風|强风|狂风|有风|大風|windy|gale',s):return WIND
    if re.search(r'无云|無雲|sunny|clear|大部晴',s):return SUN
    if re.search(r'云|雲|阴|陰|雾|霧|霾|cloud|overcast|fog|mist|haze',s):return CLOUD
    if re.search(r'晴|阳光|陽光|fair',s):return SUN
    return OFF

def windy(text):
    # Ignore gust forecasts and compass bearings. Use sustained wind only.
    s=re.split(r'阵风|陣風|gust',text.lower())[0]
    b=re.search(r'(?:风力|風力|beaufort)\s*(\d+)\s*(?:级|級)?',s)
    if b:return int(b[1])>=6
    if m:=re.search(r'每秒\s*([0-9.]+)\s*米',s):return float(m[1])>=10.8
    m=re.search(r'(\d+(?:\.\d+)?)\s*(m/s|米/秒|km/h|公里/小时|千米/小时|mph|knots?|kt)\b',s)
    if not m:return False
    factor={'m/s':1,'米/秒':1,'km/h':1/3.6,'公里/小时':1/3.6,'千米/小时':1/3.6,'mph':0.44704}
    return float(m[1])*factor.get(m[2],0.514444)>=10.8

def classify(report):
    for field in ('current','menu','sidebar'):
        scene=condition(report.get(field,''))
        if scene:break
    if scene not in (SNOW,RAIN) and windy(report.get('wind','')):return WIND
    return scene

async def read(start):
    args=[str(HELPER)]+(['--start'] if start else [])
    proc=await asyncio.create_subprocess_exec(*args,stdout=-1,stderr=-3)
    try:out,_=await asyncio.wait_for(proc.communicate(),12)
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    if proc.returncode==3:raise PermissionError('天气读取未授权')
    if proc.returncode:raise OSError('天气不可用')
    return classify(json.loads(out))

async def sync(buddy,link):
    start=True
    previous=None
    while buddy.link is link:
        try:
            scene=await read(start)
            start=False
        except PermissionError:
            if previous!=OFF:print('读取天气需要启动助手的应用具有辅助功能权限。')
            scene=OFF
        except (ValueError,TypeError,AttributeError,OSError,TimeoutError):
            scene=OFF
        if buddy.link is not link:return
        if scene!=previous:
            buddy.outbox.put_nowait((-3,bytes([ord('W'),scene])))
            previous=scene
        await asyncio.sleep(300 if scene else 60)
