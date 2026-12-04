# 常驻意识流（Resident Consciousness）

AstrBot 常驻角色扮演插件：给机器人一条 24 小时后台生命时钟。无人说话时，它也在持续推进精力、社交电量、无聊度和情绪，并按门控脉冲唤醒模型决定“此刻在干嘛、想不想说话”。

- 插件 ID：`astrbot_plugin_living_agent`
- 版本：`0.4.0`（M1–M5 代码完成）
- 要求：AstrBot `>=4.0.0`，Python `3.10+`
- 额外依赖：无（仅标准库 + AstrBot API）

## 安装

将压缩包解压到 AstrBot 的 `data/plugins/` 下，确认目录结构为：

```text
data/plugins/astrbot_plugin_living_agent/
  main.py
  metadata.yaml
  _conf_schema.json
  core/
```

重启 AstrBot，在插件管理页启用并配置。

## 最小配置

1. **providers**
   - `decision_provider_id`：脑干决策小模型（读约 400 Token 状态纸条，输出 JSON 生活决策）。
   - `chat_provider_id`：人格表达主模型（主动发言、每日复盘）。
   - 留空则回退到默认 Provider。
2. **persona**
   - `role_name`、`core_tags`、`full_persona`、`playful_meta_rules`。
3. **social**
   - 用管理员指令 `/rc bind` 绑定当前会话，或直接填 `allowed_umos`。
   - `dry_run` 在 `debug` 下默认为 `true`：只记录、不真正发群消息。确认行为正常后再改为 `false`。
4. **schedule**
   - 脉冲频率防呆护栏（心跳间隔、清醒脉冲上下限、单次睡眠兜底上限、挂起念头 TTL）；具体何时入睡/起床由 AI 根据精力与当前事件自主决定。
5. **external**（可选）
   - 天气：`weather_enabled: true`，填写 `weather_latitude` / `weather_longitude` / `weather_location_name`。
   - RSS：填 `rss_feeds`，用 `interest_keywords` 做 0-LLM 预过滤。
   - 外部内容会被标记为“不可信数据”，只作灵感。
6. **reflect**
   - 默认每天 23 点把当天 `life_logs` 压缩成日记忆，并更新各会话的长期印象。

## 管理员指令

| 指令 | 作用 |
|---|---|
| `/rc status` | 查看内稳态、当前场景、下次脉冲、绑定状态 |
| `/rc bind` / `/rc unbind` | 绑定/解绑当前会话 |
| `/rc tick` | 手动触发一次心跳脉冲 |
| `/rc diary` | 查看最近内心日记与日记忆 |
| `/rc stats` | 查看累计/今日 Token 与主动发言统计 |
| `/rc resetcooldown` | 重置当前会话的主动发言冷却与今日计数 |
| `/rc sparks` | 查看缓存的外部灵感火花 |
| `/rc reflect` | 手动执行一次每日复盘（覆盖今日日记忆） |

## 工作机制

```text
旁听消息（0 Token） → 体感增量 + 会话雷达
        ↓
内稳态 tick（0 Token） → 精力/社交电量/无聊/情绪 + 物理时钟
        ↓ 跨过门控阈值
脑干小模型 → JSON 决策（动作/地点/时长/内心独白/想不想说话/挂起念头）
        ↓
主动发言门控（单会话冷却 + 每日上限）→ 主模型组织语言 → 发送并写回会话历史
        ↓
每日 reflect → 日记忆 + 群友印象
```

## 本地测试

```bash
python -m unittest discover -s tests
```

当前共 50 项单元测试，覆盖感知规则、自主睡眠与脉冲门控、决策解析、SQLite 持久化、脉冲循环、主动发言、会话历史同步、睡眠待回、天气/RSS 解析、每日复盘与统计。

## 已知说明

- 深睡时非指令 @ 会静默进入待办，醒来后补回；仅管理员指令会放行。
- 睡前待回补发可以突破当日主动发言额度（每会话每夜最多补一次），但仍受单会话冷却约束。
- 未做真实 AstrBot 实机联调；首次使用建议保持 `dry_run: true`，用 `/rc tick` 观察 `life_logs` 和 `/rc diary`。
- “忙碌/专注时延迟回复”尚未实现；深睡待回已实现。
