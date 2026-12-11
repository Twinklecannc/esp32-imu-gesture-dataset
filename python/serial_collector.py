import csv
import math
import time
from pathlib import Path
import serial

# =========================
# 基本配置
# =========================

SERIAL_PORT = "/dev/ttyUSB0"  # ESP32 连接电脑后对应的串口号
BAUDRATE = 115200  # 串口波特率，必须与 ESP32 端配置一致

SAMPLES_PER_TRIAL = 200  # 每次 Trial 采集 200 个有效采样点
COLLECTION_TIMEOUT = 8.0  # 最长等待时间，仅用于防止串口异常时无限等待
TRIALS_PER_SESSION = 20  # 每个 Session 中，每种手势需要采集 20 次
COUNTDOWN_SECONDS = 3  # 每次采集前倒计时 3 秒

LABELS = {  # 字典：建立手势编号与手势名称之间的对应关系
    0: "Idle",  # 0 表示静止
    1: "Up",  # 1 表示向上挥动
    2: "Down",  # 2 表示向下挥动
    3: "Left",  # 3 表示向左挥动
    4: "Right",  # 4 表示向右挥动
}

# 确定原始数据保存目录
# __file__：当前 Python 脚本文件的路径
# resolve()：将路径转换为绝对路径
# parent：获取当前目录的上一级目录
# /：Path 提供的路径拼接运算符
# 最终路径：项目根目录/data/raw
OUTPUT_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"

# 定义 CSV 文件的表头，也就是每一列的字段名称
CSV_FIELDS = [
    "session_id",  # 当前数据所属的 Session 编号
    "trial_id",  # 当前数据所属的 Trial 编号
    "label",  # 手势类别编号
    "seq",  # ESP32 端发送的数据序号
    "timestamp_us",  # ESP32 端记录的时间戳，单位为微秒
    "accel_x",  # X 轴加速度，单位 g
    "accel_y",  # Y 轴加速度，单位 g
    "accel_z",  # Z 轴加速度，单位 g
    "gyro_x",  # X 轴角速度，单位 °/s
    "gyro_y",  # Y 轴角速度，单位 °/s
    "gyro_z",  # Z 轴角速度，单位 °/s
]

# =========================
# 数据帧解析
# =========================


def parse_imu_frame(line):
    """
    解析 ESP32 发送的 IMU ASCII 数据帧。

    输入：一行串口接收到的字符串
    输出：解析成功返回字典，失败返回 None

    ESP32 发送格式：
    IMU,seq,timestamp_us,accel_x,accel_y,accel_z,
        gyro_x,gyro_y,gyro_z
    """

    fields = line.strip().split(",")

    # 检查数据帧是否合法：
    if len(fields) != 9 or fields[0] != "IMU":
        return None  # 返回 None，表示本帧解析失败

    try:
        # 将解析出的字符串转换为对应的数据类型
        imu_data = {
            "seq": int(fields[1]),  # 数据序号
            "timestamp_us": int(fields[2]),  # 时间戳
            "accel_x": float(fields[3]),  # X 轴加速度
            "accel_y": float(fields[4]),  # Y 轴加速度
            "accel_z": float(fields[5]),  # Z 轴加速度
            "gyro_x": float(fields[6]),  # X 轴角速度
            "gyro_y": float(fields[7]),  # Y 轴角速度
            "gyro_z": float(fields[8]),  # Z 轴角速度
        }
    except ValueError:
        return None  # 转换失败，丢弃当前数据帧

    # 过滤 NaN 和 Inf 等非有限数值
    for key in (
            "accel_x",
            "accel_y",
            "accel_z",
            "gyro_x",
            "gyro_y",
            "gyro_z",
    ):
        if not math.isfinite(imu_data[key]):
            return None  # 只要有一个轴的数据异常，就丢弃整帧

    return imu_data  # 所有数据合法，返回解析后的字典


# =========================
# Session 和手势选择
# =========================


def select_session():
    """选择 Session，输入 q 退出程序。"""

    print("\n========== 选择 Session ==========")  # 打印 Session 选择界面

    while True:  # 无限循环，直到用户输入有效选项
        choice = input("请输入 Session 编号（1-5），或输入 q 退出：").strip()

        # 判断用户是否输入 q
        if choice.lower() == "q":
            return None  # 返回 None，通知上层函数退出采集流程

        # 判断输入是否为允许的 Session 编号
        if choice in ("1", "2", "3", "4", "5"):
            return int(choice)  # 将字符串转换为整数并返回

        print("输入无效，请重新选择。")  # 输入不合法，重新循环


def select_label(completed_counts):
    """
    选择手势类别。

    completed_counts：字典，记录每种手势已经完成的 Trial 数量

    b：返回 Session 选择
    q：退出程序
    """

    print("\n========== 选择手势类别 ==========")  # 打印手势选择界面

    for label_id, label_name in LABELS.items():

        # 根据手势编号，从 completed_counts 字典中读取已完成次数
        completed = completed_counts[label_id]

        # 判断当前手势是否已经完成规定的采集次数
        if completed >= TRIALS_PER_SESSION:
            status = "已完成"  # 已完成 20 次
        else:
            status = f"已完成 {completed}/{TRIALS_PER_SESSION} 次"

        print(f"{label_id}. {label_name:<6} {status}")

    while True:  # 持续接收用户输入，直到输入合法选项
        choice = input("\n请输入手势编号（0-4），b 返回 Session，q 退出：").strip().lower()

        if choice == "b":
            return "back"  # 返回特殊字符串，通知上层返回 Session 选择界面

        if choice == "q":
            return "quit"  # 返回特殊字符串，通知上层退出程序

        # 判断输入是否属于 0、1、2、3、4
        if choice in ("0", "1", "2", "3", "4"):
            return int(choice)  # 返回整数形式的手势编号

        print("输入无效，请重新选择。")  # 输入不合法，继续循环


# =========================
# CSV 文件管理
# =========================


def get_csv_path(session_id, label_id):
    """获取当前 Session 和手势对应的 CSV 路径。"""

    label_name = LABELS[label_id].lower()

    return (OUTPUT_DIR / f"session_{session_id}" / f"{label_name}.csv")


def get_existing_trial_ids(csv_path, session_id, label_id):
    """
    读取 CSV 中已经保存的 Trial 编号。

    返回 set 集合，避免重复统计同一个 Trial。
    """

    existing_ids = set()  # 创建空集合，用于保存已经存在的 Trial 编号

    # exists()：检查 CSV 文件是否存在
    if not csv_path.exists():
        return existing_ids  # 文件不存在，返回空集合

    with open(csv_path, "r", newline="", encoding="utf-8") as file:

        reader = csv.DictReader(file)

        # 遍历 CSV 文件中的每一行
        for row in reader:

            try:
                row_session = int(row["session_id"])
                row_trial = int(row["trial_id"])
                row_label = int(row["label"])

                # 检查当前行是否属于指定的 Session 和手势类别
                if row_session == session_id and row_label == label_id:
                    existing_ids.add(row_trial)
            # 如果字段不存在、数据无法转换等情况，跳过当前行
            except (ValueError, KeyError, TypeError):
                continue  # continue：结束当前循环，处理下一行

    return existing_ids  # 返回已经存在的 Trial 编号集合


def save_records(csv_path, records):
    """将当前 Trial 的数据追加保存到 CSV。"""

    # 如果 records 是空列表，就没有有效数据需要保存
    if not records:
        return  # 直接结束函数

    csv_path.parent.mkdir(parents=True, exist_ok=True)

    # 判断是否需要写入 CSV 表头
    write_header = (not csv_path.exists() or csv_path.stat().st_size == 0)

    with open(csv_path, "a", newline="", encoding="utf-8") as file:

        # 创建 CSV 字典写入器
        writer = csv.DictWriter(file, fieldnames=CSV_FIELDS)

        # 如果是新文件或空文件，先写入表头
        if write_header:
            writer.writeheader()

        # 将 records 中的所有字典逐行写入 CSV
        # 每个字典对应 CSV 中的一行数据
        writer.writerows(records)


# =========================
# 数据采集
# =========================


def countdown():
    """采集前倒计时。"""

    for remaining in range(COUNTDOWN_SECONDS, 0, -1):

        print(
            f"\r准备开始：{remaining} 秒",
            end="",
            flush=True,
        )

        time.sleep(1)

    print("\r开始采集！             ")


def collect_trial(ser, session_id, trial_id, label_id):
    """
    采集一次 Trial，收到指定数量的有效数据后停止。

    返回：
    records：采集到的数据
    invalid_frames：无效数据帧数量
    issues：质量检查问题
    """

    records = []
    invalid_frames = 0
    issues = []

    start_time = time.monotonic()

    # 收集指定数量的有效数据
    while len(records) < SAMPLES_PER_TRIAL:

        # 超时保护，避免串口没有数据时一直等待
        if time.monotonic() - start_time > COLLECTION_TIMEOUT:
            issues.append("采集超时")
            break

        raw_line = ser.readline().decode(
            "utf-8",
            errors="ignore",
        )

        if not raw_line:
            continue

        imu_data = parse_imu_frame(raw_line)

        if imu_data is None:
            invalid_frames += 1
            continue

        record = {
            "session_id": session_id,
            "trial_id": trial_id,
            "label": label_id,
            **imu_data,
        }

        records.append(record)

    # =========================
    # Trial 数据质量检查
    # =========================

    if len(records) != SAMPLES_PER_TRIAL:
        issues.append(f"采样数量异常：{len(records)}，预期 {SAMPLES_PER_TRIAL}")

    # 检查 ESP32 数据序号是否连续
    for previous, current in zip(records, records[1:]):

        seq_interval = (current["seq"] - previous["seq"]) & 0xFFFFFFFF

        if seq_interval != 1:
            issues.append(f"数据序号不连续：{previous['seq']} -> {current['seq']}")
            break

    # 检查 ESP32 时间戳间隔
    for previous, current in zip(records, records[1:]):

        time_interval = (current["timestamp_us"] - previous["timestamp_us"])

        if time_interval <= 0:
            issues.append("时间戳没有递增")
            break

        if abs(time_interval - 10000) > 2000:
            issues.append(f"采样间隔异常：{time_interval} us")
            break

    return records, invalid_frames, issues


# =========================
# 主采集流程
# =========================


def run_collection(ser):
    print("\n串口连接成功。")  # 提示用户串口已经成功打开
    print(f"串口：{SERIAL_PORT}")  # 显示当前串口号
    print(f"波特率：{BAUDRATE}")  # 显示当前波特率

    while True:
        # 选择 Session
        session_id = select_session()  # 调用 Session 选择函数

        # 如果返回 None，说明用户输入了 q
        if session_id is None:
            break  # break：退出当前 while 循环

        print(f"\n当前 Session：{session_id}")

        # 在当前 Session 下选择手势
        while True:

            # 创建字典，记录当前 Session 每种手势已经完成的 Trial 数量
            completed_counts = {}

            # 遍历所有手势类别
            for label_id in LABELS:

                # 根据当前 Session 和手势编号获取 CSV 文件路径
                csv_path = get_csv_path(session_id, label_id)

                # 读取该 CSV 中已经存在的 Trial 编号
                existing_ids = get_existing_trial_ids(
                    csv_path,
                    session_id,
                    label_id,
                )

                # 将已完成的 Trial 数量保存到字典中
                completed_counts[label_id] = len(existing_ids)

            # 检查当前 Session 是否所有手势都已完成
            if all(count >= TRIALS_PER_SESSION
                   for count in completed_counts.values()):
                print(f"\nSession {session_id} 已全部完成！")
                break  # 当前 Session 已完成，退出手势选择循环

            # 显示手势选择界面，并接收用户输入
            label_id = select_label(completed_counts)

            # 用户输入 b，返回 Session 选择界面
            if label_id == "back":
                break

            # 用户输入 q，退出整个采集流程
            if label_id == "quit":
                return

            # 根据手势编号获取手势名称
            label_name = LABELS[label_id]

            # 获取当前 Session 和手势对应的 CSV 文件路径
            csv_path = get_csv_path(session_id, label_id)

            # 检查对应 CSV，读取已有 Trial
            existing_ids = get_existing_trial_ids(
                csv_path,
                session_id,
                label_id,
            )

            # 获取当前手势已经完成的 Trial 数量
            completed = len(existing_ids)

            # 判断是否已经完成 20 次
            if completed >= TRIALS_PER_SESSION:
                print(f"\n{label_name} 已完成，无需重复采集。")
                continue  # 返回手势选择界面，选择其他类别

            # 计算还需要采集多少次
            remaining = TRIALS_PER_SESSION - completed

            # 确定下一个 Trial 的编号
            # 如果已经有 Trial，则取最大编号 + 1
            # 如果没有任何 Trial，则从 1 开始
            next_trial_id = (max(existing_ids) + 1 if existing_ids else 1)

            # 显示当前采集信息
            print(f"\n当前类别：{label_name}")
            print(f"CSV 文件：{csv_path}")
            print(f"已完成：{completed}/{TRIALS_PER_SESSION}")
            print(f"还需采集：{remaining} 次")

            # 逐次采集 Trial
            # 只要当前手势还没有完成 20 次，就继续采集
            while len(existing_ids) < TRIALS_PER_SESSION:

                # 获取当前已经完成的 Trial 数量
                completed = len(existing_ids)

                # 显示当前 Trial 的进度
                print(f"\n---------- "
                      f"{label_name} Trial "
                      f"{completed + 1}/{TRIALS_PER_SESSION} "
                      f"----------")

                # 等待用户确认是否开始当前 Trial
                command = input("按 Enter 开始采集，输入 q 退出程序：").strip().lower()

                # 用户输入 q，直接退出采集流程
                if command == "q":
                    return

                # 倒计时 3 秒
                countdown()

                # 清空串口接收缓冲区
                ser.reset_input_buffer()

                # 采集 200 组有效 IMU 数据
                records, invalid_frames, issues = collect_trial(
                    ser,
                    session_id,
                    next_trial_id,
                    label_id,
                )

                # 显示本次采集结果
                print(f"有效数据：{len(records)} 组")
                print(f"无效数据帧：{invalid_frames} 组")

                # 检查是否存在质量问题
                if issues:

                    print("本次 Trial 未通过质量检查：")

                    for issue in issues:
                        print(f"  - {issue}")

                    print("本次数据不会保存，请重新采集。")
                    continue

                # 保存通过检查的 Trial
                save_records(csv_path, records)

                # 将本次 Trial 编号加入集合
                existing_ids.add(next_trial_id)

                print(f"Trial {next_trial_id} 保存成功。")

                # 更新下一个 Trial 编号
                next_trial_id += 1

            # 当前手势已经完成 20 次采集
            print(f"\n{label_name} 已完成 20 次采集。")

    # 用户退出或采集流程结束
    print("\n数据采集程序已退出。")


# =========================
# 程序入口
# =========================


def main():
    try:
        # 创建串口对象并打开串口
        with serial.Serial(
                SERIAL_PORT,
                BAUDRATE,
                timeout=0.1,
        ) as ser:
            # 串口打开成功后，将串口对象传给主采集流程
            run_collection(ser)

    # 捕获串口相关异常
    except serial.SerialException as exc:
        print(f"\n串口连接或通信失败：{exc}")

    # 捕获用户按下 Ctrl+C 产生的键盘中断异常
    except KeyboardInterrupt:
        print("\n\n用户中断采集，程序退出。")


if __name__ == "__main__":
    main()  # 调用 main()，启动整个数据采集程序
