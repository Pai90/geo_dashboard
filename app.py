import streamlit as st
import geopandas as gpd
import folium
from streamlit_folium import st_folium
from folium.plugins import Draw
import matplotlib.pyplot as plt
import pandas as pd
from shapely.geometry import shape
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import inch
from reportlab.platypus import Table
from reportlab.lib.styles import getSampleStyleSheet
import io

# =========================================
# CONFIGURAÇÃO VISUAL
# =========================================
st.set_page_config(layout="wide")

st.markdown("""
    <style>
    .metric-card {
        background-color: #1f2c56;
        padding: 15px;
        border-radius: 10px;
        color: white;
        text-align: center;
    }
    </style>
""", unsafe_allow_html=True)

st.title("GeoDashboard Executivo Municipal")

# =========================================
# CARREGAR DADOS
# =========================================
car = gpd.read_file("clip_imveis_sicar.shp").to_crs(4326)
sigef = gpd.read_file("clip_imveis_certificados_sigef__particular.shp").to_crs(4326)
desmat = gpd.read_file("clip_desmatamento.shp").to_crs(4326)

# =========================================
# SIDEBAR
# =========================================
st.sidebar.header("Filtros")

if st.sidebar.button("Resetar Filtros"):
    st.rerun()

condicoes = sorted(car["condicao"].dropna().unique())
condicao_sel = st.sidebar.multiselect(
    "Condição CAR",
    condicoes,
    default=condicoes
)

status_options = sorted(sigef["status"].dropna().unique())
status_sel = st.sidebar.multiselect(
    "Status SIGEF",
    status_options,
    default=status_options
)

# Aplicar filtros
car_f = car[car["condicao"].isin(condicao_sel)]
sigef_f = sigef[sigef["status"].isin(status_sel)]

# =========================================
# FILTRO ESPACIAL (DESENHO)
# =========================================
col_map, col_side = st.columns([2,1])

with col_map:

    m = folium.Map(location=[-10, -55], zoom_start=5)
    draw = Draw(export=False)
    draw.add_to(m)

    folium.GeoJson(car_f, name="CAR").add_to(m)
    folium.GeoJson(sigef_f, name="SIGEF").add_to(m)
    folium.GeoJson(desmat, name="Desmatamento").add_to(m)

    folium.LayerControl().add_to(m)

    map_data = st_folium(m, width=900, height=600)

# Se usuário desenhar polígono
if map_data and map_data.get("last_active_drawing"):

    geom = shape(map_data["last_active_drawing"]["geometry"])

    car_f = car_f[car_f.intersects(geom)]
    sigef_f = sigef_f[sigef_f.intersects(geom)]

# =========================================
# SOBREPOSIÇÃO CAR x SIGEF
# =========================================
overlap_area = 0

try:
    inter = gpd.overlay(car_f, sigef_f, how="intersection")
    if not inter.empty:
        inter = inter.to_crs(31983)
        inter["area_m2"] = inter.geometry.area
        overlap_area = inter["area_m2"].sum() / 1_000_000
except:
    pass

# =========================================
# KPIs
# =========================================
col1, col2, col3, col4 = st.columns(4)

col1.metric("Total CAR", len(car_f))
col2.metric("Total SIGEF", len(sigef_f))
col3.metric("Sobreposição (km²)", round(overlap_area,2))

area_desmat = 0
if "AREA_KM2" in desmat.columns:
    area_desmat = desmat["AREA_KM2"].sum()

col4.metric("Área Desmatamento", round(area_desmat,2))

st.divider()

# =========================================
# GRÁFICOS
# =========================================
col_g1, col_g2 = st.columns(2)

with col_g1:
    st.subheader("Área por Condição - CAR")

    if not car_f.empty and "area" in car_f.columns:
        grp = car_f.groupby("condicao")["area"].sum()
        fig, ax = plt.subplots()
        ax.bar(grp.index, grp.values)
        ax.set_xticklabels(grp.index, rotation=90)
        st.pyplot(fig)

with col_g2:
    st.subheader("Status SIGEF")

    if not sigef_f.empty and "AREA_KM2" in sigef_f.columns:
        grp2 = sigef_f.groupby("status")["AREA_KM2"].sum()
        fig2, ax2 = plt.subplots()
        ax2.pie(grp2, labels=grp2.index, autopct="%1.1f%%",
                wedgeprops=dict(width=0.4))
        st.pyplot(fig2)

# =========================================
# DOWNLOAD CSV
# =========================================
st.subheader("Exportação")

csv = car_f.drop(columns="geometry").to_csv(index=False)
st.download_button(
    label="Download CAR CSV",
    data=csv,
    file_name="car_filtrado.csv",
    mime="text/csv"
)

# =========================================
# DOWNLOAD PDF
# =========================================
def gerar_pdf():
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4)
    elements = []

    styles = getSampleStyleSheet()
    elements.append(Paragraph("Relatório GeoDashboard Municipal", styles["Title"]))
    elements.append(Spacer(1, 0.5 * inch))

    data = [
        ["Indicador", "Valor"],
        ["Total CAR", len(car_f)],
        ["Total SIGEF", len(sigef_f)],
        ["Sobreposição (km²)", round(overlap_area,2)],
        ["Área Desmatamento", round(area_desmat,2)]
    ]

    table = Table(data)
    elements.append(table)

    doc.build(elements)
    buffer.seek(0)
    return buffer

pdf_file = gerar_pdf()

st.download_button(
    label="Download Relatório PDF",
    data=pdf_file,
    file_name="relatorio_geodashboard.pdf",
    mime="application/pdf"
)