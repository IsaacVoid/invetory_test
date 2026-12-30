# Manual de instalación

Para instalar el Inventario de equipos en una computadora con Windows necesitas Python, conexión a internet y los cuatro pasos de este manual. Al terminar, el sistema se abre en el navegador en `http://localhost:8000`.

Cada instalación es independiente: guarda sus propios datos y solo se puede abrir desde esa misma computadora. Si lo instalas en dos equipos, tendrás dos inventarios separados. El sistema no pide contraseña, así que cualquier persona que use esa sesión de Windows puede ver y cambiar los datos.

## Antes de empezar, revisa que el equipo cumpla esto

| Requisito | Detalle |
| --- | --- |
| Sistema operativo | Windows 10 u 11 |
| Python | 3.11 o posterior; se instala en el paso 1 |
| Navegador | Chrome o Edge 123, Firefox 120, o posteriores |
| Internet | Solo para instalar; después funciona sin conexión |
| Permisos | Poder instalar aplicaciones de Microsoft Store. En un equipo de la empresa, puede hacer falta el área de TI |

No necesitas Git, una cuenta de GitHub ni un servidor de base de datos.

## Instala el sistema en cuatro pasos

Abre el menú Inicio, escribe **PowerShell** y ábrelo. Copia cada bloque, pégalo en esa ventana y presiona Enter.

**Paso 1. Instala Python.** Si `py --version` ya muestra 3.11 o posterior, pasa al paso 2.

```powershell
winget install 9NQ7512CXL7T -e --accept-package-agreements --disable-interactivity
```

Cierra PowerShell, ábrelo de nuevo y comprueba la versión. La primera vez puede tardar, porque ahí termina de descargarse Python.

```powershell
py --version
```

**Paso 2. Descarga el sistema.** Queda en la carpeta `Inventario`, dentro de tu carpeta de usuario.

```powershell
cd $HOME
Invoke-WebRequest https://github.com/IsaacVoid/invetory_test/archive/refs/heads/main.zip -OutFile inventario.zip -UseBasicParsing
Expand-Archive inventario.zip -DestinationPath .
Rename-Item invetory_test-main Inventario
Remove-Item inventario.zip
```

**Paso 3. Instala sus componentes.** Se guardan dentro de la misma carpeta y no afectan a otros programas.

```powershell
cd $HOME\Inventario
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

**Paso 4. Inicia el sistema.**

```powershell
.venv\Scripts\python app.py
```

Cuando aparezca `Running on http://127.0.0.1:8000`, abre <http://localhost:8000> en el navegador. También verás una advertencia en rojo que dice "development server"; es normal en este uso local.

La instalación quedó bien si ves esta pantalla, con el inventario vacío:

![Pantalla inicial con el inventario vacío](pantalla-inicial.png)

## Para usarlo cada día, solo inícialo

Los pasos 1 a 3 se hacen una sola vez. Después, abre PowerShell y ejecuta:

```powershell
cd $HOME\Inventario
.venv\Scripts\python app.py
```

Deja abierta la ventana de PowerShell mientras uses el sistema. Para cerrarlo, presiona Ctrl + C en esa ventana. Los datos se guardan en el momento en que registras cada cosa.

## Respalda el archivo inventory.db

Todos los equipos y mantenimientos están en un solo archivo: `inventory.db`, dentro de la carpeta `Inventario`. Si se borra y no hay copia, se pierde el inventario. Para respaldarlo, cierra el sistema y crea una copia con la fecha del día:

```powershell
cd $HOME\Inventario
Copy-Item inventory.db "inventory-$(Get-Date -Format yyyy-MM-dd).db"
```

Después guarda esa copia en otro disco o en una carpeta de red.

Para pasar el inventario a otra computadora, haz ahí los pasos 1 a 3, copia tu respaldo a la carpeta `Inventario` nueva con el nombre `inventory.db` e inicia el sistema.

## Si algo falla

| Qué ves | Qué hacer |
| --- | --- |
| `winget` no se reconoce | Instala "Python Install Manager" desde [python.org/downloads](https://www.python.org/downloads/) y sigue en `py --version` |
| `py` no se reconoce | Cierra y abre PowerShell. Si sigue igual, repite el paso 1 |
| `py --version` muestra una versión anterior a 3.11 | Ejecuta `py install 3.14` y, en el paso 3, usa `py -3.14 -m venv .venv` |
| Error al descargar en el paso 2 o 3 | Revisa la conexión. En una red de empresa, pide a TI acceso a `github.com`, `codeload.github.com`, `pypi.org` y `files.pythonhosted.org` |
| El navegador dice que no puede conectarse | Revisa que la ventana de PowerShell siga abierta y muestre `Running on` |
| Se abre otro programa, o un error dice que el puerto 8000 está en uso | Cierra el otro programa. Si no puedes, cambia `port=8000` por `port=8010` en la última línea de `app.py` y abre `http://localhost:8010` |
