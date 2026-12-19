# 主页更新说明

主页采用「单一数据源」方案，所有内容都来自根目录的 `profile.json`。不要直接修改 `README.md`、`README_zh.md`、`preview.html`、`assets/banner-*.svg`、`assets/highlights-*.svg` 和 `assets/badges/*.svg`，它们由脚本自动生成，下一次构建会覆盖。

## 最简单的更新方式（网页上改）

1. 在 GitHub 打开 `smartXiaoz/smartXiaoz` 仓库中的 `profile.json`。
2. 点击编辑按钮，修改个人信息、论文或奖励（英文在顶层，中文在 `zh` 字段下）。
3. 提交修改。
4. GitHub Actions 会自动重建 `README.md`（英文）、`README_zh.md`（中文）、`preview.html` 和所有 SVG 视觉素材并提交。

## 在本地更新

```powershell
python -m pip install pillow
python scripts/build_profile.py
Start-Process .\preview.html
```

确认无误后提交并推送：

```powershell
git add profile.json README.md preview.html assets/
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
| `banner.tags` | 横幅底部 3–4 个关键词，会自动转大写 |
| `bio` | 字符串数组，每段一个元素 |
| `research` | 研究方向卡片：`title`、`description`、`work`（相关论文/仓库，可留空） |
| `publications` / `preprints` | 论文列表，预印本会排在最前 |
| `open_source` | 开源仓库：`name`、`url`、`description` |
| `awards` | 奖项字符串数组，末尾年份会自动提取到左侧年份列 |
| `service` | `patents`（专利说明）与 `reviewing`（审稿期刊数组） |

## 添加论文

在 `publications` 数组中复制一个对象并修改：

```json
{
  "title": "Paper title",
  "authors": "Shan Zhong, Coauthor, et al.",
  "venue": "Journal or Conference",
  "details": "volume:pages, year",
  "paper": "https://doi.org/...",
  "code": "https://github.com/..."
}
```

没有公开代码时删除 `code` 字段。`authors` 中的 `Shan Zhong` 会自动加粗。

## 更换头像

用新的正方形图片替换 `assets/avatar.png`（文件名不变）。重新运行脚本后，`assets/avatar-round.png` 和两张横幅会一起更新。

## 关于仓库地址

`github.com/smartXiaoz/smartXiaoz` 里的用户名重复是 GitHub 的规则：只有与账号同名的仓库，其中的 `README.md` 才会显示在个人主页。对外分享时使用 `github.com/smartXiaoz` 即可，不需要带上仓库名。
