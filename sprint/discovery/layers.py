"""Deterministic spectral estimates of two foreground layers."""
import numpy as np


def estimated_layers(audio, rate):
    x = np.asarray(audio, dtype=np.float64)
    if x.ndim != 1 or rate < 4000 or len(x) < 1024 or not np.isfinite(x).all():
        raise ValueError("Window is too short or invalid.")
    if np.max(np.abs(x)) < 1e-5:
        raise ValueError("Window is silent.")
    n, hop = 1024, 256
    window = np.hanning(n)
    pad = n // 2
    padded = np.pad(x, (pad, pad + hop))
    frames = np.lib.stride_tricks.sliding_window_view(padded, n)[::hop]
    spectrum = np.fft.rfft(frames * window, axis=1).T
    magnitude = np.abs(spectrum)
    # Estimate steady energy from the quieter frames in each frequency bin.
    floor = np.percentile(magnitude, 15, axis=1, keepdims=True)
    foreground = np.maximum(magnitude - .75 * floor, 0)
    if np.linalg.norm(foreground) < 1e-8:
        raise ValueError("No foreground energy.")
    eps = 1e-12
    first = int(np.argmax(np.sum(foreground ** 2, axis=0)))
    seed = foreground[:, first]
    similarity = (seed @ foreground) / (np.linalg.norm(seed) * np.linalg.norm(foreground, axis=0) + eps)
    second = int(np.argmin(np.where(np.linalg.norm(foreground, axis=0) > np.linalg.norm(seed) * .1,
                                    similarity, np.inf)))
    w = np.maximum(foreground[:, [first, second]].copy(), eps)
    w /= np.maximum(np.linalg.norm(w, axis=0), eps)
    h = np.maximum(w.T @ foreground, eps)
    for _ in range(50):
        h *= (w.T @ foreground) / np.maximum((w.T @ w) @ h, eps)
        w *= (foreground @ h.T) / np.maximum(w @ (h @ h.T), eps)
        norms = np.maximum(np.linalg.norm(w, axis=0), eps)
        w /= norms
        h *= norms[:, None]
    energy = np.linalg.norm(w, axis=0) * np.linalg.norm(h, axis=1)
    if min(energy) < .03 * max(energy) or float(w[:, 0] @ w[:, 1]) > .97:
        raise ValueError("Two distinct components could not be estimated.")
    order = np.argsort(np.arange(w.shape[0]) @ w / np.maximum(w.sum(axis=0), eps))
    components = [w[:, k, None] * h[k, None, :] for k in order]
    total = components[0] + components[1]
    result = []
    for component in components:
        masked = spectrum * (component / np.maximum(total + .75 * floor, eps))
        frames_out = np.fft.irfft(masked.T, n=n, axis=1) * window
        out = np.zeros(len(padded))
        weights = np.zeros(len(padded))
        for i, frame in enumerate(frames_out):
            start = i * hop
            out[start:start+n] += frame
            weights[start:start+n] += window ** 2
        out /= np.maximum(weights, 1e-8)
        result.append(out[pad:pad+len(x)])
    return result
