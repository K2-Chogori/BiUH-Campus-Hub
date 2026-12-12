"""Bind only the currently confirmed campus Ethernet adapter and gateway."""
from pathlib import Path
import json
from src.network import current, fingerprint, ROOT

if __name__=='__main__':
    card=current()
    if not card or not card['campus'] or card['kind']!='ethernet':
        raise SystemExit('No unique campus Ethernet route.')
    if input('Confirm you are on the dormitory wired campus network by typing DORM: ').strip()=='DORM':
        path=ROOT/'config.json'
        cfg=json.loads((path if path.exists() else ROOT/'config.example.json').read_text(encoding='utf-8-sig'))
        cfg['wired_dorm']=fingerprint(card)
        path.write_text(json.dumps(cfg,indent=2),encoding='utf-8')
        print('Bound for recognition only. Recovery remains off.')
