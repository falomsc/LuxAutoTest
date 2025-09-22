import os
import re
from datetime import datetime
from pathlib import Path
from typing import Literal, Sequence

from uiautomator2 import Device

from utils.zepp import Zepp

AllowedMode = Literal["gps", "bds", "gal", "gln"]

class LogParser:
    def __init__(self, zepp: Zepp, local_log_dir: str, remote_log_dir: str):
        self._zepp = zepp
        self._local_log_dir = local_log_dir
        os.makedirs(self._local_log_dir, exist_ok=True)
        self._remote_log_dir = remote_log_dir

    def get_log(self, prefix: str):
        """
        zepp导出日志到手机存储，并从手机存储拷贝到本地硬盘
        :param prefix:
        :return: 导出的log文件
        """
        self._zepp.export_log()
        latest_log = find_latest_log(log_dir_path=self._remote_log_dir, dev=self._zepp.d)
        remote_path = (Path(self._remote_log_dir) / latest_log).as_posix()
        local_path = (Path(self._local_log_dir) / f"{prefix}{latest_log}").as_posix()
        try:
            self._zepp.d.pull(remote_path, local_path)
            print(f"成功拷贝日志: {latest_log} -> {local_path}")
        except Exception as e:
            print(f"拷贝日志失败: {e}")
        return local_path


def find_latest_log(log_dir_path: str, prefix: str = "", dev: Device | None = None):
    """
    查找最新的log文件
    :param log_dir_path:
    :param prefix:
    :param dev: 如果为None则查找PC端，不为None查找手机端
    :return:
    """
    pattern = re.compile(
        rf'^{re.escape(prefix)}TERM-'
        r'(\d{4})\.(\d{2})\.(\d{2})-'
        r'(\d{2})(\d{2})(\d{2})'
        r'\.log$'
    )
    if dev is None:
        folder = Path(log_dir_path).expanduser().resolve()
        files = [p.name for p in folder.iterdir() if p.is_file()]
    else:
        res = dev.shell(f'ls -1 {log_dir_path}')
        files = res.output.strip().splitlines()

    latest_name, latest_dt = None, None
    for name in files:
        m = pattern.match(name)
        if not m:
            continue
        dt = datetime(*map(int, m.groups()))
        if latest_dt is None or dt > latest_dt:
            latest_dt, latest_name = dt, name
    if latest_name is None:
        return None
    return latest_name


def parse_gnss_logs(text: str, gnss_modes: AllowedMode | Sequence[AllowedMode] = ("gps", "bds", "gal", "gln"),
                    block_num: int | None = None, positive_ttff: bool = False,
                    start_marker: str | None = None, end_marker: str | None = None, start_delay: int = 0
                    ) -> list[dict]:
    """
    从log中提取gnss信息
    :param text:
    :param gnss_modes: 指定星座
    :param block_num: 指定第block_num个gnss info block
    :param positive_ttff: 如果为True只抓取ttff > 0
    :param start_marker: 如果为空则从text开头开始，否则从start_marker之后开始解析
    :param end_marker: 如果为空则到text结束截止，否则解析到end_marker截止
    :param start_delay: 从start_maker开始延迟start_delay个数据开始记录
    :return:
    """
    if isinstance(gnss_modes, str):
        gnss_modes = [gnss_modes]
    else:
        gnss_modes = list(gnss_modes)

    if start_marker:
        m_start = re.search(re.escape(start_marker), text)
        if not m_start:
            return []
        text = text[m_start.end():]

    if end_marker:
        m_end = re.search(re.escape(end_marker), text)
        if not m_end:
            return []
        text = text[:m_end.start()]

    pattern = re.compile(r"""
        GNSS\ INFO:
        \s*utc\ time:\s+(\d{2}:\d{2}:\d{2}).*?
        start\ Mode:\s+(\w+)\s+top4_cn:\s+([\d.]+).*?
        pos_sta:\s+(\w+)\s+pos_ttff:\s+(\d+).*?
        use_num:\s+(\d+)\s+total_sv_num:\s+(\d+).*?
        gps_gsv_info:\s*
            L1\s+(\d+)\s+([\d.]+).*?
            L1\s+(\d+)\s+([\d.]+).*?
            L1\s+(\d+)\s+([\d.]+).*?
            L1\s+(\d+)\s+([\d.]+).*?
        bds_gsv_info:\s*
            L1\s+(\d+)\s+([\d.]+).*?
            L1\s+(\d+)\s+([\d.]+).*?
            L1\s+(\d+)\s+([\d.]+).*?
            L1\s+(\d+)\s+([\d.]+).*?
        gal_gsv_info:\s*
            L1\s+(\d+)\s+([\d.]+).*?
            L1\s+(\d+)\s+([\d.]+).*?
            L1\s+(\d+)\s+([\d.]+).*?
            L1\s+(\d+)\s+([\d.]+).*?
        gln_gsv_info:\s*
            L1\s+(\d+)\s+([\d.]+).*?
            L1\s+(\d+)\s+([\d.]+).*?
            L1\s+(\d+)\s+([\d.]+).*?
            L1\s+(\d+)\s+([\d.]+)
    """, re.VERBOSE | re.DOTALL)

    gnss_infos, seen_times = [], set()
    blocks = re.split(r'(?=GNSS INFO:)', text)
    if block_num:
        blocks = [blocks[block_num]]

    for block in blocks:
        if start_delay != 0:
            start_delay -= 1
            continue
        if 'GNSS INFO:' not in block:
            continue
        m = pattern.search(block)
        if not m:
            continue

        pos_ttff = int(m.group(5))
        if positive_ttff and pos_ttff == 0:
            continue

        utc_time = m.group(1)
        if utc_time in seen_times:
            continue
        seen_times.add(utc_time)

        gnss_info = dict(
            utc_time=utc_time,
            start=m.group(2),
            top4_cn=float(m.group(3)),
            pos_sta=m.group(4),
            pos_ttff=pos_ttff,
            use_num=m.group(6),
            total_sv_num=int(m.group(7))
        )
        gsv_info = dict(
            gps_gsv_info=[(m.group(8), float(m.group(9))),
                          (m.group(10), float(m.group(11))),
                          (m.group(12), float(m.group(13))),
                          (m.group(14), float(m.group(15)))],
            bds_gsv_info=[(m.group(16), float(m.group(17))),
                          (m.group(18), float(m.group(19))),
                          (m.group(20), float(m.group(21))),
                          (m.group(22), float(m.group(23)))],
            gal_gsv_info=[(m.group(24), float(m.group(25))),
                          (m.group(26), float(m.group(27))),
                          (m.group(28), float(m.group(29))),
                          (m.group(30), float(m.group(31)))],
            gln_gsv_info=[(m.group(32), float(m.group(33))),
                          (m.group(34), float(m.group(35))),
                          (m.group(36), float(m.group(37))),
                          (m.group(38), float(m.group(39)))]
        )
        for gnss_mode in gnss_modes:
            gnss_info[f"{gnss_mode}_gsv_info"] = gsv_info[f"{gnss_mode}_gsv_info"]
        gnss_infos.append(gnss_info)

    return gnss_infos


def get_min_top4cn(gnss_infos: list, gnss_mode: Literal["gps", "bds", "gal", "gln"], cn_max_diff: int):
    """
    抓取最小的top4_cn值，注意只能是单一星座
    :param gnss_infos:
    :param gnss_mode:
    :param cn_max_diff:
    :return:
    """
    min_top4cn = None
    for gnss_info in gnss_infos:
        gnss_data = gnss_info[f"{gnss_mode}_gsv_info"]
        top4_cn = gnss_info["top4_cn"]
        gnss_cn_values = [n[1] for n in gnss_data]
        if max(gnss_cn_values) - min(gnss_cn_values) < cn_max_diff:
            if min_top4cn is None or top4_cn < min_top4cn:
                min_top4cn = top4_cn
    return min_top4cn
