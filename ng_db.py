import argparse
import sqlite3
import threading
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Iterator

BASE_DIR = Path(__file__).resolve().parent


class DatabaseManager:
    """Gestor de persistencia SQLite seguro para acceso multihilo (ng_db.py)."""

    def __init__(self, db_path: str = "gimnasio.db", reiniciar: bool = False, poblar_demo: bool = True):
        ruta = Path(db_path)
        # La BD vive junto al código, no en el directorio desde el que se lance el programa.
        self._db_path = str(ruta if ruta.is_absolute() else BASE_DIR / ruta)
        self._lock = threading.RLock()
        self.inicializar_bd(reiniciar=reiniciar, poblar_demo=poblar_demo)

    def _conectar(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    @contextmanager
    def _sesion(self) -> Iterator[sqlite3.Connection]:
        """Abre, confirma (o revierte) y CIERRA la conexión.
        `with sqlite3.connect()` solo hace commit/rollback: no cierra."""
        conn = self._conectar()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def ejecutar_consulta(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        with self._lock:
            with self._sesion() as conn:
                cursor = conn.execute(sql, params)
                return [dict(row) for row in cursor.fetchall()]

    def ejecutar_comando(self, sql: str, params: tuple = ()) -> int:
        with self._lock:
            with self._sesion() as conn:
                cursor = conn.execute(sql, params)
                return cursor.lastrowid

    def inicializar_bd(self, reiniciar: bool = False, poblar_demo: bool = True) -> None:
        with self._lock:
            with self._sesion() as conn:
                if reiniciar:
                    conn.executescript(
                        """
                        DROP TABLE IF EXISTS alertas;
                        DROP TABLE IF EXISTS asistencias;
                        DROP TABLE IF EXISTS servicios;
                        DROP TABLE IF EXISTS socios;
                        DROP TABLE IF EXISTS entrenadores;
                        DROP TABLE IF EXISTS cuotas;
                        """
                    )

                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS cuotas (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        nombre TEXT NOT NULL UNIQUE,
                        precio_mensual REAL NOT NULL,
                        descripcion TEXT,
                        max_clases_mes INTEGER NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS entrenadores (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        nombre TEXT NOT NULL,
                        dni TEXT NOT NULL UNIQUE,
                        email TEXT NOT NULL,
                        telefono TEXT NOT NULL,
                        especialidad TEXT NOT NULL,
                        salario_base REAL NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS socios (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        nombre TEXT NOT NULL,
                        dni TEXT NOT NULL UNIQUE,
                        email TEXT NOT NULL,
                        telefono TEXT NOT NULL,
                        cuota_id INTEGER NOT NULL,
                        activo INTEGER NOT NULL DEFAULT 1,
                        fecha_vencimiento TEXT NOT NULL,
                        FOREIGN KEY (cuota_id) REFERENCES cuotas(id)
                    );

                    CREATE TABLE IF NOT EXISTS servicios (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        tipo TEXT NOT NULL,
                        nombre TEXT NOT NULL,
                        descripcion TEXT,
                        aforo_maximo INTEGER NOT NULL,
                        entrenador_id INTEGER NOT NULL,
                        nivel_dificultad TEXT,
                        grupo_muscular TEXT,
                        horario TEXT,
                        sala TEXT,
                        mejora_aplicada TEXT DEFAULT 'Sin cambios pendientes',
                        fecha_mejora TEXT,
                        FOREIGN KEY (entrenador_id) REFERENCES entrenadores(id)
                    );

                    CREATE TABLE IF NOT EXISTS asistencias (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        socio_id INTEGER NOT NULL,
                        servicio_id INTEGER NOT NULL,
                        fecha_hora TEXT NOT NULL,
                        valoracion INTEGER NOT NULL,
                        FOREIGN KEY (socio_id) REFERENCES socios(id),
                        FOREIGN KEY (servicio_id) REFERENCES servicios(id)
                    );

                    CREATE TABLE IF NOT EXISTS alertas (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        tipo TEXT NOT NULL,
                        nivel TEXT NOT NULL,
                        mensaje TEXT NOT NULL,
                        recomendacion TEXT NOT NULL,
                        servicio_id INTEGER,
                        socio_id INTEGER,
                        resuelta INTEGER NOT NULL DEFAULT 0,
                        resolucion TEXT,
                        fecha_creacion TEXT NOT NULL,
                        FOREIGN KEY (servicio_id) REFERENCES servicios(id),
                        FOREIGN KEY (socio_id) REFERENCES socios(id)
                    );

                    -- Una sola alerta activa por servicio/tipo y por socio/tipo:
                    -- evita duplicados aunque el hilo monitor y la interfaz coincidan.
                    CREATE UNIQUE INDEX IF NOT EXISTS ux_alerta_servicio_activa
                        ON alertas(servicio_id, tipo) WHERE resuelta = 0 AND servicio_id IS NOT NULL;
                    CREATE UNIQUE INDEX IF NOT EXISTS ux_alerta_socio_activa
                        ON alertas(socio_id, tipo) WHERE resuelta = 0 AND socio_id IS NOT NULL;
                    """
                )
            if poblar_demo:
                self.poblar_datos_iniciales()

    def poblar_datos_iniciales(self) -> None:
        """Inserta datos realistas la primera vez para demostrar analítica y alertas."""
        existe = self.ejecutar_consulta("SELECT COUNT(*) AS total FROM cuotas")
        if existe and existe[0]["total"] > 0:
            return

        # 1. Cuotas
        self.ejecutar_comando(
            "INSERT INTO cuotas (nombre, precio_mensual, descripcion, max_clases_mes) VALUES (?, ?, ?, ?)",
            ("Básica Sala", 29.90, "Acceso a sala de musculación y 4 clases al mes", 4),
        )
        self.ejecutar_comando(
            "INSERT INTO cuotas (nombre, precio_mensual, descripcion, max_clases_mes) VALUES (?, ?, ?, ?)",
            ("Premium Total", 49.90, "Acceso ilimitado a clases grupales y rutinas", 30),
        )
        self.ejecutar_comando(
            "INSERT INTO cuotas (nombre, precio_mensual, descripcion, max_clases_mes) VALUES (?, ?, ?, ?)",
            ("VIP Personal", 79.90, "Todo incluido + seguimiento personalizado semanal", 60),
        )

        # 2. Entrenadores
        self.ejecutar_comando(
            "INSERT INTO entrenadores (nombre, dni, email, telefono, especialidad, salario_base) VALUES (?, ?, ?, ?, ?, ?)",
            ("Carlos Mendoza", "12345678A", "carlos@gymuax.es", "600111222", "Fuerza e Hipertrofia", 1650.0),
        )
        self.ejecutar_comando(
            "INSERT INTO entrenadores (nombre, dni, email, telefono, especialidad, salario_base) VALUES (?, ?, ?, ?, ?, ?)",
            ("Laura Gómez", "23456789B", "laura@gymuax.es", "600333444", "HIIT y Cardio Metabólico", 1700.0),
        )
        self.ejecutar_comando(
            "INSERT INTO entrenadores (nombre, dni, email, telefono, especialidad, salario_base) VALUES (?, ?, ?, ?, ?, ?)",
            ("Elena Ruiz", "34567890C", "elena@gymuax.es", "600555666", "Pilates y Movilidad", 1600.0),
        )

        # 3. Socios (5 vigentes y 1 con cuota vencida para demostrar validación)
        vigente = (date.today() + timedelta(days=25)).isoformat()
        vencida = (date.today() - timedelta(days=5)).isoformat()

        socios_seed = [
            ("Ana Martínez", "45678901D", "ana.m@correo.es", "611000111", 2, 1, vigente),
            ("Javier López", "56789012E", "javi.l@correo.es", "611000222", 3, 1, vigente),
            ("Sofía Navarro", "67890123F", "sofia.n@correo.es", "611000333", 2, 1, vigente),
            ("Diego Torres", "78901234G", "diego.t@correo.es", "611000444", 1, 1, vigente),
            ("Lucía Fernández", "89012345H", "lucia.f@correo.es", "611000555", 3, 1, vigente),
            ("Marcos Gil (Vencido)", "90123456J", "marcos.g@correo.es", "611000666", 1, 1, vencida),
        ]
        for s in socios_seed:
            self.ejecutar_comando(
                "INSERT INTO socios (nombre, dni, email, telefono, cuota_id, activo, fecha_vencimiento) VALUES (?, ?, ?, ?, ?, ?, ?)",
                s,
            )

        # 4. Servicios (Clases Grupales y Rutinas)
        self.ejecutar_comando(
            """INSERT INTO servicios (tipo, nombre, descripcion, aforo_maximo, entrenador_id, horario, sala)
               VALUES ('Clase Grupal', ?, ?, ?, ?, ?, ?)""",
            ("HIIT Quemagrasas", "Entrenamiento interválico de alta intensidad", 10, 2, "18:30 - 19:30", "Sala Cardio Box"),
        )
        self.ejecutar_comando(
            """INSERT INTO servicios (tipo, nombre, descripcion, aforo_maximo, entrenador_id, horario, sala)
               VALUES ('Clase Grupal', ?, ?, ?, ?, ?, ?)""",
            ("Pilates Alba", "Sesión suave de control postural a primera hora", 15, 3, "07:00 - 08:00", "Sala Zen"),
        )
        self.ejecutar_comando(
            """INSERT INTO servicios (tipo, nombre, descripcion, aforo_maximo, entrenador_id, nivel_dificultad, grupo_muscular)
               VALUES ('Rutina', ?, ?, ?, ?, ?, ?)""",
            ("Hipertrofia Full-Body", "Plan de ganancia muscular 4 días/semana", 10, 1, "Intermedio", "Cuerpo Completo"),
        )
        self.ejecutar_comando(
            """INSERT INTO servicios (tipo, nombre, descripcion, aforo_maximo, entrenador_id, nivel_dificultad, grupo_muscular)
               VALUES ('Rutina', ?, ?, ?, ?, ?, ?)""",
            ("Powerlifting Competición", "Fuerza máxima en básicos con barra", 10, 1, "Avanzado", "Fuerza Máxima"),
        )

        # 5. Asistencias iniciales
        ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for i in range(9):
            self.ejecutar_comando(
                "INSERT INTO asistencias (socio_id, servicio_id, fecha_hora, valoracion) VALUES (?, ?, ?, ?)",
                ((i % 5) + 1, 1, ahora, 5 if i < 7 else 4),
            )
        self.ejecutar_comando(
            "INSERT INTO asistencias (socio_id, servicio_id, fecha_hora, valoracion) VALUES (?, ?, ?, ?)",
            (1, 2, ahora, 2),
        )
        self.ejecutar_comando(
            "INSERT INTO asistencias (socio_id, servicio_id, fecha_hora, valoracion) VALUES (?, ?, ?, ?)",
            (3, 2, ahora, 3),
        )
        for i in range(6):
            self.ejecutar_comando(
                "INSERT INTO asistencias (socio_id, servicio_id, fecha_hora, valoracion) VALUES (?, ?, ?, ?)",
                ((i % 5) + 1, 3, ahora, 4),
            )
        self.ejecutar_comando(
            "INSERT INTO asistencias (socio_id, servicio_id, fecha_hora, valoracion) VALUES (?, ?, ?, ?)",
            (2, 4, ahora, 3),
        )


# Control de ejecución por parámetros desde terminal (ej. python ng_db.py --reset --seed)
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Utilidad de inicialización de BD SQLite para GymManager UAX")
    parser.add_argument("--db", default="gimnasio.db", help="Ruta del archivo SQLite (por defecto: gimnasio.db)")
    parser.add_argument("--reset", action="store_true", help="Elimina y recrea las tablas desde cero")
    parser.add_argument("--no-seed", action="store_true", help="Inicializa las tablas vacías sin datos de ejemplo")
    args = parser.parse_args()

    db = DatabaseManager(db_path=args.db, reiniciar=args.reset, poblar_demo=not args.no_seed)
    print(f"Base de datos '{args.db}' inicializada correctamente (reset={args.reset}, demo={not args.no_seed}).")