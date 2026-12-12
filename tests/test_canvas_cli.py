import contextlib
import io
import json
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from urllib.error import HTTPError

import canvas_cli as cli


class Response(io.BytesIO):
    def __init__(self, data, link=""):
        super().__init__(json.dumps(data).encode())
        self.headers = {"Link": link}


class Opener:
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.requests = []

    def open(self, request, timeout):
        self.requests.append(request)
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response


class Tests(unittest.TestCase):
    def test_pagination_uses_server_next_url(self):
        next_url = "https://school.test/api/v1/courses?page=opaque"
        opener = Opener(Response([{"id": 1}], f'<{next_url}>; rel="next"'), Response([{"id": 2}]))
        client = cli.CanvasClient("https://school.test", "test-token", opener=opener)
        self.assertEqual(client.pages("courses"), [{"id": 1}, {"id": 2}])
        self.assertEqual(opener.requests[1].full_url, next_url)
        self.assertEqual(opener.requests[0].get_header("Authorization"), "Bearer test-token")

    def test_empty_page_can_have_next_page(self):
        opener = Opener(Response([], '</api/v1/courses?page=2>; rel="next"'), Response([{"id": 2}]))
        self.assertEqual(cli.CanvasClient("https://school.test", "x", opener).pages("courses"), [{"id": 2}])

    def test_foreign_pagination_does_not_receive_token(self):
        for url in ("https://evil.test/api/v1/courses", "http://school.test/api/v1/courses"):
            opener = Opener(Response([], f'<{url}>; rel="next"'))
            with self.assertRaises(cli.CanvasError):
                cli.CanvasClient("https://school.test", "test-token", opener).pages("courses")
            self.assertEqual(len(opener.requests), 1)

    def test_cyclic_pagination(self):
        opener = Opener(Response([], '<https://school.test/api/v1/courses?per_page=100>; rel="next"'))
        with self.assertRaisesRegex(cli.CanvasError, "循环"):
            cli.CanvasClient("https://school.test", "x", opener).pages("courses")

    def test_retry_rate_limit(self):
        opener = Opener(HTTPError("https://school.test", 429, "limit", {"Retry-After": "2"}, None), Response([]))
        waits = []
        self.assertEqual(cli.CanvasClient("https://school.test", "x", opener, waits.append).pages("courses"), [])
        self.assertEqual(waits, [2])

    def test_auth_error_does_not_print_response(self):
        opener = Opener(HTTPError("https://school.test", 401, "sensitive body", {}, None))
        with self.assertRaisesRegex(cli.CanvasError, "HTTP 401") as error:
            cli.CanvasClient("https://school.test", "x", opener).pages("courses")
        self.assertNotIn("sensitive", str(error.exception))
        self.assertEqual(len(opener.requests), 1)

    def test_reject_redirect(self):
        opener = Opener(HTTPError("https://school.test", 302, "redirect", {"Location": "https://other.test"}, None))
        with self.assertRaisesRegex(cli.CanvasError, "重定向"):
            cli.CanvasClient("https://school.test", "x", opener).pages("courses")
        self.assertIsNone(cli.NoRedirect().redirect_request(None, None, 302, "", {}, "https://other.test"))

    def test_non_list_response(self):
        with self.assertRaisesRegex(cli.CanvasError, "列表结构"):
            cli.CanvasClient("https://school.test", "x", Opener(Response({"error": "oops"}))).pages("courses")

    def test_date_window_and_undated(self):
        now = datetime(2026, 9, 20, tzinfo=timezone.utc)
        dates = [now - timedelta(seconds=1), now, now + timedelta(days=14), now + timedelta(days=14, seconds=1), None]
        assignments = [{"id": i, "due_at": date.isoformat() if date else None} for i, date in enumerate(dates)]
        self.assertEqual([row[1]["id"] for row in cli.select_assignments(assignments, now, 14)], [1, 2])
        self.assertEqual([row[1]["id"] for row in cli.select_assignments(assignments, now, 14, include_undated=True)], [1, 2, 4])

    def test_shanghai_conversion(self):
        self.assertEqual(cli.date_label("2026-09-20T16:30:00Z", cli.ZoneInfo("Asia/Shanghai")), "2026-09-21 00:30")

    def test_submission_states(self):
        cases = [({}, "状态未知", False), ({"workflow_state": "unsubmitted"}, "未提交", True),
                 ({"workflow_state": "submitted"}, "已提交", False),
                 ({"workflow_state": "pending_review"}, "已提交·待审核", False),
                 ({"workflow_state": "graded"}, "已评分·无提交记录", False),
                 ({"excused": True, "workflow_state": "unsubmitted"}, "已豁免", False)]
        for sub, label, pending in cases:
            self.assertEqual(cli.status({"submission": sub}), (label, pending))
        for kind in ("on_paper", "external_tool", "none"):
            self.assertFalse(cli.status({"submission_types": [kind], "submission": {"workflow_state": "unsubmitted"}})[1])

    def test_pending_filter(self):
        now = datetime.now(timezone.utc)
        rows = [{"due_at": now.isoformat(), "submission": {"workflow_state": state}} for state in ("unsubmitted", "submitted")]
        self.assertEqual(len(cli.select_assignments(rows, now, 14, only_pending=True)), 1)

    def test_partial_failure_continues(self):
        def pages(client, path, params=None):
            if path == "courses":
                return [{"id": 1, "name": "A"}, {"id": 2, "name": "B"}]
            if path == "courses/1/assignments":
                raise cli.CanvasError("HTTP 403")
            return []
        out, err = io.StringIO(), io.StringIO()
        with patch.dict(os.environ, {"CANVAS_TOKEN": "test-token"}), patch.object(cli.CanvasClient, "pages", pages), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            result = cli.main(["upcoming"])
        self.assertEqual(result, 1)
        self.assertIn("[2] B", out.getvalue())
        self.assertIn("读取不完整", out.getvalue())
        self.assertIn("403", err.getvalue())

    def test_module_items_fetched_separately(self):
        opener = Opener(Response([{"id": 5, "name": "Week 1", "items": [{"title": "partial"}]}]),
                        Response([{"title": "Actual item", "type": "Page"}]))
        client = cli.CanvasClient("https://school.test", "x", opener)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.show_course(client, {"id": 1}, cli.parser().parse_args(["modules"]), datetime.now(timezone.utc), timezone.utc)
        self.assertIn("/modules/5/items?", opener.requests[1].full_url)
        self.assertIn("Actual item", out.getvalue())
        self.assertNotIn("partial", out.getvalue())

    def test_html_and_token_output(self):
        self.assertEqual(cli.plain_html("<p>Hello &amp; welcome</p><script>bad()</script><p>Again</p>"), "Hello & welcome Again")
        with patch.dict(os.environ, {"CANVAS_TOKEN": "private-test-value"}):
            self.assertEqual(cli.clean("private-test-value"), "[REDACTED]")

    def test_no_token_fails_without_network(self):
        with patch.dict(os.environ, {"CANVAS_TOKEN": ""}), patch.object(cli.CanvasClient, "pages") as pages, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(["courses"]), 2)
            pages.assert_not_called()

    def test_restricted_files_fall_back_to_visible_module_links(self):
        opener = Opener(HTTPError("https://school.test", 401, "restricted", {}, None),
                        Response([{"id": 5}]),
                        Response([{"id": 8, "content_id": 10, "type": "File", "title": "Lecture.pdf"},
                                  {"id": 9, "content_id": 10, "type": "File", "title": "Lecture.pdf"}]))
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(cli.CanvasError) as error:
            cli.show_course(cli.CanvasClient("https://school.test", "x", opener), {"id": 1},
                            cli.parser().parse_args(["files"]), datetime.now(timezone.utc), timezone.utc)
        self.assertEqual(error.exception.count, 1)
        self.assertEqual(out.getvalue().count("Lecture.pdf"), 1)
        self.assertIn("不代表完整目录", out.getvalue())


if __name__ == "__main__":
    unittest.main()
