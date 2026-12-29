"""Extract the last displayed frame from an approved previous segment."""
import json,sys,subprocess,tempfile
from pathlib import Path
from stage import check,digest,review_path

def extract(folder,source,target):
    ep=Path(folder).resolve()
    state=json.loads((ep/'项目进度.json').read_text())
    part=state['part']
    check(state['stage']==8 and part>1,'仅用于第二段及以后的接续')
    if state.get('version')==4:
        check(state['phase']==3, '已结束分段生成')
    prev=next(item for item in reversed(state['history']) if 'authorization' not in item)
    src=review_path(ep,source)
    files=prev.get("files",{})
    out=Path(target).resolve()
    check(prev.get('stage')==8 and prev['part']==part-1 and files.get(src.relative_to(ep).as_posix(),files.get(str(src)))==digest(src),'必须使用上一段已确认的原片')
    check(out.is_relative_to(ep) and out.suffix=='.png','输出须为剧集目录内的 PNG')
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        f=Path(tmp)/'last.png'
        subprocess.run(['ffmpeg','-v','error','-xerror','-i',str(src),'-map','0:v:0','-fps_mode','passthrough','-update','1',str(f)],check=True)
        check(f.is_file() and f.stat().st_size>0,'未解出尾帧')
        check(not out.exists() or digest(out)==digest(f),'尾帧与已有文件冲突，请核对版本')
        f.replace(out)
    print(out)
if __name__=='__main__': extract(*sys.argv[1:])
