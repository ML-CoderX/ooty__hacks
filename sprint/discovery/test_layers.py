import numpy as np
import pytest

from sprint.discovery.layers import estimated_layers


def test_overlapping_tones_have_distinct_estimated_layers():
    rate = 32000
    t = np.arange(rate * 2) / rate
    a = .3 * np.sin(2 * np.pi * 1100 * t) * ((t > .1) & (t < 1.4))
    b = .25 * np.sin(2 * np.pi * 2800 * t) * ((t > .6) & (t < 1.9))
    layers = estimated_layers(a + b, rate)
    assert len(layers) == 2
    assert all(x.shape == t.shape and np.isfinite(x).all() for x in layers)
    def power_at(x, hz):
        spectrum = np.abs(np.fft.rfft(x))
        frequencies = np.fft.rfftfreq(len(x), 1 / rate)
        return np.sum(spectrum[np.abs(frequencies - hz) < 40] ** 2)
    assert power_at(layers[0], 1100) > 10 * power_at(layers[0], 2800)
    assert power_at(layers[1], 2800) > 10 * power_at(layers[1], 1100)


def test_silence_and_short_windows_are_unusable():
    for x in (np.zeros(32000), np.ones(50)):
        with pytest.raises(ValueError):
            estimated_layers(x, 32000)
