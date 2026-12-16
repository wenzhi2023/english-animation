"""Launch the installed Shengying skill without storing credentials here."""
import json,os,sys
from pathlib import Path
base=Path(__file__).resolve().parents[1]
cfg=json.loads((base/'config.json').read_text())
cli=base.parent/cfg['provider']/'scripts/shengying.py'
env=os.environ.copy()
if not env.get('SHENGYING_API_KEY') and sys.argv[1:2] not in (['uuid'],['--version'],['--help']):
    try:
        private=json.loads(Path(cfg['credential_source']).expanduser().read_text())
        if private.get('platform_url')=='https://modalweb.y8h.top' and private.get('api_key'):
            env['SHENGYING_API_KEY']=private['api_key']
    except (OSError,ValueError):
        pass
os.execve(sys.executable,[sys.executable,'-B',str(cli),*sys.argv[1:]],env)
