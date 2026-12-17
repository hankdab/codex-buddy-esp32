"""Rebuild both dial fonts from the OFL Noto Sans SC variable font."""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / 'firmware/roundos/main'


def main(font_path):
    with tempfile.TemporaryDirectory() as tmp:
        font = TTFont(font_path)
        instantiateVariableFont(font, {'wght': 500}, inplace=True)
        font.save(Path(tmp)/'NotoSansSC-500.ttf')
        subprocess.run(['lv_font_conv', '--font', 'NotoSansSC-500.ttf', '--size', '22',
                        '--bpp', '2', '--format', 'lvgl', '--range',
                        '0x20-0x7e,0x3000-0x303f,0x4e00-0x9fff,0xff00-0xffef',
                        '--symbols', '→←↑↱↰…℃·', '--no-kerning', '--lv-font-name', 'ui_font',
                        '--output', 'ui_font.c'], cwd=tmp, check=True)
        (MAIN/'assets/ui_font.c').write_bytes((Path(tmp)/'ui_font.c').read_bytes())

    # Only status messages use this face. Project names use the full CJK font.
    sources = [MAIN/'buddy.c', MAIN/'buddy_ui.c', ROOT/'buddy/bridge.py', ROOT/'buddy/codex_link.py']
    chars = set('·，。…')
    for path in sources:
        chars.update(re.findall(r'[\u4e00-\u9fff]', path.read_text(encoding='utf8')))
    font = TTFont(font_path)
    subsetter = subset.Subsetter()
    subsetter.populate(text=''.join(chars), unicodes=range(32, 127))
    subsetter.subset(font)
    instantiateVariableFont(font, {'wght': 620}, inplace=True)
    with tempfile.TemporaryDirectory() as tmp:
        font.save(Path(tmp)/'NotoSansSC-620.ttf')
        subprocess.run(['lv_font_conv', '--font', 'NotoSansSC-620.ttf', '--size', '28',
                        '--bpp', '4', '--format', 'lvgl', '--range', '0x20-0x7e',
                        '--symbols', ''.join(sorted(chars)), '--no-kerning',
                        '--lv-font-name', 'buddy_status', '--lv-fallback', 'ui_font',
                        '--output', 'buddy_status.c'], cwd=tmp, check=True)
        data = (Path(tmp)/'buddy_status.c').read_bytes()
    (MAIN/'assets/buddy_status.c').write_bytes(data.rstrip()+b'\n')


if __name__ == '__main__':
    main(sys.argv[1])
