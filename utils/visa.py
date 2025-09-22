import time

import pyvisa
from pyvisa import VisaIOError


class VisaConnection:
    def __init__(self,
                 address: str,
                 timeout: int = 10000,
                 write_termination: str = "\n",
                 read_termination: str = "\n",
                 sending_interval: float = 0.5):
        self._address = address
        self._rm = pyvisa.ResourceManager()
        self._inst = self._rm.open_resource(self._address)
        self._inst.timeout = timeout
        self._inst.write_termination = write_termination
        self._inst.read_termination = read_termination
        self._inst.query_delay = sending_interval
        self._sending_interval = sending_interval

    def close(self) -> None:
        try:
            self._inst.close()
        except VisaIOError as exc:
            print(f"关闭资源时出错: {exc}")

    def __enter__(self) -> "VisaConnection":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def __del__(self) -> None:
        self.close()

    def write(self, command: str) -> None:
        self._inst.write(command)
        print(f"[-->{self._address}] {command}")
        if self._sending_interval:
            time.sleep(self._sending_interval)

    def read(self) -> str:
        rep = self._inst.read()
        print(f"[<--{self._address}] {rep}")
        return rep

    def query(self, command: str, delay: float | None = None) -> str:
        if delay is not None:
            old = self._inst.query_delay
            self._inst.query_delay = delay
            try:
                return self._inst.query(command)
            finally:
                self._inst.query_delay = old
        print(f"[-->{self._address}] {command}")
        rep = self._inst.query(command)
        print(f"[<--{self._address}] {rep}")
        return rep
