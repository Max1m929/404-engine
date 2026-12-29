#!/usr/bin/env python3
"""profile404.py DATA_DIR [--long]: takes the one-chat profile that setup.sh wrote and saves it as profile-404.json with 404 Engine's settings.
--long: 256K tokens of context instead of 64K, saved as profile-404-long.json (about 7 GB more RAM)."""
import json, os, sys
args = [x for x in sys.argv[1:] if x != '--long']; LONG = '--long' in sys.argv[1:]
if len(args) != 1 or args[0].startswith('-'): sys.exit(__doc__)
d = os.path.abspath(args[0]); src = os.path.join(d, 'profile-one.json')
if not os.path.exists(src): sys.exit(f'{src} not found: run setup.sh first')
c = json.load(open(src)); a = c['args']
ON = 'qhead,rec,att1,joint,gdns,leap,leapflow@1-5,mix5,moez,solo,ehw,khead,dhead,kdense,kple,i2f@2-8,routerw,ehtwo,couple'
c.setdefault('env', {}).update(Q4E_ON=ON, Q4E_COUPLE='1', Q4E_DRAFT_RATE='1')
for k, v in {'--spec': '7', '--lookup': '4', '--max-context': '262144' if LONG else '65536'}.items():
    if k in a: a[a.index(k) + 1] = v
    else: a += [k, v]
c['args'] = [x for x in a if x != '--vision']; c.pop('vision', None)
out = os.path.join(d, 'profile-404-long.json' if LONG else 'profile-404.json'); json.dump(c, open(out, 'w'), indent=1); print('wrote', out)
