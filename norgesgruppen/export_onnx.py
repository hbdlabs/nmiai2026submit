"""Export YOLOv8x best.pt to ONNX format for competition submission.

ONNX avoids pickle dependency — the sandbox security scanner blocks pickle
in uploaded files, so .pt files fail. ONNX uses protobuf instead.
"""

from pathlib import Path

from ultralytics import YOLO

WEIGHTS = Path(__file__).resolve().parent.parent / "runs" / "detect" / "norgesgruppen_v2" / "weights" / "best.pt"
OUTPUT = Path(__file__).resolve().parent / "best.onnx"


def export() -> None:
    model = YOLO(str(WEIGHTS))

    model.export(
        format="onnx",
        imgsz=1280,
        half=False,       # FP32 for accuracy (model is 131MB, well under 420MB)
        simplify=True,    # optimize ONNX graph
        opset=17,         # safe for onnxruntime 1.20.0 (supports up to opset 20)
    )

    # ultralytics saves the onnx next to the .pt file — move it
    exported = WEIGHTS.with_suffix(".onnx")
    if exported.exists():
        exported.rename(OUTPUT)
        print(f"Exported to {OUTPUT}")
        print(f"Size: {OUTPUT.stat().st_size / 1024 / 1024:.1f} MB")
    else:
        print(f"Export failed — expected file at {exported}")


if __name__ == "__main__":
    if not WEIGHTS.exists():
        print(f"Weights not found at {WEIGHTS}")
        raise SystemExit(1)
    export()
