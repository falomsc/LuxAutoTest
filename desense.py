import time
from datetime import datetime
from pathlib import Path
from typing import Literal

import yaml

from utils.data_storage import gnss2json, gnss2xlsx, gnss2dashboard
from utils.desense_case import DesenseCase
from utils.logparser import LogParser, parse_gnss_logs, get_min_top4cn
from utils.zepp import Zepp

with open("./config/desense.yaml", encoding="utf-8") as f:
    cfg = yaml.safe_load(f)

device_id = cfg["device_id"]
input_resource_id = cfg["input_resource_id"]
send_resource_id = cfg["send_resource_id"]
more_description = cfg["more_description"]
export_text = cfg["export_text"]
remote_log_dir = cfg["remote_log_dir"]
pos_scan_interval = cfg["pos_scan_interval"]
log_interval = cfg["log_interval"]
reboot_time = cfg["reboot_time"]
pos_cmd = cfg["pos_cmd"]
reboot_cmd = cfg["reboot_cmd"]
testing_cases = cfg["testing_cases"]
gnss_mode = cfg["gnss_mode"]
cn_max_diff = cfg["cn_max_diff"]
log_formats = cfg["log_formats"]
local_log_dir = (Path(cfg["local_log_dir"]) / f"{datetime.now().strftime("%Y%m%d_%H%M%S")}_{gnss_mode}").as_posix()

zepp = Zepp(device_id=device_id, input_resource_id=input_resource_id, send_resource_id=send_resource_id,
            more_description=more_description, export_text=export_text)
lp = LogParser(zepp=zepp, local_log_dir=local_log_dir, remote_log_dir=remote_log_dir)
reboot_flag = False
gnss_info_dict = {}
results={}

def gnss_positioning(gnss_mode: Literal["gps", "bds", "gal", "gln"]):
    print(f"{gnss_mode}卫星开始定位")
    for cmd in pos_cmd:
        zepp.send(cmd)
        time.sleep(1)
    i = 1
    while True:
        time.sleep(pos_scan_interval)
        pos_log = lp.get_log(prefix=f"positioning-{i}-")
        with open(pos_log, "r") as f:
            gnss_infos = parse_gnss_logs(text=f.read(), block_num=-1)
        if gnss_infos[0]["pos_ttff"] > 0:
            print(f"{gnss_mode}卫星成功定位")
            break
        i += 1

def format_duration(seconds: float) -> str:
    if seconds < 0:
        return "无效时间"
    total_seconds = round(seconds)
    if total_seconds < 60:
        return f"{total_seconds}秒"
    if total_seconds < 3600:
        minutes, secs = divmod(total_seconds, 60)
        return f"{minutes}分钟 {secs}秒"
    else:
        hours, remainder = divmod(total_seconds, 3600)
        minutes, secs = divmod(remainder, 60)
        return f"{hours}小时 {minutes}分钟 {secs}秒"

# Start
total_start_time = time.perf_counter()
gnss_positioning(gnss_mode)
for k, v in testing_cases.items():
    case = DesenseCase(name=k, start_cmd=v["start_cmd"], end_cmd=v["end_cmd"], start_delay=v["start_delay"],
                       need_reboot=v["need_reboot"], testing_time=v["testing_time"], log_prefix=v["log_prefix"])
    log_text = ""
    if reboot_flag:
        zepp.send(reboot_cmd)
        print("重启中")
        time.sleep(reboot_time)
        reboot_flag = False
        gnss_positioning(gnss_mode)

    if case.start_cmd:
        for cmd in case.start_cmd if isinstance(case.start_cmd, list) else [case.start_cmd]:
            zepp.send(cmd)
            start_marker = f"> {cmd}"
            time.sleep(1)
    else:
        start_marker = None
    print(f"{case.name}开始测试")
    start_time = time.time()
    next_log_time = start_time + log_interval

    j = 1
    while True:
        now = time.time()
        elapsed = now - start_time
        if elapsed >= case.testing_time:  # 如果到达测试时间，则先发送结束命令然后记录log最后break
            if case.end_cmd:
                end_marker = f"> {case.end_cmd}"
                zepp.send(case.end_cmd)
            else:
                end_marker = None
            log_file = lp.get_log(prefix=f"{case.log_prefix}-{j}-")
            with open(log_file, "r") as f:
                log_text += f.read()
            if case.need_reboot:
                reboot_flag = True
            print(f"{case.name}测试完毕")
            break

        if now >= next_log_time:  # 如果到达log记录时间
            print(f"{case.name}轮询打印日志")
            log_file = lp.get_log(prefix=f"{case.log_prefix}-{j}-")
            j += 1
            with open(log_file, "r") as f:
                log_text += f.read()
            next_log_time += log_interval
        time.sleep(1)
    gnss_infos = parse_gnss_logs(text=log_text, gnss_modes=gnss_mode, start_marker=start_marker, end_marker=end_marker,
                                 positive_ttff=True)
    min_cn = get_min_top4cn(gnss_infos=gnss_infos, gnss_mode=gnss_mode, cn_max_diff=cn_max_diff)
    results[case.name] = min_cn
    print(f"{case.name} {gnss_mode}的最小cn值为{min_cn}")
    gnss_info_dict[case.name] = gnss_infos

total_end_time = time.perf_counter()
duration_seconds = total_end_time - total_start_time
print(f"测试时间 : {format_duration(duration_seconds)}")
print(results)

# logging
if isinstance(log_formats, str):
    log_formats = [log_formats]
for log_format in log_formats:
    match log_format:
        case "json":
            gnss2json(gnss_info_dict, local_log_dir)
        case "xlsx":
            gnss2xlsx(gnss_info_dict, local_log_dir)
        case "dashboard":
            gnss2dashboard(gnss_info_dict)
