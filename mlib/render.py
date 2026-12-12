"""Render the movie library as one self-contained HTML page."""
from __future__ import annotations

import re
from datetime import datetime
from html import escape
from pathlib import Path
from urllib.parse import quote

from mlib.library import TvId, show_override
from mlib.opener import link, play_link
from mlib.parse import parse_filename
from mlib.probe import Size, quality
from mlib.scan import Section, VideoFile
from mlib.series import Show, episode_code, episode_title, find_override
from mlib.tmdb import MovieInfo

PLOT_LIMIT = 200
RECENT = 50
CHIPS = 8  # jump chips shown before "+N More"
EAGER = 12  # first posters on screen load at once; the rest lazily
POSTER_SIZE = 'width="342" height="513"'  # TMDb w342, 2:3

# Amber tile with a rounded play triangle; used as the favicon and the header mark.
ICON_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" aria-hidden="true">'
            '<rect width="32" height="32" rx="8" fill="#e8b84a"/>'
            '<path d="M13 11v10l8.5-5z" fill="#1a1408" stroke="#1a1408" stroke-width="3" '
            'stroke-linejoin="round"/></svg>')
ICON_HREF = "data:image/svg+xml," + quote(ICON_SVG)

CSS = """
:root{--bg:#101012;--rail:#0c0c0e;--panel:#1c1c21;--panel2:#24242a;--line:#26262c;--line2:#34343b;--sep:rgba(255,255,255,.06);
--text:#ecebe6;--muted:#8e8c86;--accent:#e8b84a;--accent-ink:#1a1408;--warn:#d9776a;--r:10px;--top:0px;
--mono:ui-monospace,"Cascadia Mono","Cascadia Code",Consolas,monospace;color-scheme:dark}
*{box-sizing:border-box}
html{scroll-padding-top:calc(var(--top) + var(--bar,80px));-webkit-tap-highlight-color:transparent}
body{margin:0;background:var(--bg);color:var(--text);font:14px/1.5 "Segoe UI Variable Text","Segoe UI",system-ui,sans-serif;
-webkit-font-smoothing:antialiased}
a{color:inherit;text-decoration:none}
button{font:inherit;color:inherit;cursor:pointer}
a,button,summary,label,input{touch-action:manipulation}
.sr{position:absolute;width:1px;height:1px;margin:-1px;padding:0;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap;border:0}
.skip{position:fixed;top:8px;left:8px;z-index:100;padding:10px 16px;border-radius:999px;background:var(--accent);color:var(--accent-ink);font-weight:700;transform:translateY(-200%)}
.skip:focus-visible{transform:none}
main:focus{outline:none}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.hidden,.section.off{display:none!important}

/* Full-height rail on the left (brand, search row, nav, stats). On desktop the header is a zero-height grid row
   whose search sits in the rail as the first nav row; it comes first in the markup so Tab reaches search first.
   Below 960px the header is a normal sticky bar. */
.layout{display:grid;grid-template-columns:260px minmax(0,1fr);min-height:100vh}
.brand{display:flex;align-items:center;gap:10px;margin:0;font-size:16px;font-weight:700;letter-spacing:-.01em}
.brand svg{width:26px;height:26px;flex:none}
.top{position:sticky;top:0;z-index:20;height:calc(64px + env(safe-area-inset-top,0px));display:flex;align-items:center;gap:12px;
padding:env(safe-area-inset-top,0px) max(16px,env(safe-area-inset-right,0px)) 0 max(16px,env(safe-area-inset-left,0px));
background:rgba(16,16,18,.88);backdrop-filter:blur(14px)}
.top .brand{display:none}
.search{flex:1;min-width:0;position:relative}
.search input{width:100%;height:40px;border:0;border-radius:999px;background:var(--panel);color:var(--text);
padding:0 40px 0 40px;font:inherit;transition:background .15s,box-shadow .15s}
.search input::placeholder{color:var(--muted)}
.search input:focus{background:var(--panel2);box-shadow:0 0 0 2px rgba(232,184,74,.5)}
.search svg{position:absolute;left:14px;top:12px;width:16px;height:16px;color:var(--muted);pointer-events:none}
.search kbd{position:absolute;right:8px;top:10px;display:grid;place-items:center;width:22px;height:20px;border-radius:6px;
background:rgba(255,255,255,.08);color:#cfcdc6;font:500 12px var(--mono);pointer-events:none}
.search input:focus~kbd,.search input:not(:placeholder-shown)~kbd{display:none}
.side-toggle{display:grid;place-items:center;width:40px;height:40px;padding:0;border-radius:50%;border:0;background:var(--panel);flex:none;
transition:background-color .12s}
.side-toggle:hover,.side-toggle[aria-expanded=true]{background:var(--panel2)}
.side-toggle svg{width:20px;height:20px}

.side{position:sticky;top:0;height:100vh;display:flex;flex-direction:column;overflow-y:auto;padding:0 12px 24px;background:var(--rail);
border-right:1px solid var(--sep);overscroll-behavior:contain;scrollbar-width:thin;scrollbar-color:var(--line2) transparent}
.side>.brand{position:sticky;top:0;z-index:2;flex:none;align-items:flex-start;height:116px;margin:0 -12px;
padding:calc(19px + env(safe-area-inset-top,0px)) 22px 0;background:var(--rail)}
.side nav{flex:1 0 auto}
.side .sh{margin:18px 10px 6px;font:500 11px/1 var(--mono);letter-spacing:.12em;text-transform:uppercase;color:#7d7b76}
.side .sh:first-child{margin:8px 10px 10px}
.side ul{list-style:none;margin:0;padding:0}
.side a{display:flex;align-items:center;gap:10px;padding:7px 10px;border-radius:8px;font-weight:500;color:#cfcdc6;
transition:background .12s,color .12s}
.side a:hover{background:var(--panel);color:var(--text)}
.side a span{margin-left:auto;font:500 11px var(--mono);letter-spacing:.04em;color:#77756f;font-variant-numeric:tabular-nums}
.side a.on{background:var(--panel);color:var(--text)}
.side a.on span{color:var(--accent)}
.side .ico{width:16px;height:16px;flex:none;color:var(--muted);transition:color .12s}
.side a:hover .ico{color:var(--text)}
.side a.on .ico{color:var(--accent)}
.side ul ul{display:none;margin:2px 0 6px 22px;padding-left:4px}
.side li.open>ul{display:block}
.side ul ul a{padding:4px 10px;font-size:12.5px;color:var(--muted)}
.side ul ul a.on{background:transparent;color:var(--accent)}
.side .browse{display:flex;align-items:center;justify-content:space-between;gap:8px;margin:18px 4px 6px 10px}
.side .browse .sh{margin:0}
.side li.empty{padding:7px 10px;font-size:12.5px;color:var(--muted)}
.side .browse .seg{background:rgba(255,255,255,.05)}
.side .browse .seg button{padding:4px 9px;font:500 11px var(--mono);letter-spacing:.06em;text-transform:uppercase}
body[data-browse=genres] .by-folders,body:not([data-browse=genres]) .by-genres{display:none}
.meta{flex:none;margin:28px 10px 0;padding-top:18px;border-top:1px solid var(--sep);font:11px/1 var(--mono);letter-spacing:.04em;color:#77756f}
.meta dl{display:grid;gap:11px;margin:0}
.meta dl div{display:flex;justify-content:space-between;gap:12px}
.meta dt{text-transform:uppercase;letter-spacing:.1em}
.meta dd{margin:0;color:#cfcdc6;font-variant-numeric:tabular-nums}
.meta p{margin:16px 0 0;line-height:1.5}

@media (min-width:961px){
  .top{position:static;grid-column:1/-1;height:0;padding:0;background:none;backdrop-filter:none}
  .side-toggle{display:none}
  .top .search{position:fixed;z-index:21;top:calc(66px + env(safe-area-inset-top,0px));left:12px;width:236px}
  .search input{height:35px;border-radius:8px;background:transparent;padding:0 40px 0 36px;font-weight:500}
  .search input::placeholder{color:#cfcdc6}
  .search input:hover{background:var(--panel)}
  .search input:focus{background:var(--panel)}
  .search input:focus::placeholder{color:var(--muted)}
  .search svg{left:10px;top:9.5px}
  .search kbd{top:7.5px}
  .layout .bar{padding-top:24px}
}

main{padding:0 max(28px,env(safe-area-inset-right,0px)) calc(80px + env(safe-area-inset-bottom,0px)) 28px;min-width:0}
.bar{position:sticky;top:var(--top);z-index:10;display:flex;align-items:center;gap:14px;flex-wrap:wrap;padding:16px 0 14px;
background:var(--bg)}
.bar::after{content:"";position:absolute;left:0;right:0;top:100%;height:14px;background:linear-gradient(var(--bg),rgba(16,16,18,0));pointer-events:none}
.bar h1{margin:0;font-size:26px;font-weight:700;letter-spacing:-.02em;line-height:1.2;text-wrap:balance}
.bar .count{color:var(--muted);font:500 12.5px var(--mono);letter-spacing:.04em;font-variant-numeric:tabular-nums}
.bar .right{margin-left:auto;display:flex;gap:10px;align-items:center}
.seg{display:inline-flex;align-items:center;padding:3px;border-radius:999px;background:var(--panel)}
.seg button{display:inline-flex;align-items:center;gap:5px;border:0;background:none;padding:5px 12px;border-radius:999px;font-size:12.5px;font-weight:600;color:var(--muted);
transition:background .12s,color .12s;white-space:nowrap}
.seg button svg{width:13px;height:13px;flex:none}
.seg .div{width:1px;height:14px;background:rgba(255,255,255,.1);margin:0 3px}
.seg button:hover{color:var(--text)}
.seg button[aria-pressed=true]{background:#33333a;color:var(--text)}
.chips{display:flex;gap:6px;flex-wrap:wrap;width:100%}
.chips:empty{display:none}
.chip{border:0;background:var(--panel);border-radius:999px;padding:4px 12px;font-size:12.5px;font-weight:600;
color:#d6d4cd;transition:background-color .12s,color .12s,transform .12s}
.chip:hover{background:rgba(232,184,74,.12);color:var(--accent)}
.chip:active{transform:scale(.97)}
.chip span{color:var(--muted);font-weight:500;margin-left:4px}
.chips:not(.open) .chip.extra{display:none}
.chip.more{background:transparent;color:var(--muted);cursor:pointer;font-family:inherit;text-decoration:underline;text-underline-offset:3px}

.section>h2{display:none;align-items:baseline;gap:10px;margin:30px 0 4px;font-size:19px;font-weight:700}
body[data-view=all] .section>h2{display:flex}
.section>h2 span,.group h3 span{color:var(--muted);font-weight:500;font-size:12.5px}
.group h3{display:flex;align-items:baseline;gap:10px;margin:24px 0 14px;font-size:15px;font-weight:600}
body[data-view=all] .groups{display:grid;grid-template-columns:repeat(auto-fill,minmax(var(--card,150px),1fr));gap:22px 18px;margin-top:14px}
body[data-view=all] .group,body[data-view=all] .group .grid{display:contents}
body[data-view=all] .group h3{display:none}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(var(--card,150px),1fr));gap:22px 18px;margin-top:14px}
body[data-size=s]{--card:118px}
body[data-size=l]{--card:200px}

.card{position:relative;isolation:isolate;min-width:0;cursor:pointer;content-visibility:auto;contain-intrinsic-block-size:auto 280px;
overflow-clip-margin:24px}
.card::before{content:"";position:absolute;inset:0 0 auto;z-index:-1;aspect-ratio:2/3;border-radius:var(--r);
box-shadow:0 18px 34px -16px rgba(0,0,0,.9);opacity:0;transition:opacity .2s}
.card:hover::before{opacity:1}
.pic{position:relative;display:block;width:100%;aspect-ratio:2/3;padding:0;border:0;border-radius:var(--r);overflow:hidden;
background:var(--panel);text-align:left;box-shadow:0 10px 24px -14px rgba(0,0,0,.8);transition:transform .2s}
.pic img{width:100%;height:100%;object-fit:cover;display:block;transition:transform .35s}
.card:hover .pic{transform:translateY(-2px)}
.card:hover::before{transform:translateY(-2px)}
.card:hover .pic img{transform:scale(1.03)}
.pic .ph{position:absolute;inset:0;display:grid;place-items:center;padding:12px;text-align:center;font-size:12px;color:var(--muted);
background:repeating-linear-gradient(135deg,#1a1a1e 0 10px,#1e1e23 10px 20px);word-break:break-word}
.pic .badge{position:absolute;top:8px;left:8px;font-size:10.5px;font-weight:700;padding:2px 7px;border-radius:999px;
background:var(--warn);color:#1a0d0a}
.pic .badge.tv{background:var(--accent);color:var(--accent-ink)}
.card.watch .pic::after{content:"";position:absolute;top:0;right:12px;width:20px;height:30px;background:var(--accent);
clip-path:polygon(0 0,100% 0,100% 100%,50% 78%,0 100%)}
body[data-size=s] .card.watch .pic::after{right:8px;width:15px;height:22px}
body[data-size=l] .card.watch .pic::after{right:14px;width:24px;height:36px}
.plot{position:absolute;inset:auto 0 0;margin:0;padding:40px 10px 10px;font-size:11.5px;line-height:1.4;color:#e7e5df;
background:linear-gradient(transparent,rgba(8,8,10,.94) 40%);opacity:0;transform:translateY(6px);transition:opacity .18s,transform .18s;
display:-webkit-box;-webkit-line-clamp:7;-webkit-box-orient:vertical;overflow:hidden}
.card:hover .plot,.pic:focus-visible .plot{opacity:1;transform:none}
.card h4{margin:9px 2px 0;font-size:13px;font-weight:600;line-height:1.3;display:-webkit-box;-webkit-line-clamp:2;
-webkit-box-orient:vertical;overflow:hidden;word-break:break-word}
.card .yr{margin:1px 2px 0;font-size:12px;color:var(--muted)}
body[data-size=s] .card .yr,body[data-size=s] .plot{display:none}
.c-body{min-width:0}
.c-badge,.c-desc,.c-meta{display:none}

/* Cards view: borderless editorial shelf, multiple per row */
body[data-size=cards] .grid,body[data-size=cards][data-view=all] .groups{grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:0 26px}
body[data-size=cards] .card{display:grid;grid-template-columns:100px minmax(0,1fr);grid-template-rows:1fr auto;gap:0 14px;padding:15px 0;
border-bottom:1px solid var(--sep);contain-intrinsic-block-size:auto 181px}
body[data-size=cards] .card::before{display:none}
body[data-size=cards] .card:hover .pic{transform:none}
body[data-size=cards] .card:hover h4{color:var(--accent)}
body[data-size=cards] .pic{grid-row:1/3;width:100px;border-radius:8px;box-shadow:0 12px 24px -12px rgba(0,0,0,.95)}
body[data-size=cards] .pic .badge,body[data-size=cards] .pic .plot{display:none}
body[data-size=cards] .card.watch .pic::after{right:7px;width:14px;height:21px}
body[data-size=cards] .c-body{grid-column:2;grid-row:1;display:flex;flex-direction:column;padding-top:1px}
body[data-size=cards] .c-head{display:flex;align-items:center;gap:6px;min-width:0}
body[data-size=cards] .card h4{margin:0;font-size:14.5px;line-height:1.25;display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;
transition:color .15s}
body[data-size=cards] .c-badge{display:inline-flex;align-items:center;flex:none;font-size:10px;font-weight:700;padding:1.5px 6px;border-radius:999px;
background:var(--warn);color:#1a0d0a;line-height:1.3}
body[data-size=cards] .c-badge.tv{background:var(--accent);color:var(--accent-ink)}
body[data-size=cards] .c-sub{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-top:3px;font-size:12px;color:var(--muted)}
body[data-size=cards] .card .yr{margin:0;font-size:12px}
body[data-size=cards] .c-desc{display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical;overflow:hidden;margin:7px 0 0;
font-size:12px;line-height:1.45;color:#b5b3ac}
body[data-size=cards] .c-meta{grid-column:2;grid-row:2;display:flex;align-items:center;gap:6px;flex-wrap:wrap;padding-top:8px;align-self:end}
body[data-size=cards] .c-meta:empty{display:none}
body[data-size=cards] .c-genres{display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap}
body[data-size=cards] .c-pill{font-size:11px;font-weight:500;color:var(--muted);letter-spacing:.01em}
body[data-size=cards] .c-pill+.c-pill::before{content:"·";margin-right:6px;opacity:.55}
body[data-size=cards] .c-qual-col{margin-left:auto;font:500 10.5px var(--mono);color:var(--muted);font-variant-numeric:tabular-nums}
body[data-size=cards] .card[data-kind=tv] .c-qual-col,body[data-size=cards] .c-yr-col{display:none}

/* List view: compact scannable rows */
body[data-size=list] .grid,body[data-size=list][data-view=all] .groups{grid-template-columns:minmax(0,1fr);gap:0}
body[data-size=list] .card{display:grid;grid-template-columns:48px minmax(0,1fr) auto;align-items:center;gap:14px;padding:8px 10px;
border-radius:8px;border-top:1px solid var(--sep);contain-intrinsic-block-size:auto 88px;transition:background-color .12s}
body[data-size=list] .card:first-child{border-top-color:transparent}
body[data-size=list] .card::before{display:none}
body[data-size=list] .card:hover{background:var(--panel);border-top-color:transparent}
body[data-size=list] .card:hover+.card{border-top-color:transparent}
body[data-size=list] .card:hover .pic{transform:none}
body[data-size=list] .pic{width:48px;border-radius:6px;box-shadow:none}
body[data-size=list] .pic .ph{padding:3px;font-size:9px}
body[data-size=list] .pic .badge,body[data-size=list] .pic .plot,body[data-size=list] .card.watch .pic::after{display:none}
body[data-size=list] .c-body{min-width:0}
body[data-size=list] .c-head{display:flex;align-items:center;gap:7px;min-width:0}
body[data-size=list] .card.watch .c-head::after{content:"";flex:none;width:9px;height:13px;background:var(--accent);
clip-path:polygon(0 0,100% 0,100% 100%,50% 76%,0 100%)}
body[data-size=list] .card h4{margin:0;font-size:14px;line-height:1.25;display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
body[data-size=list] .c-badge{display:inline-flex;align-items:center;flex:none;font-size:10px;font-weight:700;padding:1.5px 6px;border-radius:999px;
background:var(--warn);color:#1a0d0a;line-height:1.3}
body[data-size=list] .c-badge.tv{background:var(--accent);color:var(--accent-ink)}
body[data-size=list] .c-sub{display:none}
body[data-size=list] .c-desc{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;margin:3px 0 0;
font-size:12px;line-height:1.4;color:var(--muted)}
body[data-size=list] .c-meta{display:flex;align-items:center;gap:10px;flex:none;font-variant-numeric:tabular-nums}
body[data-size=list] .c-genres{display:inline-flex;gap:4px}
body[data-size=list] .c-pill{font-size:10.5px;font-weight:600;padding:1.5px 7px;border-radius:999px;background:rgba(255,255,255,.06);color:#cfcdc6}
body[data-size=list] .c-yr-col{font:500 11.5px var(--mono);color:#cfcdc6;min-width:36px;text-align:right}
body[data-size=list] .c-qual-col{font:500 11px var(--mono);padding:2px 6px;border-radius:5px;background:rgba(255,255,255,.05);
color:var(--muted);min-width:48px;text-align:center}
#none{padding:80px 0;text-align:center;color:var(--muted)}

.scrim{position:fixed;inset:0;z-index:40;background:rgba(0,0,0,.45);opacity:0;pointer-events:none;transition:opacity .2s}
.drawer{position:fixed;top:0;right:0;bottom:0;z-index:41;width:min(500px,100vw);background:#141417;box-shadow:-30px 0 60px rgba(0,0,0,.55);
overscroll-behavior:contain;padding:env(safe-area-inset-top,0px) env(safe-area-inset-right,0px) env(safe-area-inset-bottom,0px) 0;
transform:translateX(100%);visibility:hidden;transition:transform .25s cubic-bezier(.2,.8,.2,1),visibility 0s .25s;overflow-y:auto}
body.detail .scrim{opacity:1;pointer-events:auto}
body.detail .drawer{transform:none;visibility:visible;transition:transform .25s cubic-bezier(.2,.8,.2,1)}
.d-hero{position:relative;isolation:isolate;padding:22px 22px 26px;display:grid;grid-template-columns:190px 1fr;gap:18px;align-items:end;overflow:hidden}
.d-bg{position:absolute;inset:0;z-index:0;background-size:cover;background-position:center;filter:blur(28px) saturate(1.2);opacity:.35;transform:scale(1.2);pointer-events:none}
.d-hero::after{content:"";position:absolute;inset:0;z-index:1;pointer-events:none;
background:linear-gradient(to bottom,rgba(20,20,23,0) 0%,rgba(20,20,23,.12) 38%,rgba(20,20,23,.58) 70%,rgba(20,20,23,.92) 88%,#141417 98%)}
.d-hero img,.d-hero .ph{position:relative;display:block;width:190px;height:auto;aspect-ratio:2/3;border-radius:8px;object-fit:cover;box-shadow:0 14px 30px -10px #000}
.d-poster{position:relative;z-index:2;padding:0;border:0;background:none;border-radius:8px;cursor:zoom-in;transition:transform .15s}
.d-poster:hover{transform:translateY(-2px)}
.d-poster:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
.zoom{position:fixed;inset:0;z-index:60;display:grid;place-items:center;padding:24px;background:rgba(0,0,0,.88);cursor:zoom-out;
opacity:0;visibility:hidden;transition:opacity .2s,visibility 0s .2s}
.zoom.on{opacity:1;visibility:visible;transition:opacity .2s}
.zoom img{max-width:100%;max-height:100%;width:auto;height:min(90vh,calc((100vw - 48px)*1.5));aspect-ratio:2/3;object-fit:contain;
border-radius:10px;box-shadow:0 30px 80px -20px #000;transform:scale(.96);transition:transform .2s}
.zoom.on img{transform:none}
.d-hero .ph{z-index:2;display:grid;place-items:center;background:var(--panel);color:var(--muted);font-size:12px;text-align:center;padding:8px}
.d-hero>div:not(.d-bg){position:relative;z-index:2;min-width:0}
.drawer h2{margin:0;font-size:24px;line-height:1.15;font-weight:700;letter-spacing:-.015em;word-break:break-word;text-wrap:balance}
.d-sub{margin:8px 0 0;color:var(--muted);font-size:13px}
.d-tags{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}
.tag{display:inline-flex;align-items:center;gap:6px;height:26px;padding:0 10px;border-radius:999px;font-size:12px;font-weight:600;
background:rgba(255,255,255,.07);color:#d6d4cd;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tag.gold{color:var(--accent);background:rgba(232,184,74,.13)}
.tag.gold svg{width:13px;height:13px;flex:none;fill:currentColor}
.d-x{position:absolute;top:12px;right:12px;z-index:2;width:40px;height:40px;border-radius:50%;border:0;
background:rgba(255,255,255,.08);font-size:16px;transition:background-color .12s}
.d-x:hover{background:rgba(255,255,255,.16)}
.d-body{padding:0 22px 22px}
.d-plot{margin:0 0 20px;font-size:14.5px;line-height:1.6;color:#d6d4cd}
.d-plot.none{color:var(--muted)}
.d-plot code{font:12.5px Consolas,monospace;color:var(--text)}
.acts{display:flex;gap:8px;flex-wrap:wrap}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;height:46px;padding:0 18px;border-radius:999px;font-weight:600;
font-size:14px;border:0;background:var(--panel2);transition:transform .12s,background-color .12s}
.btn svg{width:18px;height:18px;flex:none;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.btn:hover{background:#2e2e35;transform:translateY(-1px)}
.btn:active{transform:translateY(0) scale(.98)}
.btn.wide{flex:1;min-width:0;font-size:15px}
.btn.primary{background:var(--accent);color:var(--accent-ink)}
.btn.primary:hover{background:#f0c562}
.btn.primary svg.fill{fill:currentColor;stroke-width:1}
.ib{position:relative;flex:none;width:46px;padding:0}
.ib.on{color:var(--accent);background:rgba(232,184,74,.14)}
.ib.on svg{fill:currentColor}
.ib[aria-disabled=true]{cursor:default}
.ib[aria-disabled=true]:hover{transform:none;background:rgba(232,184,74,.14)}
.ib::after{content:attr(data-tip);position:absolute;bottom:calc(100% + 8px);left:50%;z-index:3;transform:translate(-50%,4px);white-space:nowrap;
font-size:12px;font-weight:600;padding:4px 8px;border-radius:6px;background:#2a2a30;color:var(--text);opacity:0;pointer-events:none;
transition:opacity .12s,transform .12s}
.ib:last-child::after{left:auto;right:0;transform:translateY(4px)}
.ib:hover::after,.ib:focus-visible::after{opacity:1;transform:translate(-50%,0)}
.ib:last-child:hover::after,.ib:last-child:focus-visible::after{transform:none}
.d-file{margin:22px 0 0;border-radius:10px;background:var(--panel)}
.d-crumbs{display:flex;flex-wrap:wrap;gap:4px;padding:12px 14px 0;font-size:12px;color:var(--muted)}
.d-crumbs span+span::before{content:"›";margin-right:4px;opacity:.6}
.d-name{padding:4px 14px 12px;font:13px/1.45 Consolas,monospace;color:var(--text);word-break:break-word}
.d-specs{display:grid;grid-auto-columns:1fr;grid-auto-flow:column;gap:2px;padding:0 6px 6px}
.d-specs div{min-width:0;padding:10px 14px;border-radius:6px;background:rgba(255,255,255,.035)}
.d-specs small{display:block;font:500 11px var(--mono);letter-spacing:.07em;text-transform:uppercase;color:var(--muted)}
.d-specs b{display:block;font-size:13.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.eps{margin:24px 0 0}
.eps details+details{margin-top:2px}
.eps summary{display:flex;align-items:baseline;gap:10px;padding:12px 10px;border-radius:8px;background:rgba(255,255,255,.03);font-weight:600;cursor:pointer;list-style:none}
.eps summary::-webkit-details-marker{display:none}
.eps summary::before{content:"▸";color:var(--muted);transition:transform .15s}
.eps details[open] summary::before{transform:rotate(90deg)}
.eps summary span{margin-left:auto;color:var(--muted);font-weight:500;font-size:12.5px}
.eps ol{list-style:none;margin:0 0 12px;padding:0}
.eps li{display:flex;align-items:center;gap:2px;border-radius:6px}
.eps li:hover,.eps li:focus-within{background:var(--panel)}
.eps .ep{flex:1;min-width:0;display:flex;gap:12px;align-items:center;padding:4px 6px 4px 10px;border-radius:6px;color:#d6d4cd}
.eps li:hover .ep,.eps .ep:focus-visible{color:var(--text)}
.eps code{flex:none;min-width:58px;font:600 12px Consolas,monospace;color:var(--accent)}
.eps .ep span{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.eps .ep i,.eps .dir i{display:block;background:currentColor}
.eps .ep i{flex:none;display:grid;place-items:center;width:28px;height:28px;border-radius:50%;background:var(--panel2);color:var(--accent);
transition:background-color .12s,color .12s,transform .12s}
.eps .ep i::before{content:"";width:9px;height:10px;margin-left:2px;background:currentColor;clip-path:polygon(0 0,100% 50%,0 100%)}
.eps .ep:hover i,.eps .ep:focus-visible i{background:var(--accent);color:var(--accent-ink);transform:scale(1.06)}
.eps .dir{flex:none;display:grid;place-items:center;width:32px;height:32px;margin-right:4px;border-radius:50%;color:var(--muted);opacity:0;
transition:opacity .12s,color .12s,background-color .12s}
.eps .dir i{width:16px;height:16px;-webkit-mask:var(--folder) center/contain no-repeat;mask:var(--folder) center/contain no-repeat}
.eps li:hover .dir,.eps .dir:focus-visible{opacity:1}
.eps .dir:hover{color:var(--text);background:var(--panel2)}
@media (hover:none){.eps .dir{opacity:1}}
.eps{--folder:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23000' stroke-width='2' stroke-linejoin='round'%3E%3Cpath d='M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z'/%3E%3C/svg%3E")}
.d-keys{display:flex;justify-content:space-between;margin-top:22px;color:var(--muted);font-size:12.5px}
.d-keys kbd{font:600 11px inherit;padding:1px 6px;border-radius:4px;background:var(--panel2)}
.m-cta{display:inline-flex;align-items:center;gap:6px;margin-top:10px;padding:6px 14px;border:0;border-radius:999px;
background:rgba(232,184,74,.14);color:var(--accent);font-size:13px;font-weight:600;transition:background-color .12s,transform .12s}
.m-cta:hover{background:rgba(232,184,74,.22);transform:translateY(-1px)}
.m-toast{margin:0 0 16px;padding:10px 14px;border-radius:8px;background:rgba(232,184,74,.13);color:var(--accent);font-size:13px;font-weight:600}
.matcher{margin:18px 0 0;padding:14px;border-radius:10px;background:var(--panel);border:1px solid var(--line)}
.m-head{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:10px}
.m-head h3{margin:0;font-size:14px;font-weight:700}
.m-close{width:28px;height:28px;border:0;border-radius:50%;background:rgba(255,255,255,.07);font-size:13px;display:grid;place-items:center;
transition:background-color .12s}
.m-close:hover{background:rgba(255,255,255,.15)}
.m-form{display:flex;gap:8px}
.m-form input{height:36px;border:1px solid var(--line2);border-radius:8px;background:#141417;color:var(--text);padding:0 10px;font:inherit;min-width:0}
.m-form input:focus{border-color:var(--accent);outline:none}
.m-form .m-q{flex:1}
.m-form .m-yr{width:72px;flex:none;text-align:center}
.m-go{height:36px;padding:0 14px;border:0;border-radius:8px;background:var(--accent);color:var(--accent-ink);font-weight:700;font-size:13px;flex:none;
transition:background-color .12s}
.m-go:hover{background:#f0c562}
.m-status{margin:10px 0 0;font-size:12.5px;color:var(--muted);line-height:1.45}
.m-status.err{color:var(--warn)}
.m-status button{border:0;background:none;padding:0;color:var(--accent);font-weight:600;text-decoration:underline;text-underline-offset:2px}
.m-list{display:grid;gap:6px;margin-top:10px;max-height:360px;overflow-y:auto;scrollbar-width:thin;scrollbar-color:var(--line2) transparent}
.m-item{display:grid;grid-template-columns:46px 1fr;gap:12px;align-items:start;width:100%;padding:8px;border:1px solid transparent;border-radius:8px;
background:rgba(255,255,255,.03);text-align:left;transition:background-color .12s,border-color .12s}
.m-item:hover,.m-item:focus-visible{background:var(--panel2);border-color:rgba(232,184,74,.45)}
.m-item[disabled]{opacity:.55;cursor:wait}
.m-item img,.m-ph{width:46px;height:69px;border-radius:5px;object-fit:cover;display:block;background:#141417}
.m-ph{display:grid;place-items:center;font-size:10px;color:var(--muted);text-align:center;padding:4px}
.m-info{min-width:0}
.m-title{font-size:13.5px;font-weight:600;line-height:1.3;color:var(--text)}
.m-title span{color:var(--muted);font-weight:500;margin-left:5px}
.m-orig{font-size:11.5px;color:var(--muted);margin-top:1px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.m-over{margin:4px 0 0;font-size:12px;line-height:1.4;color:#b8b6af;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.m-foot{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px;padding-top:10px;border-top:1px solid var(--sep)}
.m-sub{border:0;border-radius:999px;padding:5px 11px;background:rgba(255,255,255,.06);color:#cfcdc6;font-size:12px;font-weight:600;
transition:background-color .12s,color .12s}
.m-sub:hover{background:rgba(255,255,255,.12);color:var(--text)}
.m-sub.warn:hover{background:rgba(217,119,106,.18);color:var(--warn)}

@media (max-width:960px){
  .layout{display:block}.top .brand{display:flex}.side>.brand,.meta{display:none}
  .side{position:fixed;left:0;top:var(--top);z-index:30;height:calc(100vh - var(--top));padding-top:16px;width:min(300px,86vw);transform:translateX(-102%);visibility:hidden;
  transition:transform .22s,visibility 0s .22s;box-shadow:20px 0 40px rgba(0,0,0,.5)}
  body.side-open .side{transform:none;visibility:visible;transition:transform .22s}
  body.side-open .scrim{z-index:25;opacity:1;pointer-events:auto}
}
@media (max-width:600px){
  .top{padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));gap:10px}.top .brand span{display:none}.search kbd{display:none}
  main{padding:0 max(16px,env(safe-area-inset-right,0px)) calc(60px + env(safe-area-inset-bottom,0px)) max(16px,env(safe-area-inset-left,0px))}.bar h1{font-size:21px}
  .bar{position:static;background:none;padding:18px 0 4px;gap:12px}.bar::after{display:none}
  html{scroll-padding-top:calc(var(--top) + 12px)}
  .bar .right{margin-left:0;width:100%;justify-content:space-between}
  .seg button{padding:5px 9px}
  .seg button .v-lbl{display:none}
  .chips{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;margin:0 -16px;padding:0 16px;width:calc(100% + 32px)}.chip{flex:none}
  .grid{gap:16px 12px;--card:104px}body[data-size=l]{--card:150px}body[data-size=s]{--card:84px}
  body[data-size=cards] .grid,body[data-size=cards][data-view=all] .groups{grid-template-columns:minmax(0,1fr);gap:0}
  body[data-size=cards] .card{grid-template-columns:84px minmax(0,1fr);padding:12px 0}
  body[data-size=cards] .pic{width:84px}
  body[data-size=list] .card{grid-template-columns:44px minmax(0,1fr) auto;gap:12px}
  body[data-size=list] .pic{width:44px}
  body[data-size=list] .c-genres,body[data-size=list] .c-qual-col{display:none}
  .d-hero{grid-template-columns:130px 1fr}.d-hero img,.d-hero .ph{width:130px}.d-keys{display:none}
  .d-specs{grid-auto-flow:row;grid-template-columns:1fr 1fr}
}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
"""

JS = r"""
(function(){
  var $=function(s,r){return(r||document).querySelector(s)},$$=function(s,r){return[].slice.call((r||document).querySelectorAll(s))};
  var q=$('#q'),title=$('#title'),count=$('#count'),chips=$('#chips'),none=$('#none'),lib=$('#lib'),
      listView=$('#list'),listGrid=$('#list'),top=$('.top'),bar=$('.bar'),side=$('.side');
  var libCards=$$('#lib .card'),view='all',sortBy='title',curPath='all',open=null;
  var nf=new Intl.NumberFormat(),fmt=function(n){return nf.format(n)};
  var sr=$('#sr');function announce(m){sr.textContent='';setTimeout(function(){sr.textContent=m;},50);}
  function esc(s){var d=document.createElement('div');d.textContent=s;return d.innerHTML.replace(/"/g,'&quot;');}
  function text(el){return[].filter.call(el.childNodes,function(n){return n.nodeType===3}).map(function(n){return n.textContent}).join('').trim();}
  function where(card){var s=card.closest('.section'),g=card.closest('.group'),h=g&&$('h3',g);
    return card.dataset.where||(s?text($('h2',s)):'')+(h?' · '+text(h):'');}
  function store(k,v){try{if(v===undefined)return localStorage.getItem(k);localStorage.setItem(k,v)}catch(e){return null}}

  // ---------- to-watch marks: the watch-list folder, plus movies marked here ----------
  // Marks live in watchlist.json next to this page; library_cache/watchlist.js is its copy for the page.
  // Changes go through filmlib:watch/... links, which the Film Library handler writes to disk.
  var marks={};(window.FILMLIB_WATCH||[]).forEach(function(k){marks[k]=1});
  function wkey(c){return c.dataset.imdb||c.dataset.file;}
  function inFolder(c){return c.hasAttribute('data-watch-folder');}
  function watched(c){return inFolder(c)||!!marks[wkey(c)];}
  function paintWatch(){
    $$('.card').forEach(function(c){c.classList.toggle('watch',watched(c));});
    var a=$('.side a[href="#watch"] span');if(a)a.textContent=fmt(libCards.filter(watched).length);
  }
  function toggleWatch(c){
    if(inFolder(c))return;var k=wkey(c),op=marks[k]?'remove':'add';if(op==='remove')delete marks[k];else marks[k]=1;
    paintWatch();announce(op==='add'?'Added to the watch list':'Removed from the watch list');
    var a=document.createElement('a');a.href='filmlib:watch/'+op+'/'+encodeURIComponent(k);a.click();
  }
  paintWatch();
  $$('.side a span').forEach(function(s){var n=+s.textContent;if(s.textContent&&n===n)s.textContent=fmt(n);});

  // ---------- sorting ----------
  function key(c,m){return m==='year'?+(c.dataset.year||0):m==='added'?-(+c.dataset.added):c.dataset.title;}
  function sortGrid(g,m){
    var cards=[].slice.call(g.children);
    cards.sort(function(a,b){var x=key(a,m),y=key(b,m);
      if(x!==y)return x<y?-1:1;var s=a.dataset.title,t=b.dataset.title;return s<t?-1:s>t?1:0;});
    cards.forEach(function(c){g.appendChild(c);});
  }
  function cmp(a,b){var x=key(a,sortBy),y=key(b,sortBy);if(x!==y)return x<y?-1:1;
    var s=a.dataset.title,t=b.dataset.title;return s<t?-1:s>t?1:0;}
  function doSort(){
    $$('#lib .grid').forEach(function(g){sortGrid(g,sortBy)});
    // "All films" flows a genre's sub-folders into one grid: order its cards across the whole genre.
    $$('#lib .section').forEach(function(s){$$('.card',s).sort(cmp).forEach(function(c,i){c.style.order=i;});});
    if(isList()&&view!=='recent')$$('.grid',listGrid).forEach(function(g){sortGrid(g,sortBy)});
  }

  // ---------- views: all, one genre, to watch, recently added, not identified ----------
  function isGenre(v){return /^g-\d+$/.test(v);}
  function isList(){return view==='recent'||view==='unmatched'||view==='watch'||isGenre(view);}
  function hasGenre(c,g){return(c.dataset.genres||'').split('|').indexOf(g)>=0;}
  function fillList(which){
    var src=which==='recent'
      ?libCards.slice().sort(function(a,b){return b.dataset.added-a.dataset.added}).slice(0,RECENT)
      :which==='watch'?libCards.filter(watched)
      :isGenre(which)?libCards.filter(function(c){return hasGenre(c,$('.side a[href="#'+which+'"]').dataset.genre)})
      :libCards.filter(function(c){return c.classList.contains('name-only')});
    function clone(c){var k=c.cloneNode(true);k.dataset.where=where(c);k.classList.remove('hidden');k.style.order='';return k;}
    function grid(cards){var g=document.createElement('div');g.className='grid';cards.forEach(function(c){g.appendChild(clone(c))});return g;}
    listGrid.innerHTML='';
    if(isGenre(which)){
      // One group per decade (ids like g-3-1990, g-3-0 for no year), newest first, as the sidebar lists them.
      var by={};src.forEach(function(c){var d=decade(c);(by[d]=by[d]||[]).push(c);});
      Object.keys(by).map(Number).sort(function(a,b){return(b||-1)-(a||-1)}).forEach(function(d){
        var g=document.createElement('div');g.className='group';g.id=which+'-'+d;
        g.innerHTML='<h3>'+(d?d+'s':'Unknown Year')+' <span>'+fmt(by[d].length)+'</span></h3>';
        g.appendChild(grid(by[d]));listGrid.appendChild(g);});
    }else listGrid.appendChild(grid(src));
    if(which!=='recent')$$('.grid',listGrid).forEach(function(g){sortGrid(g,sortBy)});
  }
  function decade(c){var y=+c.dataset.year;return y?Math.floor(y/10)*10:0;}
  // ---------- URL state: #<view>?q=<search>&sort=<year|added>&film=<imdb id or path> ----------
  function parseHash(){var h=location.hash.slice(1),i=h.indexOf('?');
    return{path:decodeURIComponent(i<0?h:h.slice(0,i))||'all',p:new URLSearchParams(i<0?'':h.slice(i+1))};}
  function writeHash(push){
    var p=new URLSearchParams();if(q.value)p.set('q',q.value);if(sortBy!=='title')p.set('sort',sortBy);if(open)p.set('film',wkey(open));
    var s=p.toString(),u='#'+curPath+(s?'?'+s:'');if(u===location.hash||(u==='#all'&&!location.hash))return;
    if(push)location.hash=u;else try{history.replaceState(null,'',u);}catch(e){}
  }
  function cardFor(k){var f=function(c){return wkey(c)===k};return visibleCards().filter(f)[0]||libCards.filter(f)[0];}
  function openKey(k){var c=cardFor(k);if(c){show(c);c.scrollIntoView({block:'nearest'});}}
  function route(){
    var ph=parseHash(),h=ph.path,target=null,gm=null,m=h.match(/^(sec-\d+)(-\d+)?$/);curPath=h;
    if(m&&document.getElementById(m[1])){view=m[1];if(m[2])target=document.getElementById(h);}
    else if(h==='recent'||h==='unmatched'||h==='watch')view=h;
    else if((gm=h.match(/^(g-\d+)(-\d+)?$/))&&$('.side a[href="#'+gm[1]+'"]'))view=gm[1];
    else view='all';
    if(view==='all')curPath='all';
    if(isGenre(view))setBrowse('genres');else if(/^sec-/.test(view)&&$('.by-folders a[href="#'+view+'"]'))setBrowse('folders');
    var pq=ph.p.get('q');if(pq!==null)q.value=pq;else if(view!=='all')q.value='';
    var ps=ph.p.get('sort');if(ps&&ps!==sortBy)setSort(ps);
    document.body.dataset.view=view.indexOf('sec-')===0?'genre':isGenre(view)?'tag':view;
    lib.classList.toggle('hidden',isList());
    listView.classList.toggle('hidden',!lib.classList.contains('hidden'));
    $$('#lib .section').forEach(function(s){s.classList.toggle('off',view!=='all'&&s.id!==view);});
    if(!listView.classList.contains('hidden'))fillList(view);
    if(gm&&gm[2])target=document.getElementById(h);
    var link=$('.side a[href="#'+view+'"]');
    title.textContent=view==='all'?ALL:link?text(link):'';
    filter();
    setSide(false);
    if(target)target.scrollIntoView();else window.scrollTo(0,0);
    spy();
    var f=ph.p.get('film');if(f)openKey(f);else writeHash();
  }
  window.addEventListener('hashchange',function(){
    var ph=parseHash(),f=ph.p.get('film');
    // Only the open film changed (opened a card, or Back): leave the view and scroll alone.
    if(ph.path===curPath&&(ph.p.get('q')||'')===q.value&&(ph.p.get('sort')||'title')===sortBy){
      if(!f)closeDetail();else if(!open||wkey(open)!==f)openKey(f);return;}
    closeDetail(true);route();});

  // ---------- search ----------
  function filter(){
    var t=q.value.trim().toLowerCase(),n=0,chipList=[];
    if(t&&view!=='all'&&!isList()){curPath='all';view='all';
      document.body.dataset.view='all';title.textContent=ALL;$$('#lib .section').forEach(function(s){s.classList.remove('off')});}
    var cards=lib.classList.contains('hidden')?$$('.card',listGrid):libCards;
    cards.forEach(function(c){c.classList.toggle('hidden',t!==''&&c.dataset.search.indexOf(t)<0);});
    if(lib.classList.contains('hidden')){n=$$('.card:not(.hidden)',listGrid).length;
      $$('.group',listGrid).forEach(function(g){
        var k=$$('.card:not(.hidden)',g).length;g.classList.toggle('hidden',k===0);$('h3 span',g).textContent=fmt(k);
        var gl=$('.side a[href="#'+g.id+'"]');if(gl){gl.parentNode.classList.toggle('hidden',k===0);$('span',gl).textContent=fmt(k);}
        if(k)chipList.push({id:g.id,name:text($('h3',g)),n:k});});}
    else $$('#lib .section').forEach(function(s){
      var vis=0,shown=!s.classList.contains('off');
      $$('.group',s).forEach(function(g){
        var k=$$('.card:not(.hidden)',g).length;vis+=k;g.classList.toggle('hidden',k===0);
        var h=$('h3 span',g);if(h)h.textContent=fmt(k);
        var gl=g.id&&$('.side a[href="#'+g.id+'"]');
        if(gl){gl.parentNode.classList.toggle('hidden',k===0);$('span',gl).textContent=fmt(k);}
        if(shown&&view!=='all'&&g.id&&k)chipList.push({id:g.id,name:text($('h3',g)),n:k});
      });
      s.classList.toggle('hidden',vis===0||!shown);$('h2 span',s).textContent=fmt(vis);
      var link=$('.side a[href="#'+s.id+'"]');
      if(link){link.parentNode.classList.toggle('hidden',vis===0);$('span',link).textContent=fmt(vis);}
      if(shown){n+=vis;if(view==='all'&&vis)chipList.push({id:s.id,name:text($('h2',s)),n:vis});}
    });
    if(t&&view==='all')title.textContent='Search Results';else if(view==='all')title.textContent=ALL;
    count.textContent=fmt(n)+' '+(n===1?NOUN[0]:NOUN[1]);
    renderChips(chipList);
    none.textContent=n?'':t?'No '+NOUN[1]+' match \u201c'+q.value.trim()+'\u201d. Try a shorter title or part of the file name, or press Esc to clear the search.'
      :'Nothing here yet.';
    none.classList.toggle('hidden',n>0);
    writeHash();
    spy();
  }
  q.addEventListener('input',filter);

  // ---------- jump chips: the biggest few, the rest behind "+N more" ----------
  // The page ships with the All view's chips already in place (_chips in render.py): keep the markup the same.
  var chipsOpen=store('chipsOpen')==='1';
  function renderChips(list){
    var top={};list.slice().sort(function(a,b){return b.n-a.n}).slice(0,CHIPS).forEach(function(c){top[c.id]=1});
    var extra=list.length>CHIPS?list.length-CHIPS:0;
    chips.innerHTML=list.map(function(c){return '<a class="chip'+(top[c.id]?'':' extra')+'" href="#'+c.id+'">'+esc(c.name)+'<span>'+fmt(c.n)+'</span></a>';}).join('')
      +(extra?'<button type="button" class="chip more" aria-expanded="'+chipsOpen+'">'+(chipsOpen?'Show Less':'+'+fmt(extra)+' More')+'</button>':'');
    chips.classList.toggle('open',chipsOpen);
  }
  chips.addEventListener('click',function(e){
    if(!e.target.closest('.more'))return;
    chipsOpen=!chipsOpen;store('chipsOpen',chipsOpen?'1':'0');filter();
  });
  document.addEventListener('keydown',function(e){
    if(e.key==='/'&&!open&&document.activeElement!==q&&!e.ctrlKey&&!e.altKey){e.preventDefault();setSide(false);q.focus();q.select();}
    else if(e.key==='Escape'&&document.activeElement===q&&q.value){q.value='';filter();}
    else if(e.key==='Escape'&&document.body.classList.contains('side-open')){setSide(false);$('#side-toggle').focus();}
  });

  // ---------- toolbar ----------
  function press(btn){$$('button',btn.parentNode).forEach(function(b){b.setAttribute('aria-pressed',b===btn)});}
  function setSort(m){var b=$('button[data-sort="'+m+'"]');if(!b)return;sortBy=m;press(b);doSort();}
  $$('[data-sort]').forEach(function(b){b.addEventListener('click',function(){
    setSort(b.dataset.sort);store('filmlib-sort',sortBy);writeHash();});});
  // The page is built in title order (card order included), so only another remembered sort needs work here.
  var savedSort=store('filmlib-sort');if(savedSort&&savedSort!=='title')setSort(savedSort);
  function setSize(s){var b=$('button[data-size="'+s+'"]');if(!b)return;document.body.dataset.size=s;press(b);}
  $$('button[data-size]').forEach(function(b){b.addEventListener('click',function(){setSize(b.dataset.size);store('filmlib-size',b.dataset.size);});});
  setSize(store('filmlib-size')||'m');

  // ---------- sidebar: browse by folders or by genres (remembered) ----------
  function setBrowse(m){var b=$('button[data-browse="'+m+'"]');if(!b)return;document.body.dataset.browse=m;press(b);}
  $$('button[data-browse]').forEach(function(b){b.addEventListener('click',function(){
    var m=b.dataset.browse;setBrowse(m);store('filmlib-browse',m);
    var a=$('.side a[href="#'+view+'"]'),by=a&&a.closest('.by');
    if(by&&!by.classList.contains('by-'+m))location.hash='all';else spy();});});
  setBrowse(store('filmlib-browse')||'folders');

  // ---------- sidebar ----------
  var toggle=$('#side-toggle'),mainEl=$('main');
  function setSide(o){if(document.body.classList.contains('side-open')===o)return;
    document.body.classList.toggle('side-open',o);toggle.setAttribute('aria-expanded',o);mainEl.inert=o;
    if(o){var a=$('.side a.on')||$('.side a');if(a)a.focus();}}
  toggle.addEventListener('click',function(){setSide(!document.body.classList.contains('side-open'));});
  var topH=0,barH=0;
  function setTop(){var t=top.offsetHeight,b=bar.offsetHeight;if(t===topH&&b===barH)return;topH=t;barH=b;
    document.documentElement.style.setProperty('--top',t+'px');document.documentElement.style.setProperty('--bar',b+'px');}
  setTop();
  if(window.ResizeObserver){var ro=new ResizeObserver(setTop);ro.observe(top);ro.observe(bar);}
  else window.addEventListener('resize',setTop);
  $('.skip').addEventListener('click',function(e){e.preventDefault();mainEl.focus();});

  var current=[],ticking=false;
  function spy(){
    ticking=false;
    // Read layout first (one pass), then write classes.
    var best=null;
    if(!(isList()&&!isGenre(view))){var line=topH+barH+30;
      $$(view==='all'?'#lib .section:not(.hidden)':isGenre(view)?'#list .group[id]:not(.hidden)':'#'+view+' .group[id]:not(.hidden)').forEach(function(el){
        if(el.getBoundingClientRect().top<=line)best=el;});}
    current.forEach(function(a){a.classList.remove('on')});current=[];
    $$('.side li.open').forEach(function(li){li.classList.remove('open')});
    var mark=function(a){if(a){a.classList.add('on');current.push(a);}};
    if(isList()&&!isGenre(view)){mark($('.side a[href="#'+view+'"]'));return;}
    if(view==='all'){mark($('.side a[href="#all"]'));if(best)mark($('.side a[href="#'+best.id+'"]'));return;}
    var sec=$('.side a[href="#'+view+'"]');mark(sec);if(sec)sec.parentNode.classList.add('open');
    var sub=best&&$('.side a[href="#'+best.id+'"]');mark(sub);
    var a=sub||sec;
    if(a&&getComputedStyle(side).position==='sticky'){var r=a.getBoundingClientRect(),sr=side.getBoundingClientRect();
      if(r.top<sr.top||r.bottom>sr.bottom)side.scrollTop+=r.top-sr.top-sr.height/3;}
  }
  window.addEventListener('scroll',function(){if(!ticking){ticking=true;requestAnimationFrame(spy);}},{passive:true});
  $$('.side a').forEach(function(a){a.addEventListener('click',function(){
    if(a.getAttribute('href')===location.hash){route();}});});

  // ---------- detail drawer ----------
  var drawer=$('#drawer'),scrim=$('#scrim'),behind=[$('.top'),$('.layout'),$('.skip')];
  // Visible without asking layout: not inside anything hidden or switched off.
  function visibleCards(){return(lib.classList.contains('hidden')?$$('.card',listGrid):libCards)
    .filter(function(c){return!c.closest('.hidden,.off')});}
  function setInert(on){behind.forEach(function(el){el.inert=on;});}
  function show(card,push,toast){
    open=card;
    var img=$('img',card),plot=card.dataset.plot||($('.plot',card)||{}).textContent||'',place=where(card);
    var name=$('h4',card).textContent,year=card.dataset.year,tv=card.dataset.kind==='tv',eps=$('template.eps',card);
    var src=img&&img.getAttribute('src'),unmatched=card.classList.contains('name-only');
    drawer.innerHTML='<button class="d-x" type="button" aria-label="Close">✕</button>'+
      '<div class="d-hero">'+(img?'<div class="d-bg"></div>'+
        '<button class="d-poster" type="button" aria-label="Enlarge poster" title="Enlarge poster"><img src="'+esc(src)+'" width="342" height="513" alt="Poster of '+esc(name)+'"></button>':'<div class="ph">No poster</div>')+
      '<div><h2 id="d-title">'+esc(name)+'</h2>'+tags(card,year,place)+
        (card.dataset.sub?'<p class="d-sub">'+esc(card.dataset.sub)+'</p>':'')+'</div></div>'+
      '<div class="d-body">'+(toast?'<p class="m-toast" role="status">'+esc(toast)+'</p>':'')+
      (plot?'<p class="d-plot">'+esc(plot)+'</p>':
        '<p class="d-plot none">'+(unmatched?(tv?'TMDb could not identify this series. Search TMDb below to match it, or add its folder to <code translate="no">overrides.json</code>.':'TMDb could not identify this file. Search TMDb below to match it, or add it to <code translate="no">overrides.json</code>.')+'<br><button type="button" class="m-cta" id="match-cta">Search TMDb</button>':'No plot on TMDb.')+'</p>')+
      actions(card)+'<div id="matcher-slot"></div>'+(eps?'<div class="eps">'+eps.innerHTML+'</div>':'')+fileBox(card,tv)+
      '<div class="d-keys"><span><kbd>←</kbd> previous</span><span><kbd>Esc</kbd> close</span><span>next <kbd>→</kbd></span></div></div>';
    if(src)$('.d-bg',drawer).style.backgroundImage='url("'+src.replace(/["\\\n]/g,'\\$&')+'")';
    document.body.classList.add('detail');drawer.setAttribute('aria-hidden','false');setInert(true);
    $('.d-x',drawer).addEventListener('click',function(){closeDetail()});
    var dp=$('.d-poster',drawer);if(dp)dp.addEventListener('click',function(){openZoom(img.getAttribute('src'),name);});
    paintButton();$('#watch').addEventListener('click',function(){toggleWatch(card);paintButton();});
    $('#copy').addEventListener('click',function(){var b=this,p=card.dataset.file;
      function done(){b.dataset.tip='Copied';b.setAttribute('aria-label','Copied');b.innerHTML=ICONS.check;announce('Path copied');
        setTimeout(function(){b.dataset.tip='Copy Path';b.setAttribute('aria-label','Copy Path');b.innerHTML=ICONS.copy;},1500);}
      if(navigator.clipboard)navigator.clipboard.writeText(p).then(done,fallback);else fallback();
      function fallback(){var t=document.createElement('textarea');t.value=p;document.body.appendChild(t);t.select();
        try{document.execCommand('copy');done();}catch(e){}t.remove();}});
    var mb=$('#match-btn'),mc=$('#match-cta');
    if(mb)mb.addEventListener('click',function(){toggleMatcher(card);});
    if(mc)mc.addEventListener('click',function(){openMatcher(card);});
    $('.d-x',drawer).focus();
    writeHash(push);
  }
  function paintButton(){var b=$('#watch'),t=$('#watch-tag'),c=open;if(!b||!c)return;var on=watched(c),f=inFolder(c);
    b.classList.toggle('on',on);b.setAttribute('aria-pressed',on);b.setAttribute('aria-disabled',f);
    b.dataset.tip=f?'In the Watch-List Folder':on?'On the Watch List (W)':'Add to Watch List (W)';
    b.setAttribute('aria-label',f?'In the watch-list folder; move the file out of the folder to take it off the list':'To Watch');
    if(t){t.classList.toggle('hidden',!on);$('span',t).textContent=f?'Watch-List Folder':'To Watch';}}
  // ---------- drawer parts: tags, action bar, file box ----------
  function svg(d,fill){return'<svg viewBox="0 0 24 24" aria-hidden="true"'+(fill?' class="fill"':'')+'>'+d+'</svg>';}
  var ICONS={play:svg('<path d="M8 5.5v13l10.5-6.5z"/>',1),
    ext:svg('<path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>'),
    folder:svg('<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>'),
    copy:svg('<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 0 1 2-2h8"/>'),
    check:svg('<path d="M5 12.5l4.5 4.5L19 7.5"/>'),
    mark:svg('<path d="M7 4h10v16l-5-3.5L7 20z"/>'),
    match:svg('<circle cx="11" cy="11" r="6.5"/><path d="m19.5 19.5-3.5-3.5"/>')};
  function tags(card,year,place){
    var t=(year?['<span class="tag">'+year+'</span>']:[]).concat(place.split(' · ').filter(Boolean).map(function(p){
      p=p.replace(/^\[(.*)\]$/,'$1');return'<span class="tag" title="'+esc(p)+'">'+esc(p)+'</span>';}));
    return'<div class="d-tags">'+t.join('')+'<span class="tag gold hidden" id="watch-tag">'+ICONS.mark+'<span></span></span></div>';}
  function actions(card){
    var d=card.dataset,imdb=d.imdb?'https://www.imdb.com/title/'+d.imdb+'/':'',out=[];
    var ib=function(tag,attrs,tip,icon){return'<'+tag+' class="btn ib" '+attrs+' data-tip="'+tip+'" aria-label="'+tip+'">'+icon+'</'+tag+'>';};
    if(d.play)out.push('<a class="btn primary wide" href="'+esc(d.play)+'" title="Open the file in your video player">'+ICONS.play+'Play</a>');
    if(imdb)out.push(d.play?ib('a','href="'+imdb+'" target="_blank" rel="noopener"','Open on IMDb',ICONS.ext):
      '<a class="btn primary wide" href="'+imdb+'" target="_blank" rel="noopener">Open on IMDb'+ICONS.ext+'</a>');
    out.push(d.play||imdb?ib('a','href="'+esc(d.open)+'"','Open Folder',ICONS.folder):
      '<a class="btn wide" href="'+esc(d.open)+'">'+ICONS.folder+'Open Folder</a>');
    out.push(ib('button','type="button" id="copy"','Copy Path',ICONS.copy));
    out.push(ib('button','type="button" id="watch"','To Watch',ICONS.mark));
    if(d.rel)out.push(ib('button','type="button" id="match-btn"',card.classList.contains('name-only')?'Identify on TMDb':'Change Match',ICONS.match));
    return'<div class="acts">'+out.join('')+'</div>';}
  function fileBox(card,tv){
    var parts=card.dataset.file.split(/[\\/]/).filter(Boolean),file=parts.pop()||card.dataset.file;
    if(parts.length>1&&/:$/.test(parts[0]))parts.splice(0,2,parts[0]+'\\'+parts[1]);
    var m=/^(\d+ × \d+) \((\w+)\)/.exec(card.dataset.info||''),size=/([\d.]+ [GM]B)$/.exec(card.dataset.info||''),
        ext=!tv&&/\.(\w{2,4})$/.exec(file),cells=[];
    if(m)cells.push(['Quality',m[2]],['Frame',m[1].replace(' × ','×')]);
    if(size)cells.push(['Size',size[1]]);
    if(ext)cells.push(['Type',ext[1].toUpperCase()]);
    return'<div class="d-file">'+(parts.length?'<div class="d-crumbs">'+parts.map(function(p){return'<span>'+esc(p.replace(/^\[(.*)\]$/,'$1'))+'</span>';}).join('')+'</div>':'')+
      '<div class="d-name">'+esc(file)+'</div>'+
      (cells.length?'<div class="d-specs">'+cells.map(function(c){return'<div><small>'+c[0]+'</small><b>'+esc(c[1])+'</b></div>';}).join('')+'</div>':'')+'</div>';}
  function closeDetail(quiet){if(!open)return;var c=open;open=null;document.body.classList.remove('detail');
    drawer.setAttribute('aria-hidden','true');setInert(false);if(!quiet){var b=$('.pic',c);if(b)b.focus();writeHash();}}
  scrim.addEventListener('click',function(){closeDetail();setSide(false);});
  var zoom=$('#zoom');
  function openZoom(src,name){zoom.innerHTML='<img src="'+esc(src)+'" width="342" height="513" alt="Poster of '+esc(name)+'">';
    zoom.classList.add('on');zoom.setAttribute('aria-hidden','false');drawer.inert=true;zoom.focus();}
  function zoomed(){return zoom.classList.contains('on');}
  function closeZoom(){zoom.classList.remove('on');zoom.setAttribute('aria-hidden','true');drawer.inert=false;
    var b=$('.d-poster',drawer);if(b)b.focus();}
  zoom.addEventListener('click',closeZoom);
  document.addEventListener('click',function(e){var c=e.target.closest('.card');if(c&&!e.target.closest('a'))show(c,true);});
  // ---------- TMDb live search & match picker ----------
  var GENRE_MAP={'Science Fiction':['Sci-Fi'],'Action & Adventure':['Action','Adventure'],
    'Sci-Fi & Fantasy':['Sci-Fi','Fantasy'],'War & Politics':['War'],'Kids':['Family'],'TV Movie':[]};
  function mapGenres(list){
    var out=[];(list||[]).forEach(function(g){
      var n=g&&g.name;if(!n)return;
      (GENRE_MAP[n]||[n]).forEach(function(x){if(out.indexOf(x)<0)out.push(x);});
    });return out;
  }
  function trimPlot(s){
    s=(s||'').replace(/\s+/g,' ').trim();if(s.length<=200)return s;
    var c=s.slice(0,200),sp=c.lastIndexOf(' ');if(sp>0)c=c.slice(0,sp);
    return c.replace(/[ ,.;:\u2014-]+$/,'')+'\u2026';
  }
  function fileStem(p){var b=(p||'').split(/[\\/]/).pop()||'';return b.replace(/\.[^.]+$/,'')||b;}
  function tmdbKey(){return((window.FILMLIB_TMDB&&window.FILMLIB_TMDB.key)||'').trim();}
  function tmdbFetch(path,params){
    var key=tmdbKey();
    if(!key)return Promise.reject(new Error('no-key'));
    var p=new URLSearchParams(params||{}),headers={'Accept':'application/json'};
    if(key.indexOf('eyJ')===0)headers['Authorization']='Bearer '+key;else p.set('api_key',key);
    var qs=p.toString(),url='https://api.themoviedb.org/3'+path+(qs?'?'+qs:'');
    return fetch(url,{headers:headers}).then(function(r){
      if(r.status===401)throw new Error('TMDb rejected the API key.');
      if(r.status===404)throw new Error('Not found on TMDb.');
      if(!r.ok)throw new Error('TMDb returned HTTP '+r.status+'.');
      return r.json();
    });
  }
  function parseDirectId(text,defKind){
    text=(text||'').trim();
    var u=/themoviedb\.org\/(movie|tv)\/(\d+)/i.exec(text);if(u)return{kind:u[1].toLowerCase(),id:+u[2]};
    var k=/^(movie|tv):(\d+)$/i.exec(text);if(k)return{kind:k[1].toLowerCase(),id:+k[2]};
    if(/^\d+$/.test(text)&&+text>0)return{kind:defKind,id:+text};
    return null;
  }
  function sendMatchLink(kind,val,rel){
    var a=document.createElement('a');
    a.href='filmlib:match/'+kind+'/'+val+'/'+encodeURIComponent(rel);
    a.click();
  }
  function updateUnmatchedCount(){
    var n=libCards.filter(function(c){return c.classList.contains('name-only');}).length;
    var unm='#'+'unmatched',a=$('.side a[href="'+unm+'"]');
    if(a){
      $('span',a).textContent=fmt(n);
      a.parentNode.classList.toggle('hidden',n===0);
    }else if(n>0){
      var ul=$('.side nav>ul');
      if(ul){
        var li=document.createElement('li');
        li.innerHTML='<a href="'+unm+'"><svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="8"/><path d="M9.6 9.6a2.5 2.5 0 0 1 4.8.9c0 1.7-2.4 2-2.4 3.5"/><path d="M12 16.8v.2"/></svg>Not Identified <span>'+fmt(n)+'</span></a>';
        ul.appendChild(li);
      }
    }
    $$('.meta dt').forEach(function(dt){if(dt.textContent==='Not matched'&&dt.nextElementSibling)dt.nextElementSibling.textContent=n;});
  }
  function updateOneCard(c,data,overridden){
    var tv=c.dataset.kind==='tv',pic=$('.pic',c),h4=$('h4',c),yr=$('.yr',c),
        head=$('.c-head',c),body=$('.c-body',c),meta=$('.c-meta',c);
    if(overridden)c.dataset.overridden='1';
    function setBadge(cls,txt){
      var b=$('.c-badge',c);
      if(!txt){if(b)b.remove();return;}
      if(!b&&head){b=document.createElement('span');head.appendChild(b);}
      if(b){b.className='c-badge'+(cls?' '+cls:'');b.textContent=txt;}
    }
    function setDesc(txt){
      var d=$('.c-desc',c);
      if(!txt){if(d)d.remove();return;}
      if(!d&&body){d=document.createElement('p');d.className='c-desc';body.appendChild(d);}
      if(d)d.textContent=txt;
    }
    function setMeta(genres,year){
      if(!meta)return;
      var g=$('.c-genres',meta);
      if(genres&&genres.length){
        if(!g){g=document.createElement('span');g.className='c-genres';meta.insertBefore(g,meta.firstChild);}
        g.innerHTML=genres.slice(0,2).map(function(x){return'<span class="c-pill">'+esc(x)+'</span>';}).join('');
      }else if(g)g.remove();
      var yc=$('.c-yr-col',meta);
      if(yc)yc.textContent=year||'\u2014';
    }
    if(!data){
      c.classList.add('name-only');
      var name=tv?(c.dataset.guess||fileStem(c.dataset.file)):fileStem(c.dataset.file);
      var gy=c.dataset.guessYear||'';
      c.dataset.title=(c.dataset.guess||name).toLowerCase();
      c.dataset.year=gy;
      delete c.dataset.imdb;delete c.dataset.genres;delete c.dataset.plot;
      c.dataset.search=(c.dataset.title+' '+name).toLowerCase();
      if(tv&&c.dataset.sub)c.dataset.sub=c.dataset.sub.replace(/^[^·]*on TMDb · /,'');
      if(pic){
        pic.setAttribute('aria-label',name+(tv?', series':'')+', details');
        pic.innerHTML='<span class="ph">'+esc(name)+'</span><span class="badge">'+(tv?'Series · Not Identified':'Not Identified')+'</span>';
      }
      if(h4)h4.textContent=name;
      if(yr)yr.textContent=tv?(gy?gy+' · '+(c.dataset.epCount||''):(c.dataset.epCount||'')):(gy||'\u2014');
      setBadge('',tv?'Series · Not Identified':'Not Identified');
      setDesc('');
      setMeta([],gy);
      return;
    }
    c.classList.remove('name-only');
    var t=data.title||c.dataset.guess||fileStem(c.dataset.file);
    var y=data.year?String(data.year):'';
    c.dataset.title=t.toLowerCase();
    c.dataset.year=y;
    if(data.imdb_id)c.dataset.imdb=data.imdb_id;else delete c.dataset.imdb;
    if(data.genres&&data.genres.length)c.dataset.genres=data.genres.join('|');else delete c.dataset.genres;
    var stem=fileStem(c.dataset.file);
    c.dataset.search=(t+' '+stem).toLowerCase();
    var full=(data.overview||'').replace(/\s+/g,' ').trim(),short=trimPlot(full);
    if(full&&short!==full)c.dataset.plot=full;else delete c.dataset.plot;
    if(tv){
      var baseSub=(c.dataset.sub||'').replace(/^[^·]*on TMDb · /,'');
      var tmdbSub=data.seasons?(data.seasons+' season'+(data.seasons===1?'':'s')+(data.episode_total?', '+data.episode_total+' episodes':'')+' on TMDb'):'';
      c.dataset.sub=tmdbSub?(tmdbSub+(baseSub?' · '+baseSub:'')):baseSub;
    }
    var posterSrc=data.poster||(data.poster_path?'https://image.tmdb.org/t/p/w342'+data.poster_path:'');
    var art=posterSrc?'<img src="'+esc(posterSrc)+'" width="342" height="513" loading="lazy" alt="">':'<span class="ph">'+esc(t)+'</span>';
    var badge=tv?'<span class="badge tv">Series</span>':'';
    var plotHtml=short?'<span class="plot">'+esc(short)+'</span>':'';
    if(pic){
      pic.setAttribute('aria-label',(tv?t+', series':(y?t+' ('+y+')':t))+', details');
      pic.innerHTML=art+badge+plotHtml;
    }
    if(h4)h4.textContent=t;
    if(yr)yr.textContent=tv?(y?y+' · '+(c.dataset.epCount||''):(c.dataset.epCount||'')):(y||'\u2014');
    setBadge(tv?'tv':'',tv?'Series':'');
    setDesc(short);
    setMeta(data.genres||[],y);
  }
  function applyCardMatch(rel,kind,data,overridden){
    $$('.card').forEach(function(c){
      if(c.dataset.rel===rel&&(c.dataset.kind||'movie')===kind)updateOneCard(c,data,overridden);
    });
    paintWatch();
    updateUnmatchedCount();
  }
  function toggleMatcher(card){
    var slot=$('#matcher-slot',drawer);if(!slot)return;
    if(slot.firstChild){slot.innerHTML='';return;}
    openMatcher(card);
  }
  function openMatcher(card){
    var slot=$('#matcher-slot',drawer);if(!slot)return;
    var tv=card.dataset.kind==='tv',kind=tv?'tv':'movie',rel=card.dataset.rel;
    var defQ=card.classList.contains('name-only')?(card.dataset.guess||fileStem(card.dataset.file)):($('h4',card).textContent||card.dataset.guess||'');
    var defY=card.dataset.year||card.dataset.guessYear||'';
    var hasKey=!!tmdbKey();
    slot.innerHTML='<div class="matcher" role="region" aria-label="Search TMDb">'+
      '<div class="m-head"><h3>'+(card.classList.contains('name-only')?'Identify on TMDb':'Change TMDb Match')+'</h3>'+
      '<button type="button" class="m-close" aria-label="Close search">✕</button></div>'+
      '<form class="m-form"><input class="m-q" type="search" value="'+esc(defQ)+'" placeholder="Title, TMDb ID, or URL" aria-label="TMDb search query" autocomplete="off">'+
      '<input class="m-yr" type="text" inputmode="numeric" maxlength="4" value="'+esc(defY)+'" placeholder="Year" aria-label="Release year">'+
      '<button class="m-go" type="submit">Search</button></form>'+
      '<p class="m-status" role="status"></p><div class="m-list"></div>'+
      '<div class="m-foot">'+
      (!card.classList.contains('name-only')?'<button type="button" class="m-sub warn" id="m-none">Mark as Not Identified</button>':'')+
      (card.dataset.overridden?'<button type="button" class="m-sub" id="m-reset">Reset to automatic</button>':'')+
      '</div></div>';
    var form=$('.m-form',slot),qIn=$('.m-q',slot),yIn=$('.m-yr',slot),st=$('.m-status',slot),list=$('.m-list',slot);
    $('.m-close',slot).addEventListener('click',function(){slot.innerHTML='';});
    function setStatus(msg,err,actionLabel,actionFn){
      st.className='m-status'+(err?' err':'');st.textContent=msg;
      if(actionLabel&&actionFn){
        st.appendChild(document.createTextNode(' '));
        var b=document.createElement('button');b.type='button';b.textContent=actionLabel;
        b.addEventListener('click',actionFn);st.appendChild(b);
      }
    }
    function selectResult(id,btn){
      $$('.m-item',list).forEach(function(b){b.disabled=true;});
      setStatus('Saving match\u2026');
      var detPath=tv?('/tv/'+id):('/movie/'+id);
      var detParams=tv?{append_to_response:'external_ids'}:{};
      tmdbFetch(detPath,detParams).then(function(d){
        var date=(tv?d.first_air_date:d.release_date)||'';
        var regular=tv?(d.seasons||[]).filter(function(s){return s&&(s.season_number||0)>0;}):[];
        var epTotal=tv?regular.reduce(function(a,s){return a+(s.episode_count||0);},0):null;
        var patch={
          tmdb_id:d.id,kind:kind,
          title:(tv?(d.name||d.original_name):(d.title||d.original_title))||'',
          year:/^\d{4}/.test(date)?+date.slice(0,4):null,
          overview:d.overview||'',
          imdb_id:tv?((d.external_ids&&d.external_ids.imdb_id)||null):(d.imdb_id||null),
          poster_path:d.poster_path||null,
          genres:mapGenres(d.genres),
          seasons:tv?(regular.length||d.number_of_seasons||null):null,
          episode_total:tv?(epTotal||d.number_of_episodes||null):null
        };
        sendMatchLink(kind,id,rel);
        applyCardMatch(rel,kind,patch,true);
        announce('Match saved');
        show(card,false,'Match saved to overrides.json');
      }).catch(function(err){
        $$('.m-item',list).forEach(function(b){b.disabled=false;});
        setStatus(err.message||'Could not load details from TMDb.',true);
      });
    }
    function renderResults(items,usedYear){
      list.innerHTML='';
      if(!items.length){
        if(usedYear){
          setStatus('No results for \u201c'+qIn.value.trim()+'\u201d ('+usedYear+').',false,'Search without year',function(){
            yIn.value='';runSearch(false);
          });
        }else setStatus('No results on TMDb. Try a shorter or original title, or paste a TMDb ID/URL.');
        return;
      }
      setStatus(fmt(items.length)+' result'+(items.length===1?'':'s')+' — click one to apply:');
      items.slice(0,12).forEach(function(r){
        var rt=tv?(r.name||r.original_name||''):(r.title||r.original_title||'');
        var ro=tv?(r.original_name||''):(r.original_title||'');
        var rd=(tv?r.first_air_date:r.release_date)||'';
        var ry=/^\d{4}/.test(rd)?rd.slice(0,4):'';
        var btn=document.createElement('button');btn.type='button';btn.className='m-item';
        var thumb=r.poster_path?'<img src="https://image.tmdb.org/t/p/w185'+esc(r.poster_path)+'" width="46" height="69" alt="">':'<span class="m-ph">No poster</span>';
        btn.innerHTML=thumb+'<div class="m-info"><div class="m-title">'+esc(rt)+(ry?'<span>'+ry+'</span>':'')+'</div>'+
          (ro&&ro!==rt?'<div class="m-orig">'+esc(ro)+'</div>':'')+
          (r.overview?'<p class="m-over">'+esc(r.overview)+'</p>':'')+'</div>';
        btn.addEventListener('click',function(){selectResult(r.id,btn);});
        list.appendChild(btn);
      });
    }
    function runSearch(autoFallback){
      var term=qIn.value.trim(),yr=yIn.value.trim().replace(/[^\d]/g,'');
      if(!term){setStatus('Enter a title, TMDb ID, or themoviedb.org URL.');return;}
      var direct=parseDirectId(term,kind);
      if(direct&&!hasKey){
        sendMatchLink(kind,direct.id,rel);
        announce('Override saved');
        show(card,false,'Saved TMDb #'+direct.id+' to overrides.json — run Film Library to fetch details');
        return;
      }
      if(!hasKey){
        setStatus('Live TMDb search needs a key in library_cache/tmdb.js (run Film Library once). You can still enter a numeric TMDb ID or URL above.',true);
        return;
      }
      setStatus('Searching TMDb\u2026');list.innerHTML='';
      if(direct){
        tmdbFetch((tv?'/tv/':'/movie/')+direct.id).then(function(d){
          renderResults([d],'');
        }).catch(function(err){setStatus(err.message||'Could not find that TMDb ID.',true);});
        return;
      }
      var params={query:term,include_adult:'false'};
      if(yr.length===4)params[tv?'first_air_date_year':'year']=yr;
      tmdbFetch(tv?'/search/tv':'/search/movie',params).then(function(d){
        var res=d.results||[];
        if(!res.length&&yr.length===4&&autoFallback){
          yIn.value='';
          return tmdbFetch(tv?'/search/tv':'/search/movie',{query:term,include_adult:'false'}).then(function(d2){
            renderResults(d2.results||[],'');
          });
        }
        renderResults(res,yr.length===4?yr:'');
      }).catch(function(err){
        setStatus(err.message==='no-key'?'No TMDb API key found.':(err.message||'Could not reach TMDb.'),true);
      });
    }
    form.addEventListener('submit',function(e){e.preventDefault();runSearch(false);});
    var nb=$('#m-none',slot);
    if(nb)nb.addEventListener('click',function(){
      sendMatchLink(kind,'none',rel);
      applyCardMatch(rel,kind,null,true);
      announce('Marked as Not Identified');
      show(card,false,'Marked as Not Identified in overrides.json');
    });
    var rb=$('#m-reset',slot);
    if(rb)rb.addEventListener('click',function(){
      sendMatchLink(kind,'reset',rel);
      $$('.card').forEach(function(c){if(c.dataset.rel===rel&&(c.dataset.kind||'movie')===kind)delete c.dataset.overridden;});
      announce('Override removed');
      show(card,false,'Override removed — run Film Library to re-match automatically');
    });
    qIn.focus();qIn.select();
    if(defQ&&hasKey)runSearch(true);
    else if(!hasKey)setStatus('Run Film Library once to enable live TMDb search, or enter a numeric TMDb ID / URL above.');
  }

  document.addEventListener('keydown',function(e){
    if(!open)return;
    if(zoomed()){if(e.key==='Escape'||e.key==='Enter'||e.key===' '){e.preventDefault();closeZoom();}return;}
    var ae=document.activeElement,inInput=ae&&(ae.tagName==='INPUT'||ae.tagName==='TEXTAREA');
    if(e.key==='Escape'){
      var slot=$('#matcher-slot',drawer);
      if(slot&&slot.firstChild){slot.innerHTML='';$('.d-x',drawer).focus();return;}
      closeDetail();return;
    }
    if(inInput)return;
    if((e.key==='w'||e.key==='W')&&!e.ctrlKey&&!e.altKey&&!e.metaKey){toggleWatch(open);paintButton();}
    else if(e.key==='ArrowRight'||e.key==='ArrowLeft'){var l=visibleCards(),i=l.indexOf(open);
      var n=l[i+(e.key==='ArrowRight'?1:-1)];if(n){show(n);n.scrollIntoView({block:'nearest'});}}
  });

  // Apply any matches saved via filmlib:match since the last full HTML build.
  (function(){
    var m=window.FILMLIB_MATCHES;if(!m)return;
    Object.keys(m).forEach(function(k){
      var i=k.indexOf(':');if(i<0)return;
      applyCardMatch(k.slice(i+1),k.slice(0,i),m[k],true);
    });
  })();

  // ---------- generated time, in the viewer's locale ----------
  var gt=$('#generated');if(gt)try{gt.textContent=new Intl.DateTimeFormat(undefined,{dateStyle:'medium',timeStyle:'short'})
    .format(new Date(gt.getAttribute('datetime')));}catch(e){}

  route();
})();
"""


def _trim(text: str, limit: int = PLOT_LIMIT) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[:limit]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,.;:—-") + "…"


DECADE_HEADING = re.compile(r"^(?P<lead>.*?)\s*\[(?P<inner>[^\]]*\d0'?s[^\]]*)\]$")
WATCH_LIST = re.compile(r"watch", re.I)


def _short_heading(heading: str) -> str:
    """Sidebar label: "Crime & Thriller [1980's]" -> "1980's"; deeper paths keep their last part."""
    last = heading.split(" › ")[-1]
    m = DECADE_HEADING.match(last)
    return m.group("inner") if m else last


_SIDE_ICONS = {
    "all": '<rect x="4" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.5"/>'
           '<rect x="4" y="13.5" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.5"/>',
    "watch": '<path d="M7 4h10a1 1 0 0 1 1 1v15l-6-4-6 4V5a1 1 0 0 1 1-1z"/>',
    "recent": '<circle cx="12" cy="12" r="8"/><path d="M12 8v4l2.5 2.5"/>',
    "unmatched": '<circle cx="12" cy="12" r="8"/><path d="M9.6 9.6a2.5 2.5 0 0 1 4.8.9c0 1.7-2.4 2-2.4 3.5"/><path d="M12 16.8v.2"/>',
}


def _ico(name: str) -> str:
    """Small line icon for a sidebar row; coloured by CSS via currentColor."""
    return (f'<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{_SIDE_ICONS[name]}</svg>')


def _label(name: str) -> str:
    """"[To-Be-Watched List]" -> "To-Be-Watched List"; "[Comedy]" -> "Comedy"."""
    return name[1:-1] if name.startswith("[") and name.endswith("]") else name


def _chips(entries: list[tuple[str, str, int]]) -> str:
    """Jump chips for the All view, so the grid doesn't move down when the script runs.
    Same markup as renderChips() in JS. `entries`: (section id, escaped name, count)."""
    top = {e[0] for e in sorted(entries, key=lambda e: -e[2])[:CHIPS]}
    extra = len(entries) - CHIPS
    more = f'<button type="button" class="chip more" aria-expanded="false">+{extra} More</button>' if extra > 0 else ""
    return "".join(f'<a class="chip{"" if i in top else " extra"}" href="#{i}">{name}<span>{n}</span></a>'
                   for i, name, n in entries) + more


def _title_year(v: VideoFile, info: MovieInfo | None) -> tuple[str, int | None]:
    if info:
        return info.title, info.year
    parsed = parse_filename(v.path.stem, v.path.parent.name)
    return parsed.titles[0], parsed.year


def _gb(size: int) -> str:
    return f"{size / 1024**3:.2f} GB" if size >= 1024**3 else f"{size / 1024**2:.0f} MB"


def _file_info(v: VideoFile, dims: Size | None) -> str:
    """"1920 × 800 (1080p) · 4.37 GB" for the File box in the details panel."""
    parts = [f"{dims[0]} × {dims[1]} ({quality(dims)})"] if dims else []
    if v.size:
        parts.append(_gb(v.size))
    return " · ".join(parts)


def _poster(src: str, eager: bool) -> str:
    return f'<img src="{escape(src)}" {POSTER_SIZE} loading="{"eager" if eager else "lazy"}" alt="">'


def _card_meta(genres: list[str] | None, year: int | None, qual: str = "") -> str:
    parts = []
    if genres:
        pills = "".join(f'<span class="c-pill">{escape(g)}</span>' for g in genres[:2])
        parts.append(f'<span class="c-genres">{pills}</span>')
    parts.append(f'<span class="c-yr-col">{year or "—"}</span>')
    if qual:
        parts.append(f'<span class="c-qual-col">{escape(qual)}</span>')
    return f'<div class="c-meta">{"".join(parts)}</div>'


def _card(v: VideoFile, info: MovieInfo | None, watch_folder: bool = False, dims: Size | None = None,
          eager: bool = False, overridden: bool = False, order: int = 0) -> str:
    """`order`: place in the All view, which flows a section's sub-folders into one grid."""
    parsed = parse_filename(v.path.stem, v.path.parent.name)
    title, year = (info.title, info.year) if info else (parsed.titles[0], parsed.year)
    search = f"{title} {v.path.stem}".lower()
    attrs = (f'style="order:{order}" data-title="{escape(title.lower())}" data-year="{year or ""}" data-added="{int(v.mtime)}" '
             f'data-search="{escape(search)}" data-file="{escape(str(v.path))}" data-open="{escape(link(v.path))}" '
             f'data-play="{escape(play_link(v.path))}" data-rel="{escape(v.rel)}" '
             f'data-guess="{escape(parsed.titles[0])}"')
    if parsed.year:
        attrs += f' data-guess-year="{parsed.year}"'
    if overridden:
        attrs += ' data-overridden="1"'
    file_info = _file_info(v, dims)
    if file_info:
        attrs += f' data-info="{escape(file_info)}"'
    if watch_folder:
        attrs += " data-watch-folder"
    qual = quality(dims) if dims else ""
    if info is None:
        name = v.path.stem
        meta = _card_meta(None, year, qual)
        return (f'<article class="card name-only" {attrs}>'
                f'<button class="pic" type="button" aria-label="{escape(name)}, details">'
                f'<span class="ph">{escape(name)}</span><span class="badge">Not Identified</span></button>'
                f'<div class="c-body"><div class="c-head"><h4>{escape(name)}</h4><span class="c-badge">Not Identified</span></div>'
                f'<div class="c-sub"><p class="yr">{year or "—"}</p></div></div>{meta}</article>')
    if info.imdb_id:
        attrs += f' data-imdb="{escape(info.imdb_id)}"'
    if info.genres:
        attrs += f' data-genres="{escape("|".join(info.genres))}"'
    plot, desc = "", ""
    if info.overview:
        short = _trim(info.overview)
        full = " ".join(info.overview.split())
        if short != full:
            attrs += f' data-plot="{escape(full)}"'
        plot = f'<span class="plot">{escape(short)}</span>'
        desc = f'<p class="c-desc">{escape(short)}</p>'
    art = _poster(info.poster, eager) if info.poster else f'<span class="ph">{escape(title)}</span>'
    label = f"{title} ({year})" if year else title
    meta = _card_meta(info.genres, year, qual)
    return (f'<article class="card" {attrs}>'
            f'<button class="pic" type="button" aria-label="{escape(label)}, details">{art}{plot}</button>'
            f'<div class="c-body"><div class="c-head"><h4>{escape(title)}</h4></div>'
            f'<div class="c-sub"><p class="yr">{year or "—"}</p></div>{desc}</div>{meta}</article>')


def _show_folder(show: Show) -> Path:
    """Absolute path of the show's (first) folder."""
    folder = show.folders[0] if show.folders else ""
    v = next((e.file for e in show.episodes if not folder or e.file.rel.startswith(folder + "/")),
             show.episodes[0].file)
    root = v.path.parents[len(Path(v.rel).parts) - 1]
    return root / folder if folder else v.path.parent


def _episodes_html(show: Show) -> str:
    groups: dict[str, list] = {}
    for e in show.episodes:
        groups.setdefault(e.group, []).append(e)
    out = []
    for i, (name, eps) in enumerate(groups.items()):
        rows = []
        for e in eps:
            title = episode_title(e.file.path.stem) or (f"Episode {e.number}" if e.number is not None
                                                        else e.file.path.stem)
            code = episode_code(e)
            label = escape(f"{code} {title}" if code else title)
            rows.append(f'<li><a class="ep" href="{escape(play_link(e.file.path))}" title="Play {escape(e.file.path.name)}" '
                        f'aria-label="Play {label}"><code>{code or "·"}</code><span>{escape(title)}</span><i></i></a>'
                        f'<a class="dir" href="{escape(link(e.file.path))}" title="Show in folder" '
                        f'aria-label="Show {label} in folder"><i></i></a></li>')
        out.append(f'<details{" open" if i == 0 else ""}><summary>{escape(name)}<span>{len(eps)}</span></summary>'
                   f'<ol>{"".join(rows)}</ol></details>')
    return "".join(out)


def _show_card(show: Show, info: MovieInfo | None, overridden: bool = False, order: int = 0) -> str:
    title, year = (info.title, info.year) if info else (show.name, show.year)
    folder = _show_folder(show)
    files = len(show.episodes)
    numbered = len({(e.season, e.number) for e in show.episodes if e.number is not None})
    sub = []
    if info and info.seasons:
        sub.append(f"{info.seasons} season{'s' if info.seasons != 1 else ''}"
                   + (f", {info.episode_total} episodes" if info.episode_total else "") + " on TMDb")
    sub.append(f"{files} file{'s' if files != 1 else ''} here")
    if len(show.folders) > 1:
        sub.append(f"in {len(show.folders)} folders")
    search = " ".join([title, show.name, *show.folders]).lower()
    added = max(e.file.mtime for e in show.episodes)
    count = f"{numbered or files} episode{'s' if (numbered or files) != 1 else ''}"
    attrs = (f'style="order:{order}" data-kind="tv" data-title="{escape(title.lower())}" data-year="{year or ""}" data-added="{int(added)}" '
             f'data-search="{escape(search)}" data-file="{escape(str(folder))}" data-open="{escape(link(folder))}" '
             f'data-sub="{escape(" · ".join(sub))}" data-rel="{escape(show.key)}" '
             f'data-guess="{escape(show.name)}" data-ep-count="{escape(count)}"')
    if show.year:
        attrs += f' data-guess-year="{show.year}"'
    if overridden:
        attrs += ' data-overridden="1"'
    yr = f"{year} · {count}" if year else count
    ep_short = f"{numbered or files} ep{'' if (numbered or files) == 1 else 's'}"
    template = f'<template class="eps">{_episodes_html(show)}</template>'
    if info is None:
        meta = _card_meta(None, year, ep_short)
        return (f'<article class="card name-only" {attrs}>'
                f'<button class="pic" type="button" aria-label="{escape(title)}, series, details">'
                f'<span class="ph">{escape(title)}</span><span class="badge">Series · Not Identified</span></button>'
                f'<div class="c-body"><div class="c-head"><h4>{escape(title)}</h4><span class="c-badge">Series · Not Identified</span></div>'
                f'<div class="c-sub"><p class="yr">{escape(yr)}</p></div></div>{meta}{template}</article>')
    if info.imdb_id:
        attrs += f' data-imdb="{escape(info.imdb_id)}"'
    if info.genres:
        attrs += f' data-genres="{escape("|".join(info.genres))}"'
    plot, desc = "", ""
    if info.overview:
        short = _trim(info.overview)
        full = " ".join(info.overview.split())
        if short != full:
            attrs += f' data-plot="{escape(full)}"'
        plot = f'<span class="plot">{escape(short)}</span>'
        desc = f'<p class="c-desc">{escape(short)}</p>'
    art = _poster(info.poster, False) if info.poster else f'<span class="ph">{escape(title)}</span>'
    meta = _card_meta(info.genres, year, ep_short)
    return (f'<article class="card" {attrs}>'
            f'<button class="pic" type="button" aria-label="{escape(title)}, series, details">{art}'
            f'<span class="badge tv">Series</span>{plot}</button>'
            f'<div class="c-body"><div class="c-head"><h4>{escape(title)}</h4><span class="c-badge tv">Series</span></div>'
            f'<div class="c-sub"><p class="yr">{escape(yr)}</p></div>{desc}</div>{meta}{template}</article>')


def render_page(sections: list[Section], infos: dict[str, MovieInfo | None],
                roots: Path | list[Path], generated: datetime,
                shows: list[Show] | None = None, show_infos: dict[str, MovieInfo | None] | None = None,
                sizes: dict[str, Size | None] | None = None,
                overrides: dict[str, int | None] | None = None) -> str:
    """`shows` go on their own Series shelf; `show_infos` is keyed by show key;
    `sizes` (picture width, height) by str(file path)."""
    shows, show_infos, sizes, overrides = shows or [], show_infos or {}, sizes or {}, overrides or {}
    all_files = [v for s in sections for g in s.groups for v in g.files]
    unmatched = sum(1 for v in all_files if infos.get(v.rel) is None) + sum(1 for s in shows if show_infos.get(s.key) is None)
    total = len(all_files) + len(shows)

    # The first folder named like a watch list ("[To-Be-Watched List]") seeds the to-watch view.
    watch_section = next((s for s in sections if WATCH_LIST.search(s.name)), None)
    watch_label = escape(_label(watch_section.name)) if watch_section else "To Watch"
    watch_count = sum(len(g.files) for g in watch_section.groups) if watch_section else 0

    genre_links, body, chips = [], [], []
    seen = 0  # cards so far, for eager-loading the first posters
    for n, s in enumerate(sections, 1):
        count = sum(len(g.files) for g in s.groups)
        in_watch = s is watch_section
        sub_links, groups = [], []
        by_title = [sorted(g.files, key=lambda v: _title_year(v, infos.get(v.rel))[0].lower()) for g in s.groups]
        # Keyed by path: the same rel can exist on two drives.
        order = {v.path: i for i, v in enumerate(sorted((v for files in by_title for v in files),
                                                        key=lambda v: _title_year(v, infos.get(v.rel))[0].lower()))}
        for m, (g, ordered) in enumerate(zip(s.groups, by_title), 1):
            cards = "".join(_card(v, infos.get(v.rel), in_watch, sizes.get(str(v.path)), seen + i < EAGER,
                                  (k := find_override(v.rel, overrides)) is not None and not isinstance(overrides[k], TvId),
                                  order[v.path])
                            for i, v in enumerate(ordered))
            seen += len(ordered)
            if g.heading:
                short = escape(_short_heading(g.heading))
                sub_links.append(f'<li><a href="#sec-{n}-{m}">{short} <span>{len(g.files)}</span></a></li>')
                groups.append(f'<div class="group" id="sec-{n}-{m}"><h3>{short} <span>{len(g.files)}</span></h3>'
                              f'<div class="grid">{cards}</div></div>')
            else:
                groups.append(f'<div class="group"><div class="grid">{cards}</div></div>')
        sub = f'<ul>{"".join(sub_links)}</ul>' if sub_links else ""
        name = escape(_label(s.name))
        if not in_watch:
            genre_links.append(f'<li><a href="#sec-{n}">{name} <span>{count}</span></a>{sub}</li>')
        chips.append((f"sec-{n}", name, count))
        body.append(f'<section class="section" id="sec-{n}"><h2>{name} <span>{count}</span></h2>'
                    f'<div class="groups">{"".join(groups)}</div></section>')

    series_link = ""
    if shows:
        n = len(sections) + 1
        ordered = sorted(shows, key=lambda sh: (show_infos.get(sh.key).title if show_infos.get(sh.key)
                                                else sh.name).lower())
        cards = "".join(_show_card(sh, show_infos.get(sh.key), show_override(sh, overrides)[0], i)
                        for i, sh in enumerate(ordered))
        series_link = f'<h2 class="sh">Series</h2><ul><li><a href="#sec-{n}">All Series <span>{len(shows)}</span></a></li></ul>'
        chips.append((f"sec-{n}", "Series", len(shows)))
        body.append(f'<section class="section" id="sec-{n}"><h2>Series <span>{len(shows)}</span></h2>'
                    f'<div class="groups"><div class="group"><div class="grid">{cards}</div></div></div></section>')

    # Genres from TMDb, IMDb-style names; a film is listed under each of its genres.
    # Each genre opens into its decades (ids g-<n>-1990, g-<n>-0 for no year), like the folders.
    genre_decades: dict[str, dict[int, int]] = {}
    for info in [*(infos.get(v.rel) for v in all_files), *(show_infos.get(sh.key) for sh in shows)]:
        for g in (info.genres if info else []):
            d = genre_decades.setdefault(g, {})
            decade = info.year // 10 * 10 if info.year else 0
            d[decade] = d.get(decade, 0) + 1
    genre_tags = ""
    for i, g in enumerate(sorted(genre_decades, key=str.lower), 1):
        decades = genre_decades[g]
        subs = "".join(f'<li><a href="#g-{i}-{d}">{f"{d}s" if d else "Unknown Year"} <span>{decades[d]}</span></a></li>'
                       for d in sorted(decades, key=lambda d: -d if d else 1))  # newest first, no year last
        genre_tags += (f'<li><a href="#g-{i}" data-genre="{escape(g)}">{escape(g)} <span>{sum(decades.values())}</span></a>'
                       f'<ul>{subs}</ul></li>')
    genre_tags = genre_tags or '<li class="empty">No genres yet: run movie_library.py again</li>'

    all_label = "All Titles" if shows else "All Films"
    noun = '["title","titles"]' if shows else '["film","films"]'
    library = (f'<li><a href="#all">{_ico("all")}{all_label} <span>{total}</span></a></li>'
               + f'<li><a href="#watch">{_ico("watch")}{watch_label} <span>{watch_count}</span></a></li>'
               + f'<li><a href="#recent">{_ico("recent")}Recently Added <span>{min(RECENT, total)}</span></a></li>'
               + (f'<li><a href="#unmatched">{_ico("unmatched")}Not Identified <span>{unmatched}</span></a></li>'
                  if unmatched else ""))
    episodes = sum(len(sh.episodes) for sh in shows)
    stats = [("Movies", len(all_files))] + ([("Series", len(shows)), ("Episode files", episodes)] if shows else [])
    stats.append(("Not matched", unmatched))
    meta = ('<dl>' + "".join(f"<div><dt>{k}</dt><dd>{n}</dd></div>" for k, n in stats) + '</dl>'
            f'<p>Updated <time id="generated" datetime="{generated:%Y-%m-%dT%H:%M}">{generated:%Y-%m-%d %H:%M}</time></p>')
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#101012">
<title>Film Library</title>
<link rel="icon" type="image/svg+xml" href="{ICON_HREF}">
<style>{CSS}</style>
</head>
<body data-view="all" data-size="m" data-browse="folders">
<a class="skip" href="#main">Skip to Titles</a>
<div class="layout">
<header class="top">
<div class="brand">{ICON_SVG}<span translate="no">Film Library</span></div>
<label class="search">
<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>
<input id="q" name="q" type="search" placeholder="Search" aria-label="Search {total} {'titles' if shows else 'films'} by title or file name" autocomplete="off" spellcheck="false" enterkeyhint="search">
<kbd>/</kbd>
</label>
<button id="side-toggle" class="side-toggle" type="button" aria-expanded="false" aria-controls="side" aria-label="Browse folders and genres"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h10"/></svg></button>
</header>
<aside class="side" id="side" aria-label="Browse">
<div class="brand">{ICON_SVG}<span translate="no">Film Library</span></div>
<nav>
<h2 class="sh">Library</h2><ul>{library}</ul>
<div class="browse"><h2 class="sh">Browse</h2><div class="seg" role="group" aria-label="Browse by"><button type="button" data-browse="folders" aria-pressed="true">Folders</button><button type="button" data-browse="genres" aria-pressed="false">Genres</button></div></div>
<ul class="by by-folders">{"".join(genre_links)}</ul>
<ul class="by by-genres">{genre_tags}</ul>
{series_link}
</nav>
<div class="meta">{meta}</div>
</aside>
<main id="main" tabindex="-1">
<div class="bar">
<h1 id="title">{all_label}</h1><span class="count" id="count" role="status" aria-live="polite"></span>
<div class="right">
<div class="seg" role="group" aria-label="Sort"><button type="button" data-sort="title" aria-pressed="true">A–Z</button><button type="button" data-sort="year" aria-pressed="false">Year</button><button type="button" data-sort="added" aria-pressed="false">Newest</button></div>
<div class="seg" role="group" aria-label="View"><button type="button" data-size="s" aria-pressed="false" title="Small posters">S</button><button type="button" data-size="m" aria-pressed="true" title="Medium posters">M</button><button type="button" data-size="l" aria-pressed="false" title="Large posters">L</button><span class="div" aria-hidden="true"></span><button type="button" data-size="cards" aria-pressed="false" title="Cards view" aria-label="Cards view"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="1.5" y="2.5" width="13" height="11" rx="2"/><path d="M5.5 2.5v11M8 6h4M8 9h3"/></svg><span class="v-lbl">Cards</span></button><button type="button" data-size="list" aria-pressed="false" title="List view" aria-label="List view"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" aria-hidden="true"><path d="M2 4h12M2 8h12M2 12h12"/></svg><span class="v-lbl">List</span></button></div>
</div>
<nav class="chips" id="chips" aria-label="Jump to">{_chips(chips)}</nav>
</div>
<div id="lib">{"".join(body)}</div>
<section id="list" class="hidden"></section>
<p id="none" class="hidden" role="status"></p>
</main>
</div>
<div class="scrim" id="scrim"></div>
<div class="drawer" id="drawer" role="dialog" aria-modal="true" aria-labelledby="d-title" aria-hidden="true"></div>
<p class="sr" id="sr" role="status" aria-live="polite"></p>
<div class="zoom" id="zoom" role="dialog" aria-modal="true" aria-label="Poster" aria-hidden="true" tabindex="-1"></div>
<script src="library_cache/watchlist.js"></script>
<script src="library_cache/tmdb.js"></script>
<script src="library_cache/matches.js"></script>
<script>var RECENT={RECENT},CHIPS={CHIPS},ALL="{all_label}",NOUN={noun};{JS}</script>
</body>
</html>
"""
