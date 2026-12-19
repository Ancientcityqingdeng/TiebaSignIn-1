"""贴吧账号成长等级每日签到，与逐吧签到分别记录结果。"""
import os
import re

import requests

from tieba_client import HEADERS, TBS_URL

GROWTH_URL = "https://tieba.baidu.com/mo/q/usergrowth/commitUGTaskInfo"


class GrowthError(Exception):
    """只传递可公开的固定提示或短错误码。"""


def read_response(response):
    if response.status_code != 200:
        raise GrowthError(f"HTTP {response.status_code}")
    payload = response.json()
    if not isinstance(payload, dict):
        raise GrowthError("响应格式异常")
    return payload


def sign_growth(session):
    login = read_response(session.get(TBS_URL, timeout=12, allow_redirects=False))
    tbs = login.get("tbs")
    if str(login.get("is_login")) not in {"1", "True"} or not isinstance(tbs, str) or not tbs.strip():
        raise GrowthError("未确认登录状态，请检查 BDUSS")

    # 与 aiotieba.Client.sign_growth 一致，仅提交 page_sign。
    payload = read_response(session.post(
        GROWTH_URL,
        data={"tbs": tbs, "act_type": "page_sign", "cuid": "-"},
        timeout=15,
        allow_redirects=False,
    ))
    code = str(payload.get("no"))
    if not re.fullmatch(r"-?[0-9]{1,8}", code):
        raise GrowthError("缺少有效的成长值签到结果码")
    error = str(payload.get("error") or "").strip()
    if error in {"今日已签到", "今天已签到", "今日已签到过", "今天已经签到", "今日已经签到"}:
        return "今日已签到"
    if code != "0":
        raise GrowthError(f"成长值接口错误码 {code}")
    if error.lower() not in {"", "ok", "success", "成功", "操作成功", "签到成功"}:
        raise GrowthError("接口返回了未识别的提示")
    return "签到请求成功（no=0）"


def main():
    bduss = os.getenv("BDUSS", "").strip()
    if not bduss:
        print("贴吧成长值签到未完成，缺少 BDUSS")
        return 1
    try:
        with requests.Session() as session:
            session.headers.update(HEADERS)
            session.cookies.set("BDUSS", bduss, domain="tieba.baidu.com", secure=True)
            result = sign_growth(session)
    except GrowthError as exc:
        print(f"贴吧成长值签到未完成，{exc}")
        return 1
    except (requests.RequestException, ValueError) as exc:
        print(f"贴吧成长值签到未完成，请求或响应异常（{type(exc).__name__}）")
        return 1
    print(f"贴吧成长值 · {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
