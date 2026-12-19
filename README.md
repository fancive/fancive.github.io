# fancive 的技术博客

[线上站点](https://fancivez.com/) 用 Hugo 和 PaperMod 构建。正文在 `content/posts/`，写作和分类约定见 [STYLE.md](STYLE.md)。

## 本地预览

使用 Git、Hugo Extended 和 Python 3.9 以上版本。CI 使用 Hugo Extended 0.160.1，版本和 Linux 安装包校验值在 [部署工作流](.github/workflows/hugo.yml) 中。

```sh
git submodule update --init --recursive
hugo version
./build.sh serve
```

打开 <http://localhost:1313/>。预览包含草稿，使用 `hugo server` 可以只看公开文章。日常开发使用仓库锁定的主题版本，模板改动放在 `layouts/`，样式放在 `assets/css/extended/`。

## 写文章

```sh
hugo new posts/my-first-post.md
```

1. 修改 [文章模板](archetypes/default.md) 生成的标题、描述、分类和标签。保留与文件名一致的 slug，发布旧文修订时保持原有 URL。
2. 把封面放在 `static/images/covers/`，在 `cover.image` 填写形如 `/images/covers/my-first-post.jpg` 的路径。用 `cover.alt` 说明有信息量的图。如正文已有同一张图，设置 `cover.hiddenInSingle: true` 可以保留列表缩略图和分享图。
3. 用 `<!--more-->` 标出摘要结尾。列表和站内搜索优先显示 `description`。确认发布时将 `draft` 改为 `false`，检查日期没有设到未来。

首页精选由 [config.toml](config.toml) 的 `params.featuredPost` 指定。首页会在分页前置顶，归档仍按发布时间排列。文章底部按第一个分类推荐，已出现在相邻导航中的文章会被跳过。

首页主图来自 `assets/art/field-notes-color.png`，Hugo 会生成两种尺寸的 WebP。文章列表优先使用 [entry_art.html](layouts/partials/entry_art.html) 中的线稿，未匹配时自动显示文章封面。正文和分享卡片沿用原封面配置。

按 `/` 进入搜索，输入时保留斜杠。宽度达到 1100px 时，长文目录会在右侧跟随阅读位置，窄屏沿用正文上方的折叠目录。

## 发布前检查

```sh
./build.sh check
```

命令先运行[检查脚本的回归测试](scripts/test_check_site.py)，再在临时目录生成生产站点，用[离线检查脚本](scripts/check_site.py)检查站内链接、锚点、图片候选、标题、首页分页、RSS、站点地图和搜索索引。外部 URL 需要单独验证。使用 `./build.sh build` 可保留一份本地构建到 `public/`。

修改搜索或布局时，在窄屏和桌面各试一次。搜索 `go-runtime` 检查标签匹配，搜索 `RidgeCV` 检查正文片段，用方向键选择、回车打开、Esc 清空。再检查长代码块、表格和深浅色模式。

针对 `main` 的 PR 只运行检查。推送到 `main` 后，GitHub Actions 在检查通过后发布到 Pages。仓库只提交源文件，`public/` 和旧的 `docs/` 留在本地。
