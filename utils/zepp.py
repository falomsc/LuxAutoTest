import time

import uiautomator2 as u2


class Zepp:
    def __init__(self, device_id: str,
                 input_resource_id: str, send_resource_id: str, more_description: str, export_text: str):
        self.d = u2.connect(device_id)
        self.input_ele = self.d(resourceId=input_resource_id)
        self.send_ele = self.d(resourceId=send_resource_id)
        self.more_ele = self.d(description=more_description)
        self.export_ele = self.d(text=export_text)

    def send(self, cmd: str):
        """
        zepp命令窗口发送命令
        :param cmd:
        :return:
        """
        self.input_ele.set_text(cmd)
        time.sleep(1)
        self.send_ele.click()
        time.sleep(1)

    def export_log(self):
        """
        导出zepp日志
        :return:
        """
        self.more_ele.click()
        time.sleep(1)
        self.export_ele.click()
        time.sleep(1)
