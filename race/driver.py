"""The whole driver in one object: camera frame in, Wheel and Speed out."""
from .config import load_control, load_vision
from .control import Controller
from .vision import LaneDetector


class Driver:
    def __init__(self, cfg_path=None, fps=25.0, detector=None, controller=None, replay=False):
        """replay: the video was recorded earlier, so the car in it does not follow our commands."""
        self.detector = detector or LaneDetector(load_vision(cfg_path))
        self.controller = controller or Controller(load_control(cfg_path), fps)
        self.controller.replay = replay

    def reset(self):
        self.detector.reset()
        self.controller.reset()

    def step(self, frame):
        """-> (lane, wheel, speed). The detector is told where the controller expects the line to be."""
        c = self.controller
        turn = 0 if abs(c.wheel - 50) < 8 else (1 if c.wheel > 50 else -1)
        lane = self.detector.detect(frame, c.expect(), turn)
        return (lane, *self.controller.update(lane))
