"""Verify an explicitly confirmed campus sign-in through the school's Canvas form."""
from html.parser import HTMLParser
from http.cookiejar import CookieJar
from urllib import request,parse,error
from .canvas import BASE

LOGIN=BASE+'/login/ldap'
USER='pseudonym_session[unique_id]'
PASSWORD_FIELD='pseudonym_session[password]'


class Unavailable(Exception):
    """No sign-in was sent. Only this outcome permits a PaperCut fallback."""


class NotVerified(Exception):
    pass


class SchoolRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        url=parse.urlsplit(newurl)
        if (url.scheme!='https' or url.netloc!='learn.hibiuh.edu.cn'
                or (req.data is not None and code not in (301,302,303))):
            raise NotVerified
        result=super().redirect_request(req,fp,code,msg,headers,newurl)
        if not result or result.data is not None:
            raise NotVerified
        return result


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.form=False
        self.forms=0
        self.fields={}
        self.inputs={}
        self.ids=set()

    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if a.get('id'):
            self.ids.add(a['id'])
        if tag=='form':
            self.form=(a.get('id')=='login_form' and (a.get('method') or '').lower()=='post'
                       and parse.urljoin(LOGIN,a.get('action') or '')==LOGIN)
            self.forms+=int(self.form)
        if tag=='input' and self.form and a.get('name'):
            name=a['name']
            self.inputs[name]=a.get('type')
            if a.get('type')=='hidden' and name in ('utf8','authenticity_token','redirect_to_ssl'):
                self.fields[name]=a.get('value','')

    def handle_endtag(self,tag):
        if tag=='form':
            self.form=False

    def credentials(self,pair):
        if (self.forms!=1 or not self.fields.get('authenticity_token') or
                self.inputs.get(USER)!='text' or self.inputs.get(PASSWORD_FIELD)!='password'):
            raise NotVerified
        return parse.urlencode({**self.fields,USER:pair['user'],PASSWORD_FIELD:pair['password'],
                                'pseudonym_session[remember_me]':'0'}).encode()


def _page(opener,req):
    with opener.open(req,timeout=12) as response:
        if response.status!=200 or not response.url.startswith(BASE+'/'):
            raise NotVerified
        page=Page()
        page.feed(response.read(2000000).decode('utf-8','replace'))
        return page


def verify(pair):
    # Separate short-lived cookie jar. No API token, browser profile or remember-me.
    jar=CookieJar()
    opener=request.build_opener(SchoolRedirect(),request.HTTPCookieProcessor(jar))
    try:
        try:
            page=_page(opener,LOGIN)
        except error.HTTPError as exc:
            if 500<=exc.code<600:
                raise Unavailable from None
            raise NotVerified from None
        except OSError:
            raise Unavailable from None
        req=request.Request(LOGIN,data=page.credentials(pair),headers={'Origin':BASE,'Referer':LOGIN})
        result=_page(opener,req)
        if ('global_nav_profile_link' not in result.ids or 'global_nav_courses_link' not in result.ids
                or 'login_form' in result.ids):
            raise NotVerified
    except (Unavailable,NotVerified):
        raise
    except Exception:
        # Never replay a submitted sign-in on a network error, rejection or challenge.
        raise NotVerified from None
    finally:
        jar.clear()
