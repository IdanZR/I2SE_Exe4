"""Edge cases from TESTING.md, on small hand-drawn pictures: bad frames, start line, curbs, neighbour lanes, shadows."""
import numpy as np
import pytest

from race.config import ControlConfig, VisionConfig
from race.control import Controller
from race.driver import Driver
from race.vision import LaneDetector

W, H = 424, 238
CAM = LaneDetector()


def draw(img, x0, x1, z0, z1, color):
    """Fill a floor rectangle (camera heights): the same camera model as the detector, written per pixel."""
    yy, xx = np.mgrid[0:H, 0:W]
    floor = CAM.to_floor(np.stack([xx.ravel() + 0.5, yy.ravel() + 0.5], 1), W, H).reshape(H, W, 2)
    ground = yy > VisionConfig().horizon * H + 1
    img[ground & (floor[..., 0] > x0) & (floor[..., 0] < x1) & (floor[..., 1] > z0) & (floor[..., 1] < z1)] = color


def road(dark=True, x=0.0, dashes=True):
    """A straight road with its center line at floor position x."""
    paint = (225, 225, 225) if dark else (20, 20, 20)
    img = np.full((H, W, 3), (45, 42, 40) if dark else (205, 208, 200), np.uint8)
    for side in (-1, 1):
        draw(img, x + side * 2.4 - 0.1, x + side * 2.4 + 0.1, 0, 40, paint)
    if dashes:
        for z in np.arange(1.0, 14, 1.35):
            draw(img, x - 0.12, x + 0.12, z, z + 0.7, paint)
    return img


@pytest.mark.parametrize("value", [0, 128, 255])
def test_uniform_frames_mean_line_lost_and_no_driving(value):
    lane, wheel, speed = Driver().step(np.full((H, W, 3), value, np.uint8))
    assert not lane.found and wheel == 50 and speed == 0


def test_random_noise_frame_does_not_crash():
    frame = np.random.default_rng(0).integers(0, 255, (H, W, 3), dtype=np.uint8)
    _, wheel, speed = Driver().step(frame)
    assert 0 <= wheel <= 100 and 0 <= speed <= 100


@pytest.mark.parametrize("dark", [True, False], ids=["dark-mat", "white-board"])
@pytest.mark.parametrize("x", [-1.0, 0.0, 1.0])
def test_line_is_found_on_both_track_types(dark, x):
    lane = LaneDetector().detect(road(dark, x))
    assert lane.found and len(lane.path) > 10
    assert np.abs(lane.path[:, 0] - x).max() < 0.15


@pytest.mark.parametrize("size", [(360, 640), (720, 1280), (1080, 1920)])
def test_other_resolutions(size):
    import cv2
    lane = LaneDetector().detect(cv2.resize(road(), size[::-1]))
    assert lane.found and abs(lane.center[:, 0].mean() - size[1] / 2) < 0.02 * size[1]


@pytest.mark.parametrize("dark", [True, False], ids=["dark-mat", "white-board"])
def test_road_without_dashes_is_line_lost(dark):
    assert not LaneDetector().detect(road(dark, dashes=False)).found


def test_start_line_across_the_road_is_no_obstacle():
    img = road()
    draw(img, -2.4, 2.4, 1.7, 1.9, (225, 225, 225))
    lane = LaneDetector().detect(img)
    assert lane.found and np.abs(lane.path[:, 0]).max() < 0.15


@pytest.mark.parametrize("z0", [1.8, 2.2, 3.0])
def test_checkered_start_line_tiles_are_not_dashes(z0):
    white, img = (225, 225, 225), road(dashes=False)
    draw(img, -0.12, 0.12, z0 - 0.9, z0 - 0.3, white)                             # one dash before the start line, the rest after it
    for z in np.arange(z0 + 1.6, 14, 1.35):
        draw(img, -0.12, 0.12, z, z + 0.7, white)
    for row in range(2):
        for i, x in enumerate(np.arange(-2.0, 2.2, 0.5)):
            if (i + row) % 2:
                draw(img, x, x + 0.42, z0 + 0.5 * row, z0 + 0.5 * row + 0.42, white)
    lane = LaneDetector().detect(img)
    assert lane.found and np.abs(lane.path[:, 0]).max() < 0.1


def test_line_of_the_neighbour_lane_is_not_taken():
    img = road(dashes=False)
    for z in np.arange(1.0, 14, 1.35):
        draw(img, 4.7, 4.94, z, z + 0.7, (225, 225, 225))
    expected = np.stack([np.zeros(30), np.linspace(1, 7, 30)], 1)
    assert not LaneDetector().detect(img, expected).found


def test_white_curb_blocks_between_red_ones_are_not_dashes():
    img = road(dashes=False)
    for i, z in enumerate(np.arange(1.0, 10, 0.7)):
        draw(img, 0.4, 0.7, z, z + 0.7, (225, 225, 225) if i % 2 else (40, 40, 200))
    assert not LaneDetector().detect(img).found


def test_shadow_across_the_road_does_not_hide_the_line():
    img = road(dark=False)
    img[150:190] = (img[150:190] * 0.6).astype(np.uint8)
    lane = LaneDetector().detect(img)
    assert lane.found and np.abs(lane.path[:, 0]).max() < 0.15


def test_road_edge_gives_the_line_when_the_dashes_are_out_of_view():
    """In a right turn the outer (left) edge runs from the near left to the far right. The line is half a road inside it."""
    det = LaneDetector()
    det.half_road = 2.5
    a = np.linspace(np.pi, np.pi / 2, 60)
    edge = np.stack([4 + 6.5 * np.cos(a), 0.5 + 6.5 * np.sin(a)], 1)               # circle, radius 6.5
    line = det.follow_edge(edge, turn=1)
    radius = np.hypot(line[:, 0] - 4, line[:, 1] - 0.5)
    assert abs(np.median(radius) - (6.5 - 2.5)) < 0.3


def test_speed_never_increases_faster_than_accel_limit():
    cfg = ControlConfig()
    driver, prev = Driver(controller=Controller(cfg, fps=25)), 0.0
    for _ in range(40):
        _, _, s = driver.step(road())
        assert s - prev <= cfg.accel_per_s / 25 + 1e-6
        prev = s
    assert prev > cfg.speed_max - 5


@pytest.mark.parametrize("dark", [True, False], ids=["dark-mat", "white-board"])
@pytest.mark.parametrize("tint", [(0.55, 0.40, 0.72), (0.72, 0.40, 0.55), (0.6, 0.72, 0.6)], ids=["pink", "purple", "green"])
def test_line_is_found_on_a_colored_road(dark, tint):
    """Two boards in class are pink. They were taken for a dark road (27 Dec)."""
    lane = LaneDetector().detect((road(dark, 0.5) * np.array(tint)).astype(np.uint8))
    assert lane.found and np.abs(lane.path[:, 0] - 0.5).max() < 0.15


def test_small_printed_dashes_close_together_are_a_line():
    img = road(dark=False, dashes=False)
    for z in np.arange(1.9, 9, 0.45):
        draw(img, -0.07, 0.07, z, z + 0.25, (20, 20, 20))
    lane = LaneDetector().detect(img)
    assert lane.found and np.abs(lane.path[:, 0]).max() < 0.15


def test_our_dashes_are_taken_back_when_the_memory_is_wrong():
    """Seen on the real car: after a bend it remembered the line on the left and ignored the dashes in plain view."""
    det, wrong = LaneDetector(), np.stack([np.linspace(-1.5, -4, 20), np.linspace(1.5, 2.5, 20)], 1)
    lane = det.detect(road(dark=False, x=0.8), expected=wrong, turn=-1)
    assert lane.found and np.abs(lane.path[:, 0] - 0.8).max() < 0.2


def test_dashes_behind_a_thin_edge_line_are_another_lane():
    img = road(dark=False, dashes=False)
    draw(img, -8, 8, 3.0, 3.07, (20, 20, 20))
    for z in np.arange(3.4, 9, 1.35):
        draw(img, -0.12, 0.12, z, z + 0.7, (20, 20, 20))
    lane = LaneDetector().detect(img, expected=np.stack([np.zeros(10), np.linspace(1, 3, 10)], 1), turn=0)
    assert lane.source != "dashes"
