#!/usr/bin/env python3
"""Read-only Canvas CLI. Python 3.9+, standard library only."""
import argparse
import json
import os
import re
import sys
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class CanvasError(Exception):
    def __init__(self, message, http_status=None, count=0):
        super().__init__(message)
        self.http_status = http_status
        self.count = count


def clean(value):
    text = str(value or "")
    token = os.environ.get("CANVAS_TOKEN", "").strip()
    if token:
        text = text.replace(token, "[REDACTED]")
    return " ".join("".join(c for c in text if not unicodedata.category(c).startswith("C") or c in "\n\t").split())


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class CanvasClient:
    def __init__(self, base_url, token, opener=None, sleep=time.sleep):
        self.base = base_url.rstrip("/")
        parsed = urlsplit(self.base)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username
                or parsed.password or parsed.query or parsed.fragment or parsed.path):
            raise CanvasError("CANVAS_BASE_URL 必须是 HTTPS 站点根地址。")
        if not token or any(c.isspace() for c in token):
            raise CanvasError("请先设置有效的 CANVAS_TOKEN 环境变量。")
        self.origin = (parsed.scheme, parsed.netloc.lower())
        self.token = token
        self.opener = opener or build_opener(NoRedirect())
        self.sleep = sleep

    def validate_url(self, url):
        parsed = urlsplit(url)
        if ((parsed.scheme, parsed.netloc.lower()) != self.origin
                or not parsed.path.startswith("/api/v1/") or parsed.fragment):
            raise CanvasError("拒绝不属于当前 Canvas API 的分页地址。")

    def get(self, url):
        self.validate_url(url)
        for attempt in range(3):
            req = Request(url, headers={"Authorization": "Bearer " + self.token,
                                       "Accept": "application/json",
                                       "User-Agent": "personal-canvas-cli/1.0"})
            try:
                with self.opener.open(req, timeout=30) as response:
                    try:
                        data = json.load(response)
                    except (ValueError, UnicodeError):
                        raise CanvasError("服务器没有返回有效 JSON；请检查 Canvas 地址或登录状态。") from None
                    return data, response.headers.get("Link", "")
            except HTTPError as exc:
                code = exc.code
                retry_after = exc.headers.get("Retry-After", "")
                exc.close()
                if code in (429, 500, 502, 503, 504) and attempt < 2:
                    delay = 2 ** attempt
                    try:
                        delay = float(retry_after)
                    except ValueError:
                        try:
                            delay = (parsedate_to_datetime(retry_after) - datetime.now(timezone.utc)).total_seconds()
                        except (ValueError, TypeError, OverflowError):
                            pass
                    self.sleep(min(30, max(0, delay)))
                    continue
                message = {401: "认证或接口授权失败；若其他接口正常，请检查此接口的权限或 Token 范围。",
                           403: "没有权限读取此内容（也可能受到学校访问限制）。",
                           404: "内容不存在或对你不可见。",
                           429: "请求过于频繁，请稍后重试。"}.get(code, "Canvas 请求失败。")
                if 300 <= code < 400:
                    message = "API 返回重定向；请检查站点地址或认证状态。"
                raise CanvasError(f"HTTP {code}：{message}", http_status=code) from None
            except (URLError, TimeoutError, OSError):
                raise CanvasError("无法连接 Canvas：请检查网络、VPN、代理或证书。") from None

    def pages(self, path, params=None):
        query = {"per_page": 100, **(params or {})}
        url = self.base + "/api/v1/" + path.lstrip("/") + "?" + urlencode(query, doseq=True)
        seen = set()
        rows = []
        while url:
            if url in seen:
                raise CanvasError("服务器返回了循环分页，已停止读取。")
            seen.add(url)
            data, link = self.get(url)
            if not isinstance(data, list) or any(not isinstance(x, dict) for x in data):
                raise CanvasError("API 列表结构异常。")
            rows.extend(data)
            next_url = None
            for match in re.finditer(r'<([^>]+)>\s*;\s*rel="([^"]+)"', link):
                if "next" in match.group(2).split():
                    next_url = urljoin(url, match.group(1))
                    break
            url = next_url
        return rows


def parse_date(value):
    if not value:
        return None
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if result.tzinfo is None:
            raise ValueError
        return result
    except (ValueError, TypeError, AttributeError):
        raise CanvasError("API 返回了无法识别的日期。") from None


def status(assignment):
    sub = assignment.get("submission") or {}
    state = sub.get("workflow_state")
    types = assignment.get("submission_types") or []
    if sub.get("excused"):
        label, pending = "已豁免", False
    elif state == "pending_review":
        label, pending = "已提交·待审核", False
    elif sub.get("submitted_at") or state == "submitted":
        label, pending = ("已提交·已评分" if state == "graded" else "已提交"), False
    elif state == "graded":
        label, pending = "已评分·无提交记录", False
    elif types and set(types) <= {"none", "not_graded"}:
        label, pending = "无需提交", False
    elif "on_paper" in types:
        label, pending = "线下提交·请自行确认", False
    elif "external_tool" in types:
        label, pending = "外部工具·Canvas 未记录提交", False
    elif state == "unsubmitted":
        label, pending = "未提交", True
    else:
        label, pending = "状态未知", False
    flags = []
    if sub.get("missing"):
        flags.append("Canvas 标记缺交")
    if sub.get("late"):
        flags.append("迟交")
    if assignment.get("locked_for_user"):
        flags.append("当前锁定")
    return "·".join([label] + flags), pending


def select_assignments(assignments, now, days, only_pending=False, include_undated=False):
    end = now + timedelta(days=days)
    selected = []
    for assignment in assignments:
        if assignment.get("published") is False:
            continue
        due = parse_date(assignment.get("due_at"))
        if not ((due is not None and now <= due <= end) or (due is None and include_undated)):
            continue
        label, pending = status(assignment)
        if only_pending and not pending:
            continue
        selected.append((due, assignment, label))
    return sorted(selected, key=lambda row: (row[0] is None, row[0] or end, str(row[1].get("name", ""))))


class PlainHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.hidden += 1
        if tag in ("p", "br", "div", "li"):
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.hidden = max(0, self.hidden - 1)
        self.parts.append(" ")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def plain_html(value):
    parser = PlainHTML()
    parser.feed(value or "")
    return clean("".join(parser.parts))


def date_label(value, tz):
    parsed = parse_date(value)
    return parsed.astimezone(tz).strftime("%Y-%m-%d %H:%M") if parsed else "日期未知"


def show_course(client, course, args, now, tz):
    cid = course["id"]
    prefix = f"courses/{cid}"
    if args.command == "upcoming":
        rows = select_assignments(client.pages(prefix + "/assignments", {"include[]": ["submission"]}),
                                  now, args.days, args.unsubmitted, args.include_undated)
        if not rows:
            print("  没有符合筛选条件的作业。")
        for due, item, label in rows:
            when = due.astimezone(tz).strftime("%m-%d %a %H:%M") if due else "未设置 DDL"
            print(f"  {when}  [{label}]  {clean(item.get('name'))}")
            if item.get("html_url"):
                print("    " + clean(item["html_url"]))
        return len(rows)
    if args.command == "modules":
        modules = client.pages(prefix + "/modules")
        for module in modules:
            print(f"  {clean(module.get('name'))}  [{clean(module.get('state', '状态未知'))}]")
            # Always fetch items separately: embedded module items may be truncated.
            for item in client.pages(prefix + f"/modules/{module['id']}/items"):
                requirement = item.get("completion_requirement") or {}
                completed = " · 已完成" if requirement.get("completed") else ""
                print(f"    - [{clean(item.get('type'))}] {clean(item.get('title'))}{completed}")
                if item.get("html_url"):
                    print("      " + clean(item["html_url"]))
        if not modules:
            print("  没有可见模块。")
        return len(modules)
    if args.command == "files":
        try:
            files = client.pages(prefix + "/files")
        except CanvasError as exc:
            if exc.http_status not in (401, 403):
                raise
            print(f"  文件目录接口返回 HTTP {exc.http_status}；以下仅为可见模块中的文件，不代表完整目录。")
            seen = set()
            for module in client.pages(prefix + "/modules"):
                for item in client.pages(prefix + f"/modules/{module['id']}/items"):
                    if item.get("type") != "File":
                        continue
                    key = item.get("content_id") or item["id"]
                    if key in seen:
                        continue
                    seen.add(key)
                    print("  - " + clean(item.get("title")))
                    if item.get("html_url"):
                        print("    " + clean(item["html_url"]))
            if not seen:
                print("  可见模块中没有文件条目；课程完整文件目录仍不可读取。")
            raise CanvasError(f"文件目录受限，已补充显示 {len(seen)} 个模块文件链接（不完整）。", count=len(seen)) from None
        for item in files:
            print(f"  - {clean(item.get('display_name') or item.get('filename'))}  "
                  f"({item.get('size', 0):,} bytes)" + (" [当前锁定]" if item.get("locked_for_user") else ""))
            print(f"    {client.base}/courses/{cid}/files/{item['id']}")
        if not files:
            print("  没有可见文件。")
        return len(files)
    announcements = client.pages("announcements", {
        "context_codes[]": [f"course_{cid}"], "active_only": "true",
        "start_date": (now - timedelta(days=args.days)).isoformat(), "end_date": now.isoformat()})
    announcements.sort(key=lambda x: x.get("posted_at") or x.get("created_at") or "", reverse=True)
    for item in announcements:
        print(f"  {date_label(item.get('posted_at') or item.get('created_at'), tz)}  {clean(item.get('title'))}")
        body = plain_html(item.get("message"))
        if body:
            print("    " + (body if args.full else body[:240] + ("…" if len(body) > 240 else "")))
        if item.get("html_url"):
            print("    " + clean(item["html_url"]))
    if not announcements:
        print("  该时间段没有可见公告。")
    return len(announcements)


def positive_int(value):
    result = int(value)
    if result <= 0:
        raise argparse.ArgumentTypeError("必须是正整数")
    return result


def parser():
    root = argparse.ArgumentParser(description="Canvas 个人学习助手（只读；Token 仅从 CANVAS_TOKEN 读取）")
    sub = root.add_subparsers(dest="command", required=True)
    for name, help_text in [("courses", "列出活动课程"), ("upcoming", "未来 14 天作业 / DDL"),
                            ("modules", "课程模块及内容列表"), ("files", "课程文件列表"),
                            ("announcements", "最近 14 天公告")]:
        cmd = sub.add_parser(name, help=help_text, description=help_text)
        cmd.add_argument("--course", type=positive_int, help="只查看指定课程 ID")
        cmd.add_argument("--timezone", default=os.getenv("CANVAS_TIMEZONE", "Asia/Shanghai"), help="显示时区，默认 Asia/Shanghai")
        if name in ("upcoming", "announcements"):
            cmd.add_argument("--days", type=positive_int, default=14, help="时间范围天数，默认 14")
        if name == "upcoming":
            cmd.add_argument("--unsubmitted", action="store_true", help="只显示 Canvas 明确标记未提交的在线作业")
            cmd.add_argument("--include-undated", action="store_true", help="同时列出未设置截止时间的作业")
        if name == "announcements":
            cmd.add_argument("--full", action="store_true", help="显示公告完整纯文本")
    return root


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        tz = ZoneInfo(args.timezone)
        client = CanvasClient(os.getenv("CANVAS_BASE_URL", "https://learn.hibiuh.edu.cn"),
                              os.getenv("CANVAS_TOKEN", "").strip())
        courses = client.pages("courses", {"enrollment_state": "active"})
        courses = [c for c in courses if "id" in c]
        if args.course:
            courses = [c for c in courses if c["id"] == args.course]
            if not courses:
                raise CanvasError("该课程 ID 不在当前可见的活动课程列表中。")
        courses.sort(key=lambda c: str(c.get("name") or c.get("course_code") or c["id"]).casefold())
        now = datetime.now(timezone.utc)
        print(f"Canvas 学习助手 | {now.astimezone(tz):%Y-%m-%d %H:%M} | {clean(args.timezone)}")
        if args.command == "upcoming":
            print(f"范围：现在至 {(now + timedelta(days=args.days)).astimezone(tz):%Y-%m-%d %H:%M}（含端点）")
            print("提示：不包含已过期作业；外部工具、线下提交及未知状态需自行确认。")
        elif args.command == "announcements":
            print(f"范围：最近 {args.days} 天")
        if not courses:
            print("没有可见的活动课程。")
        failures, count = 0, 0
        for course in courses:
            print(f"\n[{course['id']}] {clean(course.get('name') or course.get('course_code') or '未命名课程')}")
            if args.command == "courses":
                print(f"  {clean(course.get('course_code'))}  {client.base}/courses/{course['id']}")
                continue
            try:
                count += show_course(client, course, args, now, tz)
            except CanvasError as exc:
                failures += 1
                count += exc.count
                print(f"  读取失败：{clean(exc)}", file=sys.stderr)
        print(f"\n共 {len(courses)} 门课程" + (f"，显示 {count} 项" if args.command != "courses" else "")
              + (f"；{failures} 门读取不完整，请勿把失败视为没有待办。" if failures else "。"))
        return 1 if failures else 0
    except ZoneInfoNotFoundError:
        print("错误：时区无效或系统缺少 tzdata。", file=sys.stderr)
        return 2
    except CanvasError as exc:
        print("错误：" + clean(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n已取消。", file=sys.stderr)
        sys.exit(130)
