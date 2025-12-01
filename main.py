import streamlit as st
import pandas as pd
import requests 
from io import StringIO
from datetime import date
from typing import List, Dict
import plotly.express as px
import time 


MAX_RETRIES = 3
INITIAL_DELAY = 2
#URLS de las APIs de Permisos de Circulación por año
API_URLS_PERMISOS: Dict[str, str] = {
    "2024": "https://datos.gob.cl/dataset/1d4a6411-db2c-4350-98d6-952aaf2abfe4/resource/985d5302-9c97-40a5-a84c-02f9e1fbfaad/download/permiso-de-circulacion-2024.csv", 
    "2023": "https://datos.gob.cl/dataset/75aeb90b-ba27-4d4c-a15e-a2c96b28de21/resource/9b390ad6-f82e-486e-a83f-ef75e0aa57f7/download/permiso-de-circulacion-2023.csv",
    "2022": "https://datos.gob.cl/dataset/42a2318e-1314-4e63-895a-d70f418c2bde/resource/f2efe2ab-e261-4a15-8f52-8a2de5e6c446/download/permiso-de-circulacion-2022.csv",
    "2021": "https://datos.gob.cl/dataset/5d68d3e4-d39c-4759-b0d4-c2fd33e5cada/resource/e387edc9-15f1-43fe-bf71-87cb1312775c/download/permiso-de-circulacion-2021.csv",
    "2020": "https://datos.gob.cl/dataset/5416bac9-6d04-4940-a832-520950498151/resource/751b7f03-3568-46c8-ad9e-1c0b4aa6b483/download/permiso-de-circulacion-2020.csv",
    "2019": "https://datos.gob.cl/dataset/a6f5a55f-2a79-44d4-9904-7c2ad5d7cfb0/resource/fea9a1ff-0aa1-45d3-9d5d-43b0bf7c5389/download/permiso-de-circulacion-2019.csv",
    "2018": "https://datos.gob.cl/dataset/8f3a0e3f-5d9f-4de2-8e94-9a3f475e9026/resource/aa6a5c75-a178-4179-986a-b4f3f4068f68/download/permiso-de-circulacion-2018.csv",
}

# Nombres de las columnas que necesitamos estandarizar
COLUMNAS_CLAVE: Dict[str, str] = {
    'Año Permiso': 'año_permiso', 
    'Vehiculo': 'tipo_vehiculo',
    'Marca': 'marca',
    'Modelo': 'modelo',
    'Valor Permiso': 'valor_permiso_clp',
    'Año Fabricacion': 'año_fabricacion'
}



# Función de Fallback, datos de respaldo por si la API falla o no existe.
def get_fallback_data(year: str) -> pd.DataFrame:
    
    data = {
        'año_permiso': [year] * 5, 
        'tipo_vehiculo': ['AUTOMOVIL', 'CAMIONETA', 'AUTOMOVIL', 'FURGON', 'MOTOCICLETA'],
        'marca': ['Toyota', 'Ford', 'Hyundai', 'Peugeot', 'Honda'],
        'modelo': ['Yaris', 'Ranger', 'Accent', 'Partner', 'CB'],
        'valor_permiso_clp': [50000, 150000, 40000, 70000, 15000],
        'año_fabricacion': [2022, 2017, 2018, 2019, 2021]
    }
    df = pd.DataFrame(data)
    df['año_permiso'] = df['año_permiso'].astype(str)
    df['tipo_vehiculo'] = df['tipo_vehiculo'].str.lower()
    return df

def obtener_datos_permiso(year: str) -> pd.DataFrame:
    
    #Se implementa la api con reintentos en caso de fallos temporales.
    url = API_URLS_PERMISOS.get(year)
    if not url: return pd.DataFrame()
    
    delay = INITIAL_DELAY
    for attempt in range(MAX_RETRIES):
        try:
            # Petición HTTP con timeout para evitar bloqueos largos
            response = requests.get(url, timeout=30) 
            response.raise_for_status() 
            
            # 1. Leer el CSV desde la respuesta de texto
            df = pd.read_csv(StringIO(response.text), sep=';', encoding='latin1')
            
            # 2. Seleccionamos y renombramos las columnas clave
            df = df.rename(columns=COLUMNAS_CLAVE)
            
            cols_to_keep = [col for col in list(COLUMNAS_CLAVE.values()) if col in df.columns]
            df = df[cols_to_keep]

            # Verificamos si faltan las columnas criticas, en caso que sea asi usarmos el fallback como respaldo.
            if 'valor_permiso_clp' not in df.columns or 'año_fabricacion' not in df.columns:
                 raise Exception("Columnas críticas faltantes en el CSV descargado.")

            # 3. Limpieza y definiciones de tipos
            df.dropna(subset=['marca', 'modelo', 'valor_permiso_clp', 'año_fabricacion'], inplace=True)
            
            df['tipo_vehiculo'] = df['tipo_vehiculo'].astype(str).str.upper().str.strip()
            df['marca'] = df['marca'].astype(str).str.capitalize().str.strip()
            df['modelo'] = df['modelo'].astype(str).str.capitalize().str.strip()
            # Normalizamos los tipos de vehiculos, se agrupan los sedan, sw, hatchback dentro de automovil
            
            df['tipo_vehiculo'] = df['tipo_vehiculo'].apply(
                lambda x: 'AUTOMOVIL' if any(keyword in x for keyword in ['SEDAN', 'STATION WAGON', 'HATCHBACK', 'AUTOMOVIL', 'CITY CAR']) else x
            )
            df['tipo_vehiculo'] = df['tipo_vehiculo'].str.lower()
            
            
            df['año_permiso'] = df['año_permiso'].astype(str) 
            df['año_fabricacion'] = pd.to_numeric(df['año_fabricacion'], errors='coerce', downcast='integer')
            df['valor_permiso_clp'] = pd.to_numeric(df['valor_permiso_clp'], errors='coerce', downcast='float')
            df.dropna(subset=['año_fabricacion', 'valor_permiso_clp'], inplace=True)
            
            # st.success(f" Datos {year} cargados desde API. Filas procesadas: {len(df)}")
            return df 

        except requests.exceptions.RequestException as e:
            if attempt + 1 < MAX_RETRIES:
                # st.warning(f"Falló conexión año {year}. Reintentando en {delay}s...")
                time.sleep(delay)
                delay *= 2 
            else:
                st.error(f"Fallo de conexión definitivo para {year}. Usando data de respaldo.")
                return get_fallback_data(year)
        except Exception as e:
            st.error(f"Error procesando CSV {year}: {e}. Usando data de respaldo.")
            return get_fallback_data(year)
    
    return get_fallback_data(year) 

@st.cache_data(show_spinner="Consolidando datos multianuales...")
def load_all_data_and_api() -> pd.DataFrame:
    #Reunimos la data de los 7 años en un solo DataFrame
    
    all_years = list(API_URLS_PERMISOS.keys())
    list_of_dfs: List[pd.DataFrame] = []
    
    for year in all_years:
        df_year = obtener_datos_permiso(year)
        if not df_year.empty:
            list_of_dfs.append(df_year)

    if not list_of_dfs:
        st.error("No se pudo cargar ningún dato de Permisos de Circulación. La aplicación no puede ejecutarse.")
        return pd.DataFrame()
    
    
    df_consolidado = pd.concat(list_of_dfs, ignore_index=True)
    
    # Se calcula la antigüedad del vehículo en base a año de permiso y año de fabricación
    df_consolidado['año_permiso_num'] = pd.to_numeric(df_consolidado['año_permiso'], errors='coerce')
    df_consolidado['antiguedad_anos'] = df_consolidado['año_permiso_num'] - df_consolidado['año_fabricacion']
    
    
    df_consolidado = df_consolidado[(df_consolidado['antiguedad_anos'] >= 0) & (df_consolidado['antiguedad_anos'] < 100)]
    
    return df_consolidado




def generate_conclusion_chart(df: pd.DataFrame):
    
    # Genera los 7 graficos de torta y el promedio general incluyendo sus respectivas tabla con la información porcentual.
    st.header("Conclusión de Trazabilidad Anual y Promedio General")
    # Se entrega la tabla explicativa de categorías
    
    st.markdown("Categorización de Vehículos para el Análisis")
    
    categoria_data = {
        'Categoría Principal': ['AUTOMOVIL', 'CAMIONETA', 'JEEP / SUV', 'FURGON', 'MOTO', 'OTROS'],
        'Tipos Incluidos': [
            'AUTOMOVIL, SEDAN, STATION WAGON, HATCHBACK, CITY CAR, COUPE, CONVERTIBLE, LIMUSINA',
            'CAMIONETA, PICKUP, DOBLE CABINA',
            'JEEP, TODO TERRENO, SUV',
            'FURGON, MINIBUS (si es pequeño)',
            'MOTOCICLETA, MOTO, SCOOTER',
            'REMOLQUE, CARRO DE ARRASTRE, CASA RODANTE, AMBULANCIA, BUS, TAXIBUS, CAMION, TRACTOCAMION, MAQUINARIA'
        ]
    }
    df_categorias = pd.DataFrame(categoria_data)
    st.dataframe(df_categorias, hide_index=True, width=1000) 
    st.divider()

    
    TOP_N = 4
    top_types = df['tipo_vehiculo'].value_counts().nlargest(TOP_N).index.tolist()
    
    df_mix = df.copy()
    df_mix['tipo_agrupado'] = df_mix['tipo_vehiculo'].apply(lambda x: x if x in top_types else 'otros')
    
    
    df_mix_total = df_mix.groupby('tipo_agrupado').size().reset_index(name='Cantidad')
    df_mix_anual = df_mix.groupby(['año_permiso', 'tipo_agrupado']).size().reset_index(name='Cantidad')
    
    # Lista de los 7 años que deben mostrarse
    all_years_to_show = sorted(list(API_URLS_PERMISOS.keys()))
    
    st.caption("Participación porcentual de los tipos de vehículos más comunes año a año.")

    
    for i in range(0, len(all_years_to_show), 2): 
        cols = st.columns([1, 1, 1.5]) 
        
        for j in range(2):
            if i + j < len(all_years_to_show):
                year = all_years_to_show[i + j]
                df_year_mix = df_mix_anual[df_mix_anual['año_permiso'] == year].copy()
                
                with cols[j]:
                    st.markdown(f"**Año {year}**") 
                    if not df_year_mix.empty:
                        df_year_mix['Porcentaje'] = (df_year_mix['Cantidad'] / df_year_mix['Cantidad'].sum()) * 100
                        df_year_mix = df_year_mix.sort_values('Cantidad', ascending=False)

                        fig = px.pie(
                            df_year_mix, 
                            values='Cantidad', 
                            names='tipo_agrupado',
                            hole=.4, 
                        )
                        fig.update_traces(textposition='inside', textinfo='percent', showlegend=False, marker=dict(line=dict(color='#000000', width=1)))
                        fig.update_layout(margin=dict(l=0, r=0, t=0, b=0), height=200) 
                        st.plotly_chart(fig, use_container_width=True)

                        # MostraMOS tabla de detalle
                        df_detail_show = df_year_mix[['tipo_agrupado', 'Porcentaje']].copy()
                        df_detail_show['Porcentaje'] = df_detail_show['Porcentaje'].apply(lambda x: f"{x:.1f}%")
                        df_detail_show = df_detail_show.rename(columns={'tipo_agrupado': 'Tipo'})
                        
                        st.dataframe(df_detail_show, hide_index=True, use_container_width=True)

                    else:
                        st.info(f"Sin datos para {year}")

    
    
    #Grafico promedio general
    st.markdown("---")
    st.header("Promedio General (2018 - 2024)")
    
    df_detalle_promedio = df_mix_total.copy()
    df_detalle_promedio['Porcentaje'] = (df_detalle_promedio['Cantidad'] / df_detalle_promedio['Cantidad'].sum()) * 100
    df_detalle_promedio = df_detalle_promedio.sort_values('Cantidad', ascending=False)
    
    col_izq, col_centro, col_der = st.columns([0.5, 2, 1.5])
    
    with col_centro:
        fig_total = px.pie(
            df_mix_total, 
            values='Cantidad', 
            names='tipo_agrupado',
            title=f'Market Mix Promedio Total',
            hole=.4,
        )
        fig_total.update_traces(textposition='outside', textinfo='percent+label', marker=dict(line=dict(color='#000000', width=1)))
        fig_total.update_layout(showlegend=True, margin=dict(l=20, r=20, t=30, b=20), title_x=0.5)
        st.plotly_chart(fig_total, use_container_width=True)
    
    with col_der:
        st.markdown("##### Detalle Promedio")
        df_prom_show = df_detalle_promedio[['tipo_agrupado', 'Porcentaje']].copy()
        df_prom_show['Porcentaje'] = df_prom_show['Porcentaje'].apply(lambda x: f"{x:.2f}%")
        df_prom_show = df_prom_show.rename(columns={'tipo_agrupado': 'Tipo'})
        st.dataframe(df_prom_show, hide_index=True, width=300)


def display_results(df_data: pd.DataFrame, selected_years: List[str], min_antiguedad: int, show_top_10: bool):
    
    #Se filtra y muestra la data por año seleccionado
    
    if df_data.empty:
        st.info("No hay datos disponibles para la combinación de filtros seleccionada.")
        return
        
    for year in sorted(selected_years, reverse=True):
        df_year = df_data[df_data['año_permiso'] == year].copy()

        if not df_year.empty:
            
            # Agrupación para tabla
            df_modelos = df_year.groupby(['tipo_vehiculo', 'marca', 'modelo', 'antiguedad_anos']).agg(
                Cantidad=('modelo', 'count'),
                Valor_Promedio=('valor_permiso_clp', 'mean'),
            ).reset_index().sort_values(by='Cantidad', ascending=False)
            
            # Agrupación para gráfico para top 5 marcas
            df_marcas = df_year.groupby('marca').agg(Cantidad=('modelo', 'count')).reset_index()
            df_marcas = df_marcas.sort_values(by='Cantidad', ascending=False).head(5) 
            
            if show_top_10:
                df_modelos = df_modelos.head(10)
            
            st.markdown("---")
            st.subheader(f" Análisis Año {year} (Antigüedad Mínima: {min_antiguedad} años)")
            
            col_tabla, col_grafico = st.columns([6, 4])
            
            with col_tabla:
                st.markdown("Detalle de Modelos y Costos")
                df_modelos['Valor Promedio'] = df_modelos['Valor_Promedio'].apply(lambda x: f"${x:,.0f}")
                
                st.dataframe(
                    df_modelos[['tipo_vehiculo', 'marca', 'modelo', 'antiguedad_anos', 'Cantidad', 'Valor Promedio']].rename(columns={
                        'tipo_vehiculo': 'Tipo',
                        'antiguedad_anos': 'Antigüedad',
                        'Cantidad': 'Cant.'
                    }),
                    width=1000, 
                    hide_index=True,
                    height=450 
                )
            
            with col_grafico:
                st.markdown("##### Top 5 Marcas")
                fig = px.bar(
                    df_marcas, x='marca', y='Cantidad', color='marca',
                    title=f'Marcas ({year})', text_auto=True
                )
                fig.update_layout(showlegend=False, xaxis={'categoryorder':'total descending'})
                st.plotly_chart(fig, use_container_width=True)
        
        else:
            st.info(f"No hay resultados para el año {year} con los filtros aplicados.")


#Configuracion streamlit
st.set_page_config(layout="wide", page_title="Radiografía Vehicular La Serena")

# Cargar datos
df_consolidado = load_all_data_and_api()

# Prepararamos los filtros

años_disponibles = sorted(list(API_URLS_PERMISOS.keys()), reverse=True) 

tipos_disponibles = sorted(df_consolidado['tipo_vehiculo'].unique().tolist()) 
marcas_disponibles = sorted(df_consolidado['marca'].unique().tolist())


default_years = años_disponibles[:2] if len(años_disponibles) >= 2 else años_disponibles



#Interfaz del usuario 

st.title(" Radiografía Vehicular La Serena (2018-2024)")


st.markdown("""
    **Bienvenido a la plataforma de inteligencia automotriz comunal.**
    
    Esta herramienta consolida 7 años de datos de permisos de circulación para entregar información sobre los diferentes vehiculos en la ciudad de la Serena.
    Utiliza los filtros a continuación para explorar la popularidad de modelos , la antigüedad de la flota y la evolución de costos.
""")

with st.container(border=True):
    st.subheader(" Filtros de Análisis y Comparación")
    
    with st.form("filter_form"):
        col1, col2 = st.columns(2)
        with col1:
            st.markdown("**1. Años a Comparar**")
            year_select_value = st.multiselect("Selecciona años", options=años_disponibles, default=default_years, label_visibility="collapsed")
        with col2:
            st.markdown("**2. Tipos de Vehículo**")
            type_select_value = st.multiselect("Selecciona tipos", options=['Todos'] + tipos_disponibles, default=['Todos'], label_visibility="collapsed")

        st.markdown("---")
        col3, col4, col5 = st.columns([1, 2, 1])
        with col3:
            st.markdown("**3. Marca**")
            brand_select_value = st.selectbox("Marca", ["Todas las Marcas"] + marcas_disponibles, label_visibility="collapsed")
        with col4:
            st.markdown("**4. Rango Valor (CLP)**")
            c4a, c4b = st.columns(2)
            with c4a: min_val = st.number_input("Mín", value=50000, step=10000, label_visibility="collapsed")
            with c4b: max_val = st.number_input("Máx", value=500000, step=10000, label_visibility="collapsed")
        with col5:
            st.markdown("**Filtro Rápido**")
            top_10_checkbox = st.checkbox("Mostrar Top 10", help="Solo modelos más populares")

        st.markdown("---")
        st.markdown("**5. Filtro de Antigüedad (Años)**")
        min_age_slider = st.slider("Antigüedad", 0, 20, 0, label_visibility="collapsed")

        st.markdown("<br>", unsafe_allow_html=True)
        submitted = st.form_submit_button("Aplicar Filtros y Comparar Resultados", type="primary", use_container_width=True)


#Ejecucion de filtros y muestra de resultados
if submitted:
    df_filtered = df_consolidado.copy()
    
    # Filtro Tipo
    type_filter_lower = [t.lower() for t in type_select_value]
    if 'todos' not in type_filter_lower:
        df_filtered = df_filtered[df_filtered['tipo_vehiculo'].isin(type_filter_lower)]
        
    # Filtro Marca
    if brand_select_value != 'Todas las Marcas':
        df_filtered = df_filtered[df_filtered['marca'] == brand_select_value]
        
    # Filtros Numéricos
    df_filtered = df_filtered[
        (df_filtered['valor_permiso_clp'] >= min_val) &
        (df_filtered['valor_permiso_clp'] <= max_val) &
        (df_filtered['antiguedad_anos'] >= min_age_slider)
    ]
    
    display_results(df_filtered, year_select_value, min_age_slider, top_10_checkbox)

# --- 7. CONCLUSIÓN FINAL ---
st.markdown("---")
generate_conclusion_chart(df_consolidado)