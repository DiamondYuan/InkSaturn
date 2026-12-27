"""Compare handwritten EPD213 sources with pinned upstream snapshots. No build outputs."""
import sys
import difflib
from pathlib import Path
import re
import subprocess

if len(sys.argv) != 2:
    raise SystemExit('Usage: python3 research/source_overlap.py /path/to/EPD-nRF5')
ROOT = Path(sys.argv[1]).resolve()
FW = Path(__file__).resolve().parents[1]/'firmware'
REFS = ['06e5711', '25c5288', '17d0c74', '26e9be6']
FILES = ['main.c', 'EPD/EPD_driver.c', 'EPD/SSD16xx.c', 'EPD/EPD_service.c',
         'main.h', 'EPD/EPD_driver.h', 'EPD/EPD_config.h', 'EPD/EPD_service.h',
         'Makefile', 'gcc_nrf52.ld']


def upstream(ref, name):
    if name == 'gcc_nrf52.ld':
        name = 'SDK/17.1.0_ddde560/' + name
    if ref == '25c5288' and name == 'EPD/SSD16xx.c':
        name = 'EPD/SSD1619.c'
    if ref != '06e5711' and name == 'Makefile':
        name = 'Makefile.nRF52'
    if ref == '06e5711' and name == 'Makefile':
        return ''  # The root Makefile builds the desktop emulator.
    return subprocess.check_output(['git','show',f'{ref}:{name}'],cwd=ROOT).decode()


def lines(text, name):
    if name == 'Makefile':
        text = re.sub(r'#.*', '', text)
    else:
        # Preserve string and character literals, including embedded comment markers.
        text = re.sub(r'''"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|//[^\n]*|/\*.*?\*/''',
                      lambda m: ' ' if m[0].startswith('/') else m[0], text, flags=re.S)
    return [' '.join(s.split()) for s in text.splitlines() if re.search(r'\w', s)]


def compare(name):
    local = lines((FW/name).read_text(), name)
    matched, blocks = [], []
    for ref in REFS:
        other = lines(upstream(ref, name), name)
        runs = difflib.SequenceMatcher(None,local,other,autojunk=False).get_matching_blocks()
        matched.append(sum(r.size for r in runs))
        blocks.append({i for r in runs if r.size >= 3 for i in range(r.a,r.a+r.size)})
    return [len(local), *matched, len(blocks[0]), len(set.union(*blocks))]


if __name__ == '__main__':
    print('file | lines | main | v1.8 | PR12 | PR20 | main runs>=3 | union runs>=3')
    rows = [compare(f) for f in FILES]
    for name,row in zip(FILES,rows):
        print(name,*row,sep=' | ')
    for label,subset in [('C',rows[:4]),('headers',rows[4:8]),('C+headers',rows[:8])]:
        print(label,*map(sum,zip(*subset)),sep=' | ')
