#!/usr/bin/env python3
"""
Warmup script untuk download EasyOCR & PaddleOCR models + test GPU.
Jalankan SEKALI sebelum menjalankan server:
    python warmup_ocr.py
"""
import time
import torch

print("=" * 50)
print("OCR Warmup (GPU) — Downloading models...")
print("=" * 50)

# Check CUDA
print(f"\n[INFO] PyTorch version: {torch.__version__}")
print(f"[INFO] CUDA available: {torch.cuda.is_available()}")
if torch.cuda.is_available():
    print(f"[INFO] GPU: {torch.cuda.get_device_name(0)}")
    print(f"[INFO] CUDA version: {torch.version.cuda}")
else:
    print("[WARN] CUDA not available — OCR will run on CPU (slower)")

# ──────────────────────────────────────────────
# EasyOCR Warmup
# ──────────────────────────────────────────────
print(f"\n{'─' * 50}")
print("1/2  EasyOCR Warmup")
print(f"{'─' * 50}")

t0 = time.time()

import easyocr
reader = easyocr.Reader(['en'], gpu=torch.cuda.is_available())

t1 = time.time()
print(f"[OK] EasyOCR initialized in {t1-t0:.1f}s")

# Test OCR with a dummy image
import numpy as np
import cv2

dummy = np.zeros((100, 200, 3), dtype=np.uint8)
cv2.putText(dummy, "19", (50, 70), cv2.FONT_HERSHEY_SIMPLEX, 2, (255, 255, 255), 3)

print("[OK] Testing EasyOCR on dummy image...")
t2 = time.time()
result = reader.readtext(dummy, allowlist='0123456789')
t3 = time.time()

print(f"[OK] EasyOCR test completed in {t3-t2:.3f}s")
print(f"[OK] EasyOCR result: {result}")

# ──────────────────────────────────────────────
# PaddleOCR Warmup
# ──────────────────────────────────────────────
print(f"\n{'─' * 50}")
print("2/2  PaddleOCR Warmup")
print(f"{'─' * 50}")

try:
    from paddleocr import PaddleOCR
    import paddle

    use_gpu = torch.cuda.is_available()

    # Set device (PaddleOCR 2.8+ tidak pakai use_gpu param)
    try:
        paddle.device.set_device('gpu' if use_gpu else 'cpu')
    except Exception:
        pass

    t4 = time.time()
    paddle_ocr = PaddleOCR(
        use_angle_cls=False,
        lang='en',
        show_log=False,
    )
    t5 = time.time()
    gpu_label = "GPU (CUDA)" if use_gpu else "CPU"
    print(f"[OK] PaddleOCR initialized in {t5-t4:.1f}s ({gpu_label})")

    # Test PaddleOCR with the same dummy image
    print("[OK] Testing PaddleOCR on dummy image...")
    t6 = time.time()
    paddle_result = paddle_ocr.ocr(dummy, cls=False)
    t7 = time.time()

    print(f"[OK] PaddleOCR test completed in {t7-t6:.3f}s")
    print(f"[OK] PaddleOCR result: {paddle_result}")

except ImportError:
    print("[SKIP] PaddleOCR not installed — pip install paddlepaddle-gpu paddleocr")
except Exception as e:
    print(f"[WARN] PaddleOCR warmup failed: {e}")

# ──────────────────────────────────────────────
# Summary
# ──────────────────────────────────────────────
total_time = time.time() - t0
print(f"\n{'=' * 50}")
print(f"TOTAL: {total_time:.1f}s")
gpu_status = "GPU (CUDA)" if torch.cuda.is_available() else "CPU"
print(f"OCR engines ready on {gpu_status}. Models are cached.")
print(f"{'=' * 50}")
