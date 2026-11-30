"""Render world artifacts: ECD text, EFD-Contribuições text, NF-e XML docs,
postings.jsonl. Block-9 control totals are computed from the rendered lines —
never trusted from the model side.
"""

from __future__ import annotations

import json
from collections import Counter
from decimal import Decimal

from ..records import render_record
from ..spec import ECD, EFD_CONTRIB

D = Decimal


def control_block(spec, lines: list[str], ind_field: str, ind_val: str) -> list[str]:
    """Append bloco 9, including the control records in the 9900 counts."""
    out = list(lines)
    out.append(render_record(spec, "9001", {ind_field: ind_val}))
    counts = Counter(l.split("|")[1] for l in out)
    reg_types = set(counts) | {"9900", "9990", "9999"}
    counts["9900"] = len(reg_types)
    counts["9990"] = 1
    counts["9999"] = 1
    for reg in sorted(reg_types):
        out.append(render_record(spec, "9900", {"REG_BLC": reg, "QTD_REG_BLC": counts[reg]}))
    qtd_lin_9 = len(reg_types) + 3  # 9001 + 9900 rows + 9990 + 9999
    out.append(render_record(spec, "9990", {"QTD_LIN_9": qtd_lin_9}))
    out.append(render_record(spec, "9999", {"QTD_LIN": len(lines) + qtd_lin_9}))
    return out


def _block_close(spec, lines: list[str], open_idx: int, close_reg: str, count_field: str) -> str:
    n = len(lines) - open_idx
    return render_record(spec, close_reg, {count_field: n + 1})


def _req(spec, reg: str, vals: dict) -> dict:
    """Zero-fill missing required numeric fields (adjustment slots)."""
    for f in spec.records[reg].fields:
        if f.required and f.code not in vals:
            if f.kind == "numeric":
                vals[f.code] = D(0)
            elif f.kind == "text":
                vals[f.code] = ""
    return vals


def render_ecd(world: dict) -> str:
    """Assemble the ECD file in leiaute order."""
    co = world["company"]
    lines: list[str] = []
    d_ini, d_fin = world["periodo"]["dt_ini"], world["periodo"]["dt_fin"]

    # ---- bloco 0 ----
    b0 = len(lines)
    lines.append(render_record(ECD, "0000", {
        "DT_INI": d_ini, "DT_FIN": d_fin, "NOME": co["nome"], "CNPJ": co["cnpj"],
        "UF": co["uf"], "IE": co["ie"], "COD_MUN": co["cod_mun"],
        "IND_SIT_INI_PER": "0", "IND_FIN_ESC": "0", "IND_GRANDE_PORTE": "0",
        "TIP_ECD": "0",
    }))
    lines.append(render_record(ECD, "0001", {"IND_DAD": "0"}))
    for p in world["participants"]:
        lines.append(render_record(ECD, "0150", {
            "COD_PART": p["cod_part"], "NOME": p["nome"], "COD_PAIS": "1058",
            "CNPJ": p["cnpj"], "IE": p["ie"], "COD_MUN": p["cod_mun"], "UF": p["uf"],
        }))
    lines.append(_block_close(ECD, lines, b0, "0990", "QTD_LIN_0"))

    # ---- bloco I ----
    bI = len(lines)
    lines.append(render_record(ECD, "I001", {"IND_DAD": "0"}))
    lines.append(render_record(ECD, "I010", {"IND_ESC": "G", "COD_VER_LC": "9.0"}))
    for a in world["coa"]:
        lines.append(render_record(ECD, "I050", {
            "DT_ALT": d_ini, "COD_NAT": a["cod_nat"], "IND_CTA": a["ind_cta"],
            "NIVEL": a["nivel"], "COD_CTA": a["cod_cta"], "COD_CTA_SUP": a["cod_cta_sup"] or "",
            "CTA": a["cta"],
        }))
    for a in world["coa"]:
        if a["ind_cta"] == "A" and a.get("ref_code"):
            lines.append(render_record(ECD, "I051", {
                "COD_ENT_REF": "RFB", "COD_CTA_REF": a["ref_code"],
            }))
    for h in world.get("historicos", []):
        lines.append(render_record(ECD, "I075", {"COD_HIST": h["cod"], "DESCR_HIST": h["descr"]}))
    for (p_ini, p_fin), rows in world["balancetes"]:
        lines.append(render_record(ECD, "I150", {"DT_INI": p_ini, "DT_FIN": p_fin}))
        for r in rows:
            lines.append(render_record(ECD, "I155", {
                "COD_CTA": r["cod_cta"], "VL_SLD_INI": abs(r["sld_ini"]),
                "IND_DC_INI": r["ind_ini"], "VL_DEB": r["deb"], "VL_CRED": r["cred"],
                "VL_SLD_FIN": abs(r["sld_fin"]), "IND_DC_FIN": r["ind_fin"],
            }))
    for lc in world["lctos"]:
        lines.append(render_record(ECD, "I200", {
            "NUM_LCTO": lc["num_lcto"], "DT_LCTO": lc["dt_lcto"],
            "VL_LCTO": lc["vl_lcto"], "IND_LCTO": lc["ind_lcto"],
        }))
        for pl in lc["lines"]:
            lines.append(render_record(ECD, "I250", {
                "COD_CTA": pl["cod_cta"], "VL_DC": pl["vl"], "IND_DC": pl["dc"],
                "NUM_ARQ": pl.get("num_arq") or "", "COD_HIST_PAD": pl.get("cod_hist_pad") or "",
                "HIST": pl["hist"], "COD_PART": pl.get("cod_part") or "",
            }))
    lines.append(render_record(ECD, "I350", {"DT_RES": d_fin}))
    for r in world["i355"]:
        lines.append(render_record(ECD, "I355", {
            "COD_CTA": r["cod_cta"], "VL_CTA": abs(r["vl"]), "IND_DC": r["ind_dc"],
        }))
    lines.append(_block_close(ECD, lines, bI, "I990", "QTD_LIN_I"))

    # ---- bloco J ----
    bJ = len(lines)
    lines.append(render_record(ECD, "J001", {"IND_DAD": "0"}))
    lines.append(render_record(ECD, "J005", {
        "DT_INI": d_ini, "DT_FIN": d_fin, "ID_DEM": "1", "CAB_DEM": "D",
    }))
    for r in world["j100"]:
        lines.append(render_record(ECD, "J100", {
            "COD_AGL": r["cod_agl"], "NIVEL_AGL": r["nivel"],
            "IND_GRP_BAL": r["ind_grp"], "DESCR_COD_AGL": r["descr"],
            "VL_CTA": r["vl"], "IND_DC_BAL": r["ind_dc"],
            "VL_CTA_INI": D(0), "IND_DC_BAL_INI": r["ind_dc"],
        }))
    for r in world["j150"]:
        lines.append(render_record(ECD, "J150", {
            "COD_AGL": r["cod_agl"], "NIVEL_AGL": r["nivel"],
            "DESCR_COD_AGL": r["descr"],
            "VL_CTA": r["vl"], "IND_VL": r["ind_vl"],
            "VL_CTA_ULT_DRE": D(0), "IND_VL_ULT_DRE": r["ind_vl"],
        }))
    lines.append(_block_close(ECD, lines, bJ, "J990", "QTD_LIN_J"))

    # ---- bloco 9 ----
    out = control_block(ECD, lines, "IND_DAD", "0")
    return "\n".join(out) + "\n"


def render_efd_contrib(world: dict) -> str:
    """Assemble the EFD-Contribuições file."""
    co = world["company"]
    lines: list[str] = []
    d_ini, d_fin = world["periodo"]["dt_ini"], world["periodo"]["dt_fin"]
    S = EFD_CONTRIB

    b0 = len(lines)
    lines.append(render_record(S, "0000", {
        "COD_VER": "014", "TIPO_ESCRIT": "0", "IND_SIT_ESP": "0",
        "NUM_REC_ANTERIOR": "", "DT_INI": d_ini, "DT_FIN": d_fin,
        "NOME": co["nome"], "CNPJ": co["cnpj"], "UF": co["uf"], "COD_MUN": co["cod_mun"],
        "SUFRAMA": "", "IND_NAT_PJ": "00", "IND_ATIV": "1",
    }))
    lines.append(render_record(S, "0001", {"IND_MOV": "0"}))
    lines.append(render_record(S, "0110", {
        "COD_INC_TRIB": "1", "IND_APRO_CRED": co["ind_apro_cred"],
        "COD_TIPO_CONT": "1", "IND_REG_CUM": "",
    }))
    lines.append(render_record(S, "0140", {
        "COD_EST": "1", "NOME": co["nome"], "UF": co["uf"], "IE": co["ie"],
        "COD_MUN": co["cod_mun"],
    }))
    for p in world["participants_efd"]:
        lines.append(render_record(S, "0150", {
            "COD_PART": p["cod_part"], "NOME": p["nome"], "COD_PAIS": "1058",
            "CNPJ": p["cnpj"], "IE": p["ie"], "COD_MUN": p["cod_mun"],
            "END": p.get("end", "R GERADO"), "NUM": p.get("num", "100"),
            "BAIRRO": p.get("bairro", "CENTRO"),
        }))
    lines.append(_block_close(S, lines, b0, "0990", "QTD_LIN_0"))

    # ---- bloco A (service docs) ----
    bA = len(lines)
    lines.append(render_record(S, "A001", {"IND_MOV": "0" if world["a_docs"] else "1"}))
    for d in world["a_docs"]:
        lines.append(render_record(S, "A100", {
            "IND_OPER": "0" if d["direction"] == "in" else "1",
            "IND_EMIT": "1" if d["direction"] == "in" else "0",
            "COD_PART": d["cod_part"], "COD_SIT": "00", "NUM_DOC": d["num_doc"],
            "CHV_NFSE": "", "DT_DOC": d["dt_doc"], "DT_EXE_SERV": d["dt_doc"],
            "VL_DOC": d["vl_doc"], "IND_PGTO": "0",
            "VL_BC_PIS": d["vl_doc"] if d["creditable"] else D(0),
            "VL_PIS": d["pis_cred"], "VL_BC_COFINS": d["vl_doc"] if d["creditable"] else D(0),
            "VL_COFINS": d["cofins_cred"],
        }))
        for i, it in enumerate(d["items"], start=1):
            lines.append(render_record(S, "A170", {
                "NUM_ITEM": i, "COD_ITEM": it["ncm"], "DESCR_COMPL": it["descr"],
                "VL_ITEM": it["vl_item"],
                "CST_PIS": "01" if d["direction"] == "out" else ("50" if d["creditable"] else "70"),
                "VL_BC_PIS": it["vl_item"] if d["direction"] == "out" or d["creditable"] else D(0),
                "ALIQ_PIS": D("1.65") if d["direction"] == "out" or d["creditable"] else D(0),
                "VL_PIS": it["pis"],
                "CST_COFINS": "01" if d["direction"] == "out" else ("50" if d["creditable"] else "70"),
                "VL_BC_COFINS": it["vl_item"] if d["direction"] == "out" or d["creditable"] else D(0),
                "ALIQ_COFINS": D("7.6") if d["direction"] == "out" or d["creditable"] else D(0),
                "VL_COFINS": it["cofins"],
            }))
    lines.append(_block_close(S, lines, bA, "A990", "QTD_LIN_A"))

    # ---- bloco C ----
    bC = len(lines)
    lines.append(render_record(S, "C001", {"IND_MOV": "0"}))
    lines.append(render_record(S, "C010", {"CNPJ": co["cnpj"], "IND_ESCRI": "2"}))
    for d in world["c_docs"]:
        lines.append(render_record(S, "C100", {
            "IND_OPER": "1" if d["direction"] == "out" else "0",
            "IND_EMIT": "0" if d["direction"] == "out" else "1",
            "COD_PART": d["cod_part"], "COD_MOD": "55", "COD_SIT": "00",
            "SER": d["serie"], "NUM_DOC": d["num_doc"], "CHV_NFE": d["chave"],
            "DT_DOC": d["dt_doc"], "DT_E_S": d["dt_doc"], "VL_DOC": d["vl_doc"],
            "IND_FRT": "9",
            "VL_PIS": d["pis_cred"] if d["direction"] == "in" else d["vl_pis"],
            "VL_COFINS": d["cofins_cred"] if d["direction"] == "in" else d["vl_cofins"],
        }))
        for i, it in enumerate(d["items"], start=1):
            lines.append(render_record(S, "C170", {
                "NUM_ITEM": i, "COD_ITEM": it["ncm"], "DESCR_COMPL": it["descr"],
                "QTD": it["qty"], "UNID": it["unit"], "VL_ITEM": it["vl_item"],
                "CFOP": it["cfop"],
                "CST_PIS": "01" if d["direction"] == "out" else ("50" if d["creditable"] else "70"),
                "VL_BC_PIS": it["vl_item"] if d["direction"] == "out" or d["creditable"] else D(0),
                "ALIQ_PIS": D("1.65") if d["direction"] == "out" or d["creditable"] else D(0),
                "VL_PIS": it.get("pis", D(0)),
                "CST_COFINS": "01" if d["direction"] == "out" else ("50" if d["creditable"] else "70"),
                "VL_BC_COFINS": it["vl_item"] if d["direction"] == "out" or d["creditable"] else D(0),
                "ALIQ_COFINS": D("7.6") if d["direction"] == "out" or d["creditable"] else D(0),
                "VL_COFINS": it.get("cofins", D(0)),
            }))
    for d in world["c500_docs"]:
        lines.append(render_record(S, "C500", {
            "COD_PART": d["cod_part"], "COD_MOD": "06", "COD_SIT": "00",
            "SER": d["serie"], "NUM_DOC": d["num_doc"], "DT_DOC": d["dt_doc"],
            "DT_ENT": d["dt_doc"], "VL_DOC": d["vl_doc"],
            "VL_PIS": d["pis_cred"], "VL_COFINS": d["cofins_cred"],
        }))
        lines.append(render_record(S, "C501", {
            "CST_PIS": "50", "VL_ITEM": d["vl_doc"], "NAT_BC_CRED": "03",
            "VL_BC_PIS": d["vl_doc"], "ALIQ_PIS": D("1.65"), "VL_PIS": d["pis_cred"],
        }))
        lines.append(render_record(S, "C505", {
            "CST_COFINS": "50", "VL_ITEM": d["vl_doc"], "NAT_BC_CRED": "03",
            "VL_BC_COFINS": d["vl_doc"], "ALIQ_COFINS": D("7.6"), "VL_COFINS": d["cofins_cred"],
        }))
    lines.append(_block_close(S, lines, bC, "C990", "QTD_LIN_C"))

    # ---- bloco M ----
    bM = len(lines)
    ap = world["apuracao"]
    lines.append(render_record(S, "M001", {"IND_MOV": "0"}))
    lines.append(render_record(S, "M100", {
        "COD_CRED": "101", "IND_CRED_ORI": "0", "VL_BC_PIS": ap["pis_bc_cred"],
        "ALIQ_PIS": D("1.65"), "VL_CRED": ap["pis_cred_tot"], "IND_DESC_CRED": "0",
        "VL_CRED_DESC": ap["pis_cred_usado"], "SLD_CRED": ap["pis_cred_tot"] - ap["pis_cred_usado"],
    }))
    lines.append(render_record(S, "M105", {
        "NAT_BC_CRED": "03", "CST_PIS": "50", "VL_BC_PIS_TOT": ap["pis_bc_cred"],
        "VL_BC_PIS_CUM": D(0), "VL_BC_PIS_NC": D(0), "VL_BC_PIS": ap["pis_bc_cred"],
    }))
    lines.append(render_record(S, "M200", {
        "VL_TOT_CONT_NC_PER": ap["pis_devido"], "VL_TOT_CRED_DESC": ap["pis_cred_usado"],
        "VL_TOT_CONT_NC_DEV": ap["pis_devido"] - ap["pis_cred_usado"],
        "VL_TOT_CONT_CUM_PER": D(0), "VL_TOT_CONT_REC": ap["pis_devido"] - ap["pis_cred_usado"],
    }))
    lines.append(render_record(S, "M500", {
        "COD_CRED": "101", "IND_CRED_ORI": "0", "VL_BC_COFINS": ap["cof_bc_cred"],
        "ALIQ_COFINS": D("7.6"), "VL_CRED": ap["cof_cred_tot"], "IND_DESC_CRED": "0",
        "VL_CRED_DESC": ap["cof_cred_usado"], "SLD_CRED": ap["cof_cred_tot"] - ap["cof_cred_usado"],
    }))
    lines.append(render_record(S, "M505", {
        "NAT_BC_CRED": "03", "CST_COFINS": "50", "VL_BC_COFINS_TOT": ap["cof_bc_cred"],
        "VL_BC_COFINS_CUM": D(0), "VL_BC_COFINS_NC": D(0), "VL_BC_COFINS": ap["cof_bc_cred"],
    }))
    lines.append(render_record(S, "M600", {
        "VL_TOT_CONT_NC_PER": ap["cof_devido"], "VL_TOT_CRED_DESC": ap["cof_cred_usado"],
        "VL_TOT_CONT_NC_DEV": ap["cof_devido"] - ap["cof_cred_usado"],
        "VL_TOT_CONT_CUM_PER": D(0), "VL_TOT_CONT_REC": ap["cof_devido"] - ap["cof_cred_usado"],
    }))
    lines.append(_block_close(S, lines, bM, "M990", "QTD_LIN_M"))

    out = control_block(S, lines, "IND_MOV", "0")
    return "\n".join(out) + "\n"


def render_nfe_xml(doc: dict, company: dict, participants: dict[str, dict]) -> str:
    """Minimal NF-e-shaped XML — enough for cross-filing citations, not a
    schema-valid NF-e (declared in COVERAGE)."""
    part = participants.get(doc["cod_part"], {})
    items_xml = "".join(
        f'    <det nItem="{i}"><prod><cProd>{i}</cProd><xProd>{it["descr"]}</xProd>'
        f'<NCM>{it["ncm"]}</NCM><CFOP>{it["cfop"]}</CFOP><qCom>{it["qty"]}</qCom>'
        f'<uCom>{it["unit"]}</uCom><vProd>{it["vl_item"]}</vProd></prod></det>\n'
        for i, it in enumerate(doc["items"], start=1)
    )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<nfeProc>
  <NFe>
    <infNFe Id="NFe{doc['chave']}">
      <ide><nNF>{doc['num_doc']}</nNF><serie>{doc['serie']}</serie><dhEmi>{doc['dt_doc']}</dhEmi></ide>
      <emit><CNPJ>{(company if doc['direction'] == 'out' else part).get('cnpj', '')}</CNPJ><xNome>{(company if doc['direction'] == 'out' else part).get('nome', '')}</xNome></emit>
      <dest><CNPJ>{(part if doc['direction'] == 'out' else company).get('cnpj', '')}</CNPJ><xNome>{(part if doc['direction'] == 'out' else company).get('nome', '')}</xNome></dest>
{items_xml}      <total><vNF>{doc['vl_doc']}</vNF><vPIS>{doc['vl_pis']}</vPIS><vCOFINS>{doc['vl_cofins']}</vCOFINS></total>
    </infNFe>
  </NFe>
</nfeProc>
"""


def render_postings_jsonl(lctos: list[dict]) -> str:
    return "".join(json.dumps(lc, default=str, ensure_ascii=False) + "\n" for lc in lctos)
