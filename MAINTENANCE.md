# 主页更新说明

主页采用「单一数据源」方案，所有内容都来自根目录的 `profile.json`。不要直接修改 `README.md`、`README_en.md`、`README_zh.md`、`preview.html`、`assets/banner-*.svg`、`assets/highlights-*.svg` 和 `assets/badges/*.svg`，它们由脚本自动生成，下一次构建会覆盖。

## 最简单的更新方式（网页上改）

1. 在 GitHub 打开 `smartXiaoz/smartXiaoz` 仓库中的 `profile.json`。
2. 点击编辑按钮，修改个人信息、论文或奖励（英文在顶层，中文在 `zh` 字段下）。
3. 提交修改。
4. GitHub Actions 会自动重建 `README.md`（默认英文）、`README_en.md`（兼容原英文链接）、`README_zh.md`（中文）、`preview.html` 和所有 SVG 视觉素材并提交。

## 在本地更新

```powershell
python -m pip install pillow
python scripts/build_profile.py
Start-Process .\preview.html
```

确认无误后提交并推送：

```powershell
git add profile.json README.md README_en.md README_zh.md preview.html assets/
git commit -m "Update profile"
git push
```

Pillow 只用于把头像裁成圆形并嵌入横幅。没装 Pillow 时脚本仍可运行，横幅会退化为姓名首字母标记。

## 字段说明

| 字段 | 含义 |
| --- | --- |
| `name` / `display_name` / `chinese_name` | 完整姓名、横幅上的英文名、中文名 |
| `title` / `institution` | 职位与单位，出现在页脚和横幅副标题 |
| `tagline` | 一句话研究定位，显示在横幅姓名下方 |
| `banner.eyebrow` | 横幅顶部小字，建议保持简短（如 `Associate Researcher · UESTC`） |
| `bio` | 字符串数组，每段一个元素 |
| `research` | 研究方向卡片：`title`、`description` |
| `publications` | 中英文共用一份论文列表，按数组顺序展示。中文页同时展示译名和原题。 |
| `demo` | 演示视频、动态预览、双语说明与时长。更新时将 MP4 和动态 WebP 一起放入 `assets/`，提交后把 `playback` 中的版本号改为包含新视频的提交哈希。 |
| `awards` | 奖项字符串数组，末尾年份会自动提取到左侧年份列 |
| `service` | `patents`（专利说明）与 `reviewing`（审稿期刊数组） |

## 更新部分论文

在 `publications` 中替换相应条目。当前顺序为 TPAMI、TNNLS、TSMC、TIE、IF 和 MSSP。`venue` 填期刊全称，`short_venue` 填期刊全称左侧色条中的简称，`badge_id` 用作色条文件名。同步更新两种语言的 `highlights` 概览。

```json
{
  "title": "Paper title",
  "title_zh": "中文译名",
  "short_venue": "TPAMI",
  "badge_id": "tpami",
  "year": "2026",
  "authors": "Shan Zhong, Coauthor, et al.",
  "venue": "IEEE Transactions on Pattern Analysis and Machine Intelligence",
  "details": "volume:pages, year",
  "paper": "https://doi.org/..."
}
```

`authors` 中的 `Shan Zhong` 会自动加粗。

## 更换头像

用新的正方形图片替换 `assets/avatar.png`（文件名不变）。重新运行脚本后，`assets/avatar-round.png` 和四张横幅会一起更新。

## 关于仓库地址

`github.com/smartXiaoz/smartXiaoz` 里的用户名重复是 GitHub 的规则：只有与账号同名的仓库，其中的 `README.md` 才会显示在个人主页。对外分享时使用 `github.com/smartXiaoz` 即可，不需要带上仓库名。
