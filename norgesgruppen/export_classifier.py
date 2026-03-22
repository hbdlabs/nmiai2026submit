"""Export EfficientNet-B0 feature extractor from timm to ONNX."""

import torch
import timm
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent / "classifier.onnx"


def export() -> None:
    model = timm.create_model("efficientnet_b0", pretrained=True, num_classes=0)
    model.eval()

    dummy_input = torch.randn(1, 3, 224, 224)

    with torch.no_grad():
        test_output = model(dummy_input)
    print(f"Model output shape: {test_output.shape}")
    assert test_output.shape == (1, 1280), f"Expected (1, 1280), got {test_output.shape}"

    torch.onnx.export(
        model,
        dummy_input,
        str(OUTPUT),
        opset_version=17,
        input_names=["input"],
        output_names=["embedding"],
        dynamic_axes={
            "input": {0: "batch"},
            "embedding": {0: "batch"},
        },
    )

    size_mb = OUTPUT.stat().st_size / 1024 / 1024
    print(f"Exported to {OUTPUT} ({size_mb:.1f} MB)")


if __name__ == "__main__":
    export()
