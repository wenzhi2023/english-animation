"""Check planned English dialogue for contracted forms."""
import re,sys
from pathlib import Path

pattern=re.compile(r"(?<![a-z])[a-z]+['’‘ʼ＇](?:s|t|ll|ve|d|m|re)(?![a-z])|(?<![a-z])(?:gonna|wanna|gotta|lemme|gimme|kinda|outta)(?![a-z])",re.I)

def validate(paths):
    issues=[]
    for name in paths:
        p=Path(name)
        if p.suffix.lower() not in {'.txt','.md','.srt','.vtt','.csv'}: continue
        for i,line in enumerate(p.read_text(encoding='utf-8-sig').splitlines(),1):
            for m in pattern.finditer(line.replace('**','')):
                issues.append(f'{p}:{i} {m.group()}')
    if issues:
        raise SystemExit('请检查英文缩写或所有格，改为完整句式后再提交。\n'+'\n'.join(issues))

if __name__=='__main__':
    if len(sys.argv)<2: raise SystemExit('请提供待检查的文本文件')
    validate(sys.argv[1:])
