import streamlit as st
import pandas as pd
import numpy as np
import requests
import plotly.graph_objects as go
import plotly.express as px
from datetime import date, datetime, timedelta
from dateutil.relativedelta import relativedelta
import json
import warnings
warnings.filterwarnings("ignore")

st.set_page_config(page_title="Simulador de Carteira", layout="wide", page_icon="📊")

# ── CSS ──────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
  html, body, [class*="css"] { font-family: 'Inter', sans-serif; }
  .main { background: #f8fafc; }
  .block-container { padding: 2rem 2.5rem; max-width: 1300px; }

  .kpi-card {
    background: white; border-radius: 12px; padding: 1.25rem 1.5rem;
    border: 1px solid #e2e8f0; text-align: center;
  }
  .kpi-label { font-size: 12px; color: #64748b; font-weight: 500;
                text-transform: uppercase; letter-spacing: .05em; margin-bottom: 4px; }
  .kpi-value { font-size: 26px; font-weight: 700; color: #0f172a; }
  .kpi-sub   { font-size: 12px; color: #94a3b8; margin-top: 2px; }

  .section-title {
    font-size: 16px; font-weight: 600; color: #0f172a;
    margin: 2rem 0 1rem; padding-bottom: 8px;
    border-bottom: 2px solid #e2e8f0;
  }
  .badge-rf  { background:#dbeafe; color:#1d4ed8; padding:2px 8px;
                border-radius:999px; font-size:11px; font-weight:600; }
  .badge-rv  { background:#dcfce7; color:#15803d; padding:2px 8px;
                border-radius:999px; font-size:11px; font-weight:600; }
  .badge-mm  { background:#fef9c3; color:#854d0e; padding:2px 8px;
                border-radius:999px; font-size:11px; font-weight:600; }
  .aviso { background:#f1f5f9; border-left:3px solid #94a3b8;
            padding:10px 14px; font-size:11px; color:#64748b;
            border-radius:0 6px 6px 0; margin-top:2rem; }
  div[data-testid="stTab"] button { font-weight: 600; font-size: 14px; }
</style>
""", unsafe_allow_html=True)

# ── SESSION STATE ─────────────────────────────────────────────────────────────
if "ativos" not in st.session_state:
    st.session_state.ativos = [
        {"nome": "CRI CDI + 1.05%",  "classe": "Renda Fixa", "tipo_rent": "CDI + spread",
         "valor_spread": 1.05, "data_inicio": date(2024, 4, 30), "data_fim": date(2025, 10, 13),
         "valor_investido": 160000.0, "rating": "AA", "fgc": False, "obs": ""},
        {"nome": "DEB CDI II",        "classe": "Renda Fixa", "tipo_rent": "CDI + spread",
         "valor_spread": 1.95, "data_inicio": date(2024, 4, 30), "data_fim": date(2025, 10, 13),
         "valor_investido": 140000.0, "rating": "A",  "fgc": False, "obs": ""},
        {"nome": "LCI 88% CDI",       "classe": "Renda Fixa", "tipo_rent": "% do CDI",
         "valor_spread": 88.0, "data_inicio": date(2024, 4, 30), "data_fim": date(2025, 10, 13),
         "valor_investido": 50000.0,  "rating": "AAA","fgc": True,  "obs": ""},
    ]
if "bcb_cache" not in st.session_state:
    st.session_state.bcb_cache = {}

# ── BCB API ───────────────────────────────────────────────────────────────────
@st.cache_data(ttl=3600, show_spinner=False)
def fetch_bcb(serie: int, data_ini: str, data_fim: str) -> pd.Series:
    url = (f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{serie}/dados"
           f"?formato=json&dataInicial={data_ini}&dataFinal={data_fim}")
    try:
        r = requests.get(url, timeout=15)
        df = pd.DataFrame(r.json())
        df["data"] = pd.to_datetime(df["data"], dayfirst=True)
        df["valor"] = df["valor"].astype(float) / 100
        return df.set_index("data")["valor"]
    except Exception:
        return pd.Series(dtype=float)

def get_cdi(d0: date, d1: date) -> pd.Series:
    return fetch_bcb(12, d0.strftime("%d/%m/%Y"), d1.strftime("%d/%m/%Y"))

def get_ipca(d0: date, d1: date) -> pd.Series:
    return fetch_bcb(433, d0.strftime("%d/%m/%Y"), d1.strftime("%d/%m/%Y"))

# ── CÁLCULOS POR ATIVO ────────────────────────────────────────────────────────
def retornos_diarios(ativo: dict) -> pd.Series:
    d0, d1 = ativo["data_inicio"], ativo["data_fim"]
    tipo = ativo["tipo_rent"]
    spread = ativo["valor_spread"]

    if tipo == "% do CDI":
        cdi = get_cdi(d0, d1)
        if cdi.empty:
            dias = (d1 - d0).days
            taxa_anual = 0.1076 * (spread / 100)
            idx = pd.date_range(d0, d1, freq="B")
            return pd.Series([(1 + taxa_anual) ** (1/252) - 1] * len(idx), index=idx)
        return cdi * (spread / 100)

    elif tipo == "CDI + spread":
        cdi = get_cdi(d0, d1)
        spread_diario = (1 + spread / 100) ** (1 / 252) - 1
        if cdi.empty:
            taxa_anual = 0.1076 + spread / 100
            idx = pd.date_range(d0, d1, freq="B")
            return pd.Series([(1 + taxa_anual) ** (1/252) - 1] * len(idx), index=idx)
        return cdi + spread_diario

    elif tipo == "IPCA + spread":
        ipca_m = get_ipca(d0, d1)
        spread_mensal = (1 + spread / 100) ** (1 / 12) - 1
        if ipca_m.empty:
            taxa_anual = 0.045 + spread / 100
            idx = pd.date_range(d0, d1, freq="B")
            return pd.Series([(1 + taxa_anual) ** (1/252) - 1] * len(idx), index=idx)
        ipca_diario = (1 + ipca_m) ** (1/21) - 1
        idx_d = pd.date_range(d0, d1, freq="B")
        s = pd.Series(index=idx_d, dtype=float)
        for dt in idx_d:
            mes = ipca_m.index[ipca_m.index <= dt]
            if len(mes):
                taxa_mes = ipca_m[mes[-1]]
                s[dt] = (1 + taxa_mes) ** (1/21) - 1 + spread_mensal / 21
            else:
                s[dt] = spread_mensal / 21
        return s.fillna(spread_mensal / 21)

    elif tipo == "Prefixado":
        taxa_anual = spread / 100
        taxa_diaria = (1 + taxa_anual) ** (1 / 252) - 1
        idx = pd.date_range(d0, d1, freq="B")
        return pd.Series([taxa_diaria] * len(idx), index=idx)

    elif tipo == "Manual":
        retorno_total = spread / 100
        idx = pd.date_range(d0, d1, freq="B")
        n = len(idx)
        if n == 0:
            return pd.Series(dtype=float)
        taxa_diaria = (1 + retorno_total) ** (1 / n) - 1
        return pd.Series([taxa_diaria] * n, index=idx)

    return pd.Series(dtype=float)

def valor_acumulado(ativo: dict) -> pd.Series:
    rd = retornos_diarios(ativo)
    if rd.empty:
        return pd.Series(dtype=float)
    return ativo["valor_investido"] * (1 + rd).cumprod()

def retorno_total(ativo: dict) -> float:
    rd = retornos_diarios(ativo)
    if rd.empty:
        return 0.0
    return float((1 + rd).prod() - 1)

def retorno_anualizado(ativo: dict) -> float:
    rd = retornos_diarios(ativo)
    if rd.empty or len(rd) == 0:
        return 0.0
    n = len(rd)
    total = float((1 + rd).prod())
    return float(total ** (252 / n) - 1)

def volatilidade_anualizada(ativo: dict, dias: int = None) -> float:
    rd = retornos_diarios(ativo)
    if rd.empty:
        return 0.0
    if dias:
        rd = rd.iloc[-dias:]
    if len(rd) < 2:
        return 0.0
    vol = float(rd.std() * np.sqrt(252))
    # ajuste de crédito para prefixados
    if ativo["tipo_rent"] == "Prefixado":
        vol = 0.0
    ajuste = _ajuste_credito(ativo)
    return vol + ajuste

def _ajuste_credito(ativo: dict) -> float:
    fgc = ativo["fgc"]
    rating = ativo["rating"]
    dias = (ativo["data_fim"] - ativo["data_inicio"]).days
    if ativo["tipo_rent"] == "Prefixado":
        if fgc:
            return 0.05 if dias <= 730 else 0.15
        if rating in ("AAA", "AA"):
            return 0.25
        if rating in ("A", "BBB"):
            return 0.50
        return 1.00
    return 0.0

def sharpe(ativo: dict, dias: int = None) -> float:
    rd = retornos_diarios(ativo)
    d0, d1 = ativo["data_inicio"], ativo["data_fim"]
    cdi = get_cdi(d0, d1)
    if rd.empty or cdi.empty:
        return float("nan")
    if dias:
        rd = rd.iloc[-dias:]
        cdi = cdi.iloc[-dias:]
    cdi = cdi.reindex(rd.index, method="nearest").fillna(method="ffill")
    ret_a = float((1 + rd).prod() ** (252 / len(rd)) - 1) if len(rd) > 0 else 0
    cdi_a = float((1 + cdi).prod() ** (252 / len(cdi)) - 1) if len(cdi) > 0 else 0
    vol = float(rd.std() * np.sqrt(252))
    if vol < 0.001:
        vol = 0.001
    return round((ret_a - cdi_a) / vol, 2)

def retorno_periodo(ativo: dict, meses: int) -> float | None:
    d1 = ativo["data_fim"]
    d0_periodo = d1 - relativedelta(months=meses)
    if d0_periodo < ativo["data_inicio"]:
        return None
    rd = retornos_diarios(ativo)
    if rd.empty:
        return None
    rd_p = rd[rd.index >= pd.Timestamp(d0_periodo)]
    if len(rd_p) == 0:
        return None
    return float((1 + rd_p).prod() - 1)

def pct_cdi(ativo: dict) -> float:
    rd = retornos_diarios(ativo)
    cdi = get_cdi(ativo["data_inicio"], ativo["data_fim"])
    if rd.empty or cdi.empty:
        return float("nan")
    cdi = cdi.reindex(rd.index, method="nearest").fillna(method="ffill")
    ret_a = float((1 + rd).prod() - 1)
    ret_c = float((1 + cdi).prod() - 1)
    return (ret_a / ret_c * 100) if ret_c != 0 else float("nan")

def meses_neg_pos(ativo: dict):
    rd = retornos_diarios(ativo)
    if rd.empty:
        return 0, 0, 0
    mensal = (1 + rd).resample("ME").prod() - 1
    neg = int((mensal < 0).sum())
    pos = int((mensal >= 0).sum())
    return neg, pos, neg + pos

# ── CARTEIRA CONSOLIDADA ──────────────────────────────────────────────────────
def serie_carteira(ativos: list) -> pd.Series:
    if not ativos:
        return pd.Series(dtype=float)
    series = []
    for a in ativos:
        s = valor_acumulado(a)
        if not s.empty:
            series.append(s)
    if not series:
        return pd.Series(dtype=float)
    df = pd.concat(series, axis=1).fillna(method="ffill").fillna(method="bfill")
    return df.sum(axis=1)

def retorno_acumulado_pct(serie: pd.Series) -> pd.Series:
    if serie.empty:
        return serie
    return (serie / serie.iloc[0] - 1) * 100

# ── HELPERS ───────────────────────────────────────────────────────────────────
COLORS = ["#2563eb","#16a34a","#dc2626","#d97706","#7c3aed",
          "#0891b2","#db2777","#65a30d","#ea580c","#0369a1"]

def fmt_brl(v):
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

def fmt_pct(v, dec=2):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "—"
    return f"{v*100:.{dec}f}%"

def fmt_num(v, dec=2):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "—"
    return f"{v:.{dec}f}"

# ═══════════════════════════════════════════════════════════════════════════════
#  INTERFACE
# ═══════════════════════════════════════════════════════════════════════════════
st.markdown("## 📊 Simulador de Carteira de Investimentos")
aba1, aba2 = st.tabs(["🗂 Carteira", "📈 Análises"])

# ══════════════════════════════════════════
#  ABA 1 — CARTEIRA
# ══════════════════════════════════════════
with aba1:
    st.markdown('<div class="section-title">Adicionar ativo</div>', unsafe_allow_html=True)

    with st.form("form_ativo", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        nome       = c1.text_input("Nome do ativo *", placeholder="Ex: CRI CDI + 1.05%")
        classe     = c2.selectbox("Classe do ativo *",
                        ["Renda Fixa","Ações","FII","Multimercado","Cripto","Outro"])
        tipo_rent  = c3.selectbox("Tipo de rentabilidade *",
                        ["% do CDI","CDI + spread","IPCA + spread","Prefixado","Manual"])

        c4, c5, c6 = st.columns(3)
        labels = {"% do CDI": "% do CDI (ex: 88)",
                  "CDI + spread": "Spread a.a. % (ex: 1.05)",
                  "IPCA + spread": "Spread a.a. % (ex: 6)",
                  "Prefixado": "Taxa a.a. % (ex: 12)",
                  "Manual": "Retorno total % (ex: 21.6)"}
        valor_spread   = c4.number_input(labels.get(tipo_rent,"Valor"), value=0.0, step=0.01)
        data_inicio    = c5.date_input("Data de início *", value=date(2024, 1, 1))
        data_fim       = c6.date_input("Data de vencimento *", value=date(2026, 1, 1))

        c7, c8, c9 = st.columns(3)
        valor_investido = c7.number_input("Valor investido R$ *", value=10000.0, step=1000.0)
        rating          = c8.selectbox("Rating do emissor",
                              ["AAA","AA","A","BBB","BB","Sem rating"])
        fgc             = c9.checkbox("Possui garantia FGC?")

        obs = st.text_input("Observações (opcional)", placeholder="Banco, emissor, código...")

        submitted = st.form_submit_button("➕ Adicionar ativo", use_container_width=True,
                                          type="primary")
        if submitted:
            if not nome:
                st.error("Informe o nome do ativo.")
            elif data_fim <= data_inicio:
                st.error("Data de vencimento deve ser posterior à data de início.")
            else:
                st.session_state.ativos.append({
                    "nome": nome, "classe": classe, "tipo_rent": tipo_rent,
                    "valor_spread": valor_spread, "data_inicio": data_inicio,
                    "data_fim": data_fim, "valor_investido": valor_investido,
                    "rating": rating, "fgc": fgc, "obs": obs
                })
                st.success(f"✅ {nome} adicionado!")
                st.rerun()

    # Tabela de ativos
    if st.session_state.ativos:
        st.markdown('<div class="section-title">Ativos na carteira</div>',
                    unsafe_allow_html=True)
        total_inv = sum(a["valor_investido"] for a in st.session_state.ativos)

        for i, a in enumerate(st.session_state.ativos):
            peso = a["valor_investido"] / total_inv * 100 if total_inv else 0
            with st.expander(f"**{a['nome']}** — {fmt_brl(a['valor_investido'])} "
                             f"({peso:.1f}%) | {a['tipo_rent']} | {a['classe']}"):
                ca, cb, cc, cd = st.columns(4)
                ca.metric("Valor investido", fmt_brl(a["valor_investido"]))
                cb.metric("Peso na carteira", f"{peso:.1f}%")
                cc.metric("Início", a["data_inicio"].strftime("%d/%m/%Y"))
                cd.metric("Vencimento", a["data_fim"].strftime("%d/%m/%Y"))
                st.write(f"**Rating:** {a['rating']} | **FGC:** {'Sim' if a['fgc'] else 'Não'} "
                         f"| **Obs:** {a['obs'] or '—'}")
                if st.button(f"🗑 Remover {a['nome']}", key=f"rm_{i}"):
                    st.session_state.ativos.pop(i)
                    st.rerun()
    else:
        st.info("Nenhum ativo adicionado. Use o formulário acima para começar.")

# ══════════════════════════════════════════
#  ABA 2 — ANÁLISES
# ══════════════════════════════════════════
with aba2:
    ativos = st.session_state.ativos
    if not ativos:
        st.info("Adicione ativos na aba 'Carteira' para ver as análises.")
        st.stop()

    with st.spinner("Buscando dados do Banco Central..."):
        total_ini  = sum(a["valor_investido"] for a in ativos)
        vals_finais = []
        for a in ativos:
            s = valor_acumulado(a)
            vals_finais.append(float(s.iloc[-1]) if not s.empty else a["valor_investido"])
        total_fin = sum(vals_finais)
        ret_cart  = total_fin / total_ini - 1

    # ── KPIs ──
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.markdown(f"""<div class="kpi-card">
            <div class="kpi-label">Capital investido</div>
            <div class="kpi-value">{fmt_brl(total_ini)}</div></div>""",
            unsafe_allow_html=True)
    with k2:
        st.markdown(f"""<div class="kpi-card">
            <div class="kpi-label">Valor atual estimado</div>
            <div class="kpi-value">{fmt_brl(total_fin)}</div></div>""",
            unsafe_allow_html=True)
    with k3:
        st.markdown(f"""<div class="kpi-card">
            <div class="kpi-label">Retorno total</div>
            <div class="kpi-value" style="color:{'#16a34a' if ret_cart>=0 else '#dc2626'}">
            {fmt_pct(ret_cart)}</div></div>""",
            unsafe_allow_html=True)
    with k4:
        lucro = total_fin - total_ini
        st.markdown(f"""<div class="kpi-card">
            <div class="kpi-label">Lucro estimado</div>
            <div class="kpi-value" style="color:{'#16a34a' if lucro>=0 else '#dc2626'}">
            {fmt_brl(lucro)}</div></div>""",
            unsafe_allow_html=True)

    st.markdown("")

    # ── 1. COMPOSIÇÃO ──────────────────────────────────────────────────────────
    st.markdown('<div class="section-title">1. Composição e Valor Final da Carteira</div>',
                unsafe_allow_html=True)

    rows = []
    for i, (a, vf) in enumerate(zip(ativos, vals_finais)):
        peso = a["valor_investido"] / total_ini * 100
        rows.append({
            "Ativo": a["nome"], "Classe": a["classe"],
            "Início": a["data_inicio"].strftime("%d/%m/%Y"),
            "Vencimento": a["data_fim"].strftime("%d/%m/%Y"),
            "Peso (%)": f"{peso:.1f}%",
            "Valor Inicial": fmt_brl(a["valor_investido"]),
            "Valor Final Est.": fmt_brl(vf),
            "Retorno": fmt_pct(vf / a["valor_investido"] - 1),
        })
    rows.append({
        "Ativo": "**TOTAL**", "Classe": "—", "Início": "—", "Vencimento": "—",
        "Peso (%)": "100%",
        "Valor Inicial": fmt_brl(total_ini),
        "Valor Final Est.": fmt_brl(total_fin),
        "Retorno": fmt_pct(ret_cart),
    })
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    col_d1, col_d2 = st.columns(2)
    pesos = [a["valor_investido"] / total_ini * 100 for a in ativos]
    nomes = [a["nome"] for a in ativos]

    fig_d1 = go.Figure(go.Pie(labels=nomes, values=pesos, hole=.55,
                               marker_colors=COLORS[:len(ativos)],
                               textinfo="percent", hovertemplate="%{label}<br>%{percent}"))
    fig_d1.update_layout(title="Alocação por ativo", showlegend=True,
                          height=320, margin=dict(t=40,b=10,l=10,r=10))
    col_d1.plotly_chart(fig_d1, use_container_width=True)

    from collections import defaultdict
    cls_map = defaultdict(float)
    for a in ativos:
        cls_map[a["classe"]] += a["valor_investido"]
    fig_d2 = go.Figure(go.Pie(labels=list(cls_map.keys()),
                               values=list(cls_map.values()), hole=.55,
                               marker_colors=COLORS[:len(cls_map)],
                               textinfo="percent"))
    fig_d2.update_layout(title="Alocação por classe", showlegend=True,
                          height=320, margin=dict(t=40,b=10,l=10,r=10))
    col_d2.plotly_chart(fig_d2, use_container_width=True)

    # ── 2. RENTABILIDADE ACUMULADA ─────────────────────────────────────────────
    st.markdown('<div class="section-title">2. Rentabilidade Acumulada da Carteira</div>',
                unsafe_allow_html=True)

    fig_line = go.Figure()
    d0_global = min(a["data_inicio"] for a in ativos)
    d1_global = max(a["data_fim"]    for a in ativos)
    cdi_bench = get_cdi(d0_global, d1_global)

    for i, a in enumerate(ativos):
        s = valor_acumulado(a)
        if s.empty:
            continue
        ret_s = retorno_acumulado_pct(s)
        fig_line.add_trace(go.Scatter(
            x=ret_s.index, y=ret_s.values, name=a["nome"],
            line=dict(color=COLORS[i % len(COLORS)], width=1.5),
            hovertemplate="%{y:.2f}%<extra>" + a["nome"] + "</extra>"))

    serie_cart = serie_carteira(ativos)
    if not serie_cart.empty:
        ret_cart_s = retorno_acumulado_pct(serie_cart)
        fig_line.add_trace(go.Scatter(
            x=ret_cart_s.index, y=ret_cart_s.values, name="Carteira Total",
            line=dict(color="#0f172a", width=3, dash="dot"),
            hovertemplate="%{y:.2f}%<extra>Carteira Total</extra>"))

    if not cdi_bench.empty:
        cdi_acum = retorno_acumulado_pct((1 + cdi_bench).cumprod())
        fig_line.add_trace(go.Scatter(
            x=cdi_acum.index, y=cdi_acum.values, name="CDI (benchmark)",
            line=dict(color="#94a3b8", width=1.5, dash="dash"),
            hovertemplate="%{y:.2f}%<extra>CDI</extra>"))

    fig_line.update_layout(
        height=420, yaxis_title="Retorno acumulado (%)", xaxis_title="",
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
        hovermode="x unified", plot_bgcolor="white",
        xaxis=dict(showgrid=True, gridcolor="#f1f5f9"),
        yaxis=dict(showgrid=True, gridcolor="#f1f5f9"),
        margin=dict(t=20, b=20))
    st.plotly_chart(fig_line, use_container_width=True)

    # ── 3. RISCO x RETORNO ─────────────────────────────────────────────────────
    st.markdown('<div class="section-title">3. Risco × Retorno</div>',
                unsafe_allow_html=True)

    fig_rr = go.Figure()
    riscos, retornos_an, nomes_rr, pesos_rr = [], [], [], []

    for i, a in enumerate(ativos):
        r = volatilidade_anualizada(a)
        ret = retorno_anualizado(a)
        riscos.append(r)
        retornos_an.append(ret * 100)
        nomes_rr.append(a["nome"])
        pesos_rr.append(a["valor_investido"])
        fig_rr.add_trace(go.Scatter(
            x=[r], y=[ret * 100], mode="markers+text",
            name=a["nome"], text=[a["nome"][:18]],
            textposition="top center", textfont=dict(size=10),
            marker=dict(size=16, color=COLORS[i % len(COLORS)],
                        line=dict(width=2, color="white")),
            hovertemplate=(f"<b>{a['nome']}</b><br>Risco: %{{x:.4f}}<br>"
                           f"Retorno: %{{y:.2f}}%<extra></extra>")))

    # Carteira total
    if riscos:
        r_cart = np.average(riscos, weights=pesos_rr)
        ret_cart_an = float((1 + retorno_acumulado_pct(serie_cart).iloc[-1] / 100) **
                            (252 / max(len(serie_cart), 1)) - 1) * 100 if not serie_cart.empty else 0
        fig_rr.add_trace(go.Scatter(
            x=[r_cart], y=[ret_cart_an], mode="markers+text",
            name="Carteira Total", text=["Carteira"],
            textposition="top center",
            marker=dict(size=22, color="#0f172a", symbol="star",
                        line=dict(width=2, color="white")),
            hovertemplate=f"<b>Carteira Total</b><br>Risco: %{{x:.4f}}<br>Retorno: %{{y:.2f}}%<extra></extra>"))

    # CDI
    if not cdi_bench.empty:
        cdi_vol = float(cdi_bench.std() * np.sqrt(252))
        cdi_ret = float((1 + cdi_bench).prod() ** (252 / len(cdi_bench)) - 1) * 100
        fig_rr.add_trace(go.Scatter(
            x=[cdi_vol], y=[cdi_ret], mode="markers+text",
            name="CDI", text=["CDI"],
            textposition="top center",
            marker=dict(size=14, color="#94a3b8",
                        line=dict(width=2, color="white")),
            hovertemplate=f"<b>CDI</b><br>Risco: %{{x:.4f}}<br>Retorno: %{{y:.2f}}%<extra></extra>"))

    fig_rr.update_layout(
        height=460, xaxis_title="Risco (volatilidade anualizada)",
        yaxis_title="Retorno anualizado (%)",
        plot_bgcolor="white",
        xaxis=dict(showgrid=True, gridcolor="#f1f5f9", zeroline=True,
                   zerolinecolor="#e2e8f0"),
        yaxis=dict(showgrid=True, gridcolor="#f1f5f9"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
        margin=dict(t=20, b=40))
    st.plotly_chart(fig_rr, use_container_width=True)

    st.caption("Risco = desvio padrão dos retornos diários anualizado (√252). "
               "Para prefixados, inclui ajuste de crédito por rating e prazo.")

    # ── 4. RENTABILIDADE POR PERÍODO ───────────────────────────────────────────
    st.markdown('<div class="section-title">4. Rentabilidade por Período</div>',
                unsafe_allow_html=True)

    rows_p = []
    for a in ativos:
        neg, pos, total_m = meses_neg_pos(a)
        r6  = retorno_periodo(a, 6)
        r12 = retorno_periodo(a, 12)
        r24 = retorno_periodo(a, 24)
        r36 = retorno_periodo(a, 36)
        rt  = retorno_total(a)
        pc  = pct_cdi(a)
        rows_p.append({
            "Ativo": a["nome"],
            "Período completo": fmt_pct(rt),
            "6 meses": fmt_pct(r6) if r6 is not None else "—",
            "12 meses": fmt_pct(r12) if r12 is not None else "—",
            "24 meses": fmt_pct(r24) if r24 is not None else "—",
            "36 meses": fmt_pct(r36) if r36 is not None else "—",
            "Meses neg.": neg,
            "Meses pos.": pos,
            "Qtd meses": total_m,
            "% do CDI": f"{pc:.1f}%" if not np.isnan(pc) else "—",
        })
    st.dataframe(pd.DataFrame(rows_p), use_container_width=True, hide_index=True)

    # ── 5. ÍNDICE DE SHARPE ────────────────────────────────────────────────────
    st.markdown('<div class="section-title">5. Índice de Sharpe</div>',
                unsafe_allow_html=True)

    col_s1, col_s2 = st.columns(2)
    rows_sh = []
    for a in ativos:
        sh_ini = sharpe(a)
        sh_12  = sharpe(a, dias=252)
        rows_sh.append({
            "Ativo": a["nome"],
            "Sharpe 12 meses": fmt_num(sh_12),
            "Sharpe desde o início": fmt_num(sh_ini),
        })
    rows_sh.append({"Ativo": "CDI (benchmark)",
                    "Sharpe 12 meses": "—", "Sharpe desde o início": "—"})

    df_sh = pd.DataFrame(rows_sh)
    col_s1.dataframe(df_sh, use_container_width=True, hide_index=True)

    # gráfico de barras Sharpe
    sh_vals = [sharpe(a) for a in ativos]
    sh_vals_clean = [v if not np.isnan(v) else 0 for v in sh_vals]
    fig_sh = go.Figure(go.Bar(
        x=[a["nome"] for a in ativos], y=sh_vals_clean,
        marker_color=[COLORS[i % len(COLORS)] for i in range(len(ativos))],
        text=[fmt_num(v) for v in sh_vals_clean], textposition="outside"))
    fig_sh.add_hline(y=0, line_dash="dash", line_color="#94a3b8")
    fig_sh.update_layout(height=300, yaxis_title="Sharpe", showlegend=False,
                          plot_bgcolor="white", margin=dict(t=10, b=40))
    col_s2.plotly_chart(fig_sh, use_container_width=True)

    st.caption("Sharpe = (Retorno anualizado − CDI) / Volatilidade. "
               "Acima de 0: ativo compensou o risco em relação ao CDI.")

    # ── 6. VOLATILIDADE ────────────────────────────────────────────────────────
    st.markdown('<div class="section-title">6. Volatilidade</div>',
                unsafe_allow_html=True)

    col_v1, col_v2 = st.columns(2)
    rows_vol = []
    for a in ativos:
        v_ini = volatilidade_anualizada(a)
        v_12  = volatilidade_anualizada(a, dias=252)
        rows_vol.append({
            "Ativo": a["nome"],
            "Volatilidade 12 meses": fmt_pct(v_12),
            "Volatilidade desde o início": fmt_pct(v_ini),
        })
    df_vol = pd.DataFrame(rows_vol)
    col_v1.dataframe(df_vol, use_container_width=True, hide_index=True)

    # gráfico de barras volatilidade
    vols = [volatilidade_anualizada(a) * 100 for a in ativos]
    fig_vol = go.Figure(go.Bar(
        x=[a["nome"] for a in ativos], y=vols,
        marker_color=[COLORS[i % len(COLORS)] for i in range(len(ativos))],
        text=[f"{v:.2f}%" for v in vols], textposition="outside"))
    fig_vol.update_layout(height=300, yaxis_title="Volatilidade (%)",
                           showlegend=False, plot_bgcolor="white",
                           margin=dict(t=10, b=40))
    col_v2.plotly_chart(fig_vol, use_container_width=True)

    st.caption("Volatilidade = desvio padrão dos retornos diários × √252. "
               "Proxy: série histórica do indexador via API Banco Central do Brasil.")

    # ── AVISO LEGAL ─────────────────────────────────────────────────────────────
    st.markdown("""<div class="aviso">
    ⚠️ <strong>Aviso legal:</strong> Esta simulação é meramente exemplificativa e não constitui
    recomendação de investimento. Os cálculos são baseados nos indexadores históricos do
    Banco Central do Brasil (API SGS/BCB). Rentabilidade passada não é garantia de resultado futuro.
    A decisão de investir é de exclusiva responsabilidade do investidor.
    </div>""", unsafe_allow_html=True)
