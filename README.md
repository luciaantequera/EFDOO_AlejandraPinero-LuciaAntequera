# GIMNASIO
#  GymManager UAX — Sistema Integral de Gestión de Gimnasios

**GymManager UAX** es una aplicación web modular desarrollada en **Python** para la gestión integral de un centro deportivo. El proyecto implementa principios avanzados de **Programación Orientada a Objetos (POO)**, persistencia relacional en **SQLite**, ejecución concurrente mediante **hilos en segundo plano** y una interfaz web moderna e interactiva construida con **NiceGUI**.

---

##  Características Principales

- ** Dashboard Analítico en Tiempo Real:**
  - Indicadores clave de rendimiento (KPIs): socios activos, ingresos mensuales estimados, plantilla, asistencias y alertas activas.
  - Gráfica comparativa interactiva (**Apache ECharts**) de *Ocupación (%)* vs. *Satisfacción (%)* por actividad.
  - Historial de auditoría con las mejoras aplicadas basadas en datos.
- ** Motor Inteligente de Alertas y Mejora Continua:**
  - **Hilo Auditor en Segundo Plano (`MonitorRendimientoThread`):** Analiza periódicamente (cada 15 segundos) el vencimiento de cuotas y el rendimiento de las actividades.
  - **Detección de Bajo y Alto Éxito:** Identifica actividades con baja asistencia/valoración (`< 35%` ocupación o nota `< 3.0`) o alta demanda (`≥ 80%` ocupación y nota `≥ 4.0`).
  - **Aplicación Polimórfica de Mejoras:** Permite aplicar recomendaciones automáticas con un clic (ampliación de aforo, cambio a horario *prime*, adaptación a nivel iniciación) abriendo un periodo de observación de 5 nuevas asistencias.
- ** Gestión de Socios y Tarifas:**
  - Formulario de alta guiada en dos pasos (`ui.stepper`) con validación en tiempo real de DNI/NIE, correo electrónico y teléfono.
  - Control de estado de suscripción (*Al corriente*, *Cuota vencida*, *Baja temporal*), renovaciones y creación de planes de cuota personalizados.
- ** Gestión de Entrenadores y Retribuciones:**
  - Registro de plantilla por especialidad y cálculo dinámico del salario total incluyendo incentivos (`+45,00 €` por cada rutina o clase asignada).
- ** Catálogo de Rutinas y Clases Grupales:**
  - Gestión unificada de **Clases Grupales** (horario y sala) y **Rutinas de Entrenamiento** (nivel de dificultad y grupo muscular).
- ** Control de Asistencias (*Check-in*):**
  - Verificación automática antes de permitir el acceso: vigencia de cuota, aforo máximo diario, prevención de fichajes duplicados en el mismo día y control del límite mensual de clases de la tarifa contratada.

---

##  Estructura del Proyecto

```text
EFDOO_AlejandraPinero-LuciaAntequera-main/
├── app.py              # Capa de presentación: rutas, componentes UI NiceGUI y gráficos ECharts
├── data_manager.py     # Capa de lógica de negocio, validaciones de acceso e hilo monitor
├── models.py           # Capa de dominio: clases abstractas, herencia, polimorfismo y excepciones
├── ng_db.py            # Capa de persistencia: gestor SQLite thread-safe y datos iniciales (seed)
└── README.md           # Documentación del proyecto
```

---

##  Requisitos e Instalación

### 1. Requisitos previos
- **Python 3.10** o superior.
- Dependencia principal: `nicegui` (incluye soporte integrado para ECharts).

### 2. Instalación de dependencias
Clona o descarga el repositorio, accede a la carpeta del proyecto e instala `nicegui`:

```bash
pip install nicegui
```

---

##  Ejecución de la Aplicación

### Iniciar la aplicación web
Ejecuta el punto de entrada principal:

```bash
python app.py
```

Una vez iniciado el servidor, abre tu navegador web en:
 **`http://localhost:8080`**

*(Al arrancar por primera vez, se creará automáticamente la base de datos `gimnasio.db` poblada con datos de demostración realistas para probar todas las funcionalidades y alertas).*

### Utilidad de Base de Datos por Línea de Comandos (`ng_db.py`)
Si deseas reiniciar la base de datos desde cero o crearla vacía sin datos de ejemplo, puedes ejecutar `ng_db.py` directamente:

```bash
# Reiniciar la base de datos y volver a cargar los datos de ejemplo
python ng_db.py --reset

# Crear una base de datos limpia sin datos de demostración
python ng_db.py --reset --no-seed

# Especificar una ruta personalizada para el archivo SQLite
python ng_db.py --db mi_gimnasio.db --reset
```

---

##  Conceptos de Ingeniería y POO Aplicados

- **Herencia y Clases Abstractas (`abc.ABC`):** Jerarquías `Persona` (`Socio`, `Entrenador`) y `ServicioEntrenamiento` (`RutinaEntrenamiento`, `ClaseGrupal`).
- **Polimorfismo y Patrón *Template Method*:** Evaluación uniforme del rendimiento y ejecución de mejoras específicas según el tipo de servicio sin condicionales rígidos.
- **Encapsulamiento y Validación:** Propiedades protegidas (`@property`) con validadores mediante expresiones regulares e integridad de datos garantizada por excepciones propias (`GimnasioException`).
- **Concurrencia Segura (*Thread-Safety*):** Sincronización entre el hilo de interfaz web y el hilo auditor mediante `threading.RLock`, *context managers* transaccionales e índices únicos parciales en SQLite.

---

##  Autoras

- **Alejandra Piñero**
- **Lucía Antequera**

*Proyecto desarrollado para la asignatura de Diseño Orientado a Objetos (DOO) — Universidad Alfonso X el Sabio (UAX).*
