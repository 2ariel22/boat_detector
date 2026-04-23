# Documentacion Tecnica - Sistema de Deteccion de Barcos

## Indice
1. Arquitetura del sistema
2. Componentes principales
3. Modelo YOLO
4. Servidor de camara (Raspberry Pi)
5. Protocolo de comunicacion
6. Parametros y configuracion
7. Dependencias
8. Diagrama de flujo

---

## 1. Arquitetura del Sistema

El sistema sigue una arquitetura cliente-servidor:

```
┌─────────────────┐          ┌─────────────────┐
│   PC / Cliente  │          │  Raspberry Pi  │
│                 │          │    / Servidor   │
│  - YOLO (det)  │◄────────►│  - Captura cam  │
│  - Visualiz.   │  HTTP    │  - Stream MJPG  │
│  - UI overlay  │  (TCP)   │  - mDNS/Avahi   │
└─────────────────┘          └─────────────────┘
```

### Flujo de datos:

1. La Raspberry Pi captura frames de la camara con Picamera2
2. Los frames se codifican en JPEG y se transmiten via HTTP multipart
3. La PC recibe el stream via HTTP y lo decodifica con OpenCV
4. YOLO procesa los frames cada N fotogramas
5. Las detecciones se superponen en la imagen original
6. Se muestra el resultado con информа visual (FPS, conteo, etc.)

---

## 2. Componentes Principales

### 2.1 Programa de Deteccion (`src/main.py`)

**Responsabilidades:**
- Cargar el modelo YOLO
- Capturar frames de la fuente de video (webcam/archivo/stream)
- Ejecutar inferencia YOLO
- Filtrar detecciones por clase (barco, ship)
- Renderizar detecciones en la imagen
- Mostrar interfaz con overlay de informacion

**Estructura:**

```python
# Constantes principales
MODEL_NAME = "yolo11n.pt"    # Modelo YOLO11nano
CONF_THRESHOLD = 0.40        # Umbral de confianza
IOU_THRESHOLD = 0.45        # Threshold NMS
IMGSZ = 330                 # Resolucion de entrada
BOAT_LABELS = {"boat", "ship"}  # Clases a detectar
PROCESS_EVERY_N_FRAMES = 3   # Intervalo de procesamiento
```

### 2.2 Servidor de Camara (`src/codeRaspy.py`)

**Responsabilidades:**
- Inicializar la camara Raspberry Pi
- Capturar frames en un loop separado
- Codificar frames en JPEG
- Servir stream via HTTP multipart/x-mixed-replace
- Annunciar servicio via mDNS/Zeroconf

**Estructura:**

```python
# Configuracion de captura
FRAME_WIDTH = 480
FRAME_HEIGHT = 270
JPEG_QUALITY = 40

# Puertos y servicios
HTTP_PORT = 5000
DISCOVERY_PORT = 37020  # UDP para descubrimiento
SERVICE_TYPE = "_lancha-cam._tcp.local."
```

---

## 3. Modelo YOLO

### 3.1 Modelo Utilizado

Se utiliza **YOLO11n** (nano), el modelo mas ligero de la familia YOLO11:

- **Parametros**: ~2.5M
- **GFLOPS**: ~6.5
- **Precision COCO (mAP)**: ~39.5% (val)
- **Velocidad**: ~1.2ms (GPU) / ~8ms (CPU)

### 3.2 Classes Detectadas

El modelo COCO pre-entrenado incluye:

| Class ID | Nombre | Descripcion |
|---------|--------|-------------|
| 8 | boat | Barca, lancha pequena |
| 9 | ship | Barco, embarcacion grande |

### 3.3 Parametros de Inferencia

```python
results = model.predict(
    source=frame,       # Frame de entrada
    conf=0.40,         # Umbral de confianza
    iou=0.45,          # Threshold NMS
    imgsz=330,         # Tamano de entrada
    verbose=False      # Sin logs
)
```

### 3.4 Filtering de Resultados

```python
for box in results[0].boxes:
    cls_id = int(box.cls[0].item())
    label = str(names.get(cls_id, "")).lower()
    
    if label not in BOAT_LABELS:
        continue  # Ignorar otras clases
    
    # Extraer coordinates
    x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
    conf = float(box.conf[0].item())
```

---

## 4. Servidor de Camara (Raspberry Pi)

### 4.1 Configuracion de Picamera2

```python
from picamera2 import Picamera2

picam2 = Picamera2()

config = picam2.create_video_configuration(
    main={
        "format": "RGB888",
        "size": (FRAME_WIDTH, FRAME_HEIGHT)
    },
    buffer_count=2
)

picam2.configure(config)
picam2.start()
```

**Nota**: Picamera2 entrega RGB, pero OpenCV espera BGR para decodificar. Se aplica conversion:

```python
frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
```

### 4.2 Loop de Captura

```python
def capture_loop():
    global latest_jpeg, frame_seq
    
    while not stop_event.is_set():
        frame = picam2.capture_array("main")
        frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
        
        ok, buffer = cv2.imencode(
            ".jpg",
            frame,
            [int(cv2.IMWRITE_JPEG_QUALITY), JPEG_QUALITY]
        )
        
        if ok:
            latest_jpeg = buffer.tobytes()
            frame_seq += 1
```

### 4.3 Stream HTTP MJPG

El servidor usa el endpoint `/stream` con multipart/x-mixed-replace:

```python
@app.route("/stream")
def stream():
    return Response(
        mjpeg_generator(),
        mimetype="multipart/x-mixed-replace; boundary=frame"
    )
```

Formato JPEG multipart:
```
--frame
Content-Type: image/jpeg
Content-Length: [tamano]

[datos JPEG]
```

### 4.4 Servicio mDNS/Zeroconf

Anuncio del servicio en la red local:

```python
from zeroconf import Zeroconf, ServiceInfo

SERVICE_TYPE = "_lancha-cam._tcp.local."
SERVICE_NAME = "lancha-cam._lancha-cam._tcp.local."

info = ServiceInfo(
    SERVICE_TYPE,
    SERVICE_NAME,
    addresses=[socket.inet_aton(ip)],
    port=HTTP_PORT,
    properties={"path": "/stream"},
    server="lancha-cam.local."
)

zc.register_service(info)
```

---

## 5. Protocolo de Comunicacion

### 5.1 Stream de Video

| Aspecto | Detalle |
|---------|---------|
| Protocolo | HTTP |
| Formato | Motion JPEG (MJPG) |
| Endpoint | `/stream` |
| MIME type | `multipart/x-mixed-replace; boundary=frame` |
| Resolucion | 480x270 |
| Calidad JPEG | 40% |

### 5.2 Descubrimiento de Servicio (Opcional)

| Aspecto | Detalle |
|---------|---------|
| Protocolo | UDP |
| Puerto | 37020 |
| magic | `LANCHA_CAM_DISCOVER` |
| Respuesta | JSON con `{host, port, path}` |

---

## 6. Parametros y Configuracion

### 6.1 Parametros Ajustables

| Parametro | Valor predeterminado | Rango | Descripcion |
|----------|-------------------|-------|-------------|
| CONF_THRESHOLD | 0.40 | 0.1-1.0 | Umbral de confianza |
| IOU_THRESHOLD | 0.45 | 0.1-1.0 | Threshold NMS |
| IMGSZ | 330 | 160-640 | Tamano de entrada YOLO |
| PROCESS_EVERY_N_FRAMES | 3 | 1-12 | Intervalo de procesamiento |
| JPEG_QUALITY | 40 | 10-100 | Calidad del stream |

### 6.2 Parametros de Hardware

| Componente | Valor recomendado |
|-----------|-----------------|
| RAM | 4GB+ (PC), 2GB+ (RPi) |
| CPU | x86-64 (PC), ARMv7+ (RPi) |
| GPU | Opcional, mejora rendimiento |

---

## 7. Dependencias

### 7.1 PC / Cliente

```
opencv-contrib-python>=4.8,<5
numpy>=1.26.4,<2
ultralytics>=8.3.0
matplotlib==3.5.1
pandas>=2.1.0
seaborn==0.11.2
tqdm==4.63.0
```

### 7.2 Raspberry Pi

```
python3-opencv
python3-picamera2
flask
zeroconf
```

### 7.3 Instalacion de dependencias

```bash
# PC
pip install -r requirements.txt

# Raspberry Pi
sudo apt install python3-opencv python3-picamera2 libopencv-dev
pip install flask zeroconf
```

---

## 8. Diagrama de Flujo

### 8.1 Programa Principal

```
Inicio
  |
  +-- Cargar modelo YOLO
  +-- Abrir fuente de video
  +-- Loop principal:
  |    |
  |    +-- Leer frame
  |    |
  |    +-- Si (frame_idx % N == 0):
  |    |    +-- Ejecutar YOLO
  |    |    +-- Filtrar por clase "boat"/"ship"
  |    |    +-- Guardar detecciones
  |    |
  |    +-- Dibujar rectangulos
  |    +-- Mostrar overlay (FPS, conteo)
  |    +-- Mostrar ventana
  |    |
  |    +-- Si (tecla == 'q'): romper
  |
  +-- Liberar recursos
  |
Fin
```

### 8.2 Servidor Raspberry Pi

```
Inicio
  |
  +-- Inicializar Picamera2
  +-- Iniciar mDNS
  +-- Iniciar threads:
  |    |
  |    +-- Thread captura:
  |    |    +-- Loop:
  |    |         +-- Capturar frame
  |    |         +-- Convertir RGB->BGR
  |    |         +-- Codificar JPEG
  |    |         +-- Actualizar buffer
  |    |
  |    +-- Thread discovery:
  |         +-- Loop:
  |              +-- Recibir paquete UDP
  |              +-- Responder con JSON
  |
  +-- Iniciar Flask HTTP
  |
  +-- Esperar senal de cierre
  +-- Liberar recursos
  |
Fin
```

---

## 9. Consideraciones de Rendimiento

### 9.1 Optimizaciones Aplicadas

1. **Procesamiento cada N frames**: Reduce carga de CPU significativamente
2. **Buffer de 1 frame**: Minimiza latencia
3. **Thread separado para captura**: No bloquea el servidor
4. **Reuse de detecciones**: No requiere re-ejecutar YOLO en cada frame

### 9.2 Metricas Esperadas

| Configuracion | FPS aproximado |
|--------------|-------------|
| PC (CPU) | 15-25 FPS |
| PC (GPU NVIDIA) | 40-60 FPS |
| RPi 4 (stream) | 10-15 FPS |

---

## 10. Referencias

- Ultralytics YOLO: https://docs.ultralytics.com/
- Picamera2: https://dave.ellens.id.au/picamera2/
- OpenCV: https://docs.opencv.org/
- Zeroconf: https://python-zeroconf.readthedocs.io/