import time

import yaml

from utils.visa import VisaConnection

with open("./config/bt_sensitivity.yaml", encoding="utf-8") as f:
    cfg = yaml.safe_load(f)
resource = cfg["resource"]
burst_type = cfg["burst_type"]
phy = cfg["phy"]
loss = cfg["loss"]
rx_channels = cfg["rx_channels"]
tx_level = cfg["tx_level"]
exp_power = cfg["exp_power"]
packet_type = cfg["packet_type"]
start_level = cfg["start_level"]
level_step = cfg["level_step"]
phy_map = {"1M": "LE1M", "2M": "LE2M", "LR": "LELR"}
packet_type_map = {"2DH1": "E21P", "2DH3": "E23P", "2DH5": "E25P", "3DH1": "E31P", "3DH3": "E33P", "3DH5": "E35P"}

cmw500 = VisaConnection(resource)
# Connection
cmw500.write("*RST")
cmw500.write(f"CONF:BLU:SIGN1:RFS:EATT:OUTP {loss}")
cmw500.write(f"CONF:BLU:SIGN1:RFS:EATT:INP {loss}")
if burst_type.upper() == "BR":
    cmw500.write("CONF:BLU:SIGN1:CONN:BTYP BR")
    cmw500.write(f"CONF:BLU:SIGN1:CONN:PACK:PTYP:BRAT {packet_type.upper()}")
elif burst_type.upper() == "EDR":
    cmw500.write("CONF:BLU:SIGN1:CONN:BTYP EDR")
    cmw500.write(f"CONF:BLU:SIGN1:CONN:PACK:PTYP:EDR {packet_type_map[packet_type.upper()]}")
elif burst_type.upper() == "LE":
    cmw500.write("CONF:BLU:SIGN1:CONN:BTYP LE")
    cmw500.write(f"CONF:BLU:SIGN1:CONN:PHY:LEN {phy_map[phy.upper()]}")
else:
    raise Exception("burst type not supported")
cmw500.write(f"CONF:BLU:SIGN1:RFS:LEV {tx_level}")
cmw500.write(f"CONF:BLU:SIGN1:RFS:ENP {exp_power}")
cmw500.write("SOUR:BLU:SIGN1:STAT ON")
while True:
    time.sleep(1)
    rep = cmw500.query("FETCH:BLU:SIGN1:CONN:STAT?")
    if rep == "SBY":
        break
cmw500.write("CALL:BLU:SIGN1:CONN:ACT SINQ")
cmw500.write("CALL:BLU:SIGN1:CONN:ACT TMC")
# Testing Config
cmw500.write("CONF:BLU:SIGN1:CONN:PACK:PATT:BRAT PRBS9")
cmw500.write("CONF:BLU:MEAS1:MEV:REP SING")
cmw500.write("CONF:BLU:SIGN1:RFS:DTX:MODE:BRAT SPEC")
cmw500.write("CONF:BLU:SIGN1:RFS:DTX ON")
cmw500.write("CONF:BLU:SIGN1:RXQ:SEAR:PACK 7408")
cmw500.write(f"CONF:BLU:SIGN1:RFS:LEV {start_level}")
cmw500.write(f"CONF:BLU:SIGN1:RXQ:SEAR:STEP:BRED {level_step}")
if isinstance(rx_channels, int):
    rx_channels = [rx_channels]
else:
    rx_channels = list(rx_channels)
# Testing Run
for rx_channel in rx_channels:
    cmw500.write(f"CONF:BLU:SIGN1:RFS:CHAN:LOOP 0,{rx_channel}")
    cmw500.write("INIT:BLU:SIGN1:RXQ:SEAR:BER")
    while True:
        time.sleep(3)
        rep = cmw500.query("FETC:BLU:SIGN1:RXQ:SEAR:BER:STAT:ALL?")
        if rep == "RDY,ADJ,INV":
            break
    res = cmw500.query("FETC:BLU:SIGN1:RXQ:SEAR:BER?").strip().split(',')[-1]
    if res == 'INV':
        print(f"Rx Channel {rx_channel} 初始功率过低")
    else:
        print(f"Rx Channel {rx_channel} 灵敏度为 {float(res)}")
