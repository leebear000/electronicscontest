# 完整可运行程序：每电极独立设置参数，支持分步控制
###设置电极参数
#在右侧电极区域点击任意电极方块，颜色变为绿色表示已启用；
#弹出“电极参数设置”窗口，填写该电极的参数；
#点击“保存”关闭设置窗口。
#⚠️ 未启用的电极不会被发送，启用状态以颜色表示：
#灰色：未启用
#绿色：启用（待发送）
#蓝色：正在运行（仅在分步控制中出现）
#3️⃣ 执行控制操作
#✅ 点击“批量发送配置”：
#所有启用电极将依次发送控制帧，立即生效；
#✅ 点击“开始分步控制”：
#启用电极按编号从小到大依次激活；
#每个电极运行自身设置的“运行时间”秒后关闭，进入下一个；
#所有电极执行完毕后状态栏提示“分步完成”。
import tkinter as tk
from tkinter import ttk, messagebox
import serial
import serial.tools.list_ports
from threading import Thread
from functools import reduce
import time

class ElectrodeControlApp:
    def __init__(self, root):
        self.root = root
        self.root.title("每电极独立设置参数的DMF控制器")

        self.serial_port = None
        self.serial_connected = False

        self.electrode_configs = {
            i: {"state": 0, "amplitude": 180, "pos_width": 10, "neg_width": 0, "cycle": 250, "duration": 2}
            for i in range(1, 49)
        }

        self.create_widgets()
        self.refresh_ports()

    def create_widgets(self):
        main_frame = ttk.Frame(self.root, padding=10)
        main_frame.pack(fill=tk.BOTH, expand=True)

        left_frame = ttk.Frame(main_frame, width=250)
        left_frame.pack(side=tk.LEFT, fill=tk.Y)

        right_frame = ttk.Frame(main_frame)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        self.create_serial_controls(left_frame)
        self.create_status_display(left_frame)
        self.create_log_display(left_frame)
        ttk.Button(left_frame, text="批量发送配置", command=self.send_all_electrodes_individually).pack(pady=5)
        ttk.Button(left_frame, text="开始分步控制", command=self.start_stepwise_control).pack(pady=5)

        self.create_electrode_grid(right_frame)

    def create_serial_controls(self, parent):
        frame = ttk.LabelFrame(parent, text="串口设置", padding=10)
        frame.pack(fill=tk.X, pady=5)

        ttk.Label(frame, text="选择端口:").grid(row=0, column=0)
        self.port_combobox = ttk.Combobox(frame, width=12)
        self.port_combobox.grid(row=0, column=1, padx=5)

        ttk.Label(frame, text="波特率:").grid(row=1, column=0)
        self.baud_combobox = ttk.Combobox(frame, values=[9600], width=12)
        self.baud_combobox.current(0)
        self.baud_combobox.grid(row=1, column=1, padx=5)

        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=2, columnspan=2, pady=5)

        ttk.Button(btn_frame, text="刷新", command=self.refresh_ports).pack(side=tk.LEFT, padx=2)
        self.connect_btn = ttk.Button(btn_frame, text="打开", command=self.toggle_serial)
        self.connect_btn.pack(side=tk.LEFT, padx=2)

    def create_status_display(self, parent):
        frame = ttk.LabelFrame(parent, text="系统状态", padding=10)
        frame.pack(fill=tk.X, pady=5)

        self.status_labels = {
            "connection": ttk.Label(frame, text="状态: 未连接"),
            "mode": ttk.Label(frame, text="模式: 等待发送")
        }

        for i, (_, label) in enumerate(self.status_labels.items()):
            label.grid(row=i, column=0, sticky=tk.W)

    def create_log_display(self, parent):
        frame = ttk.LabelFrame(parent, text="通信日志", padding=10)
        frame.pack(fill=tk.BOTH, expand=True, pady=5)

        self.log_text = tk.Text(frame, height=8, state=tk.DISABLED)
        self.log_text.pack(fill=tk.BOTH, expand=True)

    def create_electrode_grid(self, parent):
        self.canvas = tk.Canvas(parent, bg='white')
        self.canvas.pack(fill=tk.BOTH, expand=True)

        rows, cols = 12, 4
        cell_size = 60

        for i in range(1, 49):
            row = (i - 1) // cols
            col = (i - 1) % cols

            x0 = col * cell_size + 10
            y0 = row * cell_size + 10
            x1 = x0 + cell_size - 5
            y1 = y0 + cell_size - 5

            rect = self.canvas.create_rectangle(x0, y0, x1, y1, fill='gray80', tags=(f"e{i}"))
            self.canvas.create_text((x0 + 20, y0 + 20), text=str(i))
            self.canvas.tag_bind(rect, '<Button-1>', lambda e, idx=i: self.toggle_electrode(idx))

    def toggle_electrode(self, electrode_id):
        cfg = self.electrode_configs[electrode_id]
        cfg["state"] ^= 1
        new_color = 'green' if cfg["state"] == 1 else 'gray80'
        self.update_electrode_color(electrode_id, new_color)
        if cfg["state"]:
            self.show_electrode_param_dialog(electrode_id)

    def update_electrode_color(self, e_id, color):
        self.canvas.itemconfig(f"e{e_id}", fill=color)

    def show_electrode_param_dialog(self, eid):
        top = tk.Toplevel(self.root)
        top.title(f"电极 {eid} 参数设置")

        cfg = self.electrode_configs[eid]
        entries = {}

        for i, (label, key) in enumerate([
            ("幅度", "amplitude"),
            ("正脉宽", "pos_width"),
            ("负脉宽", "neg_width"),
            ("周期", "cycle"),
            ("运行时间(s)", "duration")
        ]):
            ttk.Label(top, text=label).grid(row=i, column=0)
            entry = ttk.Entry(top)
            entry.insert(0, str(cfg[key]))
            entry.grid(row=i, column=1)
            entries[key] = entry

        def save_and_close():
            for key, entry in entries.items():
                try:
                    cfg[key] = float(entry.get()) if key in ["amplitude", "duration"] else int(entry.get())
                except:
                    pass
            top.destroy()

        ttk.Button(top, text="保存", command=save_and_close).grid(row=6, columnspan=2, pady=5)

    def refresh_ports(self):
        ports = [p.device for p in serial.tools.list_ports.comports()]
        self.port_combobox['values'] = ports
        if ports:
            self.port_combobox.current(0)

    def toggle_serial(self):
        if not self.serial_connected:
            port = self.port_combobox.get()
            baud = self.baud_combobox.get()
            try:
                self.serial_port = serial.Serial(port=port, baudrate=int(baud), timeout=1)
                self.serial_connected = True
                self.connect_btn.config(text="关闭")
                self.status_labels['connection'].config(text=f"已连接: {port}")
            except Exception as e:
                messagebox.showerror("连接错误", str(e))
        else:
            self.serial_port.close()
            self.serial_connected = False
            self.connect_btn.config(text="打开")
            self.status_labels['connection'].config(text="状态: 未连接")

    def send_all_electrodes_individually(self):
        if not self.serial_connected:
            return
        for eid, cfg in self.electrode_configs.items():
            if cfg["state"] == 0:
                continue
            frame = self.build_frame_for_single_electrode(eid, cfg)
            self.serial_port.write(frame)
            self.log(f"发送电极{eid}: {frame.hex(' ').upper()}")

    def build_frame_for_single_electrode(self, eid, cfg):
        stx, cmd, etx = 0x55, 0x57, 0xAA
        bit_list = ['1'] * 192
        bit_list[eid - 1] = '0'

        def reverse_bits(bits):
            return ''.join(reversed(bits))

        byte_list = [int(reverse_bits(''.join(bit_list[i:i+8])), 2) for i in range(0, 192, 8)]
        opto_bytes = bytes(byte_list)

        raw = int(cfg["amplitude"] / 180 * 4095)
        high = (raw >> 8) & 0xFF
        low = raw & 0xFF
        voltage_bytes = bytes([high, low, high, low])

        on_byte = cfg["pos_width"] // 20
        off_byte = cfg["neg_width"] // 20
        freq_code = 256 - cfg["cycle"]
        period_bytes = bytes([on_byte, off_byte, 0x00, freq_code])

        body = bytes([stx, cmd]) + opto_bytes + voltage_bytes + period_bytes
        checksum = reduce(lambda x, y: x ^ y, body)
        return body + bytes([checksum, etx])

    def start_stepwise_control(self):
        if not self.serial_connected:
            messagebox.showwarning("提示", "请先连接串口")
            return
        Thread(target=self.run_stepwise_control, daemon=True).start()

    def run_stepwise_control(self):
        self.status_labels["mode"].config(text="分步执行中...")
        for eid in sorted(self.electrode_configs.keys()):
            cfg = self.electrode_configs[eid]
            if cfg["state"] == 0:
                continue

            frame = self.build_frame_for_single_electrode(eid, cfg)
            self.serial_port.write(frame)
            self.log(f"分步电极{eid}: {frame.hex(' ').upper()}")
            self.update_electrode_color(eid, 'blue')
            time.sleep(cfg["duration"])
            self.update_electrode_color(eid, 'green')
        self.status_labels["mode"].config(text="分步完成")

    def log(self, msg):
        self.log_text.config(state=tk.NORMAL)
        self.log_text.insert(tk.END, msg + '\n')
        self.log_text.yview(tk.END)
        self.log_text.config(state=tk.DISABLED)

if __name__ == "__main__":
    root = tk.Tk()
    app = ElectrodeControlApp(root)
    root.geometry("1000x800")
    root.mainloop()