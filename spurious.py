from dataclasses import dataclass

import yaml

from utils.visa import VisaConnection


@dataclass
class SpuriousBand:
    start_hz: float
    stop_hz: float
    rbw_hz: float
    offset_db: float
    limit_dbm: float
    name: str

    measured_peak_dbm: float | None = None
    measured_peak_freq_mhz: float | None = None
    pass_fail: bool | None = None


class SpuriousTester:
    def __init__(self, conn: VisaConnection, channel: int, screenshots_folder: str,
                 bands: list[SpuriousBand], exclude_bands: list) -> None:
        self.conn = conn
        self._bands = bands
        self._channel = channel
        self._screenshots_folder = screenshots_folder
        self._exclude = [(lo, hi) for lo, hi in exclude_bands]

    def run(self) -> None:
        self._preset()
        for band in self._bands:
            self._measure_band(band)
            self._capture_screen(band)
        self._print_summary()

    def _preset(self) -> None:
        w = self.conn.write
        w(":INST SA")
        w(":SYST:PRES")
        w(":INIT:CONT OFF")
        w(":POW:ATT 0")
        self.conn.query("*OPC?")

    def _measure_band(self, band: SpuriousBand) -> None:
        if any(band.start_hz >= lo and band.stop_hz <= hi for lo, hi in self._exclude):
            raise RuntimeError(f"Band {band.name} fully inside exclude band!")
        w, q = self.conn.write, self.conn.query
        w(f":SENS:FREQ:STAR {band.start_hz}")
        w(f":SENS:FREQ:STOP {band.stop_hz}")
        w(f":SENS:BAND:RES {band.rbw_hz}")
        w(f"DISP:WIND:TRAC:Y:RLEV:OFFS {band.offset_db}")
        w(":SENS:AVER:STAT OFF")
        w(":TRAC:MODE WRIT")
        w(":INIT:CONT OFF")
        w(":INIT")
        q("*OPC?")
        w(":TRAC:MODE MAXH")
        for _ in range(1):
            w(":INIT")
            q("*OPC?")
        w(":CALC:MARK1:MAX")
        peak_dbm = float(q(":CALC:MARK1:Y?"))
        peak_freq_hz = float(q(":CALC:MARK1:X?"))

        while self.in_exclude(peak_freq_hz):
            w(":CALC:MARK1:MAX:NEXT")
            new_peak_dbm = float(q(":CALC:MARK1:Y?"))
            new_peak_freq_hz = float(q(":CALC:MARK1:X?"))
            if abs(new_peak_freq_hz - peak_freq_hz) < 1e-3:
                break
            peak_freq_hz, peak_dbm = new_peak_freq_hz, new_peak_dbm

        if self.in_exclude(peak_freq_hz):
            peak_dbm, peak_freq_hz = self._fallback_to_border(band)

        band.measured_peak_dbm = peak_dbm
        band.measured_peak_freq_mhz = peak_freq_hz / 1e6
        band.pass_fail = peak_dbm <= band.limit_dbm

        print(f"[{band.name}] Peak = {band.measured_peak_dbm:6.2f} dBm  "
              f"Frequency = {band.measured_peak_freq_mhz} MHz   "
              f"Limit = {band.limit_dbm:5.1f} dBm  "
              f"{'PASS' if band.pass_fail else 'FAIL'}")


    def _capture_screen(self, band: SpuriousBand) -> None:
        fname = f"{self._screenshots_folder}/{self._channel}_{band.name}.png"
        w = self.conn.write
        w(f':MMEM:STOR:SCR "{fname}"')
        print(f"Screenshot saved -> {fname}")

    def _print_summary(self) -> None:
        print("\n=== Spurious Test Summary ===")
        overall = True
        for b in self._bands:
            status = "PASS" if b.pass_fail else "FAIL"
            print(f"{b.name:<32} {b.measured_peak_freq_mhz} MHz {b.measured_peak_dbm:6.2f} dBm  "
                  f"Limit {b.limit_dbm:5.1f}  -> {status}")
            overall &= bool(b.pass_fail)
        print(f"\nOverall result: {'PASS 🎉' if overall else 'FAIL ❌'}")

    def in_exclude(self, f_hz: float) -> bool:
        """
        判断频点是否在exclude频点范围内
        :param f_hz:
        :return:
        """
        return any(lo <= f_hz <= hi for lo, hi in self._exclude)

    def _fallback_to_border(self, band: SpuriousBand,) -> tuple[float, float]:
        """
        获取交界处的频点对应的幅度
        :param band:
        :return:
        """
        w, q = self.conn.write, self.conn.query
        borders = []
        for lo, hi in self._exclude:
            if hi < band.start_hz or lo > band.stop_hz:
                continue
            if band.start_hz < lo < band.stop_hz:
                borders.append(lo)
            if band.start_hz < hi < band.stop_hz:
                borders.append(hi)
        best_dbm, best_freq = -1e99, None
        for f in borders:
            w(f":CALC:MARK1:X {f}")
            dbm = float(q(":CALC:MARK1:Y?"))
            if dbm > best_dbm:
                best_dbm, best_freq = dbm, f
        return best_dbm, best_freq


if __name__ == '__main__':
    with open("./config/spurious.yaml", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    bands = [SpuriousBand(b["start_hz"], b["stop_hz"], b["rbw_hz"], b["offset_db"], b["limit_dbm"], b["name"]) for b in cfg["bands"]]
    exclude_bands = cfg.get("exclude", [])
    resource = cfg["instrument"]["resource"]
    timeout = cfg["instrument"]["timeout"]
    sending_interval = cfg["instrument"]["sending_interval"]
    channel = cfg["test"]["channel"]
    screenshots_folder = cfg["test"]["screenshots_folder"]

    with VisaConnection(resource, timeout=20_000, sending_interval=0.05) as conn:
        SpuriousTester(conn, channel, screenshots_folder, bands, exclude_bands).run()