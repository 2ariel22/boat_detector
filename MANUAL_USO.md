# Manual de Usuario - Sistema de Deteccion de Barcos

## Indice
1. Introduccion
2. Requisitos del sistema
3. Instalacion
4. Configuracion inicial
5. Uso del programa
6. Modo de operacion
7. Controles de teclado
8. Solucion de problemas

---

## 1. Introduccion

Este sistema permite detectar barcos en tiempo real utilizando inteligencia artificial (YOLO). El sistema se compone de dos partes:

- **Programa principal** (`main.py`): Ejecuta en una computadora y realiza la deteccion de barcos en el video.
- **Servidor de camara** (`codeRaspy.py`): Ejecuta en una Raspberry Pi con camara y transmite el video por red.

---

## 2. Requisitos del Sistema

### Para el programa de deteccion (PC):
- Python 3.9 o superior
- Webcam integrada/externa, archivo de video, o acceso a streaming de red
- Minimo 4 GB de RAM
- GPU recomendada (NVIDIA con CUDA) para mejor rendimiento

### Para el servidor de camara (Raspberry Pi):
- Raspberry Pi 3, 4 o 5
- Camara Raspberry Pi (v1, v2 o HQ)
- Sistema operativo Raspberry Pi OS
- Conexion a la red local

---

## 3. Instalacion

### En la computadora:

1. Clone o descarga el proyecto
2. Cree un entorno virtual:
   ```bash
   python -m venv venv
   source venv/bin/activate  # Linux/Mac
   venv\Scripts\activate     # Windows
   ```

3. Instale las dependencias:
   ```bash
   pip install -r requirements.txt
   ```

4. Descargue el modelo YOLO (si no viene incluido):
   - YOLO11n: `yolo11n.pt`
   - Tambien puede usar `yolov8n.pt`

### En la Raspberry Pi:

1. Instale las dependencias del sistema:
   ```bash
   sudo apt update
   sudo apt install python3-opencv python3-picamera2 libopencv-dev
   pip install flask zeroconf
   ```

2. Configure la camara en Raspberry Pi OS:
   ```bash
   sudo raspi-config
   ```
   Vaya a: `Interface Options` > `Camera` > `Yes` > `Reboot`

---

## 4. Configuracion Inicial

### Opciones de linea de comandos:

```bash
python src/main.py [OPCIONES]
```

| Opcion | Descripcion | Predeterminado |
|--------|-------------|----------------|
| `--source` | Fuente de video: "0" (webcam), ruta a .mp4, o URL de stream | "0" |
| `--conf` | Umbral de confianza (0.0 a 1.0) | 0.40 |

### Ejemplos de uso:

**Webcam predeterminada:**
```bash
python src/main.py
```

**Camara especifica:**
```bash
python src/main.py --source 1
```

**Archivo de video:**
```bash
python src/main.py --source video.mp4
```

**Stream de red (Raspberry Pi):**
```bash
python src/main.py --source http://192.168.1.100:5000/stream
```

**Con nivel de confianza bajo (mas detections, mas falsos positivos):**
```bash
python src/main.py --conf 0.25
```

---

## 5. Uso del Programa

### Ejecutar el programa de deteccion:

1. Active el entorno virtual (si lo usa)
2. Ejecute el programa:
   ```bash
   python src/main.py
   ```

3. Se abrira una ventana con el video y las detecciones

### Ejecutar el servidor (Raspberry Pi):

1. En la Raspberry Pi, ejecute:
   ```bash
   python3 src/codeRaspy.py
   ```

2. El servidor iniciado aparecera en `http://lancha-cam.local:5000/stream`

3. Configure en la PC la direccion IP de la Raspberry Pi

---

## 6. Modo de Operacion

### Parametros de deteccion:

- **Modelo**: YOLO11n (ligero, rapido)
- **Clases detectadas**: boat, ship
- **Umbral de confianza**: 40% (configurable)
- **IOU Threshold**: 0.45 (para eliminar detecciones duplicadas)
- **Resolucion de procesamiento**: 330 pixeles

### Optimizacion de rendimiento:

El programa procesa cada N frames (predeterminado 3) para mantener un FPS alto. Las detections se reutilizan en los frames intermedios.

---

## 7. Controles de Teclado

| Tecla | Accion |
|------|-------|
| `q` | Salir del programa |
| `+` o `=` | Aumentar intervalo de procesamiento YOLO |
| `-` | Disminuir intervalo de procesamiento YOLO |

### Indicadores en pantalla:

- **FPS**: Fotogramas por segundo
- **Barcos detectados**: Numero de barcos en el frame actual
- **YOLO cada X frames**: Frecuencia de procesamiento

---

## 8. Solucion de Problemas

### No se abre la fuente de video
- Verifique que la camara este conectada
- Use `--source 0` para webcam predeterminada
- Para archivo: verifique que la ruta sea correcta

### Detecciones inexactas
- Ajuste el umbral de confianza: use un valor menor (`--conf 0.25`)
- Asegure buena iluminacion en el video

### Rendimiento bajo (FPS bajo)
- Reduzca la resolucion de procesamiento (modifique IMGSZ en el codigo)
- Reduzca el intervalo de procesamiento (tecla `-`)
- Use una computadora con GPU

### No puede conectar al stream de la Raspberry Pi
- Verifique que ambas maquinas esten en la misma red
- Use la direccion IP de la Raspberry Pi en lugar del nombre mDNS
- Verifique que el firewall permita conexiones al puerto 5000

### Error al importar ultralytics
- Reinstalar: `pip install ultralytics`
- Verificar version: `pip show ultralytics`

---

## 9. Contacto y Soporte

### Canales de Ayuda

- **GitHub Issues**: Reporte de errores y solicitudes
  `https://github.com/anomalyco/opencode/issues`

- **Correo electronico**: Consultas generales
  `soporte@ejemplo.com`

### Informacion a incluir en su reporte

Para acelerar la atencion, incluya:

1. Descripcion del problema
2. Pasos para reproducirlo
3. Mensajes de error (si aplica)
4. Sistema operativo y version de Python
5. Captura de pantalla (si es relevante)

### Como Contribuir

Si desea contribuir al proyecto:

1. Fork del repositorio
2. Cree una rama para su funcionalidad
3. Realice los cambios y pruebas
4. Envie un Pull Request

---

## 10. Licencia

Este proyecto esta bajo licencia MIT. Consulte el archivo LICENSE para mas detalles.