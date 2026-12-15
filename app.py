import sqlite3
from datetime import date, timedelta

from nicegui import app, ui

import data_manager as mydm
import ng_db as mydb
from models import (
    ClaseGrupal,
    Cuota,
    Entrenador,
    GimnasioException,
    RutinaEntrenamiento,
    Socio,
    es_dni_valido,
    es_email_valido,
    es_telefono_valido,
)

# Inicialización de persistencia (ng_db.py) e intermediario de negocio (data_manager.py)
db_manager = mydb.DatabaseManager("gimnasio.db")
dm = mydm.DataManager(db_manager)

# El hilo monitor se arranca y se detiene con el ciclo de vida de la aplicación.
app.on_startup(dm.iniciar_monitor)
app.on_shutdown(dm.detener_monitor)

MSG_ERROR_BD = "Error de base de datos. Inténtalo de nuevo en unos segundos."

# Estilo visual por tipo de alerta: (etiqueta, color del badge, clases de la tarjeta)
ESTILOS_ALERTA = {
    "ALTO_EXITO": ("ALTO ÉXITO · ESCALAR", "green", "bg-emerald-50 border-emerald-500"),
    "BAJO_EXITO": ("BAJO ÉXITO · OPTIMIZAR", "orange", "bg-amber-50 border-amber-500"),
    "CUOTA_VENCIDA": ("CUOTA VENCIDA", "red", "bg-red-50 border-red-500"),
    "CUOTA_POR_VENCER": ("CUOTA POR VENCER", "orange", "bg-amber-50 border-amber-500"),
}


def construir_marco_ui(seccion_actual: str, ruta_activa: str):
    """
    Aplica la estructura geométrica del Tema 8 (UI/UX):
    - Encabezado (ui.header) con elementos identificativos y botón de menú
    - Navegación lateral (ui.left_drawer) con enlaces activos
    - Migas de pan (breadcrumbs) para orientación espacial del usuario
    - Pie de página (ui.footer) con información institucional y versión
    """
    # Escala global de fuente (20px) y alto contraste para lectura desde el fondo del aula
    ui.add_head_html(
        """
        <style>
            html {
                font-size: 20px !important;
                color: #090d16 !important;
            }
            .q-table th, .q-table td {
                font-size: 1rem !important;
                color: #090d16 !important;
            }
            .q-field__native, .q-field__label, .q-btn {
                font-size: 1rem !important;
            }
            .q-field__label {
                color: #1e3a8a !important;
                font-weight: 600 !important;
            }
        </style>
        """
    )

    ui.colors(
        primary="#1e3a8a",
        secondary="#0f766e",
        accent="#f59e0b",
        positive="#16a34a",
        negative="#dc2626",
    )

    # 1. ENCABEZADO (Elementos de identificación + control de navegación)
    with ui.header(elevated=True).classes("bg-blue-950 text-white items-center justify-between px-4 py-2"):
        with ui.row().classes("items-center gap-3"):
            ui.button(on_click=lambda: left_drawer.toggle(), icon="menu").props("flat round color=white")
            ui.icon("fitness_center", size="32px").classes("text-amber-400")
            ui.label("GymManager UAX").classes("text-xl font-bold tracking-wide leading-tight")

        with ui.row().classes("items-center gap-3"):
            alertas_pend = len(dm.listar_alertas_activas())
            ui.badge(f"{alertas_pend} Alertas", color="amber" if alertas_pend else "green").props(
                'text-color="black"' if alertas_pend else 'text-color="white"'
            ).classes("text-base font-bold px-3 py-1")
            lbl_hilo = ui.badge("Monitor: Activo", color="teal").classes("text-sm px-3 py-1 hidden sm:inline-flex")

    # 2. NAVEGACIÓN LATERAL (ui.left_drawer)
    with ui.left_drawer(fixed=False).props("width=300").classes("bg-slate-50 border-r border-slate-200 p-4") as left_drawer:
        ui.label("MENÚ PRINCIPAL").classes("text-sm font-bold text-blue-950 tracking-wider mb-3")
        enlaces = [
            ("Panel y Alertas", "/", "analytics"),
            ("Socios y Cuotas", "/socios", "groups"),
            ("Entrenadores", "/entrenadores", "sports"),
            ("Rutinas y Clases", "/actividades", "event_available"),
            ("Control de Asistencias", "/asistencias", "how_to_reg"),
        ]
        for texto, ruta, icono in enlaces:
            activo = ruta == ruta_activa
            estilo_btn = (
                "w-full justify-start mb-1 bg-blue-900 text-white font-semibold"
                if activo
                else "w-full justify-start mb-1 text-slate-950 font-medium hover:bg-slate-200"
            )
            ui.button(texto, icon=icono, on_click=lambda r=ruta: ui.navigate.to(r)).props("flat no-caps").classes(
                estilo_btn
            )

        ui.separator().classes("my-4")
        ui.label("ESTADO DEL SISTEMA").classes("text-sm font-bold text-blue-950 tracking-wider mb-2")
        ui.label("• Hilo auditor cada 15s").classes("text-sm font-medium text-slate-950")
        ui.label("• Persistencia SQLite activa").classes("text-sm font-medium text-slate-950")

    # 3. PIE DE PÁGINA (Elementos de identificación: copyright y versión)
    with ui.footer().classes("bg-slate-900 text-white text-sm px-6 py-2 justify-between items-center"):
        ui.label("© 2026 GymManager UAX · Universidad Alfonso X el Sabio (DOO)")
        ui.label("Versión 1.0 · Arquitectura Modular NiceGUI")

    # 4. MIGAS DE PAN (Breadcrumbs) en la cabecera del área de contenido
    with ui.row().classes("w-full max-w-7xl mx-auto px-4 pt-3 pb-1 items-center gap-1 text-sm text-slate-950"):
        ui.icon("home", size="20px").classes("text-blue-900")
        ui.link("Inicio", "/").classes("text-blue-900 font-semibold no-underline hover:underline")
        ui.label(">").classes("font-bold text-slate-950")
        ui.label(seccion_actual).classes("font-bold text-slate-950")

    return lbl_hilo


# ==============================================================================
# PÁGINA 1: DASHBOARD, GRÁFICAS, ALERTAS DE ÉXITO Y MEJORAS SEGÚN DATOS
# ==============================================================================
@ui.page("/")
def pagina_dashboard():
    lbl_hilo = construir_marco_ui("Panel de Control y Alertas Inteligentes", "/")

    with ui.column().classes("w-full max-w-7xl mx-auto p-4 gap-5"):
        kpi_grid = ui.element("div").classes("grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4 w-full")

        with ui.element("div").classes("grid grid-cols-1 lg:grid-cols-3 gap-6 w-full"):
            # Columna izquierda (2/3): Alertas de Bajo / Alto Éxito y Mejoras
            with ui.card().classes("p-4 shadow-sm lg:col-span-2"):
                with ui.row().classes("w-full items-center justify-between mb-3"):
                    with ui.row().classes("items-center gap-2"):
                        ui.icon("notifications_active", color="primary", size="30px")
                        ui.label("Alertas de Rendimiento (Bajo / Alto Éxito)").classes("text-xl font-bold text-slate-950")
                    ui.button(
                        "Analizar Ahora",
                        icon="refresh",
                        on_click=lambda: (dm.analizar_rendimiento_servicios(), actualizar_dashboard()),
                    ).props("outline size=md")

                alertas_box = ui.column().classes("w-full gap-3")

            # Columna derecha (1/3): Gráfico ECharts de Ocupación y Satisfacción
            with ui.card().classes("p-4 shadow-sm"):
                ui.label("Ocupación vs. Valoración").classes("text-xl font-bold text-slate-950 mb-1")
                ui.label("Comparativa en tiempo real por actividad").classes("text-base font-medium text-blue-950 mb-2")
                chart_box = ui.column().classes("w-full")

        # Historial de mejoras aplicadas
        with ui.card().classes("w-full p-4 shadow-sm"):
            ui.label("Auditoría de Mejoras Implementadas según Datos").classes("text-lg font-bold text-slate-950 mb-2")
            historial_box = ui.column().classes("w-full gap-2")

    def ejecutar_mejora(alerta_id: int):
        try:
            detalle = dm.aplicar_mejora_servicio(alerta_id)
            ui.notify(f"Mejora aplicada en base de datos: {detalle}", type="positive", position="top-right")
        except GimnasioException as err:
            ui.notify(str(err), type="negative")
        except sqlite3.Error:
            ui.notify(MSG_ERROR_BD, type="negative")
        actualizar_dashboard()

    def posponer(alerta_id: int):
        try:
            dm.posponer_alerta(alerta_id)
            ui.notify("Alerta pospuesta: se observarán más datos antes de volver a avisar.", type="info")
        except GimnasioException as err:
            ui.notify(str(err), type="negative")
        except sqlite3.Error:
            ui.notify(MSG_ERROR_BD, type="negative")
        actualizar_dashboard()

    def actualizar_dashboard():
        metricas = dm.obtener_metricas_generales()
        lbl_hilo.set_text(
            f"Monitor: Ciclo #{dm.monitor_thread.ciclos_completados} ({dm.monitor_thread.ultima_ejecucion})"
        )

        # KPIs
        kpi_grid.clear()
        with kpi_grid:
            tarjetas = [
                ("Socios Activos", f"{metricas['socios_activos']} / {metricas['socios_totales']}", "groups", "blue-800"),
                ("Ingresos Mensuales", f"{metricas['ingresos_mensuales']:.2f} €", "payments", "emerald-600"),
                ("Entrenadores", str(metricas["entrenadores"]), "sports", "indigo-700"),
                ("Asistencias", str(metricas["asistencias"]), "check_circle", "teal-600"),
                ("Alertas Activas", str(metricas["alertas_activas"]), "warning", "amber-600"),
            ]
            for titulo, valor, icono, color in tarjetas:
                with ui.card().classes("p-4 border-l-4 border-blue-900 shadow-sm"):
                    with ui.row().classes("w-full items-center justify-between"):
                        with ui.column().classes("gap-0"):
                            ui.label(titulo).classes("text-sm uppercase font-bold text-blue-950")
                            ui.label(valor).classes("text-2xl font-bold text-slate-950")
                        ui.icon(icono, size="32px").classes(f"text-{color}")

        # Alertas
        alertas_box.clear()
        with alertas_box:
            alertas = dm.listar_alertas_activas()
            if not alertas:
                with ui.card().classes("w-full bg-emerald-50 border border-emerald-200 p-3"):
                    ui.label("Todas las actividades operan dentro de los parámetros óptimos.").classes(
                        "text-emerald-950 text-base font-semibold"
                    )
            else:
                for al in alertas:
                    etiqueta, color_badge, clase_card = ESTILOS_ALERTA.get(
                        al["tipo"], (al["tipo"], "grey", "bg-slate-50 border-slate-400")
                    )

                    with ui.card().classes(f"w-full border-l-4 {clase_card} p-3 shadow-none"):
                        with ui.row().classes("w-full items-center justify-between gap-3"):
                            with ui.column().classes("gap-1 flex-1"):
                                with ui.row().classes("items-center gap-2"):
                                    ui.badge(etiqueta, color=color_badge).classes("text-sm font-bold px-2 py-1")
                                    ui.label(al["fecha_creacion"]).classes("text-sm font-semibold text-blue-950")
                                ui.label(al["mensaje"]).classes("text-base font-bold text-slate-950")
                                ui.label(f"Recomendación: {al['recomendacion']}").classes("text-base font-medium text-slate-950")
                            if al["servicio_id"] is not None:
                                with ui.column().classes("gap-1"):
                                    ui.button(
                                        "Aplicar Mejora",
                                        icon="auto_fix_high",
                                        color="primary",
                                        on_click=lambda aid=al["id"]: ejecutar_mejora(aid),
                                    ).props("size=md")
                                    ui.button(
                                        "Posponer",
                                        icon="schedule",
                                        on_click=lambda aid=al["id"]: posponer(aid),
                                    ).props("size=md outline")
                            else:
                                ui.label("Se cierra al renovar la cuota").classes("text-sm font-semibold text-blue-950")

        # Gráfico ECharts
        servicios = dm.listar_servicios()
        chart_box.clear()
        with chart_box:
            ui.echart(
                {
                    "tooltip": {"trigger": "axis", "textStyle": {"fontSize": 16}},
                    "legend": {"data": ["Ocupación (%)", "Satisfacción (%)"], "textStyle": {"fontSize": 15, "color": "#090d16"}},
                    "xAxis": {
                        "type": "category",
                        "data": [s["nombre"][:12] for s in servicios],
                        "axisLabel": {"rotate": 20, "fontSize": 14, "color": "#090d16"},
                    },
                    "yAxis": {"type": "value", "max": 100, "axisLabel": {"fontSize": 14, "color": "#090d16"}},
                    "series": [
                        {
                            "name": "Ocupación (%)",
                            "type": "bar",
                            "data": [s["ocupacion_pct"] for s in servicios],
                            "itemStyle": {"color": "#1e3a8a"},
                        },
                        {
                            "name": "Satisfacción (%)",
                            "type": "line",
                            "data": [round(s["valoracion_media"] * 20, 1) for s in servicios],
                            "itemStyle": {"color": "#f59e0b"},
                        },
                    ],
                }
            ).classes("w-full h-72")

        # Historial de mejoras
        historial_box.clear()
        with historial_box:
            historial = dm.listar_historial_mejoras()
            if not historial:
                ui.label("No se han ejecutado mejoras automáticas todavía.").classes("text-base font-medium text-slate-950")
            else:
                for h in historial:
                    with ui.row().classes("w-full items-center gap-2 bg-slate-50 px-3 py-2 rounded border"):
                        ui.icon("verified", color="green", size="22px")
                        ui.label(f"{h['servicio_nombre']}: {h['recomendacion']}").classes("text-base font-medium text-slate-950")

    actualizar_dashboard()
    ui.timer(10.0, actualizar_dashboard)


# ==============================================================================
# PÁGINA 2: SOCIOS Y PLANES DE CUOTA (Incluye Stepper guiado y validaciones)
# ==============================================================================
@ui.page("/socios")
def pagina_socios():
    construir_marco_ui("Gestión de Socios y Cuotas", "/socios")

    with ui.column().classes("w-full max-w-7xl mx-auto p-4 gap-6"):
        with ui.element("div").classes("grid grid-cols-1 lg:grid-cols-3 gap-6 w-full"):
            # Alta guiada con ui.stepper (Tema 8 - Slide 75)
            with ui.card().classes("p-4 shadow-sm"):
                ui.label("Alta Guiada de Socio").classes("text-xl font-bold text-slate-950 mb-2")
                with ui.stepper().props("vertical").classes("w-full") as stepper:
                    with ui.step("1. Datos Personales"):
                        in_nombre = ui.input(
                            "Nombre completo",
                            placeholder="Ej. María García",
                            validation={"Mínimo 3 caracteres": lambda v: len((v or "").strip()) >= 3},
                        ).classes("w-full")
                        in_dni = ui.input(
                            "DNI / NIE",
                            placeholder="Ej. 12345678Z",
                            validation={"DNI/NIE no válido (ej. 12345678Z)": es_dni_valido},
                        ).classes("w-full")
                        in_email = ui.input(
                            "Correo electrónico",
                            placeholder="maria@correo.es",
                            validation={"Email inválido": es_email_valido},
                        ).classes("w-full")
                        in_tel = ui.input(
                            "Teléfono",
                            placeholder="600123456",
                            validation={"Entre 9 y 15 dígitos": es_telefono_valido},
                        ).classes("w-full")

                        def siguiente_paso():
                            # Lista (no generador): se validan todos los campos para mostrar todos los errores.
                            campos = [in_nombre, in_dni, in_email, in_tel]
                            if all([c.validate() for c in campos]):
                                stepper.next()
                            else:
                                ui.notify("Corrige los datos marcados antes de continuar.", type="warning")

                        with ui.stepper_navigation():
                            ui.button("Siguiente", on_click=siguiente_paso)

                    with ui.step("2. Suscripción y Cuota"):
                        sel_cuota = ui.select(options={}, label="Plan de Cuota").classes("w-full")
                        in_dias = ui.number("Días de vigencia", value=30, min=1, max=365, step=1).classes("w-full")
                        chk_activo = ui.checkbox("Activar acceso inmediato", value=True)

                        def guardar_socio():
                            try:
                                venc = (date.today() + timedelta(days=int(in_dias.value or 30))).isoformat()
                                socio = Socio(
                                    nombre=in_nombre.value,
                                    dni=in_dni.value,
                                    email=in_email.value,
                                    telefono=in_tel.value,
                                    cuota_id=sel_cuota.value,
                                    activo=chk_activo.value,
                                    fecha_vencimiento=venc,
                                )
                                dm.registrar_socio(socio)
                                ui.notify(f"Socio '{socio.nombre}' dado de alta.", type="positive")
                                in_nombre.value = in_dni.value = in_email.value = in_tel.value = ""
                                stepper.set_value("1. Datos Personales")
                                refrescar_socios()
                            except GimnasioException as err:
                                ui.notify(str(err), type="negative")
                            except sqlite3.Error:
                                ui.notify(MSG_ERROR_BD, type="negative")

                        with ui.stepper_navigation():
                            ui.button("Registrar Socio", icon="person_add", on_click=guardar_socio)
                            ui.button("Atrás", on_click=stepper.previous).props("flat")

            # Tabla paginada de socios + renovación
            with ui.card().classes("p-4 shadow-sm lg:col-span-2"):
                ui.label("Directorio de Socios").classes("text-xl font-bold text-slate-950 mb-2")
                cols_socios = [
                    {"name": "nombre", "label": "Socio", "field": "nombre", "sortable": True},
                    {"name": "dni", "label": "DNI", "field": "dni"},
                    {"name": "cuota_nombre", "label": "Plan", "field": "cuota_nombre"},
                    {"name": "fecha_vencimiento", "label": "Vencimiento", "field": "fecha_vencimiento"},
                    {"name": "estado_texto", "label": "Estado", "field": "estado_texto"},
                ]
                tabla_socios = ui.table(columns=cols_socios, rows=[], row_key="id", pagination=6).classes("w-full")

                ui.separator().classes("my-3")
                ui.label("Renovación de Cuota / Gestión de Estado").classes("text-base font-bold text-blue-950")
                with ui.row().classes("w-full items-center gap-3"):
                    sel_ren_socio = ui.select(options={}, label="Socio").classes("flex-1")
                    sel_ren_cuota = ui.select(options={}, label="Cuota").classes("flex-1")
                    in_ren_meses = ui.number("Meses", value=1, min=1, max=12).classes("w-24")

                    def renovar():
                        if not sel_ren_socio.value or not sel_ren_cuota.value:
                            ui.notify("Selecciona un socio y una cuota.", type="warning")
                            return
                        try:
                            dm.renovar_cuota_socio(
                                sel_ren_socio.value, sel_ren_cuota.value, int(in_ren_meses.value or 1)
                            )
                            ui.notify("Cuota renovada correctamente.", type="positive")
                        except GimnasioException as err:
                            ui.notify(str(err), type="negative")
                        except sqlite3.Error:
                            ui.notify(MSG_ERROR_BD, type="negative")
                        refrescar_socios()

                    def alternar_baja():
                        if not sel_ren_socio.value:
                            ui.notify("Selecciona un socio.", type="warning")
                            return
                        socio = next((s for s in dm.listar_socios() if s["id"] == sel_ren_socio.value), None)
                        if socio is None:
                            ui.notify("El socio seleccionado no existe.", type="negative")
                            return
                        nuevo_activo = not bool(socio["activo"])
                        dm.cambiar_estado_socio(socio["id"], nuevo_activo)
                        ui.notify(
                            f"{socio['nombre']}: {'reactivado' if nuevo_activo else 'baja temporal'}.",
                            type="positive",
                        )
                        refrescar_socios()

                    ui.button("Renovar", icon="autorenew", on_click=renovar)
                    ui.button("Baja / Reactivar", icon="person_off", on_click=alternar_baja).props("outline")

        # Gestión de tarifas
        with ui.card().classes("w-full p-4 shadow-sm"):
            ui.label("Planes de Cuota Disponibles").classes("text-xl font-bold text-slate-950 mb-2")
            with ui.row().classes("w-full items-end gap-3 mb-3"):
                in_c_nom = ui.input("Nombre tarifa").classes("flex-1")
                in_c_pre = ui.number("Precio (€/mes)", value=35.0, format="%.2f").classes("w-36")
                in_c_cla = ui.number("Clases/mes", value=12, min=1).classes("w-32")
                in_c_des = ui.input("Descripción").classes("flex-1")

                def crear_cuota():
                    try:
                        c = Cuota(
                            nombre=in_c_nom.value,
                            precio_mensual=float(in_c_pre.value or 0),
                            descripcion=in_c_des.value or "",
                            max_clases_mes=int(in_c_cla.value or 1),
                        )
                        dm.crear_cuota(c)
                        ui.notify(f"Tarifa '{c.nombre}' creada.", type="positive")
                        in_c_nom.value = in_c_des.value = ""
                        refrescar_socios()
                    except GimnasioException as err:
                        ui.notify(str(err), type="negative")

                ui.button("Añadir Cuota", icon="add", on_click=crear_cuota)

            cols_cuotas = [
                {"name": "nombre", "label": "Tarifa", "field": "nombre"},
                {"name": "precio_mensual", "label": "Precio (€)", "field": "precio_mensual"},
                {"name": "max_clases_mes", "label": "Clases/Mes", "field": "max_clases_mes"},
                {"name": "descripcion", "label": "Descripción", "field": "descripcion"},
            ]
            tabla_cuotas = ui.table(columns=cols_cuotas, rows=[], row_key="id", pagination=5).classes("w-full")

    def refrescar_socios():
        cuotas = dm.listar_cuotas()
        socios = dm.listar_socios()
        tabla_cuotas.rows = cuotas
        tabla_socios.rows = socios
        opts_c = {c["id"]: f"{c['nombre']} ({c['precio_mensual']:.2f} €)" for c in cuotas}
        sel_cuota.options = opts_c
        sel_ren_cuota.options = opts_c
        if cuotas and not sel_cuota.value:
            sel_cuota.value = cuotas[0]["id"]
        sel_ren_socio.options = {s["id"]: f"{s['nombre']} [{s['estado_texto']}]" for s in socios}

    refrescar_socios()


# ==============================================================================
# PÁGINA 3: ENTRENADORES
# ==============================================================================
@ui.page("/entrenadores")
def pagina_entrenadores():
    construir_marco_ui("Equipo de Entrenadores", "/entrenadores")

    with ui.column().classes("w-full max-w-7xl mx-auto p-4"):
        with ui.element("div").classes("grid grid-cols-1 lg:grid-cols-3 gap-6 w-full"):
            with ui.card().classes("p-4 shadow-sm"):
                ui.label("Nuevo Entrenador").classes("text-xl font-bold text-slate-950 mb-2")
                in_nom = ui.input("Nombre completo").classes("w-full")
                in_dni = ui.input("DNI / NIE", validation={"DNI/NIE no válido": es_dni_valido}).classes("w-full")
                in_ema = ui.input("Email corporativo", validation={"Email inválido": es_email_valido}).classes(
                    "w-full"
                )
                in_tel = ui.input("Teléfono", validation={"Entre 9 y 15 dígitos": es_telefono_valido}).classes(
                    "w-full"
                )
                in_esp = ui.input("Especialidad").classes("w-full")
                in_sal = ui.number("Salario base (€)", value=1650.0, format="%.2f").classes("w-full")

                def guardar_ent():
                    try:
                        ent = Entrenador(
                            nombre=in_nom.value,
                            dni=in_dni.value,
                            email=in_ema.value,
                            telefono=in_tel.value,
                            especialidad=in_esp.value,
                            salario_base=float(in_sal.value or 0),
                        )
                        dm.registrar_entrenador(ent)
                        ui.notify(f"Entrenador '{ent.nombre}' registrado.", type="positive")
                        in_nom.value = in_dni.value = in_ema.value = in_tel.value = in_esp.value = ""
                        refrescar_ent()
                    except GimnasioException as err:
                        ui.notify(str(err), type="negative")
                    except sqlite3.Error:
                        ui.notify(MSG_ERROR_BD, type="negative")

                ui.button("Guardar Entrenador", icon="person_add", on_click=guardar_ent).classes("w-full mt-3")

            with ui.card().classes("p-4 shadow-sm lg:col-span-2"):
                ui.label("Plantilla y Retribución con Incentivos (+45 €/actividad)").classes(
                    "text-xl font-bold text-slate-950 mb-2"
                )
                cols_ent = [
                    {"name": "nombre", "label": "Entrenador", "field": "nombre"},
                    {"name": "especialidad", "label": "Especialidad", "field": "especialidad"},
                    {"name": "total_servicios", "label": "Actividades", "field": "total_servicios"},
                    {"name": "salario_base", "label": "Base (€)", "field": "salario_base"},
                    {"name": "salario_total", "label": "Total (€)", "field": "salario_total"},
                ]
                tabla_ent = ui.table(columns=cols_ent, rows=[], row_key="id", pagination=6).classes("w-full")

    def refrescar_ent():
        tabla_ent.rows = dm.listar_entrenadores()

    refrescar_ent()


# ==============================================================================
# PÁGINA 4: RUTINAS Y CLASES GRUPALES
# ==============================================================================
@ui.page("/actividades")
def pagina_actividades():
    construir_marco_ui("Rutinas y Clases Grupales", "/actividades")

    with ui.column().classes("w-full max-w-7xl mx-auto p-4"):
        with ui.element("div").classes("grid grid-cols-1 lg:grid-cols-3 gap-6 w-full"):
            with ui.card().classes("p-4 shadow-sm"):
                ui.label("Nueva Actividad").classes("text-xl font-bold text-slate-950 mb-2")
                rad_tipo = ui.radio(["Clase Grupal", "Rutina"], value="Clase Grupal").props("inline")
                in_nom = ui.input("Nombre de la actividad").classes("w-full")
                in_des = ui.input("Descripción").classes("w-full")
                in_afo = ui.number("Aforo máximo", value=12, min=1, max=100).classes("w-full")
                sel_ent = ui.select(options={}, label="Entrenador responsable").classes("w-full")

                box_clase = ui.column().classes("w-full gap-2")
                with box_clase:
                    in_hor = ui.input("Horario", value="19:00 - 20:00").classes("w-full")
                    in_sal = ui.input("Sala", value="Sala Polivalente").classes("w-full")

                box_rutina = ui.column().classes("w-full gap-2")
                with box_rutina:
                    sel_niv = ui.select(["Iniciación", "Intermedio", "Avanzado"], value="Intermedio", label="Nivel").classes(
                        "w-full"
                    )
                    in_mus = ui.input("Grupo muscular", value="Full-Body").classes("w-full")
                box_rutina.set_visibility(False)

                def cambiar_tipo():
                    es_rutina = rad_tipo.value == "Rutina"
                    box_rutina.set_visibility(es_rutina)
                    box_clase.set_visibility(not es_rutina)

                rad_tipo.on_value_change(lambda _: cambiar_tipo())

                def guardar_actividad():
                    try:
                        if rad_tipo.value == "Rutina":
                            srv = RutinaEntrenamiento(
                                nombre=in_nom.value,
                                descripcion=in_des.value or "",
                                aforo_maximo=int(in_afo.value or 10),
                                entrenador_id=sel_ent.value,
                                nivel_dificultad=sel_niv.value,
                                grupo_muscular=in_mus.value,
                            )
                        else:
                            srv = ClaseGrupal(
                                nombre=in_nom.value,
                                descripcion=in_des.value or "",
                                aforo_maximo=int(in_afo.value or 12),
                                entrenador_id=sel_ent.value,
                                horario=in_hor.value,
                                sala=in_sal.value,
                            )
                        dm.crear_servicio(srv)
                        ui.notify(f"{srv.tipo_servicio()} '{srv.nombre}' creada.", type="positive")
                        in_nom.value = in_des.value = ""
                        refrescar_act()
                    except GimnasioException as err:
                        ui.notify(str(err), type="negative")

                ui.button("Crear Actividad", icon="add_circle", on_click=guardar_actividad).classes("w-full mt-3")

            with ui.card().classes("p-4 shadow-sm lg:col-span-2"):
                ui.label("Catálogo de Servicios, Ocupación y Mejoras").classes("text-xl font-bold text-slate-950 mb-2")
                cols_srv = [
                    {"name": "tipo", "label": "Modalidad", "field": "tipo"},
                    {"name": "nombre", "label": "Actividad", "field": "nombre"},
                    {"name": "detalle_extra", "label": "Detalle", "field": "detalle_extra"},
                    {"name": "plazas_texto", "label": "Ocupación", "field": "plazas_texto"},
                    {"name": "estado_exito", "label": "Éxito", "field": "estado_exito"},
                    {"name": "mejora_aplicada", "label": "Mejora Aplicada", "field": "mejora_aplicada"},
                ]
                tabla_srv = ui.table(columns=cols_srv, rows=[], row_key="id", pagination=6).classes("w-full")

    def refrescar_act():
        ents = dm.listar_entrenadores()
        sel_ent.options = {e["id"]: f"{e['nombre']} ({e['especialidad']})" for e in ents}
        if ents and not sel_ent.value:
            sel_ent.value = ents[0]["id"]
        tabla_srv.rows = dm.listar_servicios()

    refrescar_act()


# ==============================================================================
# PÁGINA 5: CONTROL DE ASISTENCIAS (CHECK-IN)
# ==============================================================================
@ui.page("/asistencias")
def pagina_asistencias():
    construir_marco_ui("Control de Asistencias", "/asistencias")

    with ui.column().classes("w-full max-w-7xl mx-auto p-4"):
        with ui.element("div").classes("grid grid-cols-1 lg:grid-cols-3 gap-6 w-full"):
            with ui.card().classes("p-4 shadow-sm"):
                ui.label("Registrar Entrada (Check-in)").classes("text-xl font-bold text-slate-950 mb-1")
                ui.label("Comprueba cuota vigente, plazas del día, límite mensual y duplicados.").classes("text-base font-medium text-blue-950 mb-3")
                sel_soc = ui.select(options={}, label="Socio").classes("w-full")
                sel_srv = ui.select(options={}, label="Rutina o Clase Grupal").classes("w-full")
                sld_val = ui.slider(min=1, max=5, step=1, value=5).props("label-always").classes("mt-5")
                ui.label("Satisfacción de la sesión (1 a 5 estrellas)").classes("text-base font-medium text-blue-950")

                def fichar():
                    try:
                        if not sel_soc.value or not sel_srv.value:
                            ui.notify("Selecciona un socio y una actividad.", type="warning")
                            return
                        dm.registrar_asistencia(sel_soc.value, sel_srv.value, int(sld_val.value))
                        ui.notify("Asistencia registrada y métricas recalculadas.", type="positive")
                        refrescar_as()
                    except GimnasioException as err:
                        ui.notify(str(err), type="negative", position="top")
                    except sqlite3.Error:
                        ui.notify(MSG_ERROR_BD, type="negative", position="top")

                ui.button("Confirmar Asistencia", icon="login", on_click=fichar).classes("w-full mt-3")

            with ui.card().classes("p-4 shadow-sm lg:col-span-2"):
                ui.label("Registro Histórico de Asistencias").classes("text-xl font-bold text-slate-950 mb-2")
                cols_as = [
                    {"name": "fecha_hora", "label": "Fecha y Hora", "field": "fecha_hora"},
                    {"name": "socio_nombre", "label": "Socio", "field": "socio_nombre"},
                    {"name": "servicio_nombre", "label": "Actividad", "field": "servicio_nombre"},
                    {"name": "servicio_tipo", "label": "Tipo", "field": "servicio_tipo"},
                    {"name": "valoracion", "label": "Nota (1-5)", "field": "valoracion"},
                ]
                tabla_as = ui.table(columns=cols_as, rows=[], row_key="id", pagination=7).classes("w-full")

    def refrescar_as():
        socios = dm.listar_socios()
        servicios = dm.listar_servicios()
        sel_soc.options = {s["id"]: f"{s['nombre']} [{s['estado_texto']}]" for s in socios}
        sel_srv.options = {
            srv["id"]: f"{srv['nombre']} (hoy {srv['inscritos_hoy']}/{srv['aforo_maximo']} plazas)"
            for srv in servicios
        }
        tabla_as.rows = dm.listar_asistencias()

    refrescar_as()


if __name__ in {"__main__", "__mp_main__"}:
    ui.run(title="GymManager UAX - DOO", port=8080, reload=False)
