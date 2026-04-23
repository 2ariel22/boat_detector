import argparse
import time

import cv2
from ultralytics import YOLO

MODEL_NAME = "yolo11n.pt"  # Modelo ligero para tiempo real.
CONF_THRESHOLD = 0.40
IOU_THRESHOLD = 0.45
IMGSZ = 330
BOAT_LABELS = {"boat", "ship"}
PROCESS_EVERY_N_FRAMES = 3


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Deteccion local de barcos con YOLO")
    parser.add_argument(
        "--source",
        default="0",
        help='Fuente de video: "0" (webcam), ruta a .mp4 o URL RTSP/HTTP',
    )
    parser.add_argument("--conf", type=float, default=CONF_THRESHOLD, help="Umbral de confianza")
    return parser.parse_args()


def build_source(source_arg: str):
    return int(source_arg) if source_arg.isdigit() else source_arg


def main() -> None:
    args = parse_args()
    source = build_source(args.source)
    model = YOLO(MODEL_NAME)
    names = model.names

    cap = cv2.VideoCapture(source)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    if not cap.isOpened():
        raise RuntimeError(f"No se pudo abrir la fuente: {source}")

    print(f"Modelo: {MODEL_NAME}")
    print(f"Fuente: {source}")
    print("Controles: q=salir | +/- salto de frames YOLO")

    fps = 0.0
    t_last = time.time()
    frame_idx = 0
    process_every_n_frames = PROCESS_EVERY_N_FRAMES
    cached_detections = []

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                time.sleep(0.02)
                continue

            if frame_idx % process_every_n_frames == 0 or not cached_detections:
                results = model.predict(
                    source=frame,
                    conf=args.conf,
                    iou=IOU_THRESHOLD,
                    imgsz=IMGSZ,
                    verbose=False,
                )
                cached_detections = []
                boxes = results[0].boxes
                if boxes is not None:
                    for box in boxes:
                        cls_id = int(box.cls[0].item())
                        label = str(names.get(cls_id, "")).lower()
                        if label not in BOAT_LABELS:
                            continue
                        x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                        conf = float(box.conf[0].item())
                        cached_detections.append((x1, y1, x2, y2, conf))

            for x1, y1, x2, y2, conf in cached_detections:
                cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 230, 0), 2)
                cv2.putText(
                    frame,
                    f"barco {conf:.2f}",
                    (x1, max(24, y1 - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (0, 230, 0),
                    2,
                    cv2.LINE_AA,
                )
            boats_count = len(cached_detections)

            now = time.time()
            dt = now - t_last
            if dt > 0:
                inst = 1.0 / dt
                fps = inst if fps == 0 else (0.9 * fps + 0.1 * inst)
            t_last = now

            cv2.putText(frame, f"FPS: {fps:.1f}", (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (20, 220, 255), 2)
            cv2.putText(
                frame,
                f"Barcos detectados: {boats_count}",
                (12, 62),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (20, 220, 255),
                2,
            )
            cv2.putText(
                frame,
                f"YOLO cada {process_every_n_frames} frames",
                (12, 94),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (20, 220, 255),
                2,
            )

            cv2.imshow("YOLO local - deteccion de barcos", frame)
            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key in (ord("+"), ord("=")):
                process_every_n_frames = min(12, process_every_n_frames + 1)
                print(f"YOLO cada {process_every_n_frames} frames")
            if key in (ord("-"), ord("_")):
                process_every_n_frames = max(1, process_every_n_frames - 1)
                print(f"YOLO cada {process_every_n_frames} frames")

            frame_idx += 1
    finally:
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
