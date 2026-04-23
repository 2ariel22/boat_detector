import json
import socket
import time
from typing import Optional, Tuple

import cv2
import numpy as np
from ultralytics import YOLO
from zeroconf import ServiceBrowser, ServiceStateChange, Zeroconf

DISCOVERY_PORT = 37020
DISCOVERY_MAGIC = b"LANCHA_CAM_DISCOVER"

SERVICE_TYPE = "_lancha-cam._tcp.local."
SERVICE_NAME = "lancha-cam._lancha-cam._tcp.local."

DEFAULT_HTTP_PORT = 5000
DEFAULT_PATH = "/stream"
BOAT_LABELS = {"boat", "ship"}
CONF_THRESHOLD = 0.40
DEFAULT_PROCESS_EVERY_N_FRAMES = 2
YOLO_IMGSZ = 320


def enhance_image(frame_bgr: np.ndarray) -> np.ndarray:
    # Mejora local de contraste/brillo para ganar detalle en agua y casco.
    lab = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
    l = clahe.apply(l)
    enhanced = cv2.cvtColor(cv2.merge((l, a, b)), cv2.COLOR_LAB2BGR)

    # Ligero enfoque para bordes sin meter demasiado ruido.
    sharpen_kernel = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]], dtype=np.float32)
    enhanced = cv2.filter2D(enhanced, -1, sharpen_kernel)
    return enhanced


def draw_contours_overlay(frame_bgr: np.ndarray, alpha: float = 0.30) -> np.ndarray:
    gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 70, 150)
    edges_bgr = cv2.cvtColor(edges, cv2.COLOR_GRAY2BGR)

    # Contornos en cian para distinguirlos del bounding box.
    edges_bgr[:, :, 1] = np.maximum(edges_bgr[:, :, 1], edges)
    overlay = cv2.addWeighted(frame_bgr, 1.0, edges_bgr, alpha, 0)
    return overlay


def detect_and_draw_boats(model: YOLO, frame_bgr: np.ndarray) -> np.ndarray:
    out = frame_bgr.copy()
    results = model.predict(
        source=frame_bgr,
        conf=CONF_THRESHOLD,
        imgsz=YOLO_IMGSZ,
        verbose=False,
    )
    if not results:
        return out

    names = model.names
    boxes = results[0].boxes
    if boxes is None:
        return out

    for box in boxes:
        cls_id = int(box.cls[0].item())
        label = str(names.get(cls_id, "")).lower()
        if label not in BOAT_LABELS:
            continue

        x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
        conf = float(box.conf[0].item())

        cv2.rectangle(out, (x1, y1), (x2, y2), (0, 255, 0), 2)
        cv2.putText(
            out,
            f"lancha {conf:.2f}",
            (x1, max(25, y1 - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (0, 255, 0),
            2,
            cv2.LINE_AA,
        )

    return out


def _discover_via_udp(timeout_s: float = 2.0) -> Optional[Tuple[str, int, str]]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.settimeout(timeout_s)

        sock.sendto(DISCOVERY_MAGIC, ("255.255.255.255", DISCOVERY_PORT))
        data, _addr = sock.recvfrom(2048)

        payload = json.loads(data.decode("utf-8"))
        host = str(payload.get("host") or "").strip()
        port = int(payload.get("port") or DEFAULT_HTTP_PORT)
        path = str(payload.get("path") or DEFAULT_PATH)

        if not host:
            return None
        return host, port, path
    except Exception:
        return None
    finally:
        sock.close()


def _discover_via_mdns(timeout_s: float = 2.5) -> Optional[Tuple[str, int, str]]:
    zc = Zeroconf()
    found: dict = {"result": None}

    def on_change(zeroconf: Zeroconf, service_type: str, name: str, state_change: ServiceStateChange):
        if state_change is not ServiceStateChange.Added:
            return
        if name != SERVICE_NAME:
            return

        info = zeroconf.get_service_info(service_type, name, timeout=int(1000 * timeout_s))
        if not info or not info.addresses:
            return

        host = socket.inet_ntoa(info.addresses[0])
        port = int(info.port or DEFAULT_HTTP_PORT)
        props = info.properties or {}
        path = props.get(b"path", DEFAULT_PATH.encode("utf-8")).decode("utf-8", errors="ignore")

        found["result"] = (host, port, path)

    browser = ServiceBrowser(zc, SERVICE_TYPE, handlers=[on_change])
    try:
        t0 = time.time()
        while time.time() - t0 < timeout_s and found["result"] is None:
            time.sleep(0.05)
        return found["result"]
    finally:
        try:
            del browser
        except Exception:
            pass
        zc.close()


def discover_camera() -> Tuple[str, int, str]:
    result = _discover_via_mdns()
    if result:
        return result

    result = _discover_via_udp()
    if result:
        return result

    return "127.0.0.1", DEFAULT_HTTP_PORT, DEFAULT_PATH


def main():
    host, port, path = discover_camera()
    url = f"http://{host}:{port}{path}"
    model = YOLO("yolov8n.pt")

    print("Descubierto stream:", url)
    print("Controles: q=salir | c=contornos on/off | e=mejora brillo on/off | +/- salto YOLO")
    cap = cv2.VideoCapture(url)
    if not cap.isOpened():
        raise RuntimeError(f"No pude abrir el stream en {url}")
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

    enable_contours = True
    enable_enhance = True
    process_every_n_frames = DEFAULT_PROCESS_EVERY_N_FRAMES
    frame_idx = 0
    cached_processed = None
    t_last = time.time()
    fps = 0.0

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                time.sleep(0.05)
                continue

            # Fallback: algunos pipelines entregan canales invertidos.
            frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            realtime = frame.copy()

            # El procesado pesado corre cada N frames para mantener fluidez.
            if cached_processed is None or (frame_idx % process_every_n_frames == 0):
                processed = enhance_image(frame) if enable_enhance else frame.copy()
                processed = draw_contours_overlay(processed) if enable_contours else processed
                processed = detect_and_draw_boats(model, processed)
                cached_processed = processed

            # Etiquetas en cada panel.
            cv2.putText(
                realtime,
                "Tiempo real",
                (12, 28),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )
            cv2.putText(
                realtime,
                f"FPS {fps:.1f}",
                (12, 56),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )
            processed_panel = cached_processed.copy()
            cv2.putText(
                processed_panel,
                f"Procesado YOLO (cada {process_every_n_frames}f)",
                (12, 28),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )

            combined = cv2.hconcat([realtime, processed_panel])
            cv2.imshow("Video recibido (mDNS/UDP)", combined)
            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord("c"):
                enable_contours = not enable_contours
                cached_processed = None
            if key == ord("e"):
                enable_enhance = not enable_enhance
                cached_processed = None
            if key in (ord("+"), ord("=")):
                process_every_n_frames = min(12, process_every_n_frames + 1)
                print(f"YOLO cada {process_every_n_frames} frames")
            if key in (ord("-"), ord("_")):
                process_every_n_frames = max(1, process_every_n_frames - 1)
                print(f"YOLO cada {process_every_n_frames} frames")

            frame_idx += 1
            t_now = time.time()
            dt = t_now - t_last
            if dt > 0:
                inst = 1.0 / dt
                fps = (fps * 0.9) + (inst * 0.1) if fps > 0 else inst
            t_last = t_now
    finally:
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()