import sqlite3
import threading
from datetime import date, datetime, timedelta
from typing import Any

from models import (
    AforoSuperadoError,
    AlertaSistema,
    AsistenciaDuplicadaError,
    ClaseGrupal,
    Cuota,
    EntidadDuplicadaError,
    EntidadNoEncontradaError,
    Entrenador,
    LimiteClasesError,
    RegistroAsistencia,
    RutinaEntrenamiento,
    ServicioEntrenamiento,
    Socio,
    SocioInactivoError,
    ValidacionError,
)
from ng_db import DatabaseManager

DIAS_AVISO_CUOTA = 7
# Columnas de `servicios` que se pueden actualizar desde una mejora (lista cerrada).
COLUMNAS_SERVICIO_ACTUALIZABLES = {
    "aforo_maximo",
    "horario",
    "nivel_dificultad",
    "mejora_aplicada",
    "fecha_mejora",
}


class MonitorRendimientoThread(threading.Thread):
    """Hilo en segundo plano que audita periódicamente servicios y cuotas.

    Justificación: las cuotas vencen con el paso del tiempo, sin que nadie
    pulse nada en la interfaz; el hilo detecta esos casos y genera la alerta.
    """

    def __init__(self, manager: "DataManager", intervalo_segundos: int = 15):
        super().__init__(daemon=True, name="MonitorRendimientoGym")
        self._manager = manager
        self._intervalo = intervalo_segundos
        self._parar = threading.Event()
        self.ciclos_completados = 0
        self.ultima_ejecucion = "Iniciando..."

    def run(self) -> None:
        while not self._parar.is_set():
            try:
                self._manager.ejecutar_auditoria()
                self.ciclos_completados += 1
                self.ultima_ejecucion = datetime.now().strftime("%H:%M:%S")
            except Exception as exc:  # el hilo nunca debe morir por un error puntual
                self.ultima_ejecucion = f"Error en ciclo: {exc}"
            # wait() se interrumpe al llamar a detener(); time.sleep() no.
            self._parar.wait(self._intervalo)

    def detener(self) -> None:
        self._parar.set()


class DataManager:
    """Intermediario de lógica de negocio y acceso a datos (data_manager.py)."""

    # Cada tipo de servicio sabe construirse desde una fila (sin if/else por tipo).
    TIPOS_SERVICIO = {"Rutina": RutinaEntrenamiento, "Clase Grupal": ClaseGrupal}

    def __init__(self, db: DatabaseManager):
        self._db = db
        self.monitor_thread = MonitorRendimientoThread(self, intervalo_segundos=15)
        self.ejecutar_auditoria()

    # --------------------------------------------------------------------------
    # CICLO DE VIDA DEL HILO (lo arranca/para app.py, no el constructor)
    # --------------------------------------------------------------------------

    def iniciar_monitor(self) -> None:
        if not self.monitor_thread.is_alive():
            self.monitor_thread.start()

    def detener_monitor(self) -> None:
        self.monitor_thread.detener()

    def ejecutar_auditoria(self) -> None:
        self.analizar_rendimiento_servicios()
        self.analizar_cuotas()

    # --------------------------------------------------------------------------
    # CUOTAS
    # --------------------------------------------------------------------------

    def listar_cuotas(self) -> list[dict[str, Any]]:
        return self._db.ejecutar_consulta("SELECT * FROM cuotas ORDER BY precio_mensual ASC")

    def crear_cuota(self, cuota: Cuota) -> int:
        try:
            return self._db.ejecutar_comando(
                "INSERT INTO cuotas (nombre, precio_mensual, descripcion, max_clases_mes) VALUES (?, ?, ?, ?)",
                (cuota.nombre, cuota.precio_mensual, cuota.descripcion, cuota.max_clases_mes),
            )
        except sqlite3.IntegrityError:
            raise EntidadDuplicadaError(f"Ya existe una cuota llamada '{cuota.nombre}'.")

    # --------------------------------------------------------------------------
    # SOCIOS
    # --------------------------------------------------------------------------

    def listar_socios(self) -> list[dict[str, Any]]:
        rows = self._db.ejecutar_consulta(
            """
            SELECT s.*, c.nombre AS cuota_nombre, c.precio_mensual
            FROM socios s
            JOIN cuotas c ON s.cuota_id = c.id
            ORDER BY s.id DESC
            """
        )
        for r in rows:
            # La regla de estado vive en el dominio (Socio), no se duplica aquí.
            r["estado_texto"] = Socio.calcular_estado(bool(r["activo"]), r["fecha_vencimiento"])
        return rows

    def registrar_socio(self, socio: Socio) -> int:
        try:
            return self._db.ejecutar_comando(
                """INSERT INTO socios (nombre, dni, email, telefono, cuota_id, activo, fecha_vencimiento)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    socio.nombre,
                    socio.dni,
                    socio.email,
                    socio.telefono,
                    socio.cuota_id,
                    1 if socio.activo else 0,
                    socio.fecha_vencimiento,
                ),
            )
        except sqlite3.IntegrityError as err:
            if "UNIQUE" in str(err).upper():
                raise EntidadDuplicadaError(f"Ya existe un socio registrado con el DNI {socio.dni}.")
            raise EntidadNoEncontradaError("La cuota seleccionada no existe.")

    def renovar_cuota_socio(self, socio_id: int, nueva_cuota_id: int, meses: int = 1) -> None:
        socios = self._db.ejecutar_consulta("SELECT * FROM socios WHERE id = ?", (socio_id,))
        if not socios:
            raise EntidadNoEncontradaError("El socio seleccionado no existe.")
        base_fecha = date.today()
        actual_str = socios[0]["fecha_vencimiento"]
        if actual_str >= base_fecha.isoformat():
            base_fecha = date.fromisoformat(actual_str)
        nueva_fecha = (base_fecha + timedelta(days=30 * int(meses))).isoformat()
        try:
            self._db.ejecutar_comando(
                "UPDATE socios SET cuota_id = ?, activo = 1, fecha_vencimiento = ? WHERE id = ?",
                (int(nueva_cuota_id), nueva_fecha, int(socio_id)),
            )
        except sqlite3.IntegrityError:
            raise EntidadNoEncontradaError("La cuota seleccionada no existe.")
        # Al renovar, las alertas de cuota de ese socio dejan de tener sentido.
        self._db.ejecutar_comando(
            """UPDATE alertas SET resuelta = 1, resolucion = 'AUTO'
               WHERE socio_id = ? AND resuelta = 0""",
            (int(socio_id),),
        )

    def cambiar_estado_socio(self, socio_id: int, activo: bool) -> None:
        self._db.ejecutar_comando(
            "UPDATE socios SET activo = ? WHERE id = ?",
            (1 if activo else 0, int(socio_id)),
        )
        if not activo:
            self._db.ejecutar_comando(
                "UPDATE alertas SET resuelta = 1, resolucion = 'AUTO' WHERE socio_id = ? AND resuelta = 0",
                (int(socio_id),),
            )

    # --------------------------------------------------------------------------
    # ENTRENADORES
    # --------------------------------------------------------------------------

    def listar_entrenadores(self) -> list[dict[str, Any]]:
        rows = self._db.ejecutar_consulta(
            """
            SELECT e.*, COUNT(s.id) AS total_servicios
            FROM entrenadores e
            LEFT JOIN servicios s ON s.entrenador_id = e.id
            GROUP BY e.id
            ORDER BY e.id ASC
            """
        )
        for r in rows:
            ent = Entrenador(
                r["nombre"], r["dni"], r["email"], r["telefono"], r["especialidad"], r["salario_base"], r["id"]
            )
            r["salario_total"] = ent.calcular_salario_total(r["total_servicios"])
        return rows

    def registrar_entrenador(self, entrenador: Entrenador) -> int:
        try:
            return self._db.ejecutar_comando(
                """INSERT INTO entrenadores (nombre, dni, email, telefono, especialidad, salario_base)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    entrenador.nombre,
                    entrenador.dni,
                    entrenador.email,
                    entrenador.telefono,
                    entrenador.especialidad,
                    entrenador.salario_base,
                ),
            )
        except sqlite3.IntegrityError:
            raise EntidadDuplicadaError(f"Ya existe un entrenador con DNI {entrenador.dni}.")

    # --------------------------------------------------------------------------
    # SERVICIOS (RUTINAS Y CLASES GRUPALES) + EVALUACIÓN POLIMÓRFICA
    # --------------------------------------------------------------------------

    def _construir_objeto_servicio(self, row: dict[str, Any]) -> ServicioEntrenamiento:
        return self.TIPOS_SERVICIO[row["tipo"]].desde_fila(row)

    def listar_servicios(self) -> list[dict[str, Any]]:
        hoy = date.today().isoformat()
        rows = self._db.ejecutar_consulta(
            """
            SELECT s.*,
                   e.nombre AS entrenador_nombre,
                   COUNT(a.id) AS total_asistencias,
                   COUNT(DISTINCT substr(a.fecha_hora, 1, 10)) AS dias_con_asistencia,
                   COALESCE(SUM(CASE WHEN substr(a.fecha_hora, 1, 10) = ? THEN 1 ELSE 0 END), 0) AS inscritos_hoy,
                   COALESCE(ROUND(AVG(a.valoracion), 2), 0.0) AS valoracion_media
            FROM servicios s
            JOIN entrenadores e ON s.entrenador_id = e.id
            LEFT JOIN asistencias a
                   ON a.servicio_id = s.id
                  AND (s.fecha_mejora IS NULL OR a.fecha_hora >= s.fecha_mejora)
            GROUP BY s.id
            ORDER BY s.id ASC
            """,
            (hoy,),
        )
        for r in rows:
            servicio_obj = self._construir_objeto_servicio(r)
            dias = r["dias_con_asistencia"]
            asistencia_media = r["total_asistencias"] / dias if dias else 0.0
            estado, ocupacion, recomendacion = servicio_obj.evaluar_exito(
                asistencia_media, r["valoracion_media"], r["total_asistencias"]
            )
            r["estado_exito"] = estado
            r["ocupacion_pct"] = ocupacion
            r["asistencia_media"] = round(asistencia_media, 1)
            r["recomendacion"] = recomendacion
            r["plazas_texto"] = (
                f"Hoy {r['inscritos_hoy']}/{r['aforo_maximo']} · media {ocupacion}%"
            )
            r["detalle_extra"] = servicio_obj.detalle()
        return rows

    def crear_servicio(self, servicio: ServicioEntrenamiento) -> int:
        fila = servicio.a_fila()  # cada subclase aporta sus columnas: sin isinstance
        columnas = ", ".join(fila)  # nombres de columna definidos en models.py, nunca del usuario
        marcas = ", ".join("?" for _ in fila)
        try:
            return self._db.ejecutar_comando(
                f"INSERT INTO servicios ({columnas}) VALUES ({marcas})", tuple(fila.values())
            )
        except sqlite3.IntegrityError:
            raise EntidadNoEncontradaError("El entrenador seleccionado no existe.")

    # --------------------------------------------------------------------------
    # ASISTENCIAS
    # --------------------------------------------------------------------------

    def listar_asistencias(self) -> list[dict[str, Any]]:
        return self._db.ejecutar_consulta(
            """
            SELECT a.id, a.fecha_hora, a.valoracion,
                   s.nombre AS socio_nombre, s.dni AS socio_dni,
                   srv.nombre AS servicio_nombre, srv.tipo AS servicio_tipo
            FROM asistencias a
            JOIN socios s ON a.socio_id = s.id
            JOIN servicios srv ON a.servicio_id = srv.id
            ORDER BY a.id DESC
            """
        )

    def registrar_asistencia(self, socio_id: int, servicio_id: int, valoracion: int) -> int:
        socios = self._db.ejecutar_consulta(
            """SELECT s.*, c.max_clases_mes
               FROM socios s JOIN cuotas c ON s.cuota_id = c.id
               WHERE s.id = ?""",
            (socio_id,),
        )
        if not socios:
            raise EntidadNoEncontradaError("El socio seleccionado no existe.")
        s_row = socios[0]
        socio_obj = Socio(
            s_row["nombre"],
            s_row["dni"],
            s_row["email"],
            s_row["telefono"],
            s_row["cuota_id"],
            bool(s_row["activo"]),
            s_row["fecha_vencimiento"],
            s_row["id"],
        )
        if not socio_obj.esta_al_corriente():
            raise SocioInactivoError(
                f"Acceso denegado: {socio_obj.nombre} tiene la cuota vencida o está inactivo ({socio_obj.fecha_vencimiento})."
            )

        hoy = date.today().isoformat()
        servicios = self._db.ejecutar_consulta(
            """
            SELECT srv.*, COUNT(a.id) AS inscritos_hoy
            FROM servicios srv
            LEFT JOIN asistencias a
                   ON a.servicio_id = srv.id AND substr(a.fecha_hora, 1, 10) = ?
            WHERE srv.id = ?
            GROUP BY srv.id
            """,
            (hoy, servicio_id),
        )
        if not servicios:
            raise EntidadNoEncontradaError("La actividad seleccionada no existe.")
        srv_row = servicios[0]
        if srv_row["inscritos_hoy"] >= srv_row["aforo_maximo"]:
            raise AforoSuperadoError(
                f"Aforo completo hoy en '{srv_row['nombre']}' "
                f"({srv_row['inscritos_hoy']}/{srv_row['aforo_maximo']} plazas)."
            )

        ya_hoy = self._db.ejecutar_consulta(
            """SELECT 1 FROM asistencias
               WHERE socio_id = ? AND servicio_id = ? AND substr(fecha_hora, 1, 10) = ?""",
            (socio_id, servicio_id, hoy),
        )
        if ya_hoy:
            raise AsistenciaDuplicadaError(
                f"{socio_obj.nombre} ya ha registrado su asistencia hoy en '{srv_row['nombre']}'."
            )

        este_mes = self._db.ejecutar_consulta(
            "SELECT COUNT(*) AS c FROM asistencias WHERE socio_id = ? AND substr(fecha_hora, 1, 7) = ?",
            (socio_id, hoy[:7]),
        )[0]["c"]
        if este_mes >= s_row["max_clases_mes"]:
            raise LimiteClasesError(
                f"{socio_obj.nombre} ha agotado las {s_row['max_clases_mes']} clases mensuales de su cuota."
            )

        asistencia = RegistroAsistencia(socio_id=socio_id, servicio_id=servicio_id, valoracion=valoracion)
        nuevo_id = self._db.ejecutar_comando(
            "INSERT INTO asistencias (socio_id, servicio_id, fecha_hora, valoracion) VALUES (?, ?, ?, ?)",
            (asistencia.socio_id, asistencia.servicio_id, asistencia.fecha_hora, asistencia.valoracion),
        )
        self.analizar_rendimiento_servicios()
        return nuevo_id

    # --------------------------------------------------------------------------
    # ANALÍTICA DE ÉXITO, ALERTAS E IMPLEMENTACIÓN DE MEJORAS
    # --------------------------------------------------------------------------

    def _insertar_alerta(self, alerta: AlertaSistema) -> None:
        """INSERT OR IGNORE: los índices únicos parciales impiden duplicar una alerta activa."""
        self._db.ejecutar_comando(
            """INSERT OR IGNORE INTO alertas
               (tipo, nivel, mensaje, recomendacion, servicio_id, socio_id, resuelta, fecha_creacion)
               VALUES (?, ?, ?, ?, ?, ?, 0, ?)""",
            (
                alerta.tipo,
                alerta.nivel,
                alerta.mensaje,
                alerta.recomendacion,
                alerta.servicio_id,
                alerta.socio_id,
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )

    def analizar_rendimiento_servicios(self) -> list[dict[str, Any]]:
        for srv in self.listar_servicios():
            estado = srv["estado_exito"]
            if estado not in ("BAJO", "ALTO"):  # NORMAL y OBSERVACION no generan alerta
                continue
            es_bajo = estado == "BAJO"
            self._insertar_alerta(
                AlertaSistema(
                    tipo="BAJO_EXITO" if es_bajo else "ALTO_EXITO",
                    nivel="warning" if es_bajo else "positive",
                    mensaje=(
                        f"[{srv['tipo']}] {srv['nombre']}: ocupación media {srv['ocupacion_pct']}% "
                        f"({srv['asistencia_media']}/{srv['aforo_maximo']} por sesión) · "
                        f"Nota media: {srv['valoracion_media']}/5"
                    ),
                    recomendacion=srv["recomendacion"],
                    servicio_id=srv["id"],
                )
            )
        return self.listar_alertas_activas()

    def analizar_cuotas(self) -> None:
        """Alertas dependientes del tiempo: cuotas vencidas o a punto de vencer."""
        hoy = date.today()
        limite = (hoy + timedelta(days=DIAS_AVISO_CUOTA)).isoformat()
        for s in self.listar_socios():
            if s["estado_texto"] == "Baja temporal":
                continue
            venc = s["fecha_vencimiento"]
            if venc < hoy.isoformat():
                tipo, nivel = "CUOTA_VENCIDA", "negative"
                mensaje = f"{s['nombre']}: cuota '{s['cuota_nombre']}' vencida el {venc}."
                recomendacion = "Contactar con el socio y renovar la cuota; mientras tanto no puede acceder."
                # ya no está "por vencer": está vencida
                self._db.ejecutar_comando(
                    """UPDATE alertas SET resuelta = 1, resolucion = 'AUTO'
                       WHERE socio_id = ? AND tipo = 'CUOTA_POR_VENCER' AND resuelta = 0""",
                    (s["id"],),
                )
            elif venc <= limite:
                tipo, nivel = "CUOTA_POR_VENCER", "warning"
                mensaje = f"{s['nombre']}: la cuota '{s['cuota_nombre']}' vence el {venc}."
                recomendacion = "Avisar al socio para que renueve antes del vencimiento."
            else:
                continue
            self._insertar_alerta(
                AlertaSistema(
                    tipo=tipo,
                    nivel=nivel,
                    mensaje=mensaje,
                    recomendacion=recomendacion,
                    socio_id=s["id"],
                )
            )

    def listar_alertas_activas(self) -> list[dict[str, Any]]:
        return self._db.ejecutar_consulta(
            """
            SELECT a.*, s.nombre AS servicio_nombre, s.tipo AS servicio_tipo
            FROM alertas a
            LEFT JOIN servicios s ON a.servicio_id = s.id
            WHERE a.resuelta = 0
            ORDER BY a.id DESC
            """
        )

    def listar_historial_mejoras(self) -> list[dict[str, Any]]:
        return self._db.ejecutar_consulta(
            """
            SELECT a.*, s.nombre AS servicio_nombre
            FROM alertas a
            JOIN servicios s ON a.servicio_id = s.id
            WHERE a.resuelta = 1 AND a.resolucion = 'MEJORA'
            ORDER BY a.id DESC
            LIMIT 8
            """
        )

    def _cargar_alerta_de_servicio(self, alerta_id: int) -> tuple[dict[str, Any], dict[str, Any]]:
        alertas = self._db.ejecutar_consulta("SELECT * FROM alertas WHERE id = ?", (alerta_id,))
        if not alertas:
            raise EntidadNoEncontradaError("La alerta no existe.")
        alerta = alertas[0]
        if alerta["servicio_id"] is None:
            raise ValidacionError("Esta alerta no está asociada a un servicio.")
        servicios = self._db.ejecutar_consulta("SELECT * FROM servicios WHERE id = ?", (alerta["servicio_id"],))
        if not servicios:
            raise EntidadNoEncontradaError("El servicio de la alerta ya no existe.")
        return alerta, servicios[0]

    def _actualizar_servicio(self, servicio_id: int, cambios: dict[str, Any]) -> None:
        desconocidas = set(cambios) - COLUMNAS_SERVICIO_ACTUALIZABLES
        if desconocidas:
            raise ValidacionError(f"Columnas no permitidas: {sorted(desconocidas)}")
        sets = ", ".join(f"{col} = ?" for col in cambios)
        self._db.ejecutar_comando(
            f"UPDATE servicios SET {sets} WHERE id = ?", (*cambios.values(), servicio_id)
        )

    def aplicar_mejora_servicio(self, alerta_id: int) -> str:
        """Cada servicio decide su mejora (polimorfismo); aquí solo se persiste."""
        alerta, srv_row = self._cargar_alerta_de_servicio(alerta_id)
        servicio = self._construir_objeto_servicio(srv_row)
        cambios, detalle = servicio.aplicar_mejora(alerta["tipo"])
        cambios["mejora_aplicada"] = detalle
        # Abre un periodo de observación: no se vuelve a alertar hasta tener datos nuevos.
        cambios["fecha_mejora"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self._actualizar_servicio(srv_row["id"], cambios)
        self._db.ejecutar_comando(
            "UPDATE alertas SET resuelta = 1, resolucion = 'MEJORA' WHERE id = ?", (alerta_id,)
        )
        return detalle

    def posponer_alerta(self, alerta_id: int) -> None:
        """Feedback alternativo del usuario: no aplicar mejora ahora, observar más datos."""
        alerta, srv_row = self._cargar_alerta_de_servicio(alerta_id)
        self._actualizar_servicio(
            srv_row["id"],
            {
                "mejora_aplicada": "Alerta pospuesta por el usuario (en observación)",
                "fecha_mejora": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            },
        )
        self._db.ejecutar_comando(
            "UPDATE alertas SET resuelta = 1, resolucion = 'POSPUESTA' WHERE id = ?", (alerta_id,)
        )

    def obtener_metricas_generales(self) -> dict[str, Any]:
        socios = self.listar_socios()
        activos = sum(1 for s in socios if s["estado_texto"] == "Al corriente")
        ingresos_estimados = sum(s["precio_mensual"] for s in socios if s["estado_texto"] == "Al corriente")
        entrenadores = self._db.ejecutar_consulta("SELECT COUNT(*) AS c FROM entrenadores")[0]["c"]
        servicios = self._db.ejecutar_consulta("SELECT COUNT(*) AS c FROM servicios")[0]["c"]
        asistencias = self._db.ejecutar_consulta("SELECT COUNT(*) AS c FROM asistencias")[0]["c"]
        alertas = len(self.listar_alertas_activas())
        return {
            "socios_activos": activos,
            "socios_totales": len(socios),
            "ingresos_mensuales": round(ingresos_estimados, 2),
            "entrenadores": entrenadores,
            "servicios": servicios,
            "asistencias": asistencias,
            "alertas_activas": alertas,
        }
