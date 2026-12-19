"""贴吧账号成长等级每日签到，与逐吧签到分别记录结果。"""
import os
import re

import requests

from tieba_client import TiebaClient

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


def sign_growth(client):
    tbs = client.get_tbs()
    if not tbs:
        raise GrowthError("未取得有效登录校验信息，未提交成长值签到")

    # 与 aiotieba.Client.sign_growth 一致，仅提交 page_sign。
    payload = read_response(client.session.post(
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
    # 仅在响应明确给出本次增量时记录数字，避免把总分、预测奖励或其他数据写入日志。
    data = payload.get("data")
    if isinstance(data, dict):
        for key in ("toast", "msg", "message", "tip"):
            message = data.get(key)
            if isinstance(message, str) and len(message) <= 100:
                match = re.fullmatch(r"(?:(?:今日)?签到成功[！!，,\s]*)?成长值\s*[+＋]\s*([0-9]{1,4})[！!。]?", message.strip())
                if match:
                    return f"签到请求成功（no=0），接口提示成长值 +{int(match[1])}"
    return "签到请求成功（no=0）"


def main():
    bduss = os.getenv("BDUSS", "").strip()
    if not bduss:
        print("贴吧成长值签到未完成，缺少 BDUSS")
        return 1
    try:
        client = TiebaClient(bduss)
        with client.session:
            result = sign_growth(client)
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
