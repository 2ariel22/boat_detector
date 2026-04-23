# =========================
# RASPBERRY PI - SERVIDOR CAMARA
# stream_server.py
# =========================

import cv2
import json
import socket
import threading
import time
from flask import Flask, Response
from picamera2 import Picamera2
from zeroconf import Zeroconf, ServiceInfo

app = Flask(__name__)

HTTP_PORT = 5000
DISCOVERY_PORT = 37020
DISCOVERY_MAGIC = b"LANCHA_CAM_DISCOVER"

SERVICE_TYPE = "_lancha-cam._tcp.local."
SERVICE_NAME = "lancha-cam._lancha-cam._tcp.local."

FRAME_WIDTH = 480
FRAME_HEIGHT = 270
JPEG_QUALITY = 40

picam2 = Picamera2()

# Picamera2 suele entregar RGB; OpenCV espera BGR al codificar/decodificar.
config = picam2.create_video_configuration(
    main={"format": "RGB888", "size": (FRAME_WIDTH, FRAME_HEIGHT)},
    buffer_count=2
)

picam2.configure(config)
picam2.start()

latest_jpeg = None
frame_seq = 0

frame_lock = threading.Lock()
frame_ready = threading.Condition(frame_lock)
stop_event = threading.Event()


def get_local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except:
        return "127.0.0.1"
    finally:
        s.close()


def capture_loop():
    global latest_jpeg, frame_seq

    while not stop_event.is_set():
        try:
            frame = picam2.capture_array("main")

            # Asegura colores correctos al codificar con OpenCV (BGR)
            frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)

            ok, buffer = cv2.imencode(
                ".jpg",
                frame,
                [int(cv2.IMWRITE_JPEG_QUALITY), JPEG_QUALITY]
            )

            if ok:
                with frame_ready:
                    latest_jpeg = buffer.tobytes()
                    frame_seq += 1
                    frame_ready.notify_all()

        except Exception as e:
            print("Error captura:", e)
            time.sleep(0.01)


def mjpeg_generator():
    last_seq = -1

    while not stop_event.is_set():
        with frame_ready:
            frame_ready.wait_for(
                lambda: frame_seq != last_seq or stop_event.is_set(),
                timeout=1.0
            )

            if stop_event.is_set():
                break

            if latest_jpeg is None:
                continue

            frame = latest_jpeg
            last_seq = frame_seq

        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n"
            b"Content-Length: " + str(len(frame)).encode() + b"\r\n\r\n" +
            frame + b"\r\n"
        )


@app.route("/stream")
def stream():
    return Response(
        mjpeg_generator(),
        mimetype="multipart/x-mixed-replace; boundary=frame"
    )


def discovery_loop():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("", DISCOVERY_PORT))
    sock.settimeout(1.0)

    while not stop_event.is_set():
        try:
            data, addr = sock.recvfrom(1024)

            if data.strip() == DISCOVERY_MAGIC:
                payload = json.dumps({
                    "host": get_local_ip(),
                    "port": HTTP_PORT,
                    "path": "/stream"
                }).encode("utf-8")

                sock.sendto(payload, addr)

        except socket.timeout:
            continue
        except:
            pass

    sock.close()


def start_mdns():
    zc = Zeroconf()

    ip = get_local_ip()

    info = ServiceInfo(
        SERVICE_TYPE,
        SERVICE_NAME,
        addresses=[socket.inet_aton(ip)],
        port=HTTP_PORT,
        properties={"path": "/stream"},
        server="lancha-cam.local."
    )

    zc.register_service(info)
    return zc, info


if __name__ == "__main__":
    zc, info = start_mdns()

    threading.Thread(target=capture_loop, daemon=True).start()
    threading.Thread(target=discovery_loop, daemon=True).start()

    try:
        app.run(host="0.0.0.0", port=HTTP_PORT, threaded=True)
    finally:
        stop_event.set()
        try:
            zc.unregister_service(info)
        except:
            pass
        zc.close()
