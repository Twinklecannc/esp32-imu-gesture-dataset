import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np


# =========================
# 路径与配置
# =========================

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"
OUTPUT_DIR = PROJECT_ROOT / "data" / "processed"

OUTPUT_FILE = OUTPUT_DIR / "dataset.npz"
NORMALIZATION_FILE = OUTPUT_DIR / "normalization.json"

SESSION_IDS = [1, 2, 3, 4, 5]
TRAIN_SESSIONS = [1, 2, 3]
VAL_SESSIONS = [4]
TEST_SESSIONS = [5]

TRIALS_PER_SESSION = 20
WINDOW_SIZE = 200

# 手势类别与标签编号的对应关系
LABELS = {
    "idle": 0,
    "up": 1,
    "down": 2,
    "left": 3,
    "right": 4,
}

# 模型输出类别的顺序
CLASS_NAMES = [
    "idle",
    "up",
    "down",
    "left",
    "right",
]

# 用于终端显示的中文类别名称
CLASS_DISPLAY_NAMES = [
    "静止",
    "向上",
    "向下",
    "向左",
    "向右",
]

# 六个 IMU 数据通道
FEATURE_COLUMNS = [
    "accel_x",
    "accel_y",
    "accel_z",
    "gyro_x",
    "gyro_y",
    "gyro_z",
]

# 原始 CSV 文件必须包含的字段
REQUIRED_COLUMNS = [
    "session_id",
    "trial_id",
    "label",
    "timestamp_us",
    *FEATURE_COLUMNS,
]


# =========================
# 加载原始数据
# =========================

def load_raw_trials():
    """读取所有 CSV 文件，并按照 Trial 对采样数据进行分组。"""

    trials = defaultdict(list)

    csv_files = sorted(RAW_DIR.glob("session_*/*.csv"))

    if len(csv_files) != 25:
        raise ValueError(
            f"预期存在 25 个 CSV 文件，实际找到 {len(csv_files)} 个。"
        )

    for csv_path in csv_files:

        session_name = csv_path.parent.name
        label_name = csv_path.stem.lower()

        try:
            expected_session = int(
                session_name.split("_")[1]
            )
        except (IndexError, ValueError):
            raise ValueError(
                f"无法识别 Session 目录名称：{session_name}"
            )

        if label_name not in LABELS:
            raise ValueError(
                f"未知的手势类别：{label_name}"
            )

        expected_label = LABELS[label_name]

        with open(
            csv_path,
            "r",
            newline="",
            encoding="utf-8-sig",
        ) as file:

            reader = csv.DictReader(file)

            if not reader.fieldnames:
                raise ValueError(
                    f"CSV 文件缺少表头：{csv_path}"
                )

            missing_columns = (
                set(REQUIRED_COLUMNS)
                - set(reader.fieldnames)
            )

            if missing_columns:
                raise ValueError(
                    f"CSV 文件 {csv_path} 缺少字段："
                    f"{sorted(missing_columns)}"
                )

            for row in reader:

                session_id = int(row["session_id"])
                trial_id = int(row["trial_id"])
                label = int(row["label"])

                if session_id != expected_session:
                    raise ValueError(
                        f"CSV 文件中的 Session 编号与目录不一致：{csv_path}"
                    )

                if label != expected_label:
                    raise ValueError(
                        f"CSV 文件中的 Label 与文件名不一致：{csv_path}"
                    )

                if trial_id < 1 or trial_id > TRIALS_PER_SESSION:
                    raise ValueError(
                        f"Trial 编号超出有效范围：{trial_id}，文件：{csv_path}"
                    )

                timestamp = int(row["timestamp_us"])

                features = [
                    float(row[column])
                    for column in FEATURE_COLUMNS
                ]

                sample = {
                    "timestamp_us": timestamp,
                    "features": features,
                }

                trials[
                    (session_id, label, trial_id)
                ].append(sample)

    expected_trial_count = (
        len(SESSION_IDS)
        * len(LABELS)
        * TRIALS_PER_SESSION
    )

    if len(trials) != expected_trial_count:
        raise ValueError(
            f"预期存在 {expected_trial_count} 个 Trial，"
            f"实际找到 {len(trials)} 个。"
        )

    return trials


# =========================
# 对单个 Trial 进行重采样
# =========================

def resample_trial(samples):
    """根据时间戳对单个 Trial 进行插值，使采样点数量统一。"""

    # 按照时间戳从小到大排列采样数据
    samples = sorted(
        samples,
        key=lambda item: item["timestamp_us"],
    )

    timestamps = np.array(
        [item["timestamp_us"] for item in samples],
        dtype=np.float64,
    )

    features = np.array(
        [item["features"] for item in samples],
        dtype=np.float32,
    )

    if len(samples) < 2:
        raise ValueError(
            "单个 Trial 至少需要包含两个采样点。"
        )

    # 检查时间戳是否严格递增
    if np.any(np.diff(timestamps) <= 0):
        raise ValueError(
            "发现重复或未递增的时间戳。"
        )

    # 检查 IMU 数据中是否存在 NaN 或 Inf
    if not np.all(np.isfinite(features)):
        raise ValueError(
            "IMU 数据中存在 NaN 或 Inf。"
        )

    # 在原始时间范围内生成固定数量的均匀时间点
    target_timestamps = np.linspace(
        timestamps[0],
        timestamps[-1],
        WINDOW_SIZE,
    )

    # 创建重采样结果数组
    resampled = np.empty(
        (WINDOW_SIZE, len(FEATURE_COLUMNS)),
        dtype=np.float32,
    )

    # 对六个 IMU 通道分别进行线性插值
    for channel in range(len(FEATURE_COLUMNS)):

        resampled[:, channel] = np.interp(
            target_timestamps,
            timestamps,
            features[:, channel],
        )

    return resampled


# =========================
# 构建数据集
# =========================

def build_dataset(trials):
    """将原始 Trial 转换为固定尺寸的模型输入样本。"""

    samples = []
    labels = []
    sessions = []

    for key in sorted(trials):

        session_id, label, trial_id = key

        resampled = resample_trial(trials[key])

        samples.append(resampled)
        labels.append(label)
        sessions.append(session_id)

    X = np.array(samples, dtype=np.float32)
    y = np.array(labels, dtype=np.int64)
    session_ids = np.array(sessions, dtype=np.int64)

    return X, y, session_ids


# =========================
# 按照 Session 划分数据集
# =========================

def split_dataset(X, y, session_ids):
    """按照 Session 将数据划分为训练集、验证集和测试集。"""

    train_mask = np.isin(
        session_ids,
        TRAIN_SESSIONS,
    )

    val_mask = np.isin(
        session_ids,
        VAL_SESSIONS,
    )

    test_mask = np.isin(
        session_ids,
        TEST_SESSIONS,
    )

    return {
        "X_train": X[train_mask],
        "y_train": y[train_mask],

        "X_val": X[val_mask],
        "y_val": y[val_mask],

        "X_test": X[test_mask],
        "y_test": y[test_mask],
    }


# =========================
# Z-score 标准化
# =========================

def normalize_dataset(dataset):
    """使用训练集的统计数据对所有数据集进行标准化。"""

    X_train = dataset["X_train"]

    # 分别计算六个 IMU 通道的均值和标准差
    mean = np.mean(
        X_train,
        axis=(0, 1),
    )

    std = np.std(
        X_train,
        axis=(0, 1),
    )

    if np.any(std < 1e-8):
        raise ValueError(
            "存在标准差为零或接近零的 IMU 通道。"
        )

    # 使用训练集计算出的均值和标准差处理三个数据集
    for key in [
        "X_train",
        "X_val",
        "X_test",
    ]:

        dataset[key] = (
            dataset[key] - mean
        ) / std

        dataset[key] = dataset[key].astype(
            np.float32
        )

    return dataset, mean, std


# =========================
# 保存处理后的数据集
# =========================

def save_dataset(dataset, mean, std):
    """保存数据集和标准化参数。"""

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    np.savez_compressed(
        OUTPUT_FILE,
        **dataset,
        mean=mean.astype(np.float32),
        std=std.astype(np.float32),
        class_names=np.array(CLASS_NAMES),
    )

    normalization = {
        "feature_columns": FEATURE_COLUMNS,
        "mean": mean.tolist(),
        "std": std.tolist(),
        "window_size": WINDOW_SIZE,
        "class_names": CLASS_NAMES,
        "label_mapping": LABELS,
    }

    with open(
        NORMALIZATION_FILE,
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            normalization,
            file,
            indent=4,
            ensure_ascii=False,
        )


# =========================
# 打印数据集统计信息
# =========================

def print_summary(dataset):

    print("\n========== 数据集统计信息 ==========")

    dataset_names = {
        "train": "训练集",
        "val": "验证集",
        "test": "测试集",
    }

    for name in [
        "train",
        "val",
        "test",
    ]:

        X = dataset[f"X_{name}"]
        y = dataset[f"y_{name}"]

        print(f"\n{dataset_names[name]}")
        print(f"样本数量：{len(X)}")
        print(f"输入形状：{X.shape}")

        distribution = Counter(y.tolist())

        print("各类别样本数量：")

        for label_id, class_name in enumerate(CLASS_DISPLAY_NAMES):
            print(
                f"  {class_name}："
                f"{distribution.get(label_id, 0)}"
            )


# =========================
# 主函数
# =========================

def main():

    print("正在加载原始数据...")

    trials = load_raw_trials()

    print(f"成功加载 {len(trials)} 个 Trial。")

    print("\n正在对 Trial 进行重采样...")

    X, y, session_ids = build_dataset(trials)

    print(f"数据集形状：{X.shape}")

    print("\n正在划分训练集、验证集和测试集...")

    dataset = split_dataset(
        X,
        y,
        session_ids,
    )

    print("\n正在进行 Z-score 标准化...")

    dataset, mean, std = normalize_dataset(
        dataset
    )

    print("\n正在保存处理后的数据集...")

    save_dataset(
        dataset,
        mean,
        std,
    )

    print_summary(dataset)

    print("\n========== 标准化参数 ==========")

    for index, column in enumerate(FEATURE_COLUMNS):
        print(
            f"{column}："
            f"均值={mean[index]:.6f}，"
            f"标准差={std[index]:.6f}"
        )

    print("\n========== 输出文件 ==========")
    print(f"数据集文件：{OUTPUT_FILE}")
    print(f"标准化参数文件：{NORMALIZATION_FILE}")

    print("\n数据预处理完成！")


if __name__ == "__main__":
    main()
