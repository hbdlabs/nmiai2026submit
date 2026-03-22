"""Export RT-DETR-l best.pt to ONNX format."""

from pathlib import Path

from ultralytics import RTDETR

WEIGHTS = Path(__file__).resolve().parent.parent / "runs" / "detect" / "rtdetr" / "weights" / "best.pt"
OUTPUT = Path(__file__).resolve().parent / "rtdetr.onnx"


def export() -> None:
    model = RTDETR(str(WEIGHTS))

    model.export(
        format="onnx",
        imgsz=1280,
        half=True,        # FP16 to fit in 420MB alongside YOLOv8x (262MB)
        simplify=False,   # skip onnxsim (not installed)
        opset=17,
    )

    exported = WEIGHTS.with_suffix(".onnx")
    if exported.exists():
        exported.rename(OUTPUT)
        size_mb = OUTPUT.stat().st_size / 1024 / 1024
        print(f"Exported to {OUTPUT} ({size_mb:.1f} MB)")
    else:
        print(f"Export failed — expected file at {exported}")


if __name__ == "__main__":
    if not WEIGHTS.exists():
        print(f"Weights not found at {WEIGHTS}")
        raise SystemExit(1)
    export()
