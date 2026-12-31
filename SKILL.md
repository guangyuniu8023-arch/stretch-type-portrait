---
name: stretch-type-portrait
description: 将用户上传的 1 段竖屏人像/舞蹈/街拍视频（推荐，还原舞蹈/人像动态镜头）或 1 张竖屏人像照片（单素材输入，自动附加柔和推镜动效；不支持多图轮播）离线渲染为 9:16「人像前的伸缩大字」快节奏英文动态排版短视频（720×1280、24fps、默认 10 秒可配至 28.6 秒 H.264 MP4，默认纯英文画面文案）。满幅人像画面前置高窄拉伸无衬线、高对比衬线与手写体英文大字，沿上/中/下三带快切叠加，含弹性伸缩入场、隔帧闪烁重音、自动按局部亮度切换高对比字色与轻柔阴影，以及尾段干净的由右向左裁切退场。不用于多图轮播、静态海报或交互网页。
license: "MIT"
---

# 人像前的伸缩大字 · Stretch Type over Portraits

**看画面定节奏词组与时长 → 投放素材与完整 Skill 包至沙箱工作区 → 执行唯一固定脚本生成 MP4 → 私下审阅 6 帧联系表 → 仅发布唯一最终 MP4。**

**输入媒体类型规则**：仅支持单素材输入——**1 段竖屏视频为主（推荐，原模版为舞蹈/人像动态镜头），兼容 1 张竖屏人像照片（自动附带柔和推镜动效）；不支持多图轮播或拼贴**。

本 Skill 100% 离线运行（仅依赖 Python 标准库、`Pillow`、`NumPy` 与本地 `ffmpeg`，零联网、零额外装包），支持 `.mp4/.mov/.mkv/.webm` 视频（短于目标时长时平滑循环）与 `.jpg/.png/.webp` 静态照片双输入，输出 720×1280、24fps、默认 10.0 秒（可配置至 28.625 秒）高清 H.264 `yuv420p` MP4。音频默认采用 `"reference"` 模式（优先封装随包参考音轨或本地 `bgm_path`；传 `"original"` 可保留视频原声；无可用音轨时输出干净无声 MP4，绝不合成怪异电子音效）。

---

## 执行流程

1. **查看上传素材并定制场景契合词组（必做）**
   - 必填 **1 段竖屏视频（推荐）或 1 张竖屏照片**作为 `source`（单素材输入，不支持多图轮播）；若仅安装 Skill 或未提供素材，先请用户上传视频或照片，不执行渲染。
   - **画面文字语言铁律**：画面内文字严格默认保持纯英文（与原片英文排版美学一致）：哪怕用户用中文发指令，画面里生成的全部文案也必须写自然、克制、贴合画面的英文，切勿自行写成中文以免违和；仅当用户明确要求「文字改成中文」或亲自给出指定中文词句时，才可使用中文。
   - **文案必须与上传画面真实内容相关，严禁照搬模板示例词（如 `TIME`、`COLOR`、`AGAIN`、`infinite`、`summer days`、`WITHME`）、严禁胡编画面里没有的季节/天气/元素、严禁贴幼稚标签**：必须根据上传视频或照片中真实可见的人物神态、穿着、动作与光影氛围，定制 8–16 个直接、有律动感的英文短词填入 `words`（建议单词 3–8 个英文字母，便于高窄拉伸呈现杂志感）：
     - 暗调近景人像自拍 → `["QUIET", "CLOSER", "SHADOW", "STILL", "AGAIN", "PULSE", "midnight", "soft", "gaze", "STAYHERE", "TRUE"]`
     - 练习室舞蹈/律动片段 → `["MOVE", "FASTER", "RHYTHM", "DROP", "AGAIN", "STEP", "electric", "flow", "now", "ONBEAT", "ALIVE"]`
     - 户外街拍/城市漫步 → `["WALK", "THROUGH", "STREET", "LIGHT", "DRIFT", "PACE", "cityline", "open", "air", "RIGHTNOW", "FREE"]`
   - 若用户明确指定了文案或目标时长，严格按要求填入 `words` 与 `duration`（`3.0–28.625` 秒）。详见[参数与字段说明](references/params.md)。

2. **投放素材与完整 Skill 包至沙箱工作区**
   - 将用户视频/照片（及可选本地 `bgm_path`）与本 Skill 完整目录（含 `scripts/render.py` 与 `assets/fonts/`）投放到**沙箱工作区**，后续仅使用返回的真实相对路径。
   - 严禁传入外部 URL、绝对路径、`..` 路径或内部素材代号。

3. **执行唯一固定渲染命令**
   - 在沙箱工作区根目录直接执行唯一固定命令，所有参数通过 `--config-json` 一次直传：

```text
python3 '<包相对路径>/scripts/render.py' --out '<工作区内本次输出目录>' --config-json '{"source":"<素材相对路径>","duration":10.0,"words":["QUIET","CLOSER","SHADOW","STILL","AGAIN","PULSE","midnight","soft","gaze","STAYHERE","TRUE"]}'
```

   - **单引号转义规则**：Bash 外层使用单引号包裹路径与 JSON，JSON 内统一双引号；若文案含英文撇号 `'`，在 Shell 层必须转义为 `'\''`。
   - **硬性执行边界**：严禁现场编写或修改 Python/HTML/JS 脚本、严禁另写临时 `.json` 文件、严禁联网下载依赖或字体、严禁交付交互 HTML 页面或静态图代替唯一 MP4 视频。

4. **按 stdout JSON 状态推进与私下视觉验收**
   - 退出码 `0` 时，`stdout` 返回单个 JSON，包含 `artifact.relative_path`（`outputs/final.mp4`）与 `qa.keyframes_relative_path`（`work/qa_keyframes.png` 6 帧 2×3 联系表）。
   - **私下质检与发布严格隔离**：先用宿主文件查看能力**仅私下读取** `qa.keyframes_relative_path` 验收，严禁将质检图发给用户。
   - **视觉验收门槛**：
     - 满幅 9:16 竖屏人像主体清晰、构图居中不过度裁切五官；
     - 6 帧联系表清晰展现开场人像、单行高窄拉伸大字、衬线重音、上下双带堆叠、三字体编排组（无衬线+紧凑体+手写体）以及顶部收束大字；
     - 文字在局部亮暗背景下对比度充足、阴影柔和自然、无叠字糊团、无左右越界裁切或乱码；
     - 编码符合 720×1280、24fps H.264 `yuv420p` `+faststart`。
   - 若人物位置偏移或单词过长导致略显拥挤，全任务最多进行 **1 次**有明确依据的 JSON 修正（如调整 `focus`、精简词长或指定 `text_color`）并重跑同一命令，重新私下验收；退出码 `1` 时按 `error.remedy` 最多修正 1 次，严禁循环重试。

5. **仅发布唯一最终 MP4 并收尾**
   - 质检通过后，**仅发布唯一最终**视频成品 `artifact.relative_path`（`outputs/final.mp4`）。
   - 若宿主工具将**读取列表与发布列表分开**，务必将最终 MP4 相对路径同时原样填入两者，**严禁**将 `work/qa_keyframes.png` 混入发布列表。
   - 确认发布成功后用简洁自然的简体中文简短收尾，绝不暴露沙箱路径、错误码或脚本文件名。

---

## stdout 状态机与常见定制示例

| `status` | 退出码 | 关键返回字段 | 下一步动作 |
| :--- | :---: | :--- | :--- |
| `"success"` | `0` | `artifact.relative_path`、`qa.keyframes_relative_path`、`checks.word_events` | 私下审阅 6 帧联系表并确认达标后，仅发布唯一最终 MP4。 |
| `"failed"` | `1` | `error.code`、`error.message`、`error.remedy` | 按提示做全任务最多 1 次有依据的 JSON 修正并重跑，不循环重试。 |

```text
# 1. 10 秒竖屏人像节奏快切（自动高对比白字/暗影，适配暗调人像）
python3 '<包相对路径>/scripts/render.py' --out 'outputs/stretch_type' --config-json '{"source":"inputs/portrait.mp4","duration":10.0,"words":["QUIET","CLOSER","SHADOW","STILL","AGAIN","PULSE","midnight","soft","gaze","STAYHERE","TRUE"]}'

# 2. 长版 24 秒舞蹈混剪（保留原视频音频）
python3 '<包相对路径>/scripts/render.py' --out 'outputs/stretch_type' --config-json '{"source":"inputs/dance.mp4","duration":24.0,"audio_mode":"original","words":["MOVE","FASTER","RHYTHM","DROP","AGAIN","STEP","electric","flow","now","ONBEAT","ALIVE"]}'
```

- **自动高对比文字配色**：`text_color` 默认 `"auto"`，通常渲染奶油白 `#fffefa` 配轻柔暗影；当局部背景过亮（如雪景或纯白墙）时自动切换深炭色 `#141216`，亦可手动指定 HEX。
- **灵活时长扩展**：`duration` 支持 `3.0–28.625` 秒，长视频自动扩展多轮编排循环并保持隔帧闪烁与右向左裁切退场节奏。

---

## 随包资源

- `scripts/render.py`：动态排版编排、高窄字形拉伸、自动高对比配色、隔帧闪烁与右向左裁切退场固定渲染脚本。
- `references/params.md`：完整 JSON 参数表、编排节拍说明与错误码指南。
- `assets/fonts/Oswald-Bold.ttf`：主体高窄紧凑无衬线拉伸字体。
- `assets/fonts/PlayfairDisplay-Black.ttf`：高对比杂志衬线重音字体。
- `assets/fonts/GreatVibes-Regular.ttf`：优雅铜版花体书法点缀字体（还原参考片中段花体词槽，预留充足上下边距防止花体连笔裁切）。
- `assets/fonts/NotoSansSC-Bold.ttf`：仅在用户明确指定中文文案时的字形兜底。
- `assets/fonts/OFL.txt`：随包字体 SIL Open Font License 授权文本。

---

## 停止准则

- 修正达到 1 次上限后仍不满足视觉验收、环境缺少 `ffmpeg` 或发布受阻时，立即停止并如实告知用户，**绝不发布缺陷视频**。
