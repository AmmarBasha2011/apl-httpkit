"""Starts the server, calls it, checks the answers. Usage: python test_httpkit.py"""
import sys
import httpkit_funcs as hk

ok = True


def check(name, cond):
    global ok
    print(("PASS  " if cond else "FAIL  ") + name)
    ok = ok and cond


s = hk.خادم_ويب({"/": lambda r: hk.قالب_نص("<b>{{x}}</b>", x=r.استعلام.get("اسم", "")),
                 "/بيانات": lambda r: {"ع": 3},
                 ("POST", "/ارسل"): lambda r: hk.رد_json({"got": r.json()}, 201)}, منفذ=0, خلفية=True)
check("html route with Arabic query", hk.طلب_نص(s.رابط + "/?اسم=عمار") == "<b>عمار</b>")
check("dict becomes JSON, Arabic path", hk.طلب_json(s.رابط + "/بيانات") == {"ع": 3})
check("POST json", hk.ارسل_json(s.رابط + "/ارسل", {"a": 1}) == {"got": {"a": 1}})
try:
    hk.طلب_نص(s.رابط + "/x")
    check("404 raises ConnectionError", False)
except ConnectionError:
    check("404 raises ConnectionError", True)
check("template escapes html", hk.قالب_نص("{{a}}", a="<s>") == "&lt;s&gt;")
try:
    hk.طلب_نص("file:///etc/passwd")
    check("file:// refused", False)
except ValueError:
    check("file:// refused", True)
s.أغلق()
sys.exit(0 if ok else 1)
