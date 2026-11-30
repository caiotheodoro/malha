"""Deterministic synthetic document renderer — scans of the physical paper
layer: DANFE, NFS-e, thermal receipts, delivery canhotos.

Every scan emits (png_bytes, layout_spans): the exact bounding box of every
text span at render time. Degradation (rotation/noise/fade/jpeg) is applied
with a seeded numpy RNG and the span boxes are transformed along, so the
layout stays truthful in the final image. Same seed -> byte-identical PNG.

Fonts: vendored DejaVu TTFs in malha/data/fonts (Bitstream license — see
DEJAVU-LICENSE.txt). No system fonts: they differ across platforms.
"""

from __future__ import annotations

import io
import math
import random
from decimal import Decimal
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT_DIR = Path(__file__).resolve().parent.parent / "data" / "fonts"

_font_cache: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def _font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    key = (kind, size)
    if key not in _font_cache:
        name = {"sans": "DejaVuSans.ttf", "bold": "DejaVuSans-Bold.ttf",
                "mono": "DejaVuSansMono.ttf"}[kind]
        _font_cache[key] = ImageFont.truetype(str(FONT_DIR / name), size)
    return _font_cache[key]


def brl(v) -> str:
    """BRL formatting with comma decimals + thousand dots — scan convention."""
    v = Decimal(str(v)).quantize(Decimal("0.01"))
    s = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return s


def fmt_date_br(d) -> str:
    """date -> DD/MM/YYYY"""
    return f"{d.day:02d}/{d.month:02d}/{d.year:04d}"


class Canvas:
    """Fixed-layout raster canvas. Every text() call records the exact span."""

    def __init__(self, width: int, height: int, bg: int = 255):
        self.img = Image.new("L", (width, height), bg)
        self.draw = ImageDraw.Draw(self.img)
        self.spans: list[dict] = []
        self._seq = 0

    def text(self, x: int, y: int, s: str, size: int = 20, kind: str = "sans",
             fill: int = 0, ink: tuple | None = None) -> dict:
        f = _font(kind, size)
        if ink is not None and self.img.mode == "L":
            fill = ink[0] if isinstance(ink, tuple) else fill
        self.draw.text((x, y), s, font=f, fill=fill)
        bb = self.draw.textbbox((x, y), s, font=f)
        self._seq += 1
        span = {"span_id": f"s{self._seq:04d}", "page": 1,
                "bbox": [int(bb[0]), int(bb[1]), int(bb[2]), int(bb[3])],
                "text": s, "conf": 1.0}
        self.spans.append(span)
        return span

    def hline(self, x0: int, x1: int, y: int, width: int = 2) -> None:
        self.draw.line([(x0, y), (x1, y)], fill=0, width=width)

    def rect(self, x0: int, y0: int, x1: int, y1: int, width: int = 2) -> None:
        self.draw.rectangle([x0, y0, x1, y1], outline=0, width=width)

    def text_width(self, s: str, size: int = 20, kind: str = "sans") -> int:
        f = _font(kind, size)
        return int(self.draw.textlength(s, font=f))


# =====================================================================
# document renderers — each returns (Canvas, meta)
# =====================================================================

def render_danfe(doc: dict, company: dict, part: dict,
                 overrides: dict | None = None) -> Canvas:
    """DANFE-shaped layout: header + chave + emit/dest + item table + totals."""
    ov = overrides or {}
    c = Canvas(1240, 1754)
    c.rect(30, 30, 1210, 1724, 3)
    c.text(60, 60, "DANFE", 44, "bold")
    c.text(60, 118, "Documento Auxiliar da Nota Fiscal Eletrônica", 20)
    c.text(900, 60, f"Nº {doc['num_doc']}", 28, "bold")
    c.text(900, 100, f"SÉRIE {doc.get('serie', '1')}", 20)
    c.hline(30, 1210, 170, 2)
    chave = doc.get("chave", "")
    c.text(60, 190, "Chave de Acesso", 18, "bold")
    c.text(60, 216, " ".join(chave[i:i + 4] for i in range(0, 44, 4)), 26, "mono")
    c.hline(30, 1210, 260, 2)
    emit = part if doc["direction"] == "in" else company
    dest = company if doc["direction"] == "in" else part
    c.text(60, 280, f"EMITENTE: {emit.get('nome', '')}", 22, "bold")
    c.text(60, 312, f"CNPJ: {emit.get('cnpj', '')}", 20, "mono")
    c.text(60, 352, f"DESTINATÁRIO: {dest.get('nome', '')}", 22)
    c.text(60, 384, f"CNPJ: {dest.get('cnpj', '')}", 20, "mono")
    dt = doc["dt_doc"]
    c.text(820, 280, f"DATA DE EMISSÃO: {fmt_date_br(dt)}", 20, "bold")
    c.hline(30, 1210, 430, 2)
    c.text(60, 450, "DADOS DO PRODUTO / SERVIÇO", 20, "bold")
    y = 490
    c.text(60, y, "DESCRIÇÃO", 17, "bold")
    c.text(660, y, "CFOP", 17, "bold")
    c.text(760, y, "QTD", 17, "bold")
    c.text(900, y, "VLR UNIT", 17, "bold")
    c.text(1050, y, "VLR TOTAL", 17, "bold")
    c.hline(30, 1210, y + 28, 1)
    y += 44
    items = ov.get("items", doc["items"])
    total = Decimal(0)
    for it in items:
        descr = it["descr"][:38]
        c.text(60, y, descr, 18)
        c.text(660, y, str(it["cfop"]), 18, "mono")
        qty = Decimal(str(it["qty"]))
        unit_v = (Decimal(str(it["vl_item"])) / qty).quantize(Decimal("0.01")) if qty else Decimal(0)
        c.text(760, y, str(it["qty"]).replace(".", ","), 18, "mono")
        c.text(900, y, brl(unit_v), 18, "mono")
        c.text(1050, y, brl(it["vl_item"]), 18, "mono")
        total += Decimal(str(it["vl_item"]))
        y += 34
    c.hline(30, 1210, 1400, 2)
    c.text(60, 1430, "CÁLCULO DO IMPOSTO", 20, "bold")
    vl_total = Decimal(str(ov.get("vl_total", doc["vl_doc"])))
    c.text(60, 1480, "VALOR TOTAL DA NOTA", 20, "bold")
    c.text(900, 1480, f"R$ {brl(vl_total)}", 28, "bold")
    return c


NFSE_LAYOUTS = {
    "sp": {"titulo": "NOTA FISCAL DE SERVIÇOS - MUNICÍPIO DE SÃO PAULO",
           "label_serv": "DISCRIMINAÇÃO DOS SERVIÇOS"},
    "rj": {"titulo": "NOTA Carioca - NFS-e MUNICÍPIO DO RIO DE JANEIRO",
           "label_serv": "DESCRIÇÃO DOS SERVIÇOS PRESTADOS"},
    "bh": {"titulo": "NFS-e - Prefeitura de Belo Horizonte",
           "label_serv": "DISCRIMINAÇÃO DOS SERVIÇOS"},
}


def render_nfse(doc: dict, company: dict, part: dict, layout: str = "sp",
                overrides: dict | None = None) -> Canvas:
    ov = overrides or {}
    lay = NFSE_LAYOUTS[layout]
    c = Canvas(1240, 1754)
    c.rect(30, 30, 1210, 1724, 3)
    c.text(60, 60, lay["titulo"], 26, "bold")
    c.hline(30, 1210, 110, 2)
    c.text(60, 140, f"Número da Nota: {doc['num_doc']}", 24, "bold")
    c.text(700, 140, f"Data de Emissão: {fmt_date_br(doc['dt_doc'])}", 22)
    c.hline(30, 1210, 190, 2)
    c.text(60, 215, "PRESTADOR DE SERVIÇOS", 18, "bold")
    prest = part if doc["direction"] == "in" else company
    tomador = company if doc["direction"] == "in" else part
    c.text(60, 245, f"{prest.get('nome', '')}  CNPJ: {prest.get('cnpj', '')}", 20)
    c.text(60, 300, "TOMADOR DE SERVIÇOS", 18, "bold")
    c.text(60, 330, f"{tomador.get('nome', '')}  CNPJ: {tomador.get('cnpj', '')}", 20)
    c.hline(30, 1210, 380, 2)
    c.text(60, 410, lay["label_serv"], 18, "bold")
    items = ov.get("items", doc["items"])
    y = 450
    for it in items:
        c.text(60, y, it["descr"][:58], 20)
        y += 36
    c.hline(30, 1210, 1400, 2)
    vl_total = Decimal(str(ov.get("vl_total", doc["vl_doc"])))
    c.text(60, 1440, "VALOR TOTAL DOS SERVIÇOS", 20, "bold")
    c.text(850, 1440, f"R$ {brl(vl_total)}", 28, "bold")
    c.text(60, 1520, f"CFOP/CFPS: {items[0]['cfop'] if items else ''}", 18, "mono")
    return c


def render_receipt(doc: dict, company: dict, part: dict,
                   overrides: dict | None = None) -> Canvas:
    """Thermal receipt — narrow, mono, slightly faded even when clean."""
    ov = overrides or {}
    c = Canvas(640, 1180)
    vendor = ov.get("vendor", part.get("nome", "HOTEL BRASIL LTDA"))
    lines = ov.get("lines", [it["descr"] for it in doc["items"]])
    c.text(40, 40, vendor[:30], 24, "bold")
    c.text(40, 80, f"CNPJ {part.get('cnpj', '')}", 18, "mono")
    c.text(40, 116, "CUPOM NAO FISCAL", 18, "mono")
    c.text(40, 160, f"DATA {fmt_date_br(doc['dt_doc'])}", 18, "mono")
    c.hline(20, 620, 190, 1)
    y = 210
    total = Decimal(str(ov.get("vl_total", doc["vl_doc"])))
    items = ov.get("items", doc["items"])
    for it, line in zip(items, lines):
        c.text(40, y, line[:34], 18, "mono")
        c.text(460, y, brl(it["vl_item"]), 18, "mono")
        y += 32
    c.hline(20, 620, y + 10, 1)
    y += 30
    c.text(40, y, "TOTAL R$", 22, "bold")
    c.text(430, y, brl(total), 22, "bold")
    y += 52
    guest = ov.get("guest", "")
    if guest:
        c.text(40, y, f"HOSPEDE/CARTAO: {guest}", 17, "mono")
        y += 30
    c.text(40, y + 20, "OBRIGADO PELA PREFERENCIA", 16, "mono")
    return c


def render_canhoto(doc: dict, company: dict, part: dict,
                   overrides: dict | None = None) -> Canvas:
    """Detachable delivery slip. The evidence lives in the stamp box."""
    ov = overrides or {}
    c = Canvas(1240, 900)
    c.rect(30, 30, 1210, 870, 3)
    c.text(60, 60, "CANHOTO DE ENTREGA", 32, "bold")
    c.text(60, 120, f"NF-e Nº {doc['num_doc']}  SÉRIE {doc.get('serie', '1')}", 24, "mono")
    c.text(60, 170, f"EMISSÃO: {fmt_date_br(doc['dt_doc'])}", 22)
    dest = company if doc["direction"] == "in" else part
    c.text(60, 220, f"DESTINATÁRIO: {dest.get('nome', '')}", 22)
    c.text(60, 260, f"CNPJ: {dest.get('cnpj', '')}", 20, "mono")
    c.rect(60, 340, 800, 560, 3)
    c.text(80, 360, "RECEBEMOS EM:", 26, "bold")
    stamp_date = ov.get("delivery_stamp", fmt_date_br(doc["dt_doc"]))
    # the physical ink stamp — slightly rotated text inside the box
    c.text(420, 400, stamp_date, 40, "bold", fill=90)
    c.text(80, 490, "ASSINATURA: _______________________", 22)
    c.text(60, 620, f"VALOR TOTAL R$ {brl(doc['vl_doc'])}", 22)
    return c


# =====================================================================
# degradation — seeded, deterministic, span-transforming
# =====================================================================

def _rotate(img: Image.Image, spans: list[dict], angle: float) -> tuple[Image.Image, list[dict]]:
    """PIL rotate is counter-clockwise around the image center (y-down).
    Forward-map every bbox corner through the same affine transform."""
    rotated = img.rotate(angle, resample=Image.BICUBIC, fillcolor=255)
    w, h = img.size
    cx, cy = w / 2.0, h / 2.0
    th = math.radians(angle)
    cos_t, sin_t = math.cos(th), math.sin(th)

    def fwd(x: float, y: float) -> tuple[float, float]:
        dx, dy = x - cx, y - cy
        # inverse of PIL's inverse mapping: rotate clockwise in y-down space
        # equals counter-clockwise visually — verified empirically in tests.
        return (cx + dx * cos_t + dy * sin_t,
                cy - dx * sin_t + dy * cos_t)

    out = []
    for s in spans:
        x0, y0, x1, y1 = s["bbox"]
        pts = [fwd(x0, y0), fwd(x1, y0), fwd(x1, y1), fwd(x0, y1)]
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        pad = 2
        out.append({**s, "bbox": [max(0, int(min(xs)) - pad), max(0, int(min(ys)) - pad),
                                  min(w, int(max(xs)) + pad), min(h, int(max(ys)) + pad)]})
    return rotated, out


def degrade(img: Image.Image, spans: list[dict], level: str,
            rng: random.Random) -> tuple[Image.Image, list[dict]]:
    """Apply the scan-quality regime. Levels: clean | mild_scan | noisy_scan."""
    if level == "clean":
        return img, spans
    np_rng = np.random.RandomState(rng.randrange(2**31))
    arr = np.asarray(img).astype(np.float32)

    if level == "mild_scan":
        angle = rng.uniform(-1.5, 1.5)
        img, spans = _rotate(img, spans, angle)
        arr = np.asarray(img).astype(np.float32)
        arr += np_rng.normal(0, 3.0, arr.shape)
        arr = np.clip(arr, 0, 255)
        img = Image.fromarray(arr.astype(np.uint8), mode="L")
        # jpeg compression artifacts, deterministic roundtrip
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=75)
        buf.seek(0)
        img = Image.open(buf).convert("L")
        img.load()
        return img, spans

    if level == "noisy_scan":
        angle = rng.uniform(-3.0, 3.0)
        img, spans = _rotate(img, spans, angle)
        arr = np.asarray(img).astype(np.float32)
        # thermal fade: pull toward paper white unevenly (horizontal gradient)
        _h, w = arr.shape
        grad = np.linspace(0, 55, w, dtype=np.float32)[None, :]
        arr = arr + (255 - arr) * (grad / 255.0)
        arr += np_rng.normal(0, 6.0, arr.shape)
        # salt and pepper
        mask = np_rng.random(arr.shape)
        arr[mask < 0.004] = 0
        arr[mask > 0.996] = 255
        arr = np.clip(arr, 0, 255)
        img = Image.fromarray(arr.astype(np.uint8), mode="L")
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=60)
        buf.seek(0)
        img = Image.open(buf).convert("L")
        img.load()
        return img, spans

    raise ValueError(f"unknown scan noise level {level}")


def render_scan(scan_type: str, doc: dict, company: dict, part: dict,
                overrides: dict | None = None, layout: str = "sp") -> tuple[Canvas, list[dict]]:
    """Render one scan's base layout. Returns (canvas, spans)."""
    if scan_type == "danfe":
        c = render_danfe(doc, company, part, overrides)
    elif scan_type == "nfse":
        c = render_nfse(doc, company, part, layout, overrides)
    elif scan_type == "receipt":
        c = render_receipt(doc, company, part, overrides)
    elif scan_type == "canhoto":
        c = render_canhoto(doc, company, part, overrides)
    else:
        raise ValueError(f"unknown scan type {scan_type}")
    return c, c.spans


def scan_png(canvas_img: Image.Image) -> bytes:
    buf = io.BytesIO()
    canvas_img.save(buf, format="PNG", optimize=False)
    return buf.getvalue()
