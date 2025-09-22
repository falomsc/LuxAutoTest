from dataclasses import dataclass

@dataclass
class DesenseCase:
    name: str
    start_cmd: str | list
    end_cmd: str
    start_delay: int
    need_reboot: bool
    testing_time: int
    log_prefix: str
