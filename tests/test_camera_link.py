"""The camera connection must repair itself."""
import time

import numpy as np

from race.sources import CameraLink


def test_it_connects_again_after_failures_and_ended_streams():
    opened = []

    class Stream:
        def __init__(self, source, fps):
            opened.append(self)
            if len(opened) in (1, 3):                  # the car does not answer at first, and not right after the loss
                raise IOError("nobody there")

        def __iter__(self):
            for _ in range(10 if len(opened) == 2 else 10 ** 6):
                time.sleep(0.005)
                yield np.zeros((9, 16, 3), np.uint8)

        def close(self):
            self.closed = True

    cam = CameraLink("rtsp://car", open_source=Stream, retry_s=0.05)
    states, end = [], time.monotonic() + 5
    while time.monotonic() < end and not (len(opened) >= 4 and cam.state == "connected"):
        if not states or states[-1] != cam.state:
            states.append(cam.state)
        time.sleep(0.002)
    time.sleep(0.1)
    assert states[:3] == ["connecting", "connected", "lost"] and cam.state == "connected"
    assert cam.reconnects == 1 and cam.size == (16, 9) and cam.get()[1] < 0.1 and opened[1].closed
    cam.close()
    time.sleep(0.1)
    assert opened[-1].closed
