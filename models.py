import re
from abc import ABC, abstractmethod
from datetime import date, datetime
from typing import Any, Optional

# ==============================================================================
# VALIDADORES REUTILIZABLES (los usan los setters del dominio y la interfaz)
# ==============================================================================

_RE_DNI = re.compile(r"^[XYZ]?\d{7,8}[A-Z]$")
_RE_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_RE_TELEFONO = re.compile(r"^\+?\d{9,15}$")


def es_dni_valido(valor: Optional[str]) -> bool:
    return bool(valor) and bool(_RE_DNI.match(valor.strip().upper()))


def es_email_valido(valor: Optional[str]) -> bool:
    return bool(valor) and bool(_RE_EMAIL.match(valor.strip()))


def es_telefono_valido(valor: Optional[str]) -> bool:
    return bool(valor) and bool(_RE_TELEFONO.match(valor.replace(" ", "")))


# ==============================================================================
# JERARQUÍA DE EXCEPCIONES PERSONALIZADAS
# ==============================================================================

class GimnasioException(Exception):
    """Excepción base para todos los errores de negocio del gimnasio."""
    pass


class ValidacionError(GimnasioException):
    """Se lanza cuando los datos de entrada no cumplen las reglas de integridad."""
    pass


class SocioInactivoError(GimnasioException):
    """Se lanza cuando un socio con cuota vencida o dado de baja intenta acceder."""
    pass


class AforoSuperadoError(GimnasioException):
    """Se lanza cuando una rutina o clase grupal ha alcanzado su aforo máximo."""
    pass


class EntidadDuplicadaError(GimnasioException):
    """Se lanza cuando se intenta registrar un DNI o tarifa ya existente."""
    pass


class EntidadNoEncontradaError(GimnasioException):
    """Se lanza cuando se referencia un socio, actividad, cuota o alerta que no existe."""
    pass


class AsistenciaDuplicadaError(GimnasioException):
    """Se lanza cuando un socio ya ha fichado hoy en la misma actividad."""
    pass


class LimiteClasesError(GimnasioException):
    """Se lanza cuando el socio agota el máximo de clases mensuales de su cuota."""
    pass


# ==============================================================================
# CLASE CUOTA (Encapsulamiento)
# ==============================================================================

class Cuota:
    def __init__(
        self,
        nombre: str,
        precio_mensual: float,
        descripcion: str = "",
        max_clases_mes: int = 30,
        cuota_id: Optional[int] = None,
    ):
        self._id = cuota_id
        self.nombre = nombre
        self.precio_mensual = precio_mensual
        self.descripcion = (descripcion or "").strip()
        self.max_clases_mes = max_clases_mes

    @property
    def id(self) -> Optional[int]:
        return self._id

    @property
    def nombre(self) -> str:
        return self._nombre

    @nombre.setter
    def nombre(self, valor: str) -> None:
        if not valor or not valor.strip():
            raise ValidacionError("El nombre de la cuota no puede estar vacío.")
        self._nombre = valor.strip()

    @property
    def precio_mensual(self) -> float:
        return self._precio_mensual

    @precio_mensual.setter
    def precio_mensual(self, valor: float) -> None:
        if valor is None or float(valor) <= 0:
            raise ValidacionError("El precio mensual de la cuota debe ser mayor que 0 €.")
        self._precio_mensual = round(float(valor), 2)

    @property
    def max_clases_mes(self) -> int:
        return self._max_clases_mes

    @max_clases_mes.setter
    def max_clases_mes(self, valor: int) -> None:
        if valor is None or int(valor) <= 0:
            raise ValidacionError("El límite de clases mensuales debe ser al menos 1.")
        self._max_clases_mes = int(valor)

    def calcular_precio_con_descuento(self, porcentaje: float) -> float:
        if not (0 <= porcentaje <= 100):
            raise ValidacionError("El porcentaje de descuento debe estar entre 0 y 100.")
        return round(self._precio_mensual * (1 - porcentaje / 100), 2)


# ==============================================================================
# JERARQUÍA PERSONA (Abstracción, Herencia, Polimorfismo, Encapsulamiento)
# ==============================================================================

class Persona(ABC):
    def __init__(
        self,
        nombre: str,
        dni: str,
        email: str,
        telefono: str,
        persona_id: Optional[int] = None,
    ):
        self._id = persona_id
        self.nombre = nombre
        self.dni = dni
        self.email = email
        self.telefono = telefono

    @property
    def id(self) -> Optional[int]:
        return self._id

    @property
    def nombre(self) -> str:
        return self._nombre

    @nombre.setter
    def nombre(self, valor: str) -> None:
        if not valor or len(valor.strip()) < 3:
            raise ValidacionError("El nombre completo debe tener al menos 3 caracteres.")
        self._nombre = valor.strip()

    @property
    def dni(self) -> str:
        return self._dni

    @dni.setter
    def dni(self, valor: str) -> None:
        if not es_dni_valido(valor):
            raise ValidacionError("El DNI/NIE no es válido (ej. 12345678Z o X1234567L).")
        self._dni = valor.strip().upper()

    @property
    def email(self) -> str:
        return self._email

    @email.setter
    def email(self, valor: str) -> None:
        if not es_email_valido(valor):
            raise ValidacionError("El correo electrónico no tiene un formato válido.")
        self._email = valor.strip().lower()

    @property
    def telefono(self) -> str:
        return self._telefono

    @telefono.setter
    def telefono(self, valor: str) -> None:
        if not es_telefono_valido(valor):
            raise ValidacionError("El teléfono debe contener entre 9 y 15 dígitos.")
        self._telefono = valor.replace(" ", "")

    @abstractmethod
    def obtener_rol(self) -> str:
        pass

    @abstractmethod
    def obtener_resumen(self) -> str:
        pass


class Socio(Persona):
    def __init__(
        self,
        nombre: str,
        dni: str,
        email: str,
        telefono: str,
        cuota_id: int,
        activo: bool = True,
        fecha_vencimiento: Optional[str] = None,
        socio_id: Optional[int] = None,
    ):
        super().__init__(nombre, dni, email, telefono, socio_id)
        if not cuota_id:
            raise ValidacionError("Todo socio debe tener una cuota asignada.")
        self._cuota_id = int(cuota_id)
        self._activo = bool(activo)
        self._fecha_vencimiento = fecha_vencimiento or date.today().isoformat()

    @property
    def cuota_id(self) -> int:
        return self._cuota_id

    @property
    def activo(self) -> bool:
        return self._activo

    @property
    def fecha_vencimiento(self) -> str:
        return self._fecha_vencimiento

    @staticmethod
    def calcular_estado(activo: bool, fecha_vencimiento: str) -> str:
        """Regla única de estado, reutilizable sin construir el objeto (listados SQL)."""
        if not activo:
            return "Baja temporal"
        try:
            vigente = date.fromisoformat(fecha_vencimiento) >= date.today()
        except ValueError:
            return "Cuota vencida"
        return "Al corriente" if vigente else "Cuota vencida"

    def estado_texto(self) -> str:
        return self.calcular_estado(self._activo, self._fecha_vencimiento)

    def esta_al_corriente(self) -> bool:
        return self.estado_texto() == "Al corriente"

    def obtener_rol(self) -> str:
        return "Socio"

    def obtener_resumen(self) -> str:
        return f"{self.nombre} ({self.dni}) - {self.estado_texto()} hasta {self.fecha_vencimiento}"


class Entrenador(Persona):
    INCENTIVO_POR_SERVICIO = 45.0

    def __init__(
        self,
        nombre: str,
        dni: str,
        email: str,
        telefono: str,
        especialidad: str,
        salario_base: float,
        entrenador_id: Optional[int] = None,
    ):
        super().__init__(nombre, dni, email, telefono, entrenador_id)
        if not especialidad or not especialidad.strip():
            raise ValidacionError("La especialidad del entrenador es obligatoria.")
        if salario_base is None or float(salario_base) < 0:
            raise ValidacionError("El salario base no puede ser negativo.")
        self._especialidad = especialidad.strip()
        self._salario_base = round(float(salario_base), 2)

    @property
    def especialidad(self) -> str:
        return self._especialidad

    @property
    def salario_base(self) -> float:
        return self._salario_base

    def calcular_salario_total(self, servicios_asignados: int) -> float:
        """Salario base + incentivo por cada rutina o clase dirigida."""
        return round(self._salario_base + servicios_asignados * self.INCENTIVO_POR_SERVICIO, 2)

    def obtener_rol(self) -> str:
        return "Entrenador"

    def obtener_resumen(self) -> str:
        return f"{self.nombre} - Esp: {self.especialidad} (Base: {self.salario_base:.2f} €)"


# ==============================================================================
# JERARQUÍA SERVICIO DE ENTRENAMIENTO
# Template Method: la base fija el algoritmo de evaluación y las subclases solo
# aportan lo que cambia (textos, mejora concreta, columnas propias).
# ==============================================================================

class ServicioEntrenamiento(ABC):
    UMBRAL_BAJA_OCUPACION = 35.0
    UMBRAL_ALTA_OCUPACION = 80.0
    NOTA_BAJA = 3.0
    NOTA_ALTA = 4.0
    MUESTRA_TRAS_MEJORA = 5      # asistencias nuevas necesarias para volver a evaluar
    INCREMENTO_AFORO = 5         # lo redefine cada subclase

    def __init__(
        self,
        nombre: str,
        descripcion: str,
        aforo_maximo: int,
        entrenador_id: int,
        mejora_aplicada: str = "Sin cambios pendientes",
        servicio_id: Optional[int] = None,
        fecha_mejora: Optional[str] = None,
    ):
        self._id = servicio_id
        self.nombre = nombre
        self.descripcion = (descripcion or "").strip()
        self.aforo_maximo = aforo_maximo
        if not entrenador_id:
            raise ValidacionError("Debe asignarse un entrenador responsable.")
        self._entrenador_id = int(entrenador_id)
        self._mejora_aplicada = mejora_aplicada
        self._fecha_mejora = fecha_mejora

    @property
    def id(self) -> Optional[int]:
        return self._id

    @property
    def nombre(self) -> str:
        return self._nombre

    @nombre.setter
    def nombre(self, valor: str) -> None:
        if not valor or not valor.strip():
            raise ValidacionError("El nombre de la actividad o rutina es obligatorio.")
        self._nombre = valor.strip()

    @property
    def aforo_maximo(self) -> int:
        return self._aforo_maximo

    @aforo_maximo.setter
    def aforo_maximo(self, valor: int) -> None:
        if valor is None or int(valor) <= 0:
            raise ValidacionError("El aforo máximo debe ser superior a 0.")
        self._aforo_maximo = int(valor)

    @property
    def entrenador_id(self) -> int:
        return self._entrenador_id

    @property
    def mejora_aplicada(self) -> str:
        return self._mejora_aplicada

    @property
    def fecha_mejora(self) -> Optional[str]:
        return self._fecha_mejora

    # ---- algoritmo común (no se redefine en las subclases) ----

    def ocupacion_pct(self, asistencia_media: float) -> float:
        return round(asistencia_media / self._aforo_maximo * 100, 1)

    def en_observacion(self, total_asistencias: int) -> bool:
        """Tras aplicar una mejora se espera a tener datos nuevos antes de volver a alertar."""
        return self._fecha_mejora is not None and total_asistencias < self.MUESTRA_TRAS_MEJORA

    def evaluar_exito(
        self, asistencia_media: float, valoracion_media: float, total_asistencias: int
    ) -> tuple[str, float, str]:
        """Devuelve (estado, % ocupación media por sesión, recomendación)."""
        ocupacion = self.ocupacion_pct(asistencia_media)
        if self.en_observacion(total_asistencias):
            return (
                "OBSERVACION",
                ocupacion,
                f"Mejora aplicada: en observación hasta {self.MUESTRA_TRAS_MEJORA} asistencias nuevas.",
            )
        if ocupacion < self.UMBRAL_BAJA_OCUPACION or (
            total_asistencias > 0 and valoracion_media < self.NOTA_BAJA
        ):
            return ("BAJO", ocupacion, self._recomendacion_bajo_exito())
        if ocupacion >= self.UMBRAL_ALTA_OCUPACION and valoracion_media >= self.NOTA_ALTA:
            return ("ALTO", ocupacion, self._recomendacion_alto_exito(ocupacion))
        return ("NORMAL", ocupacion, "Rendimiento dentro de los parámetros óptimos.")

    def a_fila(self) -> dict[str, Any]:
        """Columnas de la tabla `servicios` para insertar este objeto."""
        return {
            "nombre": self._nombre,
            "descripcion": self.descripcion,
            "aforo_maximo": self._aforo_maximo,
            "entrenador_id": self._entrenador_id,
            **self._campos_especificos(),
        }

    # ---- lo que cada subclase debe aportar (polimorfismo) ----

    @abstractmethod
    def tipo_servicio(self) -> str: ...

    @abstractmethod
    def detalle(self) -> str: ...

    @abstractmethod
    def aplicar_mejora(self, tipo_alerta: str) -> tuple[dict[str, Any], str]:
        """Devuelve (columnas a actualizar, descripción de la mejora aplicada)."""

    @abstractmethod
    def _campos_especificos(self) -> dict[str, Any]: ...

    @abstractmethod
    def _recomendacion_bajo_exito(self) -> str: ...

    @abstractmethod
    def _recomendacion_alto_exito(self, ocupacion: float) -> str: ...

    def _ampliar_aforo(self) -> tuple[dict[str, Any], str]:
        nuevo = self._aforo_maximo + self.INCREMENTO_AFORO
        return (
            {"aforo_maximo": nuevo},
            f"Aforo ampliado de {self._aforo_maximo} a {nuevo} plazas por alta demanda",
        )


class RutinaEntrenamiento(ServicioEntrenamiento):
    INCREMENTO_AFORO = 5
    NIVEL_INICIACION = "Iniciación + Guiado"

    def __init__(
        self,
        nombre: str,
        descripcion: str,
        aforo_maximo: int,
        entrenador_id: int,
        nivel_dificultad: str = "Intermedio",
        grupo_muscular: str = "Full-Body",
        mejora_aplicada: str = "Sin cambios pendientes",
        servicio_id: Optional[int] = None,
        fecha_mejora: Optional[str] = None,
    ):
        super().__init__(
            nombre, descripcion, aforo_maximo, entrenador_id, mejora_aplicada, servicio_id, fecha_mejora
        )
        self._nivel_dificultad = nivel_dificultad
        self._grupo_muscular = grupo_muscular

    @classmethod
    def desde_fila(cls, row: dict[str, Any]) -> "RutinaEntrenamiento":
        return cls(
            nombre=row["nombre"],
            descripcion=row["descripcion"] or "",
            aforo_maximo=row["aforo_maximo"],
            entrenador_id=row["entrenador_id"],
            nivel_dificultad=row["nivel_dificultad"] or "Intermedio",
            grupo_muscular=row["grupo_muscular"] or "Full-Body",
            mejora_aplicada=row["mejora_aplicada"] or "Sin cambios pendientes",
            servicio_id=row["id"],
            fecha_mejora=row["fecha_mejora"],
        )

    @property
    def nivel_dificultad(self) -> str:
        return self._nivel_dificultad

    @property
    def grupo_muscular(self) -> str:
        return self._grupo_muscular

    def tipo_servicio(self) -> str:
        return "Rutina"

    def detalle(self) -> str:
        return f"{self._nivel_dificultad} · {self._grupo_muscular}"

    def _campos_especificos(self) -> dict[str, Any]:
        return {
            "tipo": "Rutina",
            "nivel_dificultad": self._nivel_dificultad,
            "grupo_muscular": self._grupo_muscular,
        }

    def _recomendacion_bajo_exito(self) -> str:
        return (
            f"Baja adherencia en rutina ({self._grupo_muscular}): "
            "adaptar a nivel Iniciación y ofrecer sesión guiada."
        )

    def _recomendacion_alto_exito(self, ocupacion: float) -> str:
        return (
            f"Alta demanda en rutina ({self._nivel_dificultad}): "
            f"ampliar cupo en +{self.INCREMENTO_AFORO} plazas y habilitar bloque avanzado."
        )

    def aplicar_mejora(self, tipo_alerta: str) -> tuple[dict[str, Any], str]:
        if tipo_alerta == "ALTO_EXITO":
            return self._ampliar_aforo()
        return (
            {"nivel_dificultad": self.NIVEL_INICIACION},
            "Adaptada a nivel Iniciación con sesión guiada gratuita",
        )


class ClaseGrupal(ServicioEntrenamiento):
    INCREMENTO_AFORO = 8
    HORARIO_PRIME = "19:00 - 20:00 (Prime)"

    def __init__(
        self,
        nombre: str,
        descripcion: str,
        aforo_maximo: int,
        entrenador_id: int,
        horario: str = "18:00 - 19:00",
        sala: str = "Sala Polivalente 1",
        mejora_aplicada: str = "Sin cambios pendientes",
        servicio_id: Optional[int] = None,
        fecha_mejora: Optional[str] = None,
    ):
        super().__init__(
            nombre, descripcion, aforo_maximo, entrenador_id, mejora_aplicada, servicio_id, fecha_mejora
        )
        self._horario = horario
        self._sala = sala

    @classmethod
    def desde_fila(cls, row: dict[str, Any]) -> "ClaseGrupal":
        return cls(
            nombre=row["nombre"],
            descripcion=row["descripcion"] or "",
            aforo_maximo=row["aforo_maximo"],
            entrenador_id=row["entrenador_id"],
            horario=row["horario"] or "18:00 - 19:00",
            sala=row["sala"] or "Sala Principal",
            mejora_aplicada=row["mejora_aplicada"] or "Sin cambios pendientes",
            servicio_id=row["id"],
            fecha_mejora=row["fecha_mejora"],
        )

    @property
    def horario(self) -> str:
        return self._horario

    @property
    def sala(self) -> str:
        return self._sala

    def tipo_servicio(self) -> str:
        return "Clase Grupal"

    def detalle(self) -> str:
        return f"{self._horario} · {self._sala}"

    def _campos_especificos(self) -> dict[str, Any]:
        return {"tipo": "Clase Grupal", "horario": self._horario, "sala": self._sala}

    def _recomendacion_bajo_exito(self) -> str:
        return (
            f"Baja asistencia en horario {self._horario}: "
            "trasladar a franja prime (19:00 - 20:00) y activar promo 2x1."
        )

    def _recomendacion_alto_exito(self, ocupacion: float) -> str:
        return (
            f"Sala {self._sala} cerca del lleno ({ocupacion}%): "
            f"ampliar aforo en +{self.INCREMENTO_AFORO} plazas y abrir turno de refuerzo."
        )

    def aplicar_mejora(self, tipo_alerta: str) -> tuple[dict[str, Any], str]:
        if tipo_alerta == "ALTO_EXITO":
            return self._ampliar_aforo()
        return (
            {"horario": self.HORARIO_PRIME},
            "Reprogramada a Horario Prime (19:00 - 20:00) + Campaña Promo 2x1",
        )


# ==============================================================================
# REGISTROS Y ALERTAS
# ==============================================================================

class RegistroAsistencia:
    def __init__(
        self,
        socio_id: int,
        servicio_id: int,
        valoracion: int = 5,
        fecha_hora: Optional[str] = None,
        asistencia_id: Optional[int] = None,
    ):
        if not (1 <= int(valoracion) <= 5):
            raise ValidacionError("La valoración debe estar comprendida entre 1 y 5.")
        self._id = asistencia_id
        self._socio_id = int(socio_id)
        self._servicio_id = int(servicio_id)
        self._valoracion = int(valoracion)
        self._fecha_hora = fecha_hora or datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    @property
    def id(self) -> Optional[int]:
        return self._id

    @property
    def socio_id(self) -> int:
        return self._socio_id

    @property
    def servicio_id(self) -> int:
        return self._servicio_id

    @property
    def valoracion(self) -> int:
        return self._valoracion

    @property
    def fecha_hora(self) -> str:
        return self._fecha_hora


class AlertaSistema:
    def __init__(
        self,
        tipo: str,
        nivel: str,
        mensaje: str,
        recomendacion: str,
        servicio_id: Optional[int] = None,
        socio_id: Optional[int] = None,
        resuelta: bool = False,
        fecha_creacion: Optional[str] = None,
        alerta_id: Optional[int] = None,
    ):
        self._id = alerta_id
        self._tipo = tipo
        self._nivel = nivel
        self._mensaje = mensaje
        self._recomendacion = recomendacion
        self._servicio_id = servicio_id
        self._socio_id = socio_id
        self._resuelta = bool(resuelta)
        self._fecha_creacion = fecha_creacion or datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    @property
    def id(self) -> Optional[int]:
        return self._id

    @property
    def tipo(self) -> str:
        return self._tipo

    @property
    def nivel(self) -> str:
        return self._nivel

    @property
    def mensaje(self) -> str:
        return self._mensaje

    @property
    def recomendacion(self) -> str:
        return self._recomendacion

    @property
    def servicio_id(self) -> Optional[int]:
        return self._servicio_id

    @property
    def socio_id(self) -> Optional[int]:
        return self._socio_id

    @property
    def resuelta(self) -> bool:
        return self._resuelta