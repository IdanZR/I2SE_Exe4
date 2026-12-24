from .base import CarInterface, Command


class SimCar(CarInterface):
    """The FPV simulator behind the car interface: each command advances the world one frame."""

    def __init__(self, sim):
        super().__init__()
        self.sim = sim
        self.frame = None
        self.info: dict = {}

    def _open(self):
        self.frame = self.sim.reset()
        self.info = self.sim.info()

    def _transmit(self, cmd: Command):
        self.frame, self.info = self.sim.step(cmd.wheel, cmd.speed, cmd.reverse)
