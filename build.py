# -*- coding: utf-8 -*-
"""
个人网站生成器：读取 src/ 下的 markdown，用 pandoc 转成 HTML 输出到仓库根目录。
用法：python build.py
"""
import re
import shutil
import struct
import subprocess
from pathlib import Path

# ── 站点配置 ──────────────────────────────────────────────────
SITE_TITLE = "AI 与大模型笔记"
SITE_DESCRIPTION = "记录 AI 与大模型相关的实践、思考与学习笔记。"
AUTHOR = "ypl2000"                           # 作者署名，显示在文章页与页脚
GITHUB_LINK = ""                             # 可选：GitHub 主页链接

# ── 文章列表（新增文章：md 放进 src/，图片放进 src/img/，在这里加一条）──
ARTICLES = [
    {
        "src": "src/ai4weather.md",
        "out": "ai4weather.html",
        "title": "关于 AI4Weather 的见解",
        "series": "AI + 气象",
        "date": "2025-12-03",
        "summary": "从天气预报业务的三种范式讲起，解读盘古气象大模型，对比业界 AI 气象模型，并给出商业气象的产业观察。",
    },
    {
        "src": "src/life-science-ai.md",
        "out": "life-science-ai.html",
        "title": "生命科学AI模型发展及典型模型解析",
        "series": "AI + 生命科学",
        "date": "2026-10-19",
        "summary": "从生物学研究的核心业务难题出发，梳理 AI 进入生命科学的发展脉络，解析 scVI、Enformer、HyenaDNA、EVO、ESM、AlphaFold 2/3、RFdiffusion 等典型模型的技术思路。",
    },
    {
        "out": "llm-serving/index.html",
        "title": "LLM Serving 系列架构总览",
        "series": "LLM Serving 笔记",
        "date": "2026-10-25",
        "summary": "个人学习笔记（原文转载）：四层架构知识地图梳理 LLM 推理框架全流程——调度、KV Cache、GPU 执行、多卡扩展、模型适配、PD 分离，每层附重难点与相关知识，点击模块跳转详解与原文。",
        "external": True,
        "more": "查看知识地图",
    },
    {
        "src": "src/heterogeneous-pd-disaggregation.md",
        "out": "heterogeneous-pd-disaggregation.html",
        "title": "异构 PD 分离的趋势、实现与难点",
        "series": "LLM Serving 笔记",
        "date": "2026-11-10",
        "summary": "从 Prefill/Decode 的负载差异讲起，梳理 PD 分离与存储池化的实现逻辑，拆解异构 PD 在芯片架构、物理组网、并行策略与 connector 生态上的四类工程难点。",
    },
    {
        "src": "src/research-maas-pd-heterogeneous.md",
        "out": "research-maas-pd-heterogeneous.html",
        "title": "科研机构为什么需要 MaaS，为什么迟早要做 PD 异构",
        "series": "MaaS 与算力运营",
        "date": "2026-11-10",
        "summary": "从科研机构“分卡到人”的算力现状出发，分析使用方式与负载的错配，说明 MaaS 池化如何把散卡收成可计量、可分摊的算力池，并给出到 PD 异构的分步落地路径与投入产出测算。",
    },
    {
        "out": "mooncake-kv-cache.html",
        "title": "Mooncake：KV Cache 解耦架构技术全景",
        "series": "LLM Serving 笔记",
        "date": "2026-11-11",
        "summary": "从 Kimi 的 Prefill/Decode 解耦讲起，拆解 Mooncake 的 Store、Transfer Engine 与 Conductor 三件套，落到 vLLM-Ascend 的传输链路、部署配置与三类典型故障，并核对国内八家大厂的采用边界。",
        "external": True,
        "more": "阅读全文",
    },
    {
        "src": "src/kimi-ai4s-benchmarks.md",
        "out": "kimi-ai4s-benchmarks.html",
        "title": "Kimi 刷屏的 97 分，和它没怎么提的 38.3 分",
        "series": "AI4S 测评",
        "date": "2026-12-16",
        "summary": "拆解 Kimi × BioMaster 刷屏的“生物三件套”：消融实验显示 97 分的大头是 harness，TCSExam 闭卷 38.3 分与开放猜想白卷，画出了 AI 做科研的真实边界。",
    },
]

ROOT = Path(__file__).parent
SRC = ROOT / "src"
ASSETS = ROOT / "assets"

ARTICLE_CSS_BODY = "article-body"  # 文章正文容器 class


def pandoc(md_text: str) -> str:
    p = subprocess.run(["pandoc", "-f", "gfm", "-t", "html5"],
                       input=md_text.encode("utf-8"), capture_output=True, check=True)
    return p.stdout.decode("utf-8")


WIDE_IMG = 700  # 原图宽超过该值（px）时，移动端改为横向滚动查看


def png_size(path: Path):
    try:
        with open(path, "rb") as f:
            head = f.read(24)
        if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
            w, h = struct.unpack(">II", head[16:24])
            return int(w), int(h)
    except OSError:
        pass
    return None


def svg_size(path: Path):
    try:
        head = path.read_text(encoding="utf-8", errors="ignore")[:2000]
    except OSError:
        return None
    m = re.search(r'viewBox=["\'][\d.]+[\s,]+[\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)', head)
    if m:
        return round(float(m.group(1))), round(float(m.group(2)))
    mw = re.search(r'\bwidth=["\']([\d.]+)', head)
    mh = re.search(r'\bheight=["\']([\d.]+)', head)
    if mw and mh:
        return round(float(mw.group(1))), round(float(mh.group(1)))
    return None


def img_dimensions(name: str):
    p = SRC / "img" / name
    if name.lower().endswith(".svg"):
        return svg_size(p)
    if name.lower().endswith(".png"):
        return png_size(p)
    return None


def fix_fragment(frag: str) -> str:
    """统一引用块样式；本地图片统一指向 assets/ 并补尺寸/懒加载；
    独立成段的图片（可选后跟斜体图注）重写为 figure/figcaption。"""
    def classify(m):
        inner = m.group(1)
        cls = "todo" if "【待处理" in inner else "plain"
        return '<blockquote class="%s">%s</blockquote>' % (cls, inner)
    frag = re.sub(r"<blockquote>(.*?)</blockquote>", classify, frag, flags=re.S)

    def img(m):
        tag, src = m.group(0), m.group(1)
        if not src.startswith(("http://", "https://", "assets/")):
            name = Path(src.replace("%20", " ")).name
            if not (SRC / "img" / name).exists():
                print(f"  [警告] 缺少图片: src/img/{name}")
            src = "assets/" + name
        alt = re.search(r'alt="([^"]*)"', tag)
        alt_attr = f' alt="{alt.group(1)}"' if alt else ""
        out = f'<img{alt_attr} src="{src}" loading="lazy" decoding="async"'
        dims = img_dimensions(src.split("/")[-1])
        if dims:
            out += f' width="{dims[0]}" height="{dims[1]}"'
        return out + ">"
    frag = re.sub(r'<img[^>]*\bsrc="([^"]+)"[^>]*>', img, frag)

    # <p><img></p>（可选后跟 <p><em>图注</em></p>）→ figure；宽图加 .wide 供移动端横滚
    def figure(m):
        image, caption = m.group(1), m.group(2)
        wide = ' class="wide"' if 'width="' in image and _is_wide(image) else ""
        cap = f"<figcaption>{caption}</figcaption>" if caption else ""
        return f'<figure{wide}><div class="figwrap">{image}</div>{cap}</figure>'
    frag = re.sub(
        r"<p>\s*(<img[^>]*>)\s*</p>(?:\s*<p>\s*<em>(.*?)</em>\s*</p>)?",
        figure, frag, flags=re.S)
    return frag


def _is_wide(img_tag: str) -> bool:
    m = re.search(r'width="(\d+)"', img_tag)
    return bool(m) and int(m.group(1)) >= WIDE_IMG


def strip_first_h1(frag: str) -> str:
    return re.sub(r"^\s*<h1[^>]*>.*?</h1>\s*", "", frag, count=1, flags=re.S)


def render_page(title: str, description: str, body: str) -> str:
    github = f'<a href="{GITHUB_LINK}" target="_blank" rel="noopener">GitHub</a>' if GITHUB_LINK else ""
    nav = f"\n    <nav>{github}</nav>" if github else ""
    year = 2026
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<meta name="description" content="{description}">
<meta name="author" content="{AUTHOR}">
<title>{title}</title>
<link rel="stylesheet" href="assets/style.css?v=20261126">
</head>
<body>
<header class="topbar">
  <div class="wrap">
    <a class="brand" href="index.html">{SITE_TITLE}</a>{nav}
  </div>
</header>
{body}
<footer class="sitefoot">
  <div class="wrap">© {year} {AUTHOR} · 托管于 GitHub Pages</div>
</footer>
</body>
</html>
"""


def build_article(cfg: dict) -> None:
    md = (ROOT / cfg["src"]).read_text(encoding="utf-8")
    frag = fix_fragment(pandoc(md))
    frag = strip_first_h1(frag)
    body = f"""<main class="wrap">
  <nav class="crumb"><a href="index.html">← 返回首页</a></nav>
  <article class="{ARTICLE_CSS_BODY}">
    <header class="ahead">
      <span class="badge">{cfg['series']}</span>
      <h1>{cfg['title']}</h1>
      <div class="meta">{cfg['date']} · {AUTHOR}</div>
    </header>
    {frag.strip()}
  </article>
</main>"""
    page = render_page(f"{cfg['title']} · {SITE_TITLE}", cfg["summary"], body)
    (ROOT / cfg["out"]).write_text(page, encoding="utf-8")
    print(f"  生成 {cfg['out']}")


def build_index() -> None:
    cards = "\n".join(
        f"""    <a class="card" href="{a['out']}">
      <div class="card-top"><span class="badge">{a['series']}</span><span class="date">{a['date']}</span></div>
      <div class="card-title">{a['title']}</div>
      <div class="card-summary">{a['summary']}</div>
      <div class="card-more">{a.get('more', '阅读全文')} →</div>
    </a>"""
        for a in ARTICLES
    )
    series_count = len({a["series"] for a in ARTICLES})
    latest = max(a["date"] for a in ARTICLES)
    stats = (f'<div class="stats"><span><b>{len(ARTICLES)}</b> 篇文章</span>'
             f'<span><b>{series_count}</b> 个系列</span>'
             f'<span>更新至 <b>{latest}</b></span></div>')
    body = f"""<main>
  <section class="hero">
    <div class="wrap">
      <h1>{SITE_TITLE}</h1>
      <p>{SITE_DESCRIPTION}</p>{stats}
    </div>
  </section>
  <div class="wrap">
    <h2 class="sec">文章</h2>
    <div class="cards">
{cards}
    </div>
  </div>
</main>"""
    page = render_page(SITE_TITLE, SITE_DESCRIPTION, body)
    (ROOT / "index.html").write_text(page, encoding="utf-8")
    print("  生成 index.html")


def build_assets() -> None:
    ASSETS.mkdir(exist_ok=True)
    for f in (SRC / "img").iterdir():
        shutil.copy(f, ASSETS / f.name)
    print(f"  同步图片 → assets/（{len(list(ASSETS.iterdir()))} 个文件）")


STYLE = """:root{--line:#e5e7eb;--text:#1f2328;--muted:#6b7280;--accent:#0f766e;--teal:#0891b2;
  --bg:#f3f4f6;--card:#fff;--soft:#f8fafc;color-scheme:light}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);
  font-family:-apple-system,"Segoe UI","Microsoft YaHei","PingFang SC",Roboto,sans-serif;
  font-size:1rem;line-height:1.95}
.wrap{max-width:880px;margin:0 auto;padding:0 1.375rem}
a{color:var(--teal)}
article h1,article h2,article h3,.ahead h1,.sec,.card-title{ text-wrap:balance }
/* 顶栏 */
.topbar{position:sticky;top:0;z-index:10;background:rgba(255,255,255,.9);backdrop-filter:blur(8px);
  border-bottom:1px solid var(--line)}
.topbar .wrap{display:flex;align-items:center;gap:.875rem;height:3.25rem}
.brand{font-weight:700;color:var(--text);text-decoration:none;font-size:.969rem}
.topbar nav{margin-left:auto;display:flex;gap:.875rem;font-size:.844rem}
.topbar nav a{color:var(--muted);text-decoration:none}
.topbar nav a:hover{color:var(--accent)}
/* 首页 */
.hero{background:linear-gradient(135deg,#0f172a,#134e4a 90%);color:#e6edf6;padding:4rem 0 3.5rem}
.hero h1{margin:0 0 .625rem;font-size:1.875rem;letter-spacing:.031em}
.hero p{margin:0;color:#b8c7d9;font-size:.938rem;max-width:40rem}
.hero .stats{display:flex;gap:1.5rem;margin-top:1.25rem;font-size:.813rem;color:#9fb3c8;flex-wrap:wrap}
.hero .stats b{color:#e6edf6;font-weight:600;margin-right:.125rem}
.sec{font-size:1.25rem;margin:2.5rem 0 1rem;color:#0f172a}
.cards{display:grid;gap:.875rem;padding-bottom:4rem}
.card{display:block;background:var(--card);border:1px solid var(--line);border-radius:.875rem;
  padding:1.25rem 1.5rem;text-decoration:none;color:var(--text);
  box-shadow:0 1px 3px rgba(15,23,42,.05);transition:transform .15s,box-shadow .15s}
.card:hover{transform:translateY(-2px);box-shadow:0 4px 14px rgba(15,23,42,.09)}
.card-top{display:flex;align-items:center;gap:.625rem;margin-bottom:.5rem}
.card .date{color:var(--muted);font-size:.781rem}
.card-title{font-size:1.094rem;font-weight:700;margin-bottom:.375rem}
.card-summary{font-size:.875rem;color:var(--muted);line-height:1.8;text-wrap:pretty}
.card-more{margin-top:.75rem;font-size:.813rem;color:var(--accent);font-weight:600}
.badge{display:inline-block;font-size:.75rem;font-weight:600;color:var(--accent);
  background:#ecfdf5;border:1px solid #a7f3d0;border-radius:999px;padding:.125rem .625rem}
/* 文章页 */
.crumb{margin:1.625rem 0 .25rem;font-size:.844rem}
.crumb a{color:var(--muted);text-decoration:none}
.crumb a:hover{color:var(--accent)}
article{max-width:880px;margin:.625rem auto 4.375rem;background:var(--card);border:1px solid var(--line);
  border-radius:1rem;padding:2.75rem 3.25rem 2.25rem;box-shadow:0 1px 3px rgba(15,23,42,.06)}
.ahead{margin-bottom:.5rem}
.ahead h1{font-size:1.875rem;margin:.75rem 0 .375rem;letter-spacing:.031em;line-height:1.35}
.ahead .meta{color:var(--muted);font-size:.844rem;padding-bottom:.875rem;border-bottom:1px solid var(--line)}
.ahead .badge{margin-top:.125rem}
article h2{font-size:1.5rem;margin:2.75rem 0 .875rem;padding-bottom:.5rem;border-bottom:1px solid var(--line)}
article h3{font-size:1.25rem;margin:2.125rem 0 .625rem}
article h4{font-size:1.125rem;margin:1.75rem 0 .5rem;color:var(--accent);line-height:1.45;
  padding-left:.625rem;border-left:3px solid var(--accent)}
article p{margin:.813rem 0;text-align:justify;text-wrap:pretty}
article p,article li,article blockquote{overflow-wrap:break-word}
article a{overflow-wrap:anywhere}
article ul,article ol{margin:.75rem 0;padding-left:1.625rem}
article li{margin:.313rem 0}
/* 图片与图注：宽图（width>=700）在窄屏内横向滚动 */
figure{margin:1.5rem 0;text-wrap:pretty}
.figwrap{overflow-x:auto;border:1px solid var(--line);border-radius:.625rem;background:var(--soft);
  padding:.375rem}
.figwrap img{margin:0 auto}
figure.wide .figwrap img{min-width:42rem}
figcaption{display:block;text-align:center;color:var(--muted);font-size:.813rem;margin:.5rem .25rem 0}
article img{max-width:100%;height:auto;display:block;border-radius:.375rem}
article pre{background:#fafbfc;border:1px solid var(--line);border-radius:.625rem;padding:.875rem 1rem;
  overflow-x:auto;line-height:1.6;margin:1rem 0}
article code{background:#f1f5f9;border:1px solid #e2e8f0;border-radius:.313rem;padding:.063rem .375rem;
  font-family:Consolas,"JetBrains Mono","Courier New",monospace;font-size:.875em;overflow-wrap:anywhere}
article pre code{background:none;border:none;padding:0}
article table{width:100%;border-collapse:collapse;margin:1.125rem 0;font-size:.875rem;
  display:block;overflow-x:auto;white-space:normal}
article th{background:#f1f5f9;text-align:left;font-weight:600;white-space:nowrap}
article th,article td{border:1px solid var(--line);padding:.5rem .75rem;vertical-align:top}
article tbody tr:nth-child(even) td{background:#fafbfc}
article blockquote{margin:1rem 0;border-radius:.625rem;line-height:1.8}
article blockquote p{margin:.25rem 0;text-align:left}
article blockquote.todo{background:#fffbeb;border:1px solid #fde68a;border-left:5px solid #f59e0b;
  padding:.625rem 1rem;font-size:.875rem;color:#78350f}
article blockquote.plain{background:var(--soft);border:1px solid var(--line);border-left:4px solid #cbd5e1;
  padding:.625rem 1rem;font-size:.938rem;color:#475569}
/* 页脚 */
.sitefoot{border-top:1px solid var(--line);background:var(--card);padding:1.375rem 0;color:var(--muted);font-size:.813rem}
/* 响应式、动效与打印 */
@media (max-width:45rem){article{padding:1.625rem 1.25rem}.hero{padding:2.75rem 0 2.5rem}
  .hero h1{font-size:1.5rem}.hero .stats{gap:1rem}}
@media (prefers-reduced-motion:reduce){.card,.card:hover{transform:none;transition:none}}
@media print{body{background:#fff}.topbar,.crumb,.sitefoot{display:none}
  article{border:none;box-shadow:none;margin:0;max-width:100%;padding:0}}
"""


def main() -> None:
    print("构建站点：")
    build_assets()
    build_index()
    for cfg in ARTICLES:
        if cfg.get("external"):
            continue  # 外部页面（如 llm-serving/）由各自脚本生成
        build_article(cfg)
    style = ASSETS / "style.css"
    style.write_text(STYLE, encoding="utf-8")
    (ROOT / ".nojekyll").write_text("", encoding="utf-8")
    print("完成。输出在 site/ 目录，可直接推送 GitHub Pages。")


if __name__ == "__main__":
    main()
