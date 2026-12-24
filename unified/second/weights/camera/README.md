---
license: agpl-3.0
tags:
  - frigate
  - onnx
  - megadetector
  - yolov10
  - wildlife
  - object-detection
---

# MegaDetector v6 YOLOv10-c (Compact) `320x320` NHWC `uint8` FP16 ONNX (for Frigate NVR)

`MDV6-yolov10-c` (compact YOLOv10-n backbone, ~2.7M parameters, 4.8 MB FP16) exported at `320x320` (matching Frigate's minimum dynamic motion-region size), adapted to Frigate's `yolo-generic` output format, converted to FP16 (`keep_io_types=True`), and wrapped with `cast-first` NHWC `uint8` preprocessing.

Recommended for lower-power hardware (Intel N95/N100 iGPU or CPU, Jetson, or busy multi-camera setups) where `MDV6-yolov10-e` (`mgranberry/megadetector-v6-yolov10e-320-nhwc-fp16-onnx`) is too heavy.

## Graph & I/O Specification

- **Input**: `images`, shape `[1, 320, 320, 3]`, dtype `uint8` (RGB, `[0..255]`).
- **Output**: `frigate_adapter_output`, shape `[1, 7, 300]`, dtype `float32` (`[cx, cy, w, h, animal_score, person_score, car_score]` transposed to `[1, 4 + num_classes, N]`, matching Frigate's `yolo-generic` `post_process_yolo` parser).
- **Classes (`labels.txt`)**: `animal`, `person`, `car`.

## Why These Graph & Tensor Shapes?

Both the input and output intentionally differ from standard MegaDetector ONNX exports (`[1, 3, H, W]` `float32` in, `[1, 300, 6]` `xyxy/score/class` out) so Frigate can run the model directly with zero CPU preprocessing/postprocessing glue and full TensorRT/OpenVINO fusion:

1. **Baked `NHWC uint8` input (`cast-first`)**: Frigate natively produces `uint8` NHWC RGB frames. Prepending `Cast(uint8 -> float32) -> Div(255.0) -> Transpose(NHWC -> NCHW)` eliminates CPU normalization/transpose and lets TensorRT/OpenVINO fuse those ops. Casting before transposing avoids intermediate `uint8` tensors that TensorRT rejects.
2. **Adapted `[1, 7, 300]` output**: Native MegaDetector outputs `[1, 300, 6]` (`xyxy, score, class_id`). Appending the conversion to `[1, 7, 300]` inside the graph using `Equal` + `Cast` (instead of `OneHot`) lets stock Frigate's `yolo-generic` parser consume it directly while keeping the entire graph inside a single TensorRT engine.

## Measured Reference Latencies

- **Intel N95 (4-core Alder Lake-N, CPU-only)**: `16.6 ms` p50 (ONNX Runtime CPU, 4 threads) / `19.8 ms` p50 (OpenVINO CPU).
- **Intel N95 iGPU (16 EU, OpenVINO GPU)**: `21.9 ms` p50 (`16.5 ms` min, `11.3 s` compile).
- **NVIDIA GPU (TensorRT FP16)**: <2 ms.

See [`mgranberry/frigate-wildlife-onnx`](https://github.com/mgranberry/frigate-wildlife-onnx) for NVIDIA, Intel OpenVINO, AMD ROCm, and CPU setup paths.

## Files & SHA-256 Checksums

- `model.onnx` (`4.8 MB`): `621f35f0873121f3af3de9b280b3de39635270b4dcab51bd9dc20fc3a87e726f`
- `labels.txt`: `21d65004ba77117392dc1ee1e108a1a9ffc76d658a27536be3dc93a2ba676bc4`

## Frigate Configuration Snippet

Download `model.onnx` and `labels.txt` into `/config/model_cache/megadetector-v6-yolov10c-320/`:

```yaml
detectors:
  onnx:
    type: onnx

model:
  model_type: yolo-generic
  path: /config/model_cache/megadetector-v6-yolov10c-320/model.onnx
  labelmap_path: /config/model_cache/megadetector-v6-yolov10c-320/labels.txt
  width: 320
  height: 320
  input_tensor: nhwc
  input_dtype: int
  input_pixel_format: rgb
```

## Reproduction Scripts & Attributions

- **Preparation, Dockerfiles & verification scripts**: [`mgranberry/frigate-wildlife-onnx`](https://github.com/mgranberry/frigate-wildlife-onnx)
- **Upstream MegaDetector**: [`agentmorris/MegaDetector`](https://github.com/agentmorris/MegaDetector) / [SPARROW (`MDV6-yolov10-c.pt`)](https://zenodo.org/records/18177050) (`AGPL-3.0`, source SHA-256 `21ee78a2d4887128e2a4920937d3295b493f44d788d13e1a635378c16dd74ef7`)
