#!/usr/bin/env python3
"""profile404.py DATA_DIR: takes the one-chat profile that setup.sh wrote and saves it as profile-404.json with 404 Engine's settings."""
import json, os, sys
if len(sys.argv) != 2: sys.exit(__doc__)
d = os.path.abspath(sys.argv[1]); src = os.path.join(d, 'profile-one.json')
if not os.path.exists(src): sys.exit(f'{src} not found: run setup.sh first')
c = json.load(open(src)); a = c['args']
ON = 'qhead,rec,att1,joint,gdns,leap,leapflow@1-5,mix5,moez,solo,ehw,khead,dhead,kdense,kple,i2f@2-8,routerw,ehtwo,couple'
c.setdefault('env', {}).update(Q4E_ON=ON, Q4E_COUPLE='1', Q4E_DRAFT_RATE='1')
for k, v in {'--spec': '7', '--lookup': '4', '--max-context': '65536'}.items():
    if k in a: a[a.index(k) + 1] = v
    else: a += [k, v]
c['args'] = [x for x in a if x != '--vision']; c.pop('vision', None)
out = os.path.join(d, 'profile-404.json'); json.dump(c, open(out, 'w'), indent=1); print('wrote', out)
