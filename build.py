#!/usr/bin/env python3
"""稼ぎのトリセツ 静的サイト生成(標準ライブラリのみ)。

使い方:
  python3 build.py          content/methods/*.md から docs/ を再生成する
  python3 build.py --next   次に追加する手法(data/queue.json の先頭の未掲載)を表示する
"""
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content" / "methods"
DOCS = ROOT / "docs"
NOGA = (
    '<script>(function(){try{var m=location.search.match(/[?&]noga=([01])/),k="noga",id="G-MS9416YMMM";'
    'if(m){if(m[1]=="1")localStorage.setItem(k,"1");else localStorage.removeItem(k);'
    'var f=function(){var d=document.createElement("div");d.setAttribute("role","status");'
    'd.style.cssText="position:fixed;left:8px;right:8px;bottom:8px;z-index:99;padding:10px 14px;background:#222;color:#fff;border-radius:8px;font:14px sans-serif;text-align:center";'
    'd.textContent=m[1]=="1"?"この端末のブラウザを、アクセス解析から除外しました":"この端末のブラウザの、アクセス解析の除外をやめました";'
    'document.body.appendChild(d);setTimeout(function(){d.remove()},4000)};'
    'if(document.body)f();else addEventListener("DOMContentLoaded",f)}'
    'if(localStorage.getItem(k)=="1")window["ga-disable-"+id]=true}catch(e){}})();</script>'
)
GA_TAG = (
    NOGA +
    '<script async src="https://www.googletagmanager.com/gtag/js?id=G-MS9416YMMM"></script>'
    '<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}'
    "gtag('js',new Date());gtag('config','G-MS9416YMMM');</script>"
)
CONFIG = json.loads((ROOT / "config" / "site.json").read_text(encoding="utf-8"))
QUEUE = json.loads((ROOT / "data" / "queue.json").read_text(encoding="utf-8"))

REQUIRED = ["title", "category", "summary", "cost", "time_to_income", "skill", "face", "risk", "risk_label", "updated"]
LIST_KEYS = ("books", "sources")


def esc(s):
    return html.escape(str(s), quote=True)


# ---------- 読み込み ----------

def parse_front(text, name):
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    if not m:
        raise SystemExit(f"{name}: 先頭の --- で囲んだメタ情報がありません")
    meta, key = {}, None
    for line in m.group(1).splitlines():
        if not line.strip():
            continue
        if line.startswith("- ") and key in LIST_KEYS:
            meta[key].append([p.strip() for p in line[2:].split("|")])
        else:
            k, _, v = line.partition(":")
            key, v = k.strip(), v.strip()
            meta[key] = [] if (key in LIST_KEYS and v in ("", "[]")) else v
    for k in REQUIRED:
        if not meta.get(k):
            raise SystemExit(f"{name}: メタ情報 {k} がありません")
    if not meta.get("sources"):
        raise SystemExit(f"{name}: sources(出典)が1件もありません。調べた情報源を載せてください")
    if meta.get("category") != "caution":
        for k in ("ai_auto", "ai_auto_label"):
            if not meta.get(k):
                raise SystemExit(f"{name}: メタ情報 {k}(AIでの自動化しやすさ)がありません")
    if meta.get("ai_auto"):
        try:
            meta["ai_auto"] = int(meta["ai_auto"])
        except ValueError:
            raise SystemExit(f"{name}: ai_auto は1〜5の整数にしてください")
        if not 1 <= meta["ai_auto"] <= 5:
            raise SystemExit(f"{name}: ai_auto は1〜5の整数にしてください")
    try:
        meta["risk"] = int(meta["risk"])
    except ValueError:
        raise SystemExit(f"{name}: risk は1〜5の整数にしてください")
    if not 1 <= meta["risk"] <= 5:
        raise SystemExit(f"{name}: risk は1〜5の整数にしてください")
    return meta, m.group(2)


def load_methods():
    methods = {}
    for p in sorted(CONTENT.glob("*.md")):
        meta, body = parse_front(p.read_text(encoding="utf-8"), p.name)
        meta["slug"] = p.stem
        meta["body"] = body
        methods[p.stem] = meta
    return methods


# ---------- 簡易Markdown ----------

def inline(s):
    s = html.escape(s, quote=False)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)

    def link(m):
        url = m.group(2).replace('"', "%22")
        if not re.match(r"^(https?://|\.{0,2}/|#)", url):
            return m.group(0)
        ext = ' rel="noopener" target="_blank"' if url.startswith("http") else ""
        return f'<a href="{url}"{ext}>{m.group(1)}</a>'

    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, s)
    # 相談先の電話番号(188・#9110)は、スマホから発信できるようにする
    s = re.sub(r"(?<=[「(])188(?=[」)])", '<a href="tel:188">188</a>', s)
    s = re.sub(r"(?<=「)#9110(?=」)", '<a href="tel:%239110">#9110</a>', s)
    return s


def to_blocks(md):
    blocks, para, items, kind = [], [], [], None

    def flush():
        nonlocal para, items, kind
        if para:
            blocks.append(("p", " ".join(para)))
        if items:
            blocks.append((kind, items))
        para, items, kind = [], [], None

    fence = None
    for line in md.strip("\n").splitlines():
        s = line.strip()
        if fence is not None:
            if s == ":::":
                blocks.append(("fig", (fence[0], fence[1])))
                fence = None
            elif s:
                fence[1].append(s)
            continue
        if s.startswith(":::"):
            flush()
            fence = (s[3:].strip(), [])
        elif not s:
            flush()
        elif s.startswith("## "):
            flush(); blocks.append(("h2", s[3:]))
        elif s.startswith("### "):
            flush(); blocks.append(("h3", s[4:]))
        elif re.match(r"^[-*] ", s):
            if kind != "ul":
                flush()
            kind = "ul"; items.append(s[2:])
        elif re.match(r"^\d+\. ", s):
            if kind != "ol":
                flush()
            kind = "ol"; items.append(re.sub(r"^\d+\. ", "", s))
        else:
            if items:
                flush()
            para.append(s)
    flush()
    return blocks


def num(v):
    return float(re.sub(r"[^0-9.]", "", v) or 0)


def render_fig(head, lines):
    """図解ブロック。書式は README ではなく運営メモ(Artifact)に記載。
    :::flow 見出し       行: 見出し | 補足          (手順・しくみの流れ)
    :::yen 見出し         行: ラベル | 名前:金額 | 名前:金額 ...  (金額の内訳の帯グラフ)
    :::calc 見出し        行: [×=−+] ラベル | 値      (掛け算・引き算の計算の流れ)
    """
    kind, _, title = head.partition(" ")
    cap = f"<figcaption>{inline(title)}</figcaption>" if title else ""
    rows = [[c.strip() for c in l.split("|")] for l in lines]
    if kind == "flow":
        li = "".join(
            f"<li><strong>{inline(r[0])}</strong>" + (f"<span>{inline(r[1])}</span>" if len(r) > 1 and r[1] else "") + "</li>"
            for r in rows
        )
        return f'<figure class="fig fig-flow">{cap}<ol class="flow">{li}</ol></figure>'
    if kind == "yen":
        parsed = []
        for r in rows:
            segs = []
            for c in r[1:]:
                n, _, v = c.partition(":")
                segs.append((n.strip(), num(v)))
            parsed.append((r[0], segs))
        top = max((sum(v for _, v in s) for _, s in parsed), default=1) or 1
        out = []
        for label, segs in parsed:
            total = sum(v for _, v in segs)
            cells = "".join(
                f'<i class="seg{i}" style="width:{v / top * 100:.1f}%"></i>' for i, (_, v) in enumerate(segs)
            )
            legend = "".join(
                f'<li><i class="sw seg{i}"></i>{esc(n)} {v:,.0f}円</li>' for i, (n, v) in enumerate(segs)
            )
            out.append(
                f'<div class="bar-row"><p class="bar-label">{inline(label)}<span>合計 {total:,.0f}円</span></p>'
                f'<div class="bar" aria-hidden="true">{cells}</div><ul class="legend">{legend}</ul></div>'
            )
        return f'<figure class="fig fig-yen">{cap}{"".join(out)}</figure>'
    if kind == "calc":
        li = []
        for r in rows:
            label = r[0]
            op = ""
            if label and label[0] in "×=−+":
                op, label = label[0], label[1:].strip()
            val = r[1] if len(r) > 1 else ""
            cls = ' class="res"' if op == "=" else ""
            li.append(f'<li{cls}><b class="op" aria-hidden="true">{op}</b><span class="lb">{inline(label)}</span><span class="vl">{inline(val)}</span></li>')
        return f'<figure class="fig fig-calc">{cap}<ul class="calc">{"".join(li)}</ul></figure>'
    if kind == "mock":
        cls = {"title": "m-title", "text": "m-text", "paywall": "m-paywall", "price": "m-price",
               "button": "m-button", "field": "m-field", "image": "m-image"}
        rows_html, notes, n = [], [], 0
        for r in rows:
            k = r[0] if r[0] in cls else "text"
            label = r[1] if len(r) > 1 else ""
            note = r[2] if len(r) > 2 else ""
            badge = ""
            if note:
                n += 1
                badge = f'<b class="badge" aria-hidden="true">{n}</b>'
                notes.append(f"<li>{inline(note)}</li>")
            rows_html.append(f'<div class="{cls[k]}">{inline(label)}{badge}</div>')
        return (f'<figure class="fig fig-mock">{cap}<div class="mock"><div class="mock-bar" aria-hidden="true"><i></i><i></i><i></i></div>'
                f'<div class="mock-body">{"".join(rows_html)}</div></div>'
                f'<ol class="mock-notes">{"".join(notes)}</ol>'
                f'<p class="fig-caption-note">画面のイメージ図です。実際の画面とは異なります。</p></figure>')
    if kind == "auto":
        who = {"AI": ("ai", "AI"), "自動": ("tool", "自動"), "人": ("human", "人")}
        li = []
        for r in rows:
            c, lab = who.get(r[0], ("human", r[0]))
            title_ = r[1] if len(r) > 1 else ""
            note = r[2] if len(r) > 2 else ""
            li.append(
                f'<li class="is-{c}"><strong><span class="who who-{c}">{esc(lab)}</span>{inline(title_)}</strong>'
                + (f"<span>{inline(note)}</span>" if note else "") + "</li>"
            )
        legend = '<p class="auto-legend"><span>AI: 文章や判断をAIに任せる工程</span><span>自動: 決まった手順をツールが動かす工程</span><span>人: 人が確認・決定する工程</span></p>'
        return f'<figure class="fig fig-flow fig-auto">{cap}{legend}<ol class="flow">{"".join(li)}</ol></figure>'
    raise SystemExit(f"不明な図の種類: {kind}")


def block_html(b):
    t, c = b
    if t == "fig":
        return render_fig(*c)
    if t == "h3":
        return f"<h3>{inline(c)}</h3>"
    if t == "p":
        return f"<p>{inline(c)}</p>"
    tag = "ul" if t == "ul" else "ol"
    return f"<{tag}>" + "".join(f"<li>{inline(i)}</li>" for i in c) + f"</{tag}>"


def section_class(title):
    if title.startswith(("注意", "警告")):
        return "warn"
    if "始め方" in title or "手順" in title:
        return "steps"
    if "AI" in title:
        return "auto"
    if title.startswith("こんなとき") or "つまずき" in title:
        return "trouble"
    return ""


STOCK_URL = "https://takahiroukai.github.io/stock-memo2/"
ANNA_URL = "https://takahiroukai.github.io/anna-konna-claude/"


def sister_note(kind):
    """他のサイトへの案内(投資の手法ページ→注目銘柄メモ、AI自動化の節→あんなことこんなことClaude)。"""
    if kind == "invest":
        return (f'<p class="sister">個別の銘柄の見方や、投資の用語を学びたい人には、姉妹サイトの '
                f'<a href="{STOCK_URL}" rel="noopener">注目銘柄メモ</a>(別サイト)があります。</p>')
    return (f'<p class="sister">AIへの頼み方を具体的に知りたい人には、姉妹サイトの '
            f'<a href="{ANNA_URL}" rel="noopener">あんなことこんなことClaude</a>(別サイト)があります。</p>')


def render_body(md, category=""):
    """h2 ごとに <section> に分け、(本文HTML, ページ内目次) を返す。"""
    sections, cur = [], {"title": None, "blocks": []}
    for b in to_blocks(md):
        if b[0] == "h2":
            sections.append(cur)
            cur = {"title": b[1], "blocks": []}
        else:
            cur["blocks"].append(b)
    sections.append(cur)

    out, nav, n = [], [], 0
    for sec in sections:
        inner = "".join(block_html(b) for b in sec["blocks"])
        if sec["title"] and category != "caution":
            if sec["title"].startswith("AIで自動化"):
                inner += sister_note("ai")
            elif sec["title"].startswith("始め方") and category == "invest":
                inner += sister_note("invest")
        if sec["title"] is None:
            out.append(inner)
            continue
        n += 1
        sid = f"s{n}"
        nav.append((sid, sec["title"]))
        cls = section_class(sec["title"])
        out.append(f'<section id="{sid}"{f" class=\"{cls}\"" if cls else ""}><h2>{inline(sec["title"])}</h2>{inner}</section>')
        if n == 4 and len(sections) >= 7:
            out.append(ad_slot())
    return "".join(out), nav


# ---------- 部品 ----------

def risk_dots(n):
    cells = "".join(
        f'<i class="on{" hot" if n >= 4 else ""}"></i>' if i < n else "<i></i>" for i in range(5)
    )
    return f'<span class="risk" role="img" aria-label="リスク度 {n}/5">{cells}</span>'


def ai_dots(n):
    cells = "".join('<i class="on"></i>' if i < n else "<i></i>" for i in range(5))
    return f'<span class="auto-gauge" role="img" aria-label="AIでの自動化しやすさ {n}/5">{cells}</span>'


def score_text(n):
    return f'<span class="score">{n}/5</span>'


def ad_slot():
    ads = CONFIG.get("ads", {})
    if not ads.get("enabled"):
        if ads.get("placeholder"):
            return '<aside class="ad-slot is-empty" aria-label="広告"><span>広告スペース(準備中)</span></aside>'
        return ""
    snippet = ""
    f = ROOT / ads.get("snippet_file", "")
    if f.is_file():
        snippet = f.read_text(encoding="utf-8")
    return f'<aside class="ad-slot" aria-label="広告">{snippet}</aside>'


def affiliate_on():
    return bool(CONFIG.get("affiliate", {}).get("amazon_tag"))


def book_item(b):
    title = b[0]
    author = b[1] if len(b) > 1 else ""
    isbn = re.sub(r"[^0-9Xx]", "", b[2]) if len(b) > 2 else ""
    tag = CONFIG.get("affiliate", {}).get("amazon_tag", "")
    name = esc(title)
    if tag and isbn:
        url = f"https://www.amazon.co.jp/s?k={esc(isbn)}&amp;tag={esc(tag)}"
        name = f'<a href="{url}" rel="sponsored noopener" target="_blank">{name}</a>'
    by = f'<div class="by">{esc(author)}</div>' if author else ""
    return f"<li>{name}{by}</li>"


def book_for_source(src, books):
    """書誌情報の出典から、対応する紹介本(書名, ISBN13)を探す。"""
    if "書誌情報" not in src[0]:
        return None
    url = src[1] if len(src) > 1 else ""
    mm = re.search(r"(97[89]\d{10})", url)
    for b in books:
        isbn = re.sub(r"[^0-9Xx]", "", b[2]) if len(b) > 2 else ""
        if isbn and mm and isbn == mm.group(1):
            return b[0], isbn
    for b in books:  # URLにISBNが無いときは、書名で対応づける
        isbn = re.sub(r"[^0-9Xx]", "", b[2]) if len(b) > 2 else ""
        if isbn and b[0][:10] in src[0]:
            return b[0], isbn
    return None


def source_item(src, books):
    tag = CONFIG.get("affiliate", {}).get("amazon_tag", "")
    book = book_for_source(src, books or []) if tag else None
    if book and len(src) > 1:
        title, isbn = book
        store = re.split(r"[「(]", src[0])[0]
        aff = f"https://www.amazon.co.jp/s?k={esc(isbn)}&amp;tag={esc(tag)}"
        return (f'<li><a href="{aff}" rel="sponsored noopener" target="_blank">{esc(title)}(Amazonで見る)</a>'
                f'<span class="by">書誌情報の確認: <a href="{esc(src[1])}" rel="noopener" target="_blank">{esc(store)}</a></span></li>')
    if len(src) > 1:
        return f'<li><a href="{esc(src[1])}" rel="noopener" target="_blank">{esc(src[0])}</a></li>'
    return f"<li>{esc(src[0])}</li>"


def page_url(path):
    return CONFIG["base_url"].rstrip("/") + "/" + path


SHARE_JS = r"""
(function () {
  var box = document.querySelector('.share');
  if (!box) return;
  var url = box.getAttribute('data-url'), title = box.getAttribute('data-title');
  var st = box.querySelector('.share-status');
  function say(m) { if (st) st.textContent = m; }
  var copy = box.querySelector('.share-copy');
  if (copy) copy.addEventListener('click', function () {
    function fallback() {
      var ta = document.createElement('textarea');
      ta.value = url; ta.setAttribute('readonly', ''); ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select();
      var ok = false; try { ok = document.execCommand('copy'); } catch (e) {}
      document.body.removeChild(ta);
      say(ok ? 'リンクをコピーしました' : 'コピーできませんでした。アドレスバーから直接コピーしてください');
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(url).then(function () { say('リンクをコピーしました'); }, fallback);
    } else { fallback(); }
  });
  var nat = box.querySelector('.share-native');
  if (nat && navigator.share) {
    nat.hidden = false;
    nat.querySelector('button').addEventListener('click', function () {
      navigator.share({ title: title, url: url }).catch(function () {});
    });
  }
})();
"""


def share_block(title, path):
    """SNS共有ボタン。外部の共有スクリプトは読み込まず、各サービスの共有URLへのリンクにする。"""
    url = page_url(path)
    text = title if title == CONFIG["name"] else f"{title} | {CONFIG['name']}"
    u, t = quote(url, safe=""), quote(text, safe="")
    links = [
        ("share-x", "X", f"https://x.com/intent/post?url={u}&amp;text={t}"),
        ("share-line", "LINE", f"https://social-plugins.line.me/lineit/share?url={u}"),
        ("share-fb", "Facebook", f"https://www.facebook.com/sharer/sharer.php?u={u}"),
        ("share-hb", "はてなブックマーク", f"https://b.hatena.ne.jp/add?mode=confirm&amp;url={u}&amp;title={t}"),
    ]
    items = "".join(
        f'<li><a class="share-btn {c}" href="{h}" target="_blank" rel="noopener noreferrer">{n}<span class="sr-only">で共有(新しいタブで開きます)</span></a></li>'
        for c, n, h in links
    )
    return (
        f'<aside class="share" aria-labelledby="share-h" data-url="{esc(url)}" data-title="{esc(text)}">'
        f'<h2 id="share-h">このページを共有する</h2><ul class="share-list">{items}'
        '<li><button type="button" class="share-btn share-copy">リンクをコピー</button></li>'
        '<li class="share-native" hidden><button type="button" class="share-btn">その他のアプリで共有</button></li>'
        '</ul><p class="share-status" role="status" aria-live="polite"></p></aside>'
    )


def search_title(m):
    """検索結果・共有時に出る題名。手法名のあとに、読者が検索しそうな言葉を足す(ページ内の見出しは変えない)。"""
    t = m["title"]
    if m["category"] == "caution":
        return t if "見分け" in t else f"{t}の見分け方・相談先"
    return f"{t}のやり方・費用・リスク"


def layout(title, desc, body, root, show_disclosure, path=""):
    name = CONFIG["name"]
    full = name if title == name else f"{title} | {name}"
    disclosure = ""
    if show_disclosure or affiliate_on() or CONFIG.get("ads", {}).get("enabled"):
        parts = []
        if affiliate_on():
            parts.append("このサイトには、書籍紹介のアフィリエイトリンク(広告)が含まれます。リンク先で購入されると、運営者に報酬が入ることがあります。")
            parts.append(f"Amazonのアソシエイトとして、{name}は適格販売により収入を得ています。")
        if CONFIG.get("ads", {}).get("enabled"):
            parts.append("広告枠を設けています。")
        if parts:
            disclosure = f'<p><strong>広告について</strong> {"".join(parts)}</p>'
    share_js = f"<script>{SHARE_JS}</script>\n" if 'class="share"' in body else ""
    return f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
{GA_TAG}
<title>{esc(full)}</title>
<meta name="description" content="{esc(desc)}">
<meta property="og:title" content="{esc(full)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{esc(name)}">
<meta property="og:url" content="{esc(page_url(path))}">
<meta property="og:image" content="{esc(CONFIG["base_url"].rstrip("/") + "/assets/og.png")}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="稼ぎのトリセツ 1人でお金を稼ぐ道">
<meta name="twitter:card" content="summary_large_image">
<link rel="canonical" href="{esc(page_url(path))}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=BIZ+UDPGothic:wght@400;700&amp;display=swap">
<link rel="stylesheet" href="{root}assets/style.css">
</head>
<body>
<header class="site-head">
  <div class="wrap">
    <a class="site-name" href="{root or './'}">{esc(name)}</a>
    <p class="site-tag">{esc(CONFIG["subtitle"])}</p>
  </div>
</header>
<main>
{body}
</main>
<footer class="site-foot">
  <div class="wrap">
    <p><strong>ご利用にあたって</strong> このサイトは一般的な情報の整理であり、収益を保証するものでも、投資の助言や勧誘でもありません。金額・手数料・規約は変わることがあるため、始める前に必ず公式の情報を確認してください。最終的な判断はご自身の責任でお願いします。</p>
    {disclosure}
  </div>
</footer>
{share_js}</body>
</html>
"""


# ---------- ページ生成 ----------

def related_methods(m, methods):
    """次に読むページ(最大3件)。同じ種類を優先し、普通の手法には怪しい話の見分け方を1件添える。"""
    order = {q["slug"]: i for i, q in enumerate(QUEUE)}
    others = sorted((x for x in methods.values() if x["slug"] != m["slug"]), key=lambda x: order.get(x["slug"], 999))
    is_caution = m["category"] == "caution"
    pool = [x for x in others if (x["category"] == "caution") == is_caution]
    same = [x for x in pool if x["category"] == m["category"]]
    picks = same + [x for x in pool if x not in same]
    picks = picks[:3]
    if not is_caution and "suspicious-claims" in methods and "suspicious-claims" != m["slug"]:
        if all(x["slug"] != "suspicious-claims" for x in picks):
            picks = picks[:2] + [methods["suspicious-claims"]]
    return picks


def render_related(m, methods):
    items = related_methods(m, methods)
    if not items:
        return ""
    lead = "ほかの手口も、あわせて確かめておくと見分けやすくなります。" if m["category"] == "caution" else "同じ種類の手法と、損をしないための見分け方です。"
    rows = "".join(
        f'<li><a href="{esc(x["slug"])}.html">{esc(x["title"])}</a><span>{esc(x["summary"])}</span></li>'
        for x in items
    )
    return f'<section class="related"><h2>次に読む</h2><p>{lead}</p><ul class="related-list">{rows}</ul></section>'


def render_method(m, methods):
    body_html, nav = render_body(m["body"], m["category"])
    spec_rows = [
        ("初期費用", esc(m["cost"])),
        ("収益化まで", esc(m["time_to_income"])),
        ("必要なスキル", esc(m["skill"])),
        ("顔出し", esc(m["face"])),
        ("リスク度", f'{risk_dots(m["risk"])}{score_text(m["risk"])} {esc(m["risk_label"])}'),
    ]
    if m.get("ai_auto"):
        spec_rows.append(("AI自動化しやすさ", f'{ai_dots(m["ai_auto"])}{score_text(m["ai_auto"])} {esc(m["ai_auto_label"])}'))
    spec = "".join(f"<tr><th scope=\"row\">{k}</th><td>{v}</td></tr>" for k, v in spec_rows)
    inpage = "".join(f'<li><a href="#{sid}">{esc(t)}</a></li>' for sid, t in nav)
    books = ""
    if m.get("books"):
        books = (
            f'<section class="books"><h2>{"被害を防ぐために、さらに知りたい人向けの本" if m.get("category") == "caution" else "この手法を紹介している本"}</h2><ul class="book-list">'
            + "".join(book_item(b) for b in m["books"])
            + "</ul></section>"
        )
    sources = (
        '<section class="sources"><h2>調べた情報源</h2><ul class="source-list">'
        + "".join(source_item(s, m.get("books")) for s in m["sources"])
        + "</ul></section>"
    )
    is_caution = m["category"] == "caution"
    quiz_cta = '<p class="quiz-link"><a href="../quiz/">クイズ: 怪しい話に気づけるか、選択式で確かめる</a></p><p class="quiz-link"><a href="../help/">お金を払う前・払ってしまったあとの相談先</a></p>' if m["category"] == "caution" else ""
    if m["category"] != "caution" and re.search(r"188|#9110", m.get("body", "") or "") :
        quiz_cta = '<p class="quiz-link"><a href="../help/">お金を払う前・払ってしまったあとの相談先</a></p>'
    banner = '<p class="caution-banner">稼ぎ方ではなく、手を出してはいけない話(怪しい話・違法な話)の解説です</p>' if is_caution else ""
    page = f"""<div class="wrap doc{" cat-caution" if is_caution else ""}">
  <div class="doc-head">
    {banner}
    <p class="crumb"><a href="../">もくじ</a></p>
    <h1>{esc(m["title"])}</h1>
    <p class="summary">{esc(m["summary"])}</p>
    <p class="stamp">{esc(m["updated"])} 時点の情報</p>
    <table class="spec"><caption>仕様</caption><tbody>{spec}</tbody></table>
    <ul class="inpage" aria-label="このページの内容">{inpage}</ul>
  </div>
  {body_html}
  {ad_slot()}
  {books}
  {sources}
  {render_related(m, methods)}
  {quiz_cta}
  {share_block(m["title"], f"methods/{m['slug']}.html")}
  <p style="margin-top:2.5rem"><a href="../">もくじにもどる</a></p>
</div>"""
    return layout(search_title(m), m["summary"], page, "../", False, f"methods/{m['slug']}.html")


def render_index(methods):
    cats = CONFIG["categories"]
    order = {q["slug"]: i for i, q in enumerate(QUEUE)}
    groups = []
    for c in cats:
        items = sorted((m for m in methods.values() if m["category"] == c["id"]), key=lambda m: order.get(m["slug"], 999))
        groups.append((c, items))
    total = len(QUEUE)
    done = len(methods)

    toc = []
    for c, items in groups:
        if items:
            rows = "".join(
                f'<li><div class="toc-row"><a href="methods/{esc(m["slug"])}.html">{esc(m["title"])}</a>'
                f'<span class="leader" aria-hidden="true"></span><span class="toc-meta"><span><small>リスク</small>{risk_dots(m["risk"])}{score_text(m["risk"])}</span>'
                + (f'<span><small>自動化</small>{ai_dots(m["ai_auto"])}{score_text(m["ai_auto"])}</span>' if m.get("ai_auto") else "")
                + '</span></div>'
                f'<p class="toc-sum">{esc(m["summary"])}</p></li>'
                for m in items
            )
            lst = f'<ul class="toc-list">{rows}</ul>'
        else:
            lst = '<p class="toc-empty">これから追加します。</p>'
        note = ""
        if c["id"] == "caution":
            note = '<p class="caution-note">ここから先は、稼ぎ方ではありません。詐欺・違法行為・それに近い話を、見分けて避けるための解説です。</p>'
        qlink = '<p class="quiz-link"><a href="quiz/">クイズ: 怪しい話に気づけるか、選択式で確かめる</a></p>' if c["id"] == "caution" else ""
        toc.append(
            f'<div class="toc-group{" cat-caution" if c["id"] == "caution" else ""}"><h3>{esc(c["name"])}</h3>{note}<p class="desc">{esc(c["desc"])}</p>{lst}{qlink}</div>'
        )

    start_defs = [
        ("まずは、危ない話を避けたい", "suspicious-claims", "怪しい稼ぎ話の見分け方", "お金を先に払わせる話など、共通の特徴と相談先を知る。読んだあとは、クイズで確かめられます。"),
        ("文章で、費用を抑えて試したい", "web-writer", "Webライター", "始めるのにお金はほとんどかかりません。note、ブログとも見比べられます。"),
        ("働いて稼ぐのではなく、お金を増やす話を知りたい", "index-investing", "インデックス投資(積立)", "元本は保証されません。稼ぐ方法とは性質が違うので、先に読んでおくと迷いにくくなります。"),
    ]
    start_items = "".join(
        f'<li><strong>{esc(q)}</strong><br><a href="methods/{slug}.html">{esc(t)}</a>: {esc(d)}</li>'
        for q, slug, t, d in start_defs if slug in methods
    )
    start_items += (
        '<li><strong>お金を払うよう言われた・払ってしまった</strong><br>'
        '<a href="help/">お金を払う前・払ってしまったあとの相談先</a>: 確認する順番と、相談窓口の番号・受付時間をまとめています。</li>'
    )
    start_html = (
        f'<section class="howto start-here"><h2>迷ったら、ここから</h2><ul>{start_items}</ul></section>'
        if start_items else ""
    )

    body = f"""<div class="wrap">
  <div class="cover">
    <h1>{esc(CONFIG["name"])}</h1>
    <p class="sub">{esc(CONFIG["subtitle"])}</p>
    <p class="lead">副業や個人事業で稼ぐ方法は、数が多く、怪しい話も混ざっています。ここでは手法を、取扱説明書の形で整理します。どの手法も同じ順番(しくみ、向き不向き、リスク、始め方)で書くので、見比べて選べます。</p>
    <div class="howto">
      <h2>この説明書の読み方</h2>
      <dl>
        <dt>仕様</dt><dd>各ページの最初の表です。初期費用、収益化までの目安、必要なスキル、顔出しの要否、リスク度をまとめています。</dd>
        <dt>リスク度 {risk_dots(1)} から {risk_dots(5)}</dt><dd>点が多いほど、お金や時間を失いやすい手法です。4以上は黄色で示します。</dd>
        <dt>自動化しやすさ {ai_dots(1)} から {ai_dots(5)}</dt><dd>AIとツールに任せられる作業が多いほど、点が多くなります。最後の確認と判断は、どの手法でも人が行います。</dd>
        <dt>黄色と黒の枠</dt><dd>損をしやすいポイントです。始める前に必ず読んでください。</dd>
      </dl>
    </div>
    {start_html}
  </div>
  <section class="toc">
    <h2>もくじ</h2>
    <p class="toc-count">掲載中 {done}件 / 追加予定を含め {total}件。</p>
    {"".join(toc)}
  </section>
  {share_block(CONFIG["name"], "")}
  {ad_slot()}
</div>"""
    return layout("副業のやり方としくみ・リスク・詐欺の見分け方", CONFIG["description"], body, "", False, "")


QUIZ_JS = r"""
(function () {
  var Q = JSON.parse(document.getElementById('quiz-data').textContent);
  var root = document.getElementById('quiz');
  var T = JSON.parse(document.getElementById('quiz-topics').textContent);
  var idx = 0, score = 0, order = [], missed = [];
  function esc(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }
  function shuffle(a) { a = a.slice(); for (var i = a.length - 1; i > 0; i--) { var j = Math.floor(Math.random() * (i + 1)); var t = a[i]; a[i] = a[j]; a[j] = t; } return a; }
  function start() { idx = 0; score = 0; missed = []; order = shuffle(Q.map(function (_, i) { return i; })); show(); }
  function show() {
    if (idx >= order.length) return result();
    var q = Q[order[idx]];
    var opts = shuffle(q.options.map(function (t, i) { return { t: t, ok: i === q.answer }; }));
    var h = '<p class="q-count">' + (idx + 1) + ' / ' + order.length + ' 問目</p>' +
      '<p class="q-text" id="q-text">' + esc(q.scenario) + '</p>' +
      '<div class="q-opts" role="group" aria-labelledby="q-text">' + opts.map(function (o, i) {
        return '<button type="button" class="q-opt" data-i="' + i + '">' + esc(o.t) + '</button>'; }).join('') + '</div>' +
      '<div class="q-fb" id="q-fb" aria-live="polite"></div>';
    root.innerHTML = h;
    Array.prototype.forEach.call(root.querySelectorAll('.q-opt'), function (btn) {
      btn.addEventListener('click', function () { answer(q, opts, parseInt(btn.getAttribute('data-i'), 10)); });
    });
  }
  function answer(q, opts, pick) {
    var btns = root.querySelectorAll('.q-opt');
    Array.prototype.forEach.call(btns, function (b, i) {
      b.disabled = true;
      if (opts[i].ok) b.className += ' is-ok';
      else if (i === pick) b.className += ' is-ng';
    });
    var ok = opts[pick].ok;
    if (ok) score++;
    else if (q.topic && T[q.topic] && missed.indexOf(q.topic) < 0) missed.push(q.topic);
    var more = (q.topic && T[q.topic]) ? '<p class="q-more">くわしくは: <a href="../methods/' + esc(q.topic) + '.html">' + esc(T[q.topic]) + '</a></p>' : '';
    var last = idx + 1 >= order.length;
    var src = q.source ? '<p class="q-src">出典: <a href="' + esc(q.source[1]) + '" rel="noopener" target="_blank">' + esc(q.source[0]) + '</a></p>' : '';
    var fb = document.getElementById('q-fb');
    fb.innerHTML = '<p class="q-verdict ' + (ok ? 'ok' : 'ng') + '">' + (ok ? '正解です。' : '惜しい。正解は、色のついた選択肢です。') + '</p>' +
      '<p>' + esc(q.explain) + '</p>' + src + more +
      '<button type="button" class="q-next" id="q-next">' + (last ? '結果を見る' : '次の問題へ') + '</button>';
    document.getElementById('q-next').addEventListener('click', function () { idx++; show(); window.scrollTo(0, root.getBoundingClientRect().top + window.pageYOffset - 16); });
    document.getElementById('q-next').focus();
  }
  function result() {
    var n = order.length, msg;
    if (score === n) msg = '全問正解です。どの話にも、まず止まって確かめる習慣が身についています。';
    else if (score >= n * 0.7) msg = 'よくできています。間違えた問題の解説を、もう一度見ておきましょう。';
    else msg = '見分けるポイントは、これから身につけられます。解説と出典を読んで、もう一度挑戦してみてください。';
    var review = missed.length ? '<p>間違えた問題に出た話は、次のページで読み返せます。</p><ul class="q-review">' + missed.map(function (t) {
      return '<li><a href="../methods/' + esc(t) + '.html">' + esc(T[t]) + '</a></li>'; }).join('') + '</ul>' : '';
    root.innerHTML = '<p class="q-count">結果</p><p class="q-score"><strong>' + score + '</strong> / ' + n + ' 問正解</p><p>' + msg + '</p>' + review +
      '<p>困ったときは、消費者ホットライン「188」(最寄りの消費生活センターなどにつながります)や、警察相談専用窓口「#9110」に相談できます。</p>' +
      '<button type="button" class="q-next" id="q-again">もう一度挑戦する</button>';
    document.getElementById('q-again').addEventListener('click', start);
  }
  start();
})();
"""


def render_quiz():
    quiz = json.loads((ROOT / "data" / "quiz.json").read_text(encoding="utf-8"))
    data = json.dumps(quiz, ensure_ascii=False).replace("</", "<\\/")
    topics = {slug: m["title"] for slug, m in load_methods().items()}
    topic_data = json.dumps(topics, ensure_ascii=False).replace("</", "<\\/")
    body = f"""<div class="wrap doc cat-caution">
  <div class="doc-head">
    <p class="caution-banner">稼ぎ方ではなく、手を出してはいけない話(怪しい話・違法な話)を見分けるためのクイズです</p>
    <p class="crumb"><a href="../">もくじ</a></p>
    <h1>怪しい話に気づけるかクイズ</h1>
    <p class="summary">SNSの広告やダイレクトメッセージで届く「もうけ話」に出会ったとき、どう動けばよいかを、{len(quiz)}問で確かめます。選択肢から選ぶ形式で、答えるたびに、解説と出典が出ます。</p>
  </div>
  <section class="quiz-box" aria-label="クイズ">
    <div id="quiz"></div>
    <noscript><p>このクイズは、JavaScriptを有効にすると使えます。</p></noscript>
  </section>
  {share_block("怪しい話に気づけるかクイズ", "quiz/")}
  {ad_slot()}
  <p class="quiz-note">問題の内容は、消費者庁・国民生活センター・警察庁・金融庁などの公開情報をもとにしています。個別の相談は、消費者ホットライン「188」などの窓口にしてください。</p>
  <p style="margin-top:2.5rem"><a href="../methods/suspicious-claims.html">「怪しい稼ぎ話の見分け方」のページを読む</a></p>
  <p><a href="../help/">お金を払う前・払ってしまったあとの相談先を見る</a></p>
  <p><a href="../">もくじにもどる</a></p>
</div>
<script type="application/json" id="quiz-data">{data}</script>
<script type="application/json" id="quiz-topics">{topic_data}</script>
<script>{QUIZ_JS}</script>"""
    return layout("副業詐欺・もうけ話を見分けるクイズ", "SNSの広告やDMで届く副業・もうけ話が詐欺かどうか、見分けられるかを選択式のクイズで確かめます。答えるたびに、解説と公的機関などの出典が出ます。", body, "../", False, "quiz/")


def render_help():
    """お金を払う前・払ってしまった後の相談先と動き方(公式ページで確認した内容。確認日を本文に書く)。"""
    checked = "2026年11月16日"
    rows = [
        ("消費者ホットライン「188」", "188", "tel:188",
         "最寄りの消費生活センターなどを案内する全国共通の番号です。相談は無料ですが、窓口につながった時点から通話料がかかります。",
         "受付時間は窓口ごとに異なります。土日祝日は、地元の窓口が開いていないとき、国民生活センターが相談を補う案内があります(年末年始などを除く)。曜日と時間は、国民生活センターのページで確認してください。",
         "契約・支払いの前の迷い、払ってしまったあとの相談、どちらも。",
         [("https://www.caa.go.jp/policies/policy/local_cooperation/local_consumer_administration/hotline/", "消費者庁「消費者ホットライン」"), ("https://www.kokusen.go.jp/map/weekend_madoguchi.html", "国民生活センター「土曜、日曜、祝日に利用できる相談窓口」")]),
        ("警察相談専用電話「#9110」", "#9110", "tel:%239110",
         "緊急ではない相談を受け付ける短縮ダイヤルです。通常の通話料がかかります。いままさに被害に遭っているときは110番です。",
         "受付時間は都道府県の警察ごとに異なります。公式サイトで確認してください。",
         "だまされたかもしれない、脅された、勧誘が続くなど。",
         [("https://www.keishicho.metro.tokyo.lg.jp/sodan/madoguchi/sogo.html", "警視庁「相談ホットラインのご案内」")]),
        ("金融庁「詐欺的な投資に関する相談ダイヤル」", "0570-050588", "tel:0570050588",
         "IP電話からは 03-6206-6066。ナビダイヤルです。ウェブサイトからは24時間受け付けています。",
         "電話は平日10時〜17時です。",
         "投資や運用をうたう勧誘に不審を感じたとき、損をしてしまったとき。他機関の紹介や論点の整理が中心で、個別の取引のあっせん・仲介・調停はしないとされています。",
         [("https://www.fsa.go.jp/ordinary/chuui/attention.html", "金融庁「詐欺的な投資勧誘等にご注意ください!」"), ("https://www.fsa.go.jp/news/r5/sonota/20240619/toshisagi.html", "金融庁「詐欺的な投資に関する相談ダイヤル」の開設について")]),
    ]
    cards = "".join(
        f'<li class="help-card"><h3>{esc(n)}</h3>'
        f'<p class="help-tel"><a href="{t}">{esc(num)}</a>に電話する</p>'
        f'<p>{esc(what)}</p><p><strong>受付時間:</strong> {esc(hours)}</p>'
        f'<p><strong>相談できること:</strong> {esc(topic)}</p>'
        f'<p class="help-src">公式: ' + "、".join(f'<a href="{u}" target="_blank" rel="noopener noreferrer">{esc(ut)}</a>' for u, ut in srcs) + '</p></li>'
        for n, num, t, what, hours, topic, srcs in rows
    )
    body = f"""<div class="wrap doc cat-caution">
  <div class="doc-head">
    <p class="caution-banner">稼ぎ方ではなく、お金のトラブルを避ける・小さくするための案内です</p>
    <p class="crumb"><a href="../">もくじ</a></p>
    <h1>お金を払う前・払ってしまったあとの相談先</h1>
    <p class="summary">「先にお金を払えば稼げる」と言われたとき、すでに払ってしまったときに、何を確かめ、どこに相談するかを順番にまとめました。窓口の番号と受付時間は、{checked}に公式ページで確認した内容です。変わることがあるため、かける前に公式ページでも確かめてください。</p>
    <ul class="inpage"><li><a href="#before">払う前</a></li><li><a href="#after">払ってしまったあと</a></li><li><a href="#desk">相談窓口</a></li></ul>
  </div>
  <section id="before">
    <h2>払う前に迷っているとき</h2>
    <ol>
      <li><strong>その場で払わない。</strong>「今日中」「残りわずか」と急かされても、返事は待ってもらえます。急かされること自体が、見直すきっかけになります。</li>
      <li><strong>お金を払う相手と理由を、自分の言葉で言えるか確かめます。</strong>運営者の名前・住所・連絡先、何に対して払うのか、いつ何が受け取れるのかが書かれていなければ、先に進まないでください。</li>
      <li><strong>払い方を見ます。</strong>個人名義の口座への振込、電子マネーのコードを送る方法、暗号資産での支払いを求められたときは、立ち止まって相談してください。</li>
      <li><strong>1人で決めず、窓口に聞きます。</strong>消費者ホットライン「188」は、契約する前の相談もできます。</li>
    </ol>
    <p>話の見分け方は、<a href="../methods/suspicious-claims.html">怪しい稼ぎ話の見分け方</a>で、手口ごとの特徴は各ページで読めます。<a href="../quiz/">クイズ</a>で確かめることもできます。</p>
  </section>
  <section id="after">
    <h2>お金を払ってしまったあと</h2>
    <ol>
      <li><strong>それ以上、払わない。</strong>「解約には手数料が要る」「被害を取り戻すために費用が要る」と、さらに払うよう求められても、応じる前に相談してください。</li>
      <li><strong>証拠を残す。</strong>やり取りの画面(メッセージ、広告、相手のアカウント名)、送金の控え、契約書や申込画面を、削除せずに保存します。</li>
      <li><strong>相手に個人情報を、これ以上渡さない。</strong>免許証や口座の情報をすでに送ったときは、そのことも相談時に伝えます。</li>
      <li><strong>早めに相談する。</strong>契約の種類によっては、契約を取り消せる期間が決まっています。期間や条件は契約ごとに違うため、窓口で確認してください。</li>
      <li><strong>お金が戻るとうたう連絡に注意する。</strong>被害を取り戻すと持ちかける連絡が、新たな勧誘のことがあります。応じる前に、188や警察に相談してください。</li>
    </ol>
    <p>ここに書いたのは一般的な進め方です。個別の事情で変わるため、法律上の判断が必要なときは、窓口や弁護士などの専門家に相談してください。</p>
  </section>
  <section id="desk">
    <h2>相談窓口(確認日 {checked})</h2>
    <ul class="help-list">{cards}</ul>
    <p>番号は、スマホでは押すとそのまま電話をかけられます。通話料は、お使いの電話の契約によって変わります。</p>
  </section>
  {share_block("お金を払う前・払ってしまったあとの相談先", "help/")}
  <p style="margin-top:2.5rem"><a href="../">もくじにもどる</a></p>
</div>"""
    return layout("お金を払う前・払ってしまったあとの相談先", "副業・もうけ話で先にお金を払うよう求められたとき、払ってしまったときの確認手順と、消費者ホットライン188・警察相談専用電話#9110・金融庁の相談ダイヤルの番号と受付時間をまとめました。", body, "../", False, "help/")


def write_sitemap(methods=()):
    """docs/ にある公開ページから sitemap.xml と robots.txt を作る(毎回のビルドで更新される)。"""
    base = CONFIG["base_url"].rstrip("/") + "/"
    urls = set()
    # 手法ページは、本文の updated(最終確認日)を lastmod に入れる。もくじは、その最新の日付。
    lastmod = {}
    for m in (methods.values() if isinstance(methods, dict) else methods):
        if m.get("updated"):
            lastmod[base + f"methods/{m['slug']}.html"] = str(m["updated"])
    if lastmod:
        lastmod[base] = max(lastmod.values())
    for p in DOCS.rglob("*.html"):
        if p.name.startswith("google"):
            continue
        rel = p.relative_to(DOCS).as_posix()
        if rel == "index.html":
            rel = ""
        elif rel.endswith("/index.html"):
            rel = rel[: -len("index.html")]
        urls.add(base + rel)
    body = "".join(
        f"<url><loc>{html.escape(u)}</loc>" + (f"<lastmod>{lastmod[u]}</lastmod>" if u in lastmod else "") + "</url>"
        for u in sorted(urls))
    (DOCS / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>\n', encoding="utf-8")
    (DOCS / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}sitemap.xml\n", encoding="utf-8")
    return len(urls)


def build():
    methods = load_methods()
    known = {q["slug"] for q in QUEUE}
    for slug in methods:
        if slug not in known:
            print(f"注意: {slug} は data/queue.json にありません(もくじには出ますが、順序は最後になります)")
    (DOCS / "methods").mkdir(parents=True, exist_ok=True)
    for old in (DOCS / "methods").glob("*.html"):
        if old.stem not in methods:
            old.unlink()
    (DOCS / ".nojekyll").write_text("", encoding="utf-8")
    (DOCS / "index.html").write_text(render_index(methods), encoding="utf-8")
    (DOCS / "quiz").mkdir(parents=True, exist_ok=True)
    (DOCS / "quiz" / "index.html").write_text(render_quiz(), encoding="utf-8")
    (DOCS / "help").mkdir(parents=True, exist_ok=True)
    (DOCS / "help" / "index.html").write_text(render_help(), encoding="utf-8")
    for slug, m in methods.items():
        (DOCS / "methods" / f"{slug}.html").write_text(render_method(m, methods), encoding="utf-8")
    n_urls = write_sitemap(methods)
    print(f"生成しました: もくじ + 手法ページ {len(methods)}件 / sitemap {n_urls}件")


def show_next():
    done = {p.stem for p in CONTENT.glob("*.md")}
    for q in QUEUE:
        if q["slug"] not in done:
            print(f'{q["slug"]}\t{q["title"]}\t{q["category"]}')
            return
    print("追加予定の手法はすべて掲載済みです。data/queue.json に候補を足してください。")


if __name__ == "__main__":
    show_next() if "--next" in sys.argv else build()
