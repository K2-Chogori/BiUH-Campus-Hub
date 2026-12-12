"""Read-only subset of Canvas Study. Each refresh replaces the complete view."""
from datetime import datetime, timezone, timedelta
import re
import time
from .canvas_cli import CanvasClient, CanvasError, clean, parse_date, status

BASE='https://learn.hibiuh.edu.cn'
LOCAL=timezone(timedelta(hours=8))


def client(token=''):
    # New installations never import an ambient token or a different application's account.
    secret=token.strip()
    if not secret:
        raise CanvasError('No saved sign-in',401)
    return CanvasClient(BASE,secret)


def safe_link(url):
    return isinstance(url,str) and bool(re.fullmatch(re.escape(BASE)+r'/courses/\d+/(assignments|quizzes)/\d+/?',url))


def collect(api, now=None):
    now=now or datetime.now(timezone.utc)
    courses=api.pages('courses',{'enrollment_state':'active'})
    rows=[]
    errors=[]
    excluded=review=0
    for c in courses:
        if not isinstance(c.get('id'),int):
            errors.append('Incomplete course')
            continue
        try:
            items=api.pages(f"courses/{c['id']}/assignments",{'include[]':['submission']})
            for a in items:
                if a.get('published') is False:
                    continue
                label, pending=status(a)
                if not pending:
                    excluded+=1
                    if label.startswith(('状态未知','外部工具','线下提交')):
                        review+=1
                    continue
                due=parse_date(a.get('due_at'))
                link=a.get('html_url')
                sub=a.get('submission') or {}
                rows.append(dict(name=clean(a.get('name')),course=clean(c.get('name') or c.get('course_code')),
                                 link=link if safe_link(link) else '',due=due.timestamp() if due else None,
                                 date=due.astimezone(LOCAL).strftime('%Y-%m-%d %H:%M') if due else 'No date',
                                 overdue=bool(due and due<now),locked=bool(a.get('locked_for_user')),
                                 missing=bool(sub.get('missing'))))
        except CanvasError as exc:
            if exc.http_status==401:
                raise
            errors.append('Restricted' if exc.http_status==403 else 'Read failed')
    rows.sort(key=lambda r:(r['due'] is None,r['due'] or 0,r['name']))
    return dict(rows=rows,courses=len(courses),excluded=excluded,review=review,errors=errors)


def refresh(token=''):
    start=time.perf_counter()
    try:
        data=collect(client(token))
        return dict(**data,state='Partial' if data['errors'] else 'Updated',
                    when=time.strftime('%H:%M:%S'),seconds=round(time.perf_counter()-start,3))
    except CanvasError as exc:
        msg={401:'Sign in again or check API access',403:'Access denied',429:'Rate limited'}.get(
            exc.http_status,'Check connection, sign-in or API response')
    except Exception:
        msg='Canvas data unavailable'
    return dict(state=msg,when=None,rows=[],errors=[msg])
