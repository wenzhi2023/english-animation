"""Check each decoded opening frame before delivery."""
from pathlib import Path
import subprocess,sys

def validate(paths):
    for path in paths:
        if Path(path).suffix.lower() not in {'.mp4','.mov','.m4v','.webm','.mkv','.avi'}:
            continue
        result=subprocess.run(['ffmpeg','-nostdin','-v','error','-xerror','-i',str(Path(path).resolve()),
            '-map','0:V:0','-an','-frames:v','8','-vf','scale=160:90:out_range=full,format=gray',
            '-fps_mode','passthrough','-f','rawvideo','pipe:1'],capture_output=True)
        data=result.stdout
        size=160*90
        if result.returncode or not data or len(data)%size:
            raise SystemExit(f'{path} 开场画面解码失败，请核查视频。')
        for i in range(0,len(data),size):
            frame=data[i:i+size]
            if sum(v<=18 for v in frame)>=0.98*size:
                raise SystemExit(f'{path} 第{i//size+1}帧为黑帧或近黑帧，请修复开场并重新导出。')

if __name__=='__main__':
    validate(sys.argv[1:])
