"""Create/update an authenticated LAN config. TLS certificate/key must already exist."""
import argparse, json, getpass, secrets, hashlib
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('username');p.add_argument('--config',default='lan.json');p.add_argument('--certificate');p.add_argument('--key');p.add_argument('--bind',default='0.0.0.0');args=p.parse_args()
f=Path(args.config);c=json.loads(f.read_text()) if f.exists() else {'users':{}}
if args.certificate:c['certificate']=str(Path(args.certificate).resolve())
if args.key:c['key']=str(Path(args.key).resolve())
if not all(c.get(k) and Path(c[k]).is_file() for k in ('certificate','key')):raise SystemExit('Provide valid TLS certificate and key paths')
pw=getpass.getpass('Password (at least 12 characters): ')
if len(pw)<12 or pw!=getpass.getpass('Confirm password: '):raise SystemExit('Passwords must match and be at least 12 characters')
salt=secrets.token_bytes(16);c['users'][args.username]={'salt':salt.hex(),'hash':hashlib.pbkdf2_hmac('sha256',pw.encode(),salt,300000).hex()};c['bind']=args.bind
f.write_text(json.dumps(c,indent=2));print('Config saved. Restrict file permissions and use Launch-Studio.bat --lan-config',f)
