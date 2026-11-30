"""Economic engine: monthly transaction stream -> documents + postings.

Every economic fact exists in three places by construction: the source
document (NF-e XML / C500 bill / payroll summary), the journal posting, and
the filing totals. Defects later break one of the three links; the oracle
re-derives the break from the artifacts.

Money is Decimal, cents-exact. Dates are datetime.date.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from .company import Participant

PIS_RATE = Decimal("0.0165")
COFINS_RATE = Decimal("0.076")
D = Decimal


@dataclass
class DocItem:
    descr: str
    ncm: str
    cfop: str
    qty: Decimal
    unit: str
    vl_item: Decimal


@dataclass
class Document:
    doc_id: str            # e.g. 'NFE-000123' or 'ENR-0007'
    kind: str              # 'nfe' | 'energy' | 'payroll' | 'service'
    direction: str         # 'in' | 'out' | 'internal'
    dt_doc: date
    cod_part: str | None
    num_doc: str
    serie: str
    chave: str             # 44-digit synthetic access key (nfe only)
    items: list[DocItem]
    vl_doc: Decimal
    vl_pis: Decimal
    vl_cofins: Decimal
    creditable: bool       # PIS/COFINS credit basis (non-cumulative)
    pis_cred: Decimal
    cofins_cred: Decimal


@dataclass
class PostingLine:
    cod_cta: str
    dc: str                # 'D' | 'C'
    vl: Decimal
    hist: str
    cod_part: str | None = None
    num_arq: str | None = None  # links the line to a source Document.doc_id


@dataclass
class Lancamento:
    num_lcto: str
    dt_lcto: date
    ind_lcto: str          # 'N' normal | 'E' encerramento | 'X' extemporâneo
    lines: list[PostingLine]
    doc_id: str | None = None

    @property
    def vl_lcto(self) -> Decimal:
        return sum(l.vl for l in self.lines if l.dc == "D")


NCM_POOL = ["8471", "2201", "3904", "7318", "4802", "1515", "3926", "8536", "9403", "2710"]
CFOP_OUT = ["5101", "5102", "6101", "6108"]
CFOP_IN = ["1101", "1102", "2101", "2108"]
CFOP_IN_NOCRED = ["1556", "2556"]
PRODUCT_WORDS = [
    "RESINA POLIETILENO", "PARAFUSO SEXTAVADO", "PAPEL A4 BRANCO", "CABO FLEX 2.5MM",
    "OLEO LUBRIFICANTE", "EMBALAGEM PET 500ML", "MOTOR ELETRICO 5CV", "CHAPA ACO 3MM",
    "TINTA EPOXI CINZA", "ROLAMENTO 6204", "GRAXA INDUSTRIAL", "DISCO CORTE 7POL",
    "SERVICOS DE MANUTENCAO", "FRETE RODOVIARIO", "CONSULTORIA TECNICA", "LICENCA SOFTWARE",
]


def _money(x) -> Decimal:
    return D(str(x)).quantize(D("0.01"))


def _key44(rng: random.Random) -> str:
    return "".join(str(rng.randrange(10)) for _ in range(44))


def simulate(
    rng: random.Random,
    profile,
    customers: list[Participant],
    suppliers: list[Participant],
    year: int,
    months: int = 12,
) -> tuple[list[Document], list[Lancamento], dict]:
    """Simulate the fiscal year. Returns (documents, lancamentos, stats)."""
    docs: list[Document] = []
    lctos: list[Lancamento] = []
    n = 0
    doc_n = 0
    counters = {"nfe_out": 0, "nfe_in": 0, "energy": 0, "payroll": 0, "service": 0}

    def next_lcto() -> str:
        nonlocal n
        n += 1
        return f"{n:06d}"

    def mk_doc(kind, direction, dt, cod_part, items, vl, pis_c, cofins_c, creditable, vl_pis=None, vl_cof=None):
        nonlocal doc_n
        doc_n += 1
        num = f"{doc_n:06d}"
        vl_pis = D(0) if vl_pis is None else vl_pis
        vl_cof = D(0) if vl_cof is None else vl_cof
        counters_key = {"nfe": "nfe_out" if direction == "out" else "nfe_in"}.get(kind, kind)
        counters[counters_key] = counters.get(counters_key, 0) + 1
        return Document(
            doc_id=f"{kind.upper()}-{num}", kind=kind, direction=direction, dt_doc=dt,
            cod_part=cod_part, num_doc=num, serie="1",
            chave=_key44(rng) if kind == "nfe" else "",
            items=items, vl_doc=vl, vl_pis=vl_pis, vl_cofins=vl_cof,
            creditable=creditable, pis_cred=pis_c, cofins_cred=cofins_c,
        )

    monthly_sales: list[Decimal] = []
    for m in range(1, months + 1):
        month = date(year, m, 1)
        vendas_mes = D(0)

        # ---- sales (NF-e out) ----
        n_sales = rng.randint(4, 12)
        for _ in range(n_sales):
            dt = month + timedelta(days=rng.randint(0, 27))
            part = rng.choice(customers)
            items = [
                DocItem(rng.choice(PRODUCT_WORDS), rng.choice(NCM_POOL), rng.choice(CFOP_OUT),
                        _money(D(rng.randint(1, 40))), "UN",
                        D(0))
                for _ in range(rng.randint(1, 3))
            ]
            for it in items:
                it.vl_item = _money(it.qty * D(str(round(rng.uniform(80, 3000), 2))))
            vl = sum((it.vl_item for it in items), D(0))
            vendas_mes += vl
            doc = mk_doc("nfe", "out", dt, part.cod_part, items, vl, D(0), D(0), False,
                         vl_pis=_money(vl * PIS_RATE), vl_cof=_money(vl * COFINS_RATE))
            docs.append(doc)
            lctos.append(Lancamento(next_lcto(), dt, "N", [
                PostingLine("1.01.02", "D", vl, f"Venda NF {doc.num_doc}", part.cod_part, doc.doc_id),
                PostingLine("4.01.01", "C", vl, f"Venda NF {doc.num_doc}", part.cod_part, doc.doc_id),
            ], doc_id=doc.doc_id))
            # partial receipt
            if rng.random() < 0.8:
                lctos.append(Lancamento(next_lcto(), dt + timedelta(days=rng.randint(1, 25)), "N", [
                    PostingLine("1.01.01", "D", vl, f"Recebimento NF {doc.num_doc}", part.cod_part, doc.doc_id),
                    PostingLine("1.01.02", "C", vl, f"Recebimento NF {doc.num_doc}", part.cod_part, doc.doc_id),
                ], doc_id=doc.doc_id))
        monthly_sales.append(vendas_mes)

        # ---- purchases (NF-e in) ----
        n_purch = rng.randint(3, 8)
        for _ in range(n_purch):
            dt = month + timedelta(days=rng.randint(0, 27))
            part = rng.choice(suppliers)
            creditable = rng.random() < 0.7
            items = [
                DocItem(rng.choice(PRODUCT_WORDS), rng.choice(NCM_POOL),
                        rng.choice(CFOP_IN if creditable else CFOP_IN_NOCRED),
                        _money(D(rng.randint(1, 60))), "UN", D(0))
                for _ in range(rng.randint(1, 3))
            ]
            for it in items:
                it.vl_item = _money(it.qty * D(str(round(rng.uniform(30, 900), 2))))
            vl = sum((it.vl_item for it in items), D(0))
            pis_c = _money(vl * PIS_RATE) if creditable else D(0)
            cof_c = _money(vl * COFINS_RATE) if creditable else D(0)
            doc = mk_doc("nfe", "in", dt, part.cod_part, items, vl, pis_c, cof_c, creditable)
            docs.append(doc)
            lines = [
                PostingLine("1.01.03", "D", vl, f"Compra NF {doc.num_doc}", part.cod_part, doc.doc_id),
            ]
            if creditable:
                lines += [
                    PostingLine("1.01.04", "D", pis_c, f"Crédito PIS NF {doc.num_doc}", part.cod_part, doc.doc_id),
                    PostingLine("1.01.04", "D", cof_c, f"Crédito COFINS NF {doc.num_doc}", part.cod_part, doc.doc_id),
                ]
            lines.append(PostingLine("2.01.01", "C", vl + pis_c + cof_c,
                                     f"Compra NF {doc.num_doc}", part.cod_part, doc.doc_id))
            lctos.append(Lancamento(next_lcto(), dt, "N", lines, doc_id=doc.doc_id))
            # CMV pass-through: keep estoques roughly balanced
            if rng.random() < 0.9:
                cmv = _money(vl * D(str(round(rng.uniform(0.85, 0.98), 2))))
                lctos.append(Lancamento(next_lcto(), dt + timedelta(days=rng.randint(0, 10)), "N", [
                    PostingLine("4.02.01", "D", cmv, "Baixa CMV", part.cod_part, doc.doc_id),
                    PostingLine("1.01.03", "C", cmv, "Baixa CMV", part.cod_part, doc.doc_id),
                ], doc_id=doc.doc_id))
            # payment
            if rng.random() < 0.75:
                lctos.append(Lancamento(next_lcto(), dt + timedelta(days=rng.randint(3, 30)), "N", [
                    PostingLine("2.01.01", "D", vl + pis_c + cof_c, f"Pagto NF {doc.num_doc}", part.cod_part, doc.doc_id),
                    PostingLine("1.01.01", "C", vl + pis_c + cof_c, f"Pagto NF {doc.num_doc}", part.cod_part, doc.doc_id),
                ], doc_id=doc.doc_id))

        # ---- energy bill (C500, always creditable) ----
        dt = month + timedelta(days=rng.randint(3, 10))
        vl_en = _money(D(str(round(rng.uniform(2_000, 9_000), 2))))
        pis_c = _money(vl_en * PIS_RATE)
        cof_c = _money(vl_en * COFINS_RATE)
        doc = mk_doc("energy", "in", dt, suppliers[5].cod_part,
                     [DocItem("ENERGIA ELETRICA", "2716", "1253", _money(D(rng.randint(500, 4000))), "KWH", vl_en)],
                     vl_en, pis_c, cof_c, True)
        docs.append(doc)
        lctos.append(Lancamento(next_lcto(), dt, "N", [
            PostingLine("4.02.03", "D", vl_en, "Conta energia", doc.cod_part, doc.doc_id),
            PostingLine("1.01.04", "D", pis_c, "Crédito PIS energia", doc.cod_part, doc.doc_id),
            PostingLine("1.01.04", "D", cof_c, "Crédito COFINS energia", doc.cod_part, doc.doc_id),
            PostingLine("1.01.01", "C", vl_en + pis_c + cof_c, "Pagto energia", doc.cod_part, doc.doc_id),
        ], doc_id=doc.doc_id))

        # ---- payroll ----
        dt = date(year, m, 28)
        sal = _money(D(str(round(rng.uniform(45_000, 90_000), 2))))
        doc = mk_doc("payroll", "internal", dt, None, [], sal, D(0), D(0), False)
        docs.append(doc)
        lctos.append(Lancamento(next_lcto(), dt, "N", [
            PostingLine("4.02.02", "D", sal, "Folha do mês", None, doc.doc_id),
            PostingLine("2.01.02", "C", sal, "Folha do mês", None, doc.doc_id),
        ], doc_id=doc.doc_id))
        pay_dt = (dt + timedelta(days=35)).replace(day=5) if m < 12 else date(year, 12, 30)
        lctos.append(Lancamento(next_lcto(), pay_dt, "N", [
            PostingLine("2.01.02", "D", sal, "Pagto folha", None, doc.doc_id),
            PostingLine("1.01.01", "C", sal, "Pagto folha", None, doc.doc_id),
        ], doc_id=doc.doc_id))

        # ---- service docs (A100-like, in) ----
        n_svc = rng.randint(0, 2)
        for _ in range(n_svc):
            dt = month + timedelta(days=rng.randint(0, 27))
            part = rng.choice(suppliers)
            vl = _money(D(str(round(rng.uniform(1_500, 12_000), 2))))
            creditable = rng.random() < 0.5
            pis_c = _money(vl * PIS_RATE) if creditable else D(0)
            cof_c = _money(vl * COFINS_RATE) if creditable else D(0)
            doc = mk_doc("service", "in", dt, part.cod_part,
                         [DocItem(rng.choice(PRODUCT_WORDS[12:]), "0000", "1933", D(1), "SV", vl)],
                         vl, pis_c, cof_c, creditable)
            docs.append(doc)
            lines = [PostingLine("4.02.04", "D", vl, f"Serviço doc {doc.num_doc}", part.cod_part, doc.doc_id)]
            if creditable:
                lines += [
                    PostingLine("1.01.04", "D", pis_c, "Crédito PIS serviço", part.cod_part, doc.doc_id),
                    PostingLine("1.01.04", "D", cof_c, "Crédito COFINS serviço", part.cod_part, doc.doc_id),
                ]
            lines.append(PostingLine("2.01.01", "C", vl + pis_c + cof_c,
                                     f"Serviço doc {doc.num_doc}", part.cod_part, doc.doc_id))
            lctos.append(Lancamento(next_lcto(), dt, "N", lines, doc_id=doc.doc_id))


        # ---- travel expenses (v2: paper-receipt layer; no fiscal doc, no credit) ----
        # quarterly business trips guarantee hospedagem targets exist in every world
        travel_specs = []
        if m in (3, 6, 9, 12):
            travel_specs.append("hospedagem")
        for _ in range(rng.randint(0, 1)):
            travel_specs.append(rng.choice(["hospedagem", "passagem", "refeicao"]))
        for spec in travel_specs:
            dt = month + timedelta(days=rng.randint(0, 27))
            part = rng.choice(suppliers)
            if spec == "hospedagem":
                vl = _money(D(str(round(rng.uniform(320, 1900), 2))))
                descr, hist = "HOSPEDAGEM 2-3 DIARIAS", "Hospedagem viagem técnica"
            elif spec == "passagem":
                vl = _money(D(str(round(rng.uniform(580, 3100), 2))))
                descr, hist = "PASSAGEM AEREA IDA E VOLTA", "Passagem aérea visita cliente"
            else:
                vl = _money(D(str(round(rng.uniform(85, 460), 2))))
                descr, hist = "REFEICAO RESTAURANTE", "Refeição reunião comercial"
            doc = mk_doc("travel", "in", dt, part.cod_part,
                         [DocItem(descr, "0000", "0", D(1), "UN", vl)],
                         vl, D(0), D(0), False)
            docs.append(doc)
            lctos.append(Lancamento(next_lcto(), dt, "N", [
                PostingLine("4.02.08", "D", vl, hist, part.cod_part, doc.doc_id),
                PostingLine("1.01.01", "C", vl, hist, part.cod_part, doc.doc_id),
            ], doc_id=doc.doc_id))

        # ---- monthly PIS/COFINS accrual on sales (non-cumulative) ----
        last = date(year, m, 28)
        pis_due = _money(vendas_mes * PIS_RATE)
        cof_due = _money(vendas_mes * COFINS_RATE)
        lctos.append(Lancamento(next_lcto(), last, "N", [
            PostingLine("4.02.06", "D", pis_due, "PIS s/ vendas"),
            PostingLine("2.01.03", "C", pis_due, "PIS s/ vendas"),
        ]))
        lctos.append(Lancamento(next_lcto(), last, "N", [
            PostingLine("4.02.07", "D", cof_due, "COFINS s/ vendas"),
            PostingLine("2.01.04", "C", cof_due, "COFINS s/ vendas"),
        ]))
        # use credits against payables
        cred_pis_m = sum((d.pis_cred for d in docs if d.creditable and d.dt_doc.month == m), D(0))
        cred_cof_m = sum((d.cofins_cred for d in docs if d.creditable and d.dt_doc.month == m), D(0))
        use_pis = min(cred_pis_m, pis_due)
        use_cof = min(cred_cof_m, cof_due)
        if use_pis > 0:
            lctos.append(Lancamento(next_lcto(), last, "N", [
                PostingLine("2.01.03", "D", use_pis, "Compensação créditos PIS"),
                PostingLine("1.01.04", "C", use_pis, "Compensação créditos PIS"),
            ]))
        if use_cof > 0:
            lctos.append(Lancamento(next_lcto(), last, "N", [
                PostingLine("2.01.04", "D", use_cof, "Compensação créditos COFINS"),
                PostingLine("1.01.04", "C", use_cof, "Compensação créditos COFINS"),
            ]))

    # ---- v2.2: the fixed scan inventory needs >= 4 service documents ----
    # n_svc is 0..2 a month, so a full year almost always has them; the rare
    # economy that does not gets non-creditable top-ups here, at the very end
    # of the stream — every other world's RNG draws are untouched, and no
    # monthly credit compensation above is affected (no credit on these).
    # Full-year worlds only: shorter worlds are debugging surfaces.
    while months == 12 and counters["service"] < 4:
        dt = date(year, rng.randint(1, 12), 1) + timedelta(days=rng.randint(0, 27))
        part = rng.choice(suppliers)
        vl = _money(D(str(round(rng.uniform(1_500, 12_000), 2))))
        doc = mk_doc("service", "in", dt, part.cod_part,
                     [DocItem(rng.choice(PRODUCT_WORDS[12:]), "0000", "1933", D(1), "SV", vl)],
                     vl, D(0), D(0), False)
        docs.append(doc)
        lctos.append(Lancamento(next_lcto(), dt, "N", [
            PostingLine("4.02.04", "D", vl, f"Serviço doc {doc.num_doc}", part.cod_part, doc.doc_id),
            PostingLine("2.01.01", "C", vl, f"Serviço doc {doc.num_doc}", part.cod_part, doc.doc_id),
        ], doc_id=doc.doc_id))

    stats = {
        "monthly_sales": monthly_sales,
        "counters": counters,
        "n_lctos": len(lctos),
        "n_docs": len(docs),
        "receita_bruta": sum(monthly_sales, D(0)),
    }
    return docs, lctos, stats
