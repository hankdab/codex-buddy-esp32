import asyncio,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'buddy'))
import weather as w

class WeatherTests(unittest.IsolatedAsyncioTestCase):
    def test_conditions(self):
        for expected,labels in [(w.SUN,['晴朗','大部晴朗无云','Clear']),(w.CLOUD,['多云','阴','雾','Partly Cloudy']),(w.RAIN,['小雨','雷阵雨','Drizzle']),(w.SNOW,['阵雪','雨夹雪','Snow']),(w.WIND,['大风','Windy'])]:
            for label in labels:self.assertEqual(w.classify({'current':label}),expected)
    def test_alert_and_outlook(self):
        self.assertEqual(w.classify({'menu':'极端天气警报, 3°C','wind':'风、风速为风力2级\n阵风风速最高每秒15米','current':'多云, 3°','sidebar':'极端天气'}),w.CLOUD)
        for label in ['明天降雨概率55%','暴雪预警','道路结冰','--','未加载','Rain tomorrow','大风警报']:
            self.assertEqual(w.classify({'sidebar':label}),w.OFF)
    def test_default(self):
        self.assertEqual(w.classify({'menu':'小雨, 5°','sidebar':'多云'}),w.RAIN)
        self.assertEqual(w.classify({'menu':'警报','sidebar':'多云'}),w.CLOUD)
        self.assertEqual(w.classify({}),w.OFF)
    def test_wind(self):
        for label in ['风速为风力6级','风速为每秒11米','风速 40 km/h','Wind 27 mph','风力10级']:
            self.assertEqual(w.classify({'current':'晴','wind':label}),w.WIND)
            self.assertEqual(w.classify({'current':'小雪','wind':label}),w.SNOW)
            self.assertEqual(w.classify({'current':'微雨','wind':label}),w.RAIN)
        self.assertFalse(w.windy('风力5级'))
    async def test_delivery(self):
        class Buddy:pass
        b=Buddy();b.link=object();b.outbox=asyncio.Queue()
        async def disconnect(delay):b.link=None
        with patch('weather.read',return_value=w.CLOUD),patch('weather.asyncio.sleep',disconnect):
            await w.sync(b,b.link)
        self.assertEqual(b.outbox.get_nowait(),(-3,b'W\x02'))
    async def test_missing_permission(self):
        class Buddy:pass
        b=Buddy();b.link=object();b.outbox=asyncio.Queue()
        async def disconnect(delay):b.link=None
        with patch('weather.read',side_effect=PermissionError),patch('weather.asyncio.sleep',disconnect):
            await w.sync(b,b.link)
        self.assertEqual(b.outbox.get_nowait(),(-3,b'W\0'))
