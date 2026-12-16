#!/usr/bin/env python3
"""百度贴吧自动签到 - GitHub Actions 入口
用法:
    python run.py                          # 自动读取环境变量 BDUSS
    python run.py --bduss "your_bduss"     # 命令行传入 BDUSS
"""
import argparse
import logging
import os
import random
import time
from datetime import datetime, timezone, timedelta

from tieba_client import SignInError, TiebaClient
import wechat_notify

BJ_TZ = timezone(timedelta(hours=8))
logging.Formatter.converter = staticmethod(
    lambda s: datetime.fromtimestamp(s, BJ_TZ).timetuple()
)
logging.basicConfig(
    level=logging.INFO,
    format="[%(levelname)s] %(asctime)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


def parse_args() -> str:
    parser = argparse.ArgumentParser(description="百度贴吧自动签到")
    parser.add_argument("--bduss", default=None, help="贴吧 BDUSS Cookie 值（优先级高于环境变量）")
    args = parser.parse_args()
    bduss = args.bduss or os.environ.get("BDUSS", "")
    if not bduss:
        parser.error("请通过 --bduss 参数或 BDUSS 环境变量提供 BDUSS")
    return bduss


def sign_round(
    client: TiebaClient,
    forums: list[dict],
    tbs: str,
    stats: dict,
    *,
    delay_range: tuple[float, float],
    extra_rest: tuple[float, float],
    prefix: str = "",
) -> list[dict]:
    """对 forums 执行一轮签到，返回仍然失败的贴吧列表。"""
    failed = []
    total = len(forums)
    for idx, forum in enumerate(forums):
        time.sleep(random.uniform(*delay_range))
        if (idx + 1) % 10 == 0:
            extra = random.uniform(*extra_rest)
            logger.info(f"已处理 {idx + 1}/{total} 个，休息 {extra:.1f}s ...")
            time.sleep(extra)

        fid, fname = forum.get("id", ""), forum.get("name", "")
        result = client.sign_forum(fid, fname, tbs)
        status = result["status"]
        stats[status] += 1

        # 仓库日志公开，只记录序号，不展示关注偏好和接口原文。
        tag = f"({prefix}{idx + 1}/{total})"
        if status == "success":
            rank = f"，第 {result['rank']} 个签到" if result.get("rank") else ""
            logger.info(f"{tag} 签到成功{rank}")
        elif status == "exist":
            logger.info(f"{tag} 今日已签到")
        elif status == "shield":
            logger.warning(f"{tag} 贴吧已被屏蔽")
        else:
            logger.error(f"{tag} 签到失败")
            failed.append(forum)
    return failed


def build_wechat_content(total: int, stats: dict) -> str:
    date_str = datetime.now(BJ_TZ).strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "# 贴吧签到结果",
        f"> 时间：{date_str}",
        f"- 贴吧总数：**{total}**",
        f"- 签到成功：**{stats['success']}**",
        f"- 已经签到：{stats['exist']}",
        f"- 被屏蔽的：{stats['shield']}",
        f"- 签到失败：{stats['error']}",
    ]
    if stats["error"] or stats["shield"]:
        lines.append("> 本轮未全部完成，请查看 Actions 运行日志")
    return "\n".join(lines)


def sign_all(client: TiebaClient, forums: list[dict], tbs: str) -> dict:
    """逐轮只重试失败项。被屏蔽的吧保留在汇总里，不在本轮反复请求。"""
    stats = {"success": 0, "exist": 0, "shield": 0, "error": 0}
    logger.info("开始第 1 轮签到，共 %d 个贴吧", len(forums))
    failed = sign_round(
        client, forums, tbs, stats,
        delay_range=(1.0, 2.5), extra_rest=(5, 10),
    )
    for attempt, delay in enumerate((15, 60), start=1):
        if not failed:
            break
        logger.info("%d 个失败，%d 秒后第 %d 次重试", len(failed), delay, attempt)
        time.sleep(delay)
        tbs = client.get_tbs()
        if not tbs:
            logger.error("刷新 tbs 失败，保留未完成状态")
            break
        stats["error"] = 0
        failed = sign_round(
            client, failed, tbs, stats,
            delay_range=(1.5, 3.0), extra_rest=(5, 8),
            prefix=f"重试 {attempt} ",
        )
    return stats


def run(client: TiebaClient) -> bool:
    started = datetime.now(BJ_TZ).date()
    tbs = client.get_tbs()
    if not tbs:
        raise SignInError("获取 tbs 失败，退出")

    forums = client.get_favorites()
    if not forums:
        raise SignInError("未获取到关注的贴吧，签到结束")

    total = len(forums)
    stats = sign_all(client, forums, tbs)
    summary = [
        "\n========== 签到汇总 ==========",
        f"贴吧总数: {total}",
        f"签到成功: {stats['success']}",
        f"已经签到: {stats['exist']}",
        f"被屏蔽的: {stats['shield']}",
        f"签到失败: {stats['error']}",
    ]
    logger.info("\n".join(summary))

    if datetime.now(BJ_TZ).date() != started:
        raise SignInError("签到跨过北京时间零点，不能确认单日全部完成")

    complete = stats["success"] + stats["exist"] == total
    content = build_wechat_content(total, stats)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as report:
            print(content, file=report)
    wechat_notify.send_markdown(content)
    return complete


def main() -> int:
    try:
        return 0 if run(TiebaClient(parse_args())) else 1
    except Exception as exc:
        # 仅呈现已知故障，避免把带凭证的请求异常写入公开日志。
        reason = str(exc) if isinstance(exc, SignInError) else type(exc).__name__
        logger.error("签到中断：%s", reason)
        wechat_notify.send_markdown(f"# 贴吧签到未完成\n> {reason}，请查看 Actions 日志")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
