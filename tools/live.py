"""Read-only measurements without personal fields."""
from datetime import datetime
import json
import time
from src import canvas, network


def stamp():
    return datetime.now().astimezone().isoformat(timespec='seconds')


def run():
    cfg=network.ROOT/'config.json'
    m=network.Monitor(json.loads(cfg.read_text(encoding='utf-8-sig')) if cfg.exists() else {})
    records=[]
    for i in range(3):
        start=time.perf_counter()
        m.check()
        records.append(dict(at=stamp(),module='Network',network=m.info['network'],
                            state=m.info['state'],seconds=round(time.perf_counter()-start,3),
                            recovery=m.info['recovery']))
        if i<2:
            time.sleep(30)
    from src.settings import Settings
    api=canvas.client(Settings().secret('canvas') or '')
    start=time.perf_counter()
    r=canvas.collect(api)
    elapsed=round(time.perf_counter()-start,3)
    due=[a['due'] for a in r['rows'] if a['due'] is not None]
    matches=checked=0
    for a in r['rows'][:3]:
        if not a['link'] or '/assignments/' not in a['link']:
            continue
        obj,_=api.get(a['link'].replace(canvas.BASE,canvas.BASE+'/api/v1')+'?include%5B%5D=submission')
        d=canvas.parse_date(obj.get('due_at'))
        sub=obj.get('submission') or {}
        checked+=1
        matches+=int(sub.get('workflow_state')=='unsubmitted' and not sub.get('submitted_at')
                     and not sub.get('excused') and (d.timestamp() if d else None)==a['due']
                     and obj.get('html_url')==a['link'] and canvas.clean(obj.get('name'))==a['name'])
    records.append(dict(at=stamp(),module='Canvas',courses=r['courses'],incomplete=len(r['errors']),
                        pending=len(r['rows']),links=sum(bool(a['link']) for a in r['rows']),
                        undated=len(r['rows'])-len(due),overdue=sum(a['overdue'] for a in r['rows']),
                        sorted=due==sorted(due) and all(a['due'] is None for a in r['rows'][len(due):]),
                        sample=checked,matches=matches,seconds=elapsed))
    return records


if __name__=='__main__':
    print(json.dumps(run(),indent=2))
