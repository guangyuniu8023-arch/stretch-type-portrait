# 参数与字段说明 · stretch-type-portrait

## 固定与可配输出规格

- **画幅与分辨率**：`720 × 1280`（9:16 竖版）
- **帧率与时长**：`24 fps`，默认 `10.0` 秒（`240` 帧），可配置范围 `3.0–28.625` 秒（最多 `687` 帧）
- **动态排版编排（按总时长自动伸缩节奏槽位）**：
  - 开场短暂呼吸留白，先建立人像主角锚点
  - 单行超高纵向拉伸粗体字（中下带与顶部带轮替，入场 4 帧弹性伸缩定格）
  - 偶发隔帧闪烁（strobe）高能重音词槽
  - 上下双带同步堆叠大字（上带 + 中下带齐现）
  - 多字体编排组合（高窄无衬线顶字 `Oswald-Bold.ttf` + 紧凑无衬线中左 + 优雅铜版花体书法中右 `GreatVibes-Regular.ttf` + 紧凑小字标签）
  - 尾段与收束词槽执行干净的**由右向左裁切退场（right-to-left wipe）**
- **视频编码**：H.264（`libx264`）、`yuv420p`、`+faststart`、默认 `crf=18`
- **音频策略**：默认 `"reference"`（优先封装随包参考音轨或 `bgm_path`；传 `"original"` 可保留原视频音轨；无可用音轨或传 `"mute"` 时输出干净无声 MP4，不添加程序合成音效）
- **质检产物**：`<out>/work/qa_keyframes.png`（6 帧 2×3 联系表，仅内部质检，严禁对外发布）

## JSON 配置字段

| 字段 | 类型 | 默认值 | 说明 |
| :--- | :--- | :--- | :--- |
| `source` | `string` | 必填 | 用户竖版视频（`.mp4/.mov/.mkv/.webm`）或照片（`.jpg/.png/.webp`）沙箱相对路径（兼容 `video`/`photo`/`photos[0]`） |
| `words` | `string[]` | 12 组默认英文词 | 4–85 组短词或短语（默认纯英文，也可传 `text` 列表或空格分隔字符串；仅用户明确要求时支持中文兜底）；超出或不足节奏槽位时按节拍自动平滑轮播 |
| `duration` | `number` | `10.0` | 成片时长（秒），支持 `3.0` 至 `28.625` 秒（长视频自动扩展多轮编排循环） |
| `focus` | `[number, number]` | `[0.50, 0.42]` | 9:16 满幅裁切归一化焦点 `[fx, fy]` |
| `text_color` | `string` | `"auto"` | `"auto"` 默认使用奶油白 `#fffefa` 配轻柔暗影，遇局部高亮过曝区自动切深炭色 `#141216`；也可显式传 HEX（如 `"#fffefa"`） |
| `audio_mode` | `string` | `"reference"` | `"reference"` / `"original"`（保留视频原声）/ `"mute"`（静音） |
| `bgm_path` | `string` | 无 | 可选本地音频相对路径（自动对齐成片时长封装 AAC 128k） |
| `crf` | `integer` | `18` | H.264 压缩质量（`14–28`） |

## stdout 返回结构

```json
{
  "status": "success",
  "artifact": {
    "relative_path": "outputs/final.mp4",
    "format": "mp4",
    "width": 720,
    "height": 1280,
    "fps": 24,
    "frames": 240,
    "duration": 10.0,
    "audio": "mute"
  },
  "qa": {
    "keyframes_relative_path": "work/qa_keyframes.png",
    "sampled_frames": [5, 24, 77, 113, 175, 214]
  },
  "checks": {
    "input_kind": "video",
    "word_events": 11,
    "unique_words": 11,
    "glyph_coverage": "ok",
    "external_network_urls": 0
  },
  "visual_review": "not_performed"
}
```

## 常见错误码与处置

- `INVALID_JSON` / `INVALID_CONFIG`：检查 `--config-json` 是否合法且撇号已正确转义。
- `SOURCE_NOT_FOUND` / `UNSUPPORTED_FORMAT` / `VIDEO_DECODE_FAILED`：核对视频或照片相对路径与格式可读性。
- `FFMPEG_MISSING` / `FFMPEG_ENCODE_FAILED`：环境缺少 `ffmpeg` 时立即停止并如实告知用户。
