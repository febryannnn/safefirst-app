"""Konfigurasi runtime (semua dari variabel lingkungan, lihat README_DEPLOYMENT.md bagian 12)."""
import os


def _f(name: str, default: float) -> float:
    return float(os.environ.get(name, default))


def _i(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


CLASS_NAMES = ["person", "helmet", "vest", "gloves", "goggles"]  # diverifikasi dari checkpoint
PPE_CLASSES = ["helmet", "vest", "gloves", "goggles"]

DETECTOR_NAME = "rfdetr-medium"
WEIGHTS_PATH = os.environ.get("DETECTOR_WEIGHTS", "/weights/rfdetr_medium_ep14.ckpt")
YOLO_NAME = "yolo26m"
YOLO_WEIGHTS_PATH = os.environ.get("YOLO_WEIGHTS", "/weights/yolo26m_1280.pt")
YOLO_IMGSZ = _i("YOLO_IMGSZ", 1280)  # sama dengan imgsz training
PERSON_NMS_IOU = _f("PERSON_NMS_IOU", 0.7)  # kotak person dengan IoU di atas ini dianggap kembar (1.0 = nonaktif)
CONF = _f("CONF", 0.25)  # [USULAN] 0,25; belum dituning per kelas
# [ISI] APD wajib per area belum diputuskan tim -> default helmet + vest, ubah lewat env.
REQUIRED_PPE = [x for x in os.environ.get("REQUIRED_PPE", "helmet,vest").split(",") if x]
MAX_LONG_SIDE = _i("MAX_LONG_SIDE", 1280)  # sama dengan dataset
IOA_MIN = _f("IOA_MIN", 0.5)
MIN_TRACK_FRAMES = _i("MIN_TRACK_FRAMES", 5)  # di bawah ini -> tidak_pasti (video)
SMOOTH_WINDOW = _i("SMOOTH_WINDOW", 9)  # suara mayoritas pada N frame terproses terakhir
MIN_PERSON_H = _i("MIN_PERSON_H", 40)  # px (setelah resize); lebih kecil -> tidak_pasti
PROCESS_FPS = _f("PROCESS_FPS", 12)  # target fps terproses; sisanya di-skip (stride)

# Cabang VLM (opsional, dijalankan di worker GPU terpisah; lihat modal_app.py `VlmWorker`)
VLM_ENABLED = os.environ.get("VLM_ENABLED", "0") == "1"
VLM_BACKEND = os.environ.get("VLM_BACKEND", "hf")  # hf (bf16, L4 24 GB) | hf4 (4-bit) | mock
VLM_SAMPLE_FPS = _f("VLM_SAMPLE_FPS", 1.7)  # frame yang dikirim ke VLM per detik video (3 frame = 1 keputusan)
VLM_MIN_WORKER_PX = _i("VLM_MIN_WORKER_PX", 70)  # pekerja lebih pendek -> VLM menandai tidak pasti (MIN_PERSON_H=40 milik app)

MAX_UPLOAD_MB = _i("MAX_UPLOAD_MB", 100)
MAX_DURATION_S = _i("MAX_DURATION_S", 60)  # [ISI] batas durasi video; default 60 detik demi biaya
JOB_TTL_H = _i("JOB_TTL_H", 24)


# URL preview/branch Vercel, mis. https://safefirst-app-git-main-<akun>.vercel.app
ALLOWED_ORIGIN_REGEX = os.environ.get("ALLOWED_ORIGIN_REGEX", r"https://safefirst-app(-[a-z0-9-]+)?\.vercel\.app") or None

ALLOWED_ORIGINS = [
    o.strip()
    for o in os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
    if o.strip()
]
