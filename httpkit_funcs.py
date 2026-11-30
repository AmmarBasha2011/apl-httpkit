"""
APL - httpkit: طلبات HTTP وخادم ويب صغير وقوالب بالعربي (مكتبة بايثون القياسية فقط).

    طلب_نص("https://example.com")                    نص الصفحة
    طلب_json("https://api.example.com/x")            بيانات JSON كقاموس/قائمة
    ارسل_json("https://api.example.com/x", {"أ": 1}) إرسال POST بـJSON وقراءة الرد
    نزّل_ملف("https://example.com/a.zip", "a.zip")   حفظ ملف
    قالب_نص("أهلا {{اسم}}", اسم="عمار")              ملء قالب
    خادم_ويب({"/": دالة}, منفذ=8000)                 تشغيل خادم صغير
"""
import json as _json
import re as _re
import threading as _threading
import urllib.error as _uerr
import urllib.request as _ureq
from http.server import BaseHTTPRequestHandler as _Handler, ThreadingHTTPServer as _Server
from urllib.parse import parse_qs as _parse_qs, quote as _quote, unquote as _unquote, urlparse as _urlparse

_UA = "APL-httpkit/1.0"


def _open(request, timeout):
    try:
        with _ureq.urlopen(request, timeout=timeout) as response:  # nosec B310 - http(s) only, checked below
            charset = response.headers.get_content_charset() or "utf-8"
            return response.read().decode(charset, "replace")
    except _uerr.HTTPError as error:
        raise ConnectionError("الخادم رد بخطأ %d: %s" % (error.code, error.reason)) from None
    except _uerr.URLError as error:
        raise ConnectionError("تعذر الوصول للرابط: %s" % error.reason) from None


def _check(url):
    if not str(url).lower().startswith(("http://", "https://")):
        raise ValueError("الرابط لازم يبدأ بـ http:// أو https://")
    return _quote(str(url), safe=":/?&=#%+@,;~!$'()*[]")   # Arabic letters in the link are encoded


def طلب_نص(رابط, مهلة=15, ترويسات=None):
    """نص الرد على طلب GET."""
    headers = {"User-Agent": _UA}
    headers.update(ترويسات or {})
    return _open(_ureq.Request(_check(رابط), headers=headers), مهلة)


def طلب_json(رابط, مهلة=15, ترويسات=None):
    """رد GET كبيانات JSON."""
    return _json.loads(طلب_نص(رابط, مهلة, ترويسات))


def ارسل_json(رابط, بيانات, مهلة=15, ترويسات=None):
    """يرسل POST بـJSON ويرجع الرد (JSON لو أمكن، وإلا نص)."""
    headers = {"User-Agent": _UA, "Content-Type": "application/json; charset=utf-8"}
    headers.update(ترويسات or {})
    body = _json.dumps(بيانات, ensure_ascii=False).encode("utf-8")
    text = _open(_ureq.Request(_check(رابط), data=body, headers=headers, method="POST"), مهلة)
    try:
        return _json.loads(text)
    except ValueError:
        return text


def نزّل_ملف(رابط, مسار, مهلة=60):
    """يحفظ محتوى الرابط في ملف ويرجع المسار."""
    request = _ureq.Request(_check(رابط), headers={"User-Agent": _UA})
    try:
        with _ureq.urlopen(request, timeout=مهلة) as response, open(مسار, "wb") as out:  # nosec B310
            while True:
                chunk = response.read(65536)
                if not chunk:
                    break
                out.write(chunk)
    except _uerr.URLError as error:
        raise ConnectionError("تعذر التنزيل: %s" % error.reason) from None
    return مسار


def قالب_نص(نص, **قيم):
    """يستبدل {{اسم}} بالقيمة. اسم ناقص يتساب فاضي. القيم بتتهرّب من HTML تلقائيا."""
    import html as _html

    def fill(match):
        return _html.escape(str(قيم.get(match.group(1).strip(), "")))
    return _re.sub(r"\{\{\s*([^{}]+?)\s*\}\}", fill, نص)


class طلب_ويب:
    """الطلب اللي بيوصل لدالة المسار."""

    def __init__(self, طريقة, مسار, استعلام, جسم):
        self.طريقة = طريقة
        self.مسار = مسار
        self.استعلام = استعلام
        self.جسم = جسم

    def json(self):
        return _json.loads(self.جسم.decode("utf-8")) if self.جسم else None


def رد_json(بيانات, حالة=200):
    return (حالة, "application/json; charset=utf-8", _json.dumps(بيانات, ensure_ascii=False))


def رد_html(نص, حالة=200):
    return (حالة, "text/html; charset=utf-8", نص)


def _normalize(result):
    if isinstance(result, tuple) and len(result) == 3:
        return result
    if isinstance(result, (dict, list)):
        return رد_json(result)
    if result is None:
        return (204, "text/plain; charset=utf-8", "")
    return (200, "text/html; charset=utf-8", str(result))


def _make_handler(routes):
    class Handler(_Handler):
        def log_message(self, *args):
            pass

        def _serve(self, method):
            url = _urlparse(self.path)
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b""
            path = _unquote(url.path)
            handler = routes.get((method, path)) or routes.get(path)
            if handler is None:
                status, kind, text = 404, "text/plain; charset=utf-8", "الصفحة مش موجودة"
            else:
                try:
                    request = طلب_ويب(method, path, {k: v[0] for k, v in _parse_qs(url.query).items()}, body)
                    status, kind, text = _normalize(handler(request))
                except Exception as error:  # noqa: BLE001 - a route bug must not kill the server
                    status, kind, text = 500, "text/plain; charset=utf-8", "خطأ في الخادم: %s" % error
            data = text.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self._serve("GET")

        def do_POST(self):
            self._serve("POST")
    return Handler


class خادم:
    """خادم شغال. .منفذ، .رابط، .أغلق()."""

    def __init__(self, server):
        self._server = server
        self.منفذ = server.server_address[1]
        self.رابط = "http://127.0.0.1:%d" % self.منفذ

    def أغلق(self):
        self._server.shutdown()
        self._server.server_close()


def خادم_ويب(مسارات, منفذ=8000, مضيف="127.0.0.1", خلفية=False):
    """يشغل خادم ويب. المسارات: {"/": دالة} أو {("POST", "/ارسل"): دالة}.

    الدالة بتاخد طلب_ويب وترجع نص أو قاموس (JSON) أو رد_json/رد_html.
    مضيف 127.0.0.1 معناه الجهاز ده بس. خلفية=صواب بيرجع خادم تقدر تقفله.
    """
    server = _Server((مضيف, منفذ), _make_handler(dict(مسارات)))
    if خلفية:
        _threading.Thread(target=server.serve_forever, daemon=True).start()
        return خادم(server)
    print("الخادم شغال على http://%s:%d  (Ctrl+C للإيقاف)" % (مضيف, server.server_address[1]))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


HTTPKIT_FUNCS = {n: "_apl_httpkit." + n for n in (
    "طلب_نص", "طلب_json", "ارسل_json", "نزّل_ملف", "قالب_نص", "رد_json", "رد_html", "خادم_ويب")}
HTTPKIT_PATTERN = r"(?<![\w.\u0600-\u06FF])(" + "|".join(sorted(HTTPKIT_FUNCS, key=len, reverse=True)) + r")\s*\("

HTTPKIT_HELP = [
    "# httpkit - طلبات HTTP وخادم ويب صغير",
    "طلب_نص(رابط) / طلب_json(رابط)      - GET",
    "ارسل_json(رابط, بيانات)            - POST بـJSON",
    "نزّل_ملف(رابط, مسار)               - حفظ ملف",
    "قالب_نص('أهلا {{اسم}}', اسم='س')   - قالب",
    "خادم_ويب({'/': دالة}, منفذ=8000)   - خادم صغير",
]

IMPORT_CHECK = r"_apl_httpkit\."
# The helper functions live in this file, so the program loads it through the library registry.
IMPORT_STATEMENT = ("from core.libraries import registry as _apl_reg; "
                    "_apl_httpkit = _apl_reg.module(next(e for e in _apl_reg.entries() if e['module'] == 'httpkit_funcs'))")
