"""Synthetic company identity: CNPJ (valid check digits, reserved 99.x base),
participants, and the MALHA chart of accounts.

CNPJ convention (CONTRACTS): base digits drawn as 99.XXX.XXX with suffix
/0001, check digits computed by the official mod-11 rule. Absolute
unassignment cannot be proven; the reserved-shape convention plus synthetic
names is the control. Never inject a real CNPJ.
"""

from __future__ import annotations

import random
from dataclasses import dataclass


def cnpj_check_digits(base12: str) -> str:
    """Compute the two mod-11 verification digits for a 12-digit CNPJ base."""

    def dv(digits: str, weights: list[int]) -> int:
        s = sum(int(d) * w for d, w in zip(digits, weights))
        r = s % 11
        return 0 if r < 2 else 11 - r

    w13 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    w14 = [6] + w13
    d1 = dv(base12, w13)
    d2 = dv(base12 + str(d1), w14)
    return f"{d1}{d2}"


def gen_cnpj(rng: random.Random) -> str:
    """Synthetic CNPJ: 99.XXX.XXX/0001-DV — reserved-shape, check-digit valid."""
    base = f"99{rng.randrange(0, 1_000_000):06d}0001"
    dv = cnpj_check_digits(base)
    return f"{base}{dv}"


def fmt_cnpj(cnpj: str) -> str:
    return cnpj  # SPED fields take the 14 digits unformatted


def gen_cpf(rng: random.Random) -> str:
    """Synthetic CPF from the same reserved convention (contador, signatários)."""
    base = f"{rng.randrange(0, 1_000_000_000):09d}"
    base = "99" + base[2:]
    d1 = _cpf_dv(base, list(range(10, 1, -1)))
    d2 = _cpf_dv(base + str(d1), list(range(11, 1, -1)))
    return f"{base}{d1}{d2}"


def _cpf_dv(digits: str, weights: list[int]) -> int:
    s = sum(int(d) * w for d, w in zip(digits, weights))
    r = (s * 10) % 11
    return 0 if r == 10 else r


@dataclass
class Account:
    cod_cta: str
    cta: str
    cod_nat: str  # 01 ativo | 02 passivo | 03 PL | 04 resultado | 05 compensação
    ind_cta: str  # A analítica | S sintética
    nivel: int
    cod_cta_sup: str | None
    ind_dc_default: str  # 'D' devedora | 'C' credora
    ref_code: str | None  # MALHA-REF referencial mapping


def chart_of_accounts() -> list[Account]:
    """MALHA-COA v1: ~30 leaf accounts under a 3-level tree.

    cod_nat values follow the ECD domain: 01 ativo, 02 passivo, 03 PL,
    04 contas de resultado. MALHA-REF codes are our referencial subset
    (COVERAGE.md — not the official RFB table).
    """
    A: list[Account] = []

    def add(cod, cta, nat, ind, nivel, sup, dc, ref):
        A.append(Account(cod, cta, nat, ind, nivel, sup, dc, ref))

    add("1", "ATIVO", "01", "S", 1, None, "D", "R1")
    add("1.01", "Ativo Circulante", "01", "S", 2, "1", "D", "R1.01")
    add("1.01.01", "Caixa e Equivalentes", "01", "A", 3, "1.01", "D", "R1.01.01")
    add("1.01.02", "Clientes a Receber", "01", "A", 3, "1.01", "D", "R1.01.02")
    add("1.01.03", "Estoques", "01", "A", 3, "1.01", "D", "R1.01.03")
    add("1.01.04", "PIS/COFINS a Recuperar", "01", "A", 3, "1.01", "D", "R1.01.04")
    add("1.02", "Ativo Não Circulante", "01", "S", 2, "1", "D", "R1.02")
    add("1.02.01", "Imobilizado", "01", "A", 3, "1.02", "D", "R1.02.01")
    add("1.02.02", "(-) Depreciação Acumulada", "01", "A", 3, "1.02", "C", "R1.02.02")
    add("2", "PASSIVO", "02", "S", 1, None, "C", "R2")
    add("2.01", "Passivo Circulante", "02", "S", 2, "2", "C", "R2.01")
    add("2.01.01", "Fornecedores a Pagar", "02", "A", 3, "2.01", "C", "R2.01.01")
    add("2.01.02", "Obrigações Trabalhistas", "02", "A", 3, "2.01", "C", "R2.01.02")
    add("2.01.03", "PIS a Recolher", "02", "A", 3, "2.01", "C", "R2.01.03")
    add("2.01.04", "COFINS a Recolher", "02", "A", 3, "2.01", "C", "R2.01.04")
    add("2.02", "Passivo Não Circulante", "02", "S", 2, "2", "C", "R2.02")
    add("2.02.01", "Empréstimos", "02", "A", 3, "2.02", "C", "R2.02.01")
    add("3", "PATRIMÔNIO LÍQUIDO", "03", "S", 1, None, "C", "R3")
    add("3.01", "Capital e Reservas", "03", "S", 2, "3", "C", "R3.01")
    add("3.01.01", "Capital Social", "03", "A", 3, "3.01", "C", "R3.01.01")
    add("3.01.02", "Resultado Acumulado", "03", "A", 3, "3.01", "C", "R3.01.02")
    add("4", "CONTAS DE RESULTADO", "04", "S", 1, None, "C", "R4")
    add("4.01", "Receitas", "04", "S", 2, "4", "C", "R4.01")
    add("4.01.01", "Receita de Vendas", "04", "A", 3, "4.01", "C", "R4.01.01")
    add("4.01.02", "Receita de Serviços", "04", "A", 3, "4.01", "C", "R4.01.02")
    add("4.02", "Custos e Despesas", "04", "S", 2, "4", "D", "R4.02")
    add("4.02.01", "CMV", "04", "A", 3, "4.02", "D", "R4.02.01")
    add("4.02.02", "Despesas com Pessoal", "04", "A", 3, "4.02", "D", "R4.02.02")
    add("4.02.03", "Despesas com Energia", "04", "A", 3, "4.02", "D", "R4.02.03")
    add("4.02.04", "Despesas Administrativas", "04", "A", 3, "4.02", "D", "R4.02.04")
    add("4.02.05", "Depreciação", "04", "A", 3, "4.02", "D", "R4.02.05")
    add("4.02.06", "PIS s/ Vendas", "04", "A", 3, "4.02", "D", "R4.02.06")
    add("4.02.07", "COFINS s/ Vendas", "04", "A", 3, "4.02", "D", "R4.02.07")
    add("4.02.08", "Despesas de Viagem", "04", "A", 3, "4.02", "D", "R4.02.08")
    add("4.03", "Transitórias", "04", "S", 2, "4", "D", "R4.03")
    add("4.03.01", "Transitória de Apuração", "04", "A", 3, "4.03", "D", "R4.03.01")
    return A


@dataclass
class Participant:
    cod_part: str
    nome: str
    cnpj: str
    uf: str
    ie: str
    cod_mun: str


CUSTOMER_NAMES = [
    "Comercial Aurora Ltda", "Distribuidora Norte S.A.", "Vetor Alimentos EIRELI",
    "Prisma Componentes Ltda", "Serralheria Boa Vista ME", "Grupo Mirante S.A.",
    "Litoral Embalagens Ltda", "Fazenda Três Rios S.A.",
]
SUPPLIER_NAMES = [
    "Insumos Vale Verde Ltda", "Química Farol Indústria S.A.", "TecnoParts Comércio Ltda",
    "Madeireira Horizonte EIRELI", "Polímeros Atlântico S.A.", "Eletro Service Ltda",
    "Papelaria Central S.A.", "Ferragens São Jorge ME", "Cooperativa Semente Boa",
    "Tecidos Mar Azul Ltda",
]
COMPANY_NAMES = [
    ("Indústria Metais Rio Claro Ltda", "2511-0", "SP", "3550308"),
    ("Alimentos Serra Doce S.A.", "1120-4", "MG", "3106200"),
    ("Componentes Alto Vale EIRELI", "2399-1", "SC", "4205407"),
    ("Manufatura Porto Seco Ltda", "2731-2", "PR", "4106902"),
]


@dataclass
class CompanyProfile:
    cnpj: str
    nome: str
    cnae: str
    uf: str
    cod_mun: str
    ie: str
    contador_crc: str
    contador_cpf: str
    regime: str = "lucro_real"
    ind_apro_cred: str = "2"  # 1 caixa | 2 competência — EFD 0110
    receita_bruta_periodo: float = 0.0


def gen_company(rng: random.Random, world_id: str) -> tuple[CompanyProfile, list[Participant], list[Participant]]:
    nome, cnae, uf, cod_mun = COMPANY_NAMES[rng.randrange(len(COMPANY_NAMES))]
    profile = CompanyProfile(
        cnpj=gen_cnpj(rng),
        nome=nome,
        cnae=cnae,
        uf=uf,
        cod_mun=cod_mun,
        ie=f"{rng.randrange(100_000_000, 999_999_999)}",
        contador_crc=f"2SP{rng.randrange(100000, 999999)}/O",
        contador_cpf=gen_cpf(rng),
    )
    customers = [
        Participant(f"C{i+1:03d}", CUSTOMER_NAMES[i], gen_cnpj(rng), rng.choice(["SP", "RJ", "MG", "PR", "SC"]),
                    f"{rng.randrange(100_000_000, 999_999_999)}", "3550308")
        for i in range(len(CUSTOMER_NAMES))
    ]
    suppliers = [
        Participant(f"F{i+1:03d}", SUPPLIER_NAMES[i], gen_cnpj(rng), rng.choice(["SP", "MG", "RS", "GO", "BA"]),
                    f"{rng.randrange(100_000_000, 999_999_999)}", "3550308")
        for i in range(len(SUPPLIER_NAMES))
    ]
    return profile, customers, suppliers
