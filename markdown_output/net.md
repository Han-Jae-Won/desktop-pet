# net.py

## 파일 정보
- 파일명: net.py
- 언어: Python
- 원본 파일: net.py

## 소스 코드

````python
"""
인터넷을 쓰는 펫: 구글 검색(브라우저 열기)·웹 크롤링·뉴스. 시켰을 때만 접속함

- 검색: 구글 검색 결과 페이지를 기본 브라우저로 엶 (결과를 긁어 오지 않음)
- 크롤링: 주소 하나(또는 같은 사이트 몇 쪽)의 글을 모아 파일로 저장. robots.txt 를 지키고 1초씩 쉼
- 뉴스: 구글 뉴스 RSS 의 제목 (개인적·비상업적 용도)
"""
import email.utils
import html
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

import productivity as prod
import shell

AGENT = "Mozilla/5.0 (compatible; personal-page-reader)"
CRAWL_DIR = os.path.join(prod.DATA_DIR, "crawl")
MAX_BYTES, TIMEOUT = 3_000_000, 15
MAX_PAGES, DELAY = 20, 1.0
NEWS = "https://news.google.com/rss"
NEWS_LOCALE = "hl=ko&gl=KR&ceid=KR:ko"


class NetError(Exception):
    """사용자에게 그대로 보여 줄 문제."""


def search_url(query):
    return "https://www.google.com/search?q=" + urllib.parse.quote_plus(query)


def open_url(url):
    """기본 브라우저로 열기. http(s) 주소만. 성공하면 True."""
    if not re.match(r"https?://", url, re.I):
        return False
    try:
        shell.startfile(url)
        return True
    except OSError:
        return False


def safe_url(url):
    """한글이 든 주소도 쓸 수 있게 바꾸고, 쓸 수 없는 주소면 NetError."""
    try:
        p = urllib.parse.urlsplit(url.strip())
        if p.scheme.lower() not in ("http", "https") or not p.hostname or p.username or p.password:
            raise ValueError
        host = p.hostname.encode("idna").decode()
        netloc = f"[{host}]" if ":" in host else host
        if p.port:
            netloc += f":{p.port}"
    except (ValueError, UnicodeError):
        raise NetError(f"쓸 수 없는 주소예요: {url}")
    return urllib.parse.urlunsplit((p.scheme.lower(), netloc, urllib.parse.quote(p.path or "/", safe="/%:@!$&'()*+,;=~-._"),
                                    urllib.parse.quote(p.query, safe="=&%/:?@!$'()*+,;~-._"), ""))


class OnlyWeb(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, safe_url(newurl))


def fetch(url):
    """(마지막 주소, 내용 종류, 글자 부호화, 바이트). 문제가 있으면 NetError."""
    req = urllib.request.Request(safe_url(url), headers={"User-Agent": AGENT, "Accept-Language": "ko,en;q=0.7"})
    try:
        with urllib.request.build_opener(OnlyWeb).open(req, timeout=TIMEOUT) as r:
            data = r.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise NetError(f"너무 커서 읽지 않았어요 (최대 {MAX_BYTES // 1_000_000}MB)")
            return r.geturl(), r.headers.get_content_type(), r.headers.get_content_charset(), data
    except urllib.error.HTTPError as e:
        e.close()
        raise NetError({401: "로그인이 필요한 페이지예요", 403: "사이트가 접근을 막았어요", 404: "페이지가 없어요",
                        429: "사이트가 잠시 쉬라고 해요"}.get(e.code, "사이트가 오류를 냈어요") + f" ({e.code})")
    except urllib.error.URLError as e:
        raise NetError("인증서를 확인할 수 없는 사이트예요" if "CERTIFICATE" in str(e.reason).upper()
                       else "연결하지 못했어요. 인터넷이나 주소를 확인해 주세요")
    except (OSError, ValueError, EOFError) as e:
        raise NetError("시간이 너무 오래 걸려요" if isinstance(e, TimeoutError) else "페이지를 읽지 못했어요")


def decode(data, charset):
    m = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", data[:4096], re.I)
    for enc in (charset, m and m.group(1).decode("ascii"), "utf-8", "cp949"):
        try:
            if enc:
                return data.decode(enc)
        except (LookupError, UnicodeDecodeError):
            pass
    return data.decode("utf-8", "replace")


class PageParser(HTMLParser):
    SKIP = {"script", "style", "noscript", "template", "svg", "head"}
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "ul", "ol",
             "table", "header", "footer", "nav", "main", "blockquote", "pre", "dt", "dd"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title, self.parts, self.links, self.skip, self.in_title = "", [], [], [], False

    def handle_starttag(self, tag, attrs):
        if tag == "title" and not self.title:
            self.in_title = True
        elif tag == "body":
            self.skip = []                       # 닫지 않은 head 때문에 본문까지 빠지지 않게
        elif tag in self.SKIP:
            self.skip.append(tag)
        elif tag in self.BLOCK:
            self.parts.append("\n")
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.links.append(href)

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        elif tag in self.skip:
            while self.skip and self.skip.pop() != tag:
                pass
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        elif not self.skip:
            self.parts.append(data)


def parse_page(text, base):
    """(제목, 본문, [절대 주소])"""
    p = PageParser()
    try:
        p.feed(text)
        p.close()
    except (AssertionError, ValueError):
        pass                                     # 망가진 HTML 은 읽은 데까지만
    lines = [" ".join(s.split()) for s in "".join(p.parts).split("\n")]
    links = []
    for h in p.links:
        try:
            u = urllib.parse.urldefrag(urllib.parse.urljoin(base, h.strip()))[0]
        except ValueError:
            continue
        if re.match(r"https?://", u, re.I) and u not in links:
            links.append(u)
    return " ".join(p.title.split()), "\n".join(s for s in lines if s), links


class Robots:
    """사이트별 robots.txt."""

    def __init__(self):
        self.cache = {}

    def allowed(self, url):
        p = urllib.parse.urlsplit(url)
        root = f"{p.scheme}://{p.netloc}"
        if root not in self.cache:
            rp = urllib.robotparser.RobotFileParser()
            try:
                _, _, charset, data = fetch(root + "/robots.txt")
                rp.parse(decode(data, charset).splitlines())
            except NetError as e:
                # 없으면(404) 제한 없음, 막혔거나 못 읽으면 조심해서 접근하지 않음
                rp.parse([] if "(404)" in str(e) else ["User-agent: *", "Disallow: /"])
            self.cache[root] = rp
        return self.cache[root].can_fetch(AGENT, url)


def crawl(url, pages=1, stop=None, delay=DELAY):
    """주소에서 시작해 같은 사이트를 pages 쪽까지 모음. 반환: [{url, title, text, links}] 와 건너뛴 까닭들."""
    stop = stop or threading.Event()
    robots, todo, seen, out, skipped = Robots(), [safe_url(url)], set(), [], []
    host = None
    while todo and len(out) < pages and len(seen) < pages * 5 and not stop.is_set():
        u = todo.pop(0)
        if u in seen:
            continue
        if seen and stop.wait(delay):
            break
        seen.add(u)
        try:
            if not robots.allowed(u):
                raise NetError("사이트 규칙(robots.txt)이 허락하지 않거나 확인할 수 없어요")
            final, kind, charset, data = fetch(u)
            if urllib.parse.urlsplit(final).netloc != urllib.parse.urlsplit(u).netloc and not robots.allowed(final):
                raise NetError("옮겨 간 사이트의 규칙(robots.txt)이 허락하지 않아요")
            if kind not in ("text/html", "application/xhtml+xml", "text/plain"):
                raise NetError(f"글이 아닌 파일이에요 ({kind})")
        except NetError as e:
            if not out and not todo:
                raise
            skipped.append(f"{u}: {e}")
            continue
        seen.add(final)
        here = urllib.parse.urlsplit(final).netloc
        host = host or here
        if here != host:
            skipped.append(f"{u}: 다른 사이트로 옮겨 가서 뺐어요")
            continue
        text = decode(data, charset)
        title, body, links = ("", text, []) if kind == "text/plain" else parse_page(text, final)
        out.append({"url": final, "title": title or final, "text": body, "links": links})
        for link in links:
            if urllib.parse.urlsplit(link).netloc == host and len(todo) < 300:
                try:
                    todo.append(safe_url(link))
                except NetError:
                    pass
    return out, skipped


def save_crawl(result):
    """모은 글을 파일 하나로. 반환: 파일 위치."""
    os.makedirs(CRAWL_DIR, exist_ok=True)
    host = re.sub(r"[^\w.-]", "_", urllib.parse.urlsplit(result[0]["url"]).hostname or "page")[:60]
    path = os.path.join(CRAWL_DIR, f"{time.strftime('%Y%m%d-%H%M%S')}-{host}.txt")
    n = 2
    while os.path.exists(path):
        path = re.sub(r"(?:-\d+)?\.txt$", f"-{n}.txt", path) if n > 2 else path[:-4] + f"-{n}.txt"
        n += 1
    with open(path, "w", encoding="utf-8") as f:
        for p in result:
            f.write(f"# {p['title']}\n{p['url']}\n\n{p['text']}\n\n링크 {len(p['links'])}개\n"
                    + "".join(f"- {u}\n" for u in p["links"]) + "\n" + "=" * 60 + "\n\n")
    return path


def news(query="", limit=10):
    """[{title, source, when, url}] 구글 뉴스 (최신 주요 뉴스 또는 검색)."""
    url = f"{NEWS}/search?q={urllib.parse.quote_plus(query)}&{NEWS_LOCALE}" if query else f"{NEWS}?{NEWS_LOCALE}"
    return parse_news(fetch(url)[3], limit)


def parse_news(data, limit=10):
    if b"<!ENTITY" in data:
        raise NetError("뉴스를 읽지 못했어요")
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        raise NetError("뉴스를 읽지 못했어요")
    out = []
    for it in root.iter("item"):
        title = html.unescape((it.findtext("title") or "").strip())
        link = (it.findtext("link") or "").strip()
        source = (it.findtext("source") or "").strip()
        if not title or not re.match(r"https?://", link, re.I):
            continue
        if source and title.endswith(" - " + source):
            title = title[:-len(source) - 3]
        try:
            when = email.utils.parsedate_to_datetime(it.findtext("pubDate")).timestamp()
        except (TypeError, ValueError, OverflowError):
            when = None
        out.append({"title": title, "source": source, "when": when, "url": link})
        if len(out) >= limit:
            break
    return out


def ago(when, now=None):
    if not when:
        return ""
    m = max(0, int(((now or time.time()) - when) / 60))
    return f"{m}분 전" if m < 60 else f"{m // 60}시간 전" if m < 1440 else f"{m // 1440}일 전"


class Task:
    """뒤에서 work(stop) 을 돌리고 끝나면 done(결과, 문제) 를 작업 스레드에서 부름."""

    def __init__(self, label, work, done):
        self.label, self.stop = label, threading.Event()

        def run():
            result = why = None
            try:
                result = work(self.stop)
            except NetError as e:
                why = str(e)
            except Exception as e:
                why = f"문제가 생겼어요 ({type(e).__name__})"
            done(self, result, why)
        threading.Thread(target=run, daemon=True).start()
````
