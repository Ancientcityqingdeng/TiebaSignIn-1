<div align="center"> 
<h1 align="center">贴吧签到助手</h1>
<img src="https://img.shields.io/github/issues/LuoSue/TiebaSignIn-1?color=green">
<img src="https://img.shields.io/github/stars/LuoSue/TiebaSignIn-1?color=yellow">
<img src="https://img.shields.io/github/forks/LuoSue/TiebaSignIn-1?color=orange">
<img src="https://img.shields.io/github/license/LuoSue/TiebaSignIn-1?color=ff69b4">
<img src="https://img.shields.io/github/languages/code-size/LuoSue/TiebaSignIn-1?color=blueviolet">
</div>

# 简介

用的是手机端的接口，签到经验更多，用户只需要填写`BDUSS`即可，使用Github Actions自动签到。

# 功能

+ 贴吧自动签到
+ 签到结果通过企业微信群机器人推送到企业微信群

# 使用方法

## 1.fork本项目
### 必须检查的仓库设置

1. 确保 `Settings -> Actions -> General` 中 Actions 处于启用状态。`tieba.yml` 中的 `workflow-keepalive` job 已配置 `actions: write` 权限，无需授予仓库 `Read and write permissions`。

2. 确保仓库没有被 Archived（Settings -> General -> Danger Zone: Archive repository）。

## 2.获取BDUSS

在网页中登录上贴吧，然后按下`F12`打开调试模式，在`cookie`中找到`BDUSS`，并复制其`Value`值。

![](./assets/获取BDUSS.gif)

## 3.将BDUSS添加到仓库的Secrets中

Name | Value
-|-
BDUSS | xxxxxxxxxxx

将上一步骤获取到的`BDUSS`粘贴到`Secrets`中

![](./assets/添加BDUSS.gif)

## 4.可选：将 WECHAT_WEBHOOK_KEY 添加到仓库的 Secrets 中

Name | Value
-|-
WECHAT_WEBHOOK_KEY | 企业微信群机器人 Webhook 地址里 key= 后面那一段

在你 fork 的仓库 Settings → Secrets and variables → Actions → New repository secret 加一条

## 5.开启actions

默认`actions`是处于禁止的状态，需要手动开启。

![](./assets/开启actions.gif)

## 6.启动与检查

在 Actions → Daily Tieba Sign-In → Run workflow 选择默认分支并运行。修改 master 上的签到脚本、单元测试或该工作流时也会自动运行测试并检查签到。测试使用模拟数据，不使用仓库密钥。

### 自动签到规则

- 每天按北京时间 00:17、06:37、12:47、18:23、21:43 计划检查。GitHub 可能延迟触发，按任务实际运行当天签到。不同批次串行执行。
- 获取完整关注列表后，首轮失败项会在 15 秒和 60 秒的等待后分别重试。屏蔽项单独统计。登录失败、关注列表异常、仍有未完成的吧或执行跨过零点时，任务标为失败，不写入新的完成记录。
- 全部成功或已签后，Actions 缓存中只记录北京时间日期。当日后续任务直接跳过，缓存失效时会重新检查。当天新关注了吧或更换了账号，可手动勾选 `force` 重新检查。
- 在 Actions 运行摘要中查看结果和失败提示。配置 `WECHAT_WEBHOOK_KEY` 后会推送实际签到结果，跳过时不推送。当天若所有调度均未启动，工作流无法自行发出提醒。
- `workflow-keepalive` 每天随其中一轮计划运行。无需提交 `run.txt`。

本地测试（Python 3.11，安装 `requests` 后）可运行 `python -m unittest -v test_signin`。

## 2026-9-11

+ 增加了推送签到结果到企业微信群机器人功能

## 2026-5-30

+ 代码重构

+ 修改 API 以及签到策略

## 2020-11-01

+ 代码重构

+ 修改签到策略

大大提高一次运行，贴吧签到的成功率，基本很少的贴吧会签到失败。

+ 去除多用户的支持

+ 增加支持server酱推送，可以推送至微信

## 2020-10-19

~~增加支持多账户签到，每个账号的`BDUSS`使用`&&`分割，具体格式如下。~~
