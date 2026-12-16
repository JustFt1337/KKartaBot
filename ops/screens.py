"""Render actual menu() strings and button rows in a local presentation shell."""

from html import escape
from pathlib import Path

import pymupdf
from weasyprint import HTML

from kk.bot import menu
from kk.protocol import DEFAULT


def card(lang, page, label):
    p = dict(
        DEFAULT,
        lang=lang,
        alerts=["planter_ready"],
        auto=True,
        upload=True,
        quiet=[1320, 480],
    )
    title, kb = menu(
        dict(settings=p, rev=6, enabled=True, last_seen=1797452400),
        dict(status="sent"),
        page,
    )
    buttons = "".join(
        "<div>"
        + "".join("<button>" + escape(k.text) + "</button>" for k in row)
        + "</div>"
        for row in kb.inline_keyboard
    )
    return f"<section><h2>{label}</h2><article><header><b>КК</b><strong>Konturnaya Karta<small>{'бот' if lang == 'ru' else 'bot'}</small></strong></header><main><p>{escape(title)}</p>{buttons}</main></article></section>"


html = (
    """<!doctype html><meta charset="utf-8"><style>
*{box-sizing:border-box}body{margin:0;padding:40px 42px;background:#111418;color:#fafafa;font:17px "Liberation Sans",sans-serif}h1{font-size:32px;margin:0 0 24px}h1 span{float:right;color:#ffd069;font-size:15px;letter-spacing:1px;padding-top:12px}aside{display:flex;gap:22px}section{flex:1}h2{font-size:17px;color:#b1bfcc;font-weight:400;margin:0 0 12px}article{border:1px solid #394859;background:radial-gradient(ellipse at 0% 100%,#293f46,#111e2a 76%);height:522px;border-radius:20px;overflow:hidden}header{background:#202f3f;display:flex;align-items:center;padding:15px 20px;gap:12px}b{background:#ffd069;color:#30220e;border-radius:100%;padding:11px;font-size:16px}small{display:block;color:#a0b6c7;margin-top:3px;font-weight:400}main{padding:18px 15px}p{white-space:pre-wrap;background:#26394c;padding:15px;line-height:1.42;border-radius:13px 13px 13px 3px;margin:0 0 5px}div{display:flex;gap:5px;margin-bottom:5px}button{flex:1;border:0;border-radius:7px;background:#344959;color:white;font:600 15px "Liberation Sans",sans-serif;height:46px}footer{color:#aab8c5;margin-top:20px;font-size:16px}</style>
<h1>Konturnaya Karta <span>TELEGRAM &nbsp; / &nbsp; S1</span></h1><aside>"""
    + card("ru", "home", "01   /   Главная")
    + card("ru", "settings", "02   /   Настройки")
    + card("en", "panels", "03   /   Report panels")
    + "</aside><footer>Локальный предпросмотр · Тексты и кнопки KKartaBot · Синтетические данные</footer>"
)
html = html.replace(
    "<style>",
    "<style>@page{size:1310px 750px;margin:0}button{text-align:center;line-height:46px;padding-top:12px}",
).replace("section{flex:1}", "section{width:394px}")
pdf = HTML(string=html).write_pdf()
with pymupdf.open(stream=pdf, filetype="pdf") as doc:
    doc[0].get_pixmap(matrix=pymupdf.Matrix(1.6, 1.6)).save(
        Path("docs/KKartaBot-UI.png")
    )
