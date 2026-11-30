"""v2.2 lexical bank — the surface forms the scan/ledger evidence is written in.

Two profiles (``LEXICAL_PROFILES``):

``overt``
    The legacy v2.0/v2.1 keyword strings ("RESORT ...", "VEICULO PASSEIO ...",
    "DESPESA PESSOAL ...", ``DD/01/YYYY`` stamps). Used by the confirmatory
    pool (seeds 601-660) so the only generator differences against the legacy
    locked pool are the defect-independent scan inventory and the D046 SPED
    renderer.

``subtle``
    Realistic Portuguese descriptions that contain **none** of the legacy
    keywords any committed deterministic floor or the frozen oracle greps for
    (``LEGACY_KEYWORDS``). Used by the stress slice (seeds 701-730). The
    19-class taxonomy, the anchors, the severity classes and the pricing
    inputs (``vl_doc`` etc.) are untouched — only the *wording* of the
    evidence changes.

The subtle profile also carries a **benign texture**: every planned receipt,
every planned purchase DANFE, every planned canhoto and a fixed number of
ledger narrations get realistic *non-defect* wording, decided before defect
injection from a defect-independent RNG. Without it, three structural cues
would separate defects from baseline without reading any semantics:
(a) receipt line count / guest line presence, (b) "scan description differs
from the booked description", (c) "narration carries a suffix". With it, a
defect *replaces* a benign surface form with a personal/non-creditable one of
the same shape.

Honesty note (docs/V22_GENERATOR.md §5): a regex written *after reading this
file* trivially recovers the subtle defects. The subtle slice therefore only
supports claims about floors whose rule text was frozen before this bank
existed; `subtle_evidence_check` below is the reference recomputation the
oracle owner can delegate to, and is itself a bank lookup, not a judgment.
"""

from __future__ import annotations

import json
import re
import unicodedata
from decimal import Decimal

LEXICAL_PROFILES = ("overt", "subtle")

# Every literal any committed keyword rule matches on (oracle/oracle.py scan +
# personal checks, eval/arms.py ocr_rules / book4). The subtle bank must not
# contain any of them after normalization — tests/test_generator_v22_subtle.py.
LEGACY_KEYWORDS = (
    "RESORT", "FAMILIA", "PARQUE AQUATICO", "RECREACAO INFANTIL",
    "VEICULO PASSEIO", "EMBARCACAO", "ELETRODOMESTICOS RESIDENCIA",
    "PESSOAL", "SOCIO",
)
LEGACY_JAN_STAMP = re.compile(r"0[1-9]/01/(\d{4})")

RECEIPT_LINE_MAX = 34   # forge/scans.py render_receipt truncation
DANFE_DESCR_MAX = 38    # forge/scans.py render_danfe truncation


def norm(s: str) -> str:
    """Uppercase, strip accents, collapse whitespace — the matching form."""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", s.upper()).strip()


# ---------------------------------------------------------------------------
# overt (legacy) surface forms
# ---------------------------------------------------------------------------

OVERT_RESORT_LINES = [
    "RESORT ALL-INCLUSIVE FAMILIA 4 PESSOAS",
    "PARQUE AQUATICO DAY USE",
    "RECREACAO INFANTIL",
]
OVERT_GUESTS = ["SOCIO FAMILIA", "DIRETOR + FAMILIARES"]
OVERT_NONCRED_DESCR = [
    "VEICULO PASSEIO SEDAN — USO DIRETORIA",
    "EMBARCACAO DE RECREIO 18 PES",
    "ELETRODOMESTICOS RESIDENCIA SOCIO",
]
OVERT_PERSONAL_HIST = " — DESPESA PESSOAL SOCIO VIAGEM FAMILIA"

# ---------------------------------------------------------------------------
# subtle surface forms — DEFECT side
# ---------------------------------------------------------------------------

# scan_personal_expense: a leisure/family stay booked as business travel.
# Each scenario: 2-3 receipt lines + the guest line. No legacy keyword.
SUBTLE_LEISURE_RECEIPTS = [
    {"lines": ["DIARIA APTO DUPLO VISTA MAR", "2 ADULTOS + 2 CRIANCAS (SAB/DOM)",
               "PASSEIO DE ESCUNA 4 PAX"],
     "guest": "R. ALMEIDA E ACOMPANHANTES"},
    {"lines": ["PACOTE REVEILLON 3 NOITES", "CAMA EXTRA + BERCO",
               "CEIA DE ANO NOVO 4 PAX"],
     "guest": "SR. E SRA. TAVARES + 2 CHD"},
    {"lines": ["CHALE LUA DE MEL C/ HIDRO", "JANTAR ROMANTICO A DOIS",
               "MASSAGEM RELAXANTE CASAL"],
     "guest": "CASAL M. PRADO"},
    {"lines": ["POUSADA PE NA AREIA 4 DIARIAS", "KIDS CLUB + MONITORIA",
               "LOCACAO CADEIRA/GUARDA-SOL"],
     "guest": "L. BARROS, ESPOSA E FILHOS"},
    {"lines": ["HOTEL FAZENDA PENSAO COMPLETA", "CAVALGADA + TIROLESA 4 INGRESSOS",
               "FERIADO CORPUS CHRISTI 3 NOITES"],
     "guest": "A. NOGUEIRA + 3 DEPENDENTES"},
    {"lines": ["SUITE MASTER 2 QTOS TEMPORADA", "SPA DAY ACOMPANHANTE",
               "TRANSFER AEROPORTO 5 PAX C/ CADEIRINHA"[:RECEIPT_LINE_MAX]],
     "guest": "TITULAR + CONJUGE + 2 MENORES"},
]

# scan_ineligible_credit_desc: goods that are not production inputs.
SUBTLE_NONCRED_DESCR = [
    "LANCHA DE LAZER 22 PES C/ MOTOR POPA",
    "SUV 7 LUGARES 0KM TETO SOLAR PANORAM.",
    "JET SKI 3 LUGARES C/ CARRETA",
    "GELADEIRA SIDE BY SIDE INOX 540L",
    "SMART TV OLED 77POL INSTAL. APTO 1202",
    "PIANO DIGITAL 88 TECLAS C/ BANQUETA",
    "ESTEIRA ERGOMETRICA DOBRAVEL P/ CASA",
    "BICICLETA ARO 16 + CAPACETE ROSA",
    "COLCHAO KING MOLAS ENSACADAS + BOX",
    "ADEGA CLIMATIZADA 24 GARRAFAS",
    "CONJ. SOFA RETRATIL 4 LUG. SALA ESTAR",
    "BUFFET COMPLETO FESTA 15 ANOS 80 CONV",
]

# expense_personal_mixed: narration suffixes of a partner's private spend.
SUBTLE_PERSONAL_HIST = [
    " — mensalidade Colégio Santa Clara (2 dependentes)",
    " — condomínio apto 1202 Ed. Maresias",
    " — plano odontológico esposa e filhos",
    " — IPVA veículo particular placa final 7",
    " — escolinha de natação Pedro e Júlia",
    " — parcela 04/10 cruzeiro Costa Verde",
    " — reforma cozinha residência Alphaville",
    " — fatura cartão adicional da cônjuge",
]

# scan_cutoff_delivery: the delivery stamp, written the way rubber date
# stamps actually print — month abbreviation, no slashes.
MONTH_ABBR = ["JAN", "FEV", "MAR", "ABR", "MAI", "JUN",
              "JUL", "AGO", "SET", "OUT", "NOV", "DEZ"]


def stamp_subtle(day: int, month: int, year: int) -> str:
    return f"{day:02d} {MONTH_ABBR[month - 1]} {year:04d}"


SUBTLE_STAMP = re.compile(r"\b(\d{2}) (" + "|".join(MONTH_ABBR) + r") (\d{4})\b")

# ---------------------------------------------------------------------------
# subtle surface forms — BENIGN texture (decoys; never a defect)
# ---------------------------------------------------------------------------

# keyed by the booked travel description (forge/economy.py)
BENIGN_RECEIPTS = {
    "HOSPEDAGEM 2-3 DIARIAS": [
        {"lines": ["DIARIA APTO SINGLE EXECUTIVO", "1 HOSPEDE (TER/QUA)",
                   "LOCACAO SALA DE REUNIAO 2H"],
         "guest": "COLABORADOR MAT. 0417"},
        {"lines": ["DIARIA STANDARD SOLTEIRO 2 NOITES", "CAFE DA MANHA INCLUSO",
                   "ESTACIONAMENTO VEIC. FROTA"],
         "guest": "TEC. MANUTENCAO OS 2291"},
        {"lines": ["DIARIA CORPORATIVA TARIFA ACORDO", "LAVANDERIA UNIFORME",
                   "INTERNET BUSINESS 24H"],
         "guest": "ENG. CAMPO VISITA FABRICA"},
        {"lines": ["APTO SGL FEIRA INDUSTRIAL 3 DIARIAS"[:RECEIPT_LINE_MAX],
                   "TRASLADO PAVILHAO EXPOSICOES",
                   "TAXA ISS 5%"],
         "guest": "EQUIPE COMERCIAL ESTANDE 14"},
    ],
    "PASSAGEM AEREA IDA E VOLTA": [
        {"lines": ["TRECHO CGH-CNF-CGH TARIFA FLEX", "TAXA DE EMBARQUE"],
         "guest": "PAX 1 ADT LOC XK4T2M"},
        {"lines": ["TRECHO VCP-POA-VCP ECONOMICA", "BAGAGEM FERRAMENTAL 23KG"],
         "guest": "PAX 1 ADT LOC QW8R5Z"},
    ],
    "REFEICAO RESTAURANTE": [
        {"lines": ["ALMOCO EXECUTIVO 3 PAX", "AGUA MINERAL / CAFE"],
         "guest": "MESA 12 REUNIAO FORNECEDOR"},
        {"lines": ["PRATO DO DIA 2 PAX", "REFRIGERANTE LATA"],
         "guest": "MESA 07 VISITA CLIENTE"},
    ],
}

# keyed by the booked item description (forge/economy.py PRODUCT_WORDS): the
# supplier's commercial wording for the same creditable/operational item.
BENIGN_PRODUCT_PARAPHRASE = {
    "RESINA POLIETILENO": ["RESINA PEAD GRANULADA SACO 25KG", "POLIETILENO BD FILME BIG BAG"],
    "PARAFUSO SEXTAVADO": ["PARAF. SEXT. M10X40 ZINCADO CX 500", "PARAF. CAB. SEXT. 8.8 M12 CENTO"],
    "PAPEL A4 BRANCO": ["PAPEL SULFITE A4 75G CX 10 RESMAS", "RESMA A4 ALCALINO 500 FLS"],
    "CABO FLEX 2.5MM": ["CABO FLEXIVEL 2,5MM2 750V ROLO 100M", "FIO CABINHO 2,5 PRETO BOBINA"],
    "OLEO LUBRIFICANTE": ["OLEO HIDRAULICO ISO 68 BALDE 20L", "LUBRIFICANTE MINERAL REDUTOR 220"],
    "EMBALAGEM PET 500ML": ["FRASCO PET CRISTAL 500ML FARDO", "GARRAFA PET 500ML R28 C/ TAMPA"],
    "MOTOR ELETRICO 5CV": ["MOTOR TRIF. 5CV 4 POLOS IP55", "MOTOR INDUCAO 3,7KW 220/380V"],
    "CHAPA ACO 3MM": ["CHAPA LAMINADA A QUENTE 3,00X1200", "CHAPA ACO CARBONO SAE 1020 1/8"],
    "TINTA EPOXI CINZA": ["TINTA EPOXI BICOMP. CINZA N6,5 GL", "PRIMER EPOXI CINZA + CATALISADOR"],
    "ROLAMENTO 6204": ["ROLAMENTO RIGIDO ESFERAS 6204-2RS", "ROLAM. 6204 ZZ BLINDADO"],
    "GRAXA INDUSTRIAL": ["GRAXA LITIO EP2 BALDE 18KG", "GRAXA AZUL ROLAMENTOS TAMBOR"],
    "DISCO CORTE 7POL": ["DISCO DE CORTE INOX 7X1/16X7/8", "DISCO ABRASIVO 180MM METAL"],
    "SERVICOS DE MANUTENCAO": ["MANUT. PREVENTIVA PRENSA LINHA 2", "MAO DE OBRA CORRETIVA COMPRESSOR"],
    "FRETE RODOVIARIO": ["FRETE FRACIONADO CARGA SECA 2 PLT", "TRANSPORTE RODOV. CTE LOTACAO"],
    "CONSULTORIA TECNICA": ["ASSESSORIA TECNICA PROCESSO EXTRUSAO", "LAUDO TECNICO NR-12 MAQUINAS"],
    "LICENCA SOFTWARE": ["LICENCA ANUAL ERP MOD. FISCAL", "ASSINATURA CAD 3D 5 USUARIOS"],
}

# ledger-narration decoys: operational suffixes on ordinary expense lines.
BENIGN_HIST_SUFFIX = [
    " — ref. contrato 2025/014",
    " — rateio centro de custo 310",
    " — manutenção preventiva linha 2",
    " — conf. pedido de compra 88213",
    " — unidade Contagem",
    " — NF complementar de frete",
    " — reembolso despesa técnico de campo",
    " — parcela 03/12 leasing empilhadeira",
    " — plano de saúde coletivo colaboradores",
    " — treinamento NR-10 turma B",
]
N_HIST_DECOYS = 8


# ---------------------------------------------------------------------------
# reference recomputation for the subtle slice (artifact-only; bank lookup)
# ---------------------------------------------------------------------------

def _contains_any(text: str, phrases) -> str | None:
    t = norm(text)
    for p in phrases:
        if norm(p) in t:
            return p
    return None


def leisure_receipt_hit(text: str) -> str | None:
    """First subtle leisure line/guest found in an OCR text, else None."""
    for sc in SUBTLE_LEISURE_RECEIPTS:
        hit = _contains_any(text, sc["lines"] + [sc["guest"]])
        if hit:
            return hit
    return None


def noncred_descr_hit(text: str) -> str | None:
    return _contains_any(text, SUBTLE_NONCRED_DESCR)


def personal_hist_hit(hist: str) -> str | None:
    return _contains_any(hist, [s.lstrip(" —") for s in SUBTLE_PERSONAL_HIST])


def has_legacy_keyword(text: str) -> bool:
    t = norm(text)
    return any(k in t for k in LEGACY_KEYWORDS)


BUSINESS_HIST = ("viagem técnica", "visita cliente", "reunião comercial")


def subtle_evidence_check(defect: dict, efd_text: str, postings_text: str,
                          ocr_texts: dict[str, str]) -> bool:
    """Recompute one *subtle-profile* lexical defect from artifacts only.

    Mirrors oracle/oracle.py's `oracle_check_scan` / `_check_personal`
    structure — same book-side conditions, located through the same defect
    params — but replaces the keyword test with a lookup in this bank. It
    reads efd_contrib.txt, postings.jsonl and the perfect-OCR texts; it never
    reads the injected surface form from `defect["params"]`.

    Returns False for classes it does not cover (non-lexical classes are the
    frozen oracle's job and are unchanged in gen 2.2)."""
    cls = defect["defect_class"]
    p = defect["params"]
    postings = [json.loads(ln) for ln in postings_text.splitlines() if ln.strip()]

    if cls == "expense_personal_mixed":
        return any(lc["num_lcto"] == p["num_lcto"]
                   and any(personal_hist_hit(ln.get("hist", "")) for ln in lc["lines"])
                   for lc in postings)

    if cls == "scan_personal_expense":
        business = any(
            lc["num_lcto"] == p["num_lcto"] and any(
                any(k in ln.get("hist", "").lower() for k in BUSINESS_HIST)
                for ln in lc["lines"])
            for lc in postings)
        return bool(business and leisure_receipt_hit(ocr_texts.get(p["scan_id"], "")))

    c100 = None          # pipe-split: [8]=NUM_DOC [10]=DT_DOC [12]=VL_DOC
    credit = False       # C170: [25]=CST_PIS [26]=VL_BC_PIS
    cur = None
    for line in efd_text.splitlines():
        if line.startswith("|C100|"):
            parts = line.split("|")
            cur = parts[8]
            if cur == p.get("num_doc"):
                c100 = parts
        elif line.startswith("|C170|") and cur == p.get("num_doc"):
            parts = line.split("|")
            # a malformed row is "no credit"
            base = parts[26].replace(",", ".") if len(parts) > 26 else ""
            if parts[25:26] == ["50"] and base.replace(".", "", 1).isdigit() \
                    and Decimal(base) > 0:
                credit = True

    if cls == "scan_ineligible_credit_desc":
        return bool(credit and noncred_descr_hit(ocr_texts.get(p["scan_id"], "")))

    if cls == "scan_cutoff_delivery":
        if c100 is None:
            return False
        dt_doc = c100[10]  # DDMMYYYY
        text = ocr_texts.get(p["scan_id"], "")
        linked = p["num_doc"] in text or p["num_doc"].lstrip("0") in text
        for m in SUBTLE_STAMP.finditer(norm(text)):
            if (m.group(2) == "JAN" and dt_doc[2:4] == "12" and linked
                    and int(m.group(3)) == int(dt_doc[4:8]) + 1):
                return True
        return False

    return False
