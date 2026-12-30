# Inventario de equipos de cómputo

Aplicación web local para dar seguimiento a computadoras y a su historial de mantenimiento. Usa Python, Flask y SQLite.

## Instalar y ejecutar

Requiere Python 3.11 o posterior. Para instalarlo en Windows paso a paso, sigue el [manual de instalación](docs/manual-de-instalacion.md).

Windows (PowerShell):

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python app.py
```

Linux o macOS:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Abre <http://localhost:8000>. La aplicación solo acepta conexiones de la misma computadora y no pide contraseña.

## Datos

Los datos se guardan en `inventory.db`, que se crea en esta carpeta al iniciar por primera vez. Para respaldarlos, cierra la aplicación y copia ese archivo. Git lo ignora.

| Tabla | Contenido |
| --- | --- |
| `computers` | Un registro por equipo. `hostname` y `service_tag` no se repiten. |
| `maintenance_records` | Fecha, agente y actividad de cada mantenimiento. |
| `maintenance_tags` | Etiquetas de cada mantenimiento. |

El historial sigue al equipo aunque cambie su hostname. Un equipo con mantenimientos registrados no se puede eliminar.

## Pruebas

```bash
python -m unittest
```

Ejecuta el comando con el Python de `.venv`.
