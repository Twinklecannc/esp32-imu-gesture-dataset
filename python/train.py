"""
IMU 手势识别模型训练脚本

数据来源：
    data/processed/dataset.npz

使用的数据：
    X_train、y_train：训练集
    X_val、y_val：验证集

注意：
    本脚本不会读取或使用 X_test、y_test。
    测试集留给 evaluate.py，在模型训练和选择完成后进行最终评估。
"""

import csv
import random
from pathlib import Path

import numpy as np
import tensorflow as tf

from model import build_model

# ---------------------------------------------------------------------------
# 路径与训练配置
# ---------------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATASET_PATH = PROJECT_ROOT / "data" / "processed" / "dataset.npz"
MODEL_DIR = PROJECT_ROOT / "models"

BEST_MODEL_PATH = MODEL_DIR / "best_model.keras"
HISTORY_PATH = MODEL_DIR / "training_history.csv"

RANDOM_SEED = 42

BATCH_SIZE = 16
MAX_EPOCHS = 100
LEARNING_RATE = 0.001

EARLY_STOPPING_PATIENCE = 12

REDUCE_LR_PATIENCE = 5
REDUCE_LR_FACTOR = 0.5
MIN_LEARNING_RATE = 1e-6

# ---------------------------------------------------------------------------
# 随机种子
# ---------------------------------------------------------------------------


def set_random_seed(seed):
    """尽可能固定随机过程，方便复现实验。"""
    random.seed(seed)
    np.random.seed(seed)
    tf.keras.utils.set_random_seed(seed)


# ---------------------------------------------------------------------------
# GPU 设置
# ---------------------------------------------------------------------------


def configure_gpu():
    """检测 GPU，并启用按需分配显存。"""
    gpus = tf.config.list_physical_devices("GPU")

    if not gpus:
        print("未检测到 GPU，将使用 CPU 训练。")
        return

    print(f"检测到 {len(gpus)} 个 GPU：")
    for gpu in gpus:
        print(f"  {gpu}")

    # 按需申请显存，避免程序启动时一次性占用全部可用显存。
    for gpu in gpus:
        try:
            tf.config.experimental.set_memory_growth(gpu, True)
        except RuntimeError as error:
            print(f"GPU 显存配置提示：{error}")

    logical_gpus = tf.config.list_logical_devices("GPU")
    print(f"TensorFlow 可用的逻辑 GPU 数量：{len(logical_gpus)}")


# ---------------------------------------------------------------------------
# 数据加载
# ---------------------------------------------------------------------------


def load_training_data():
    """只加载训练集和验证集，不读取测试集。"""
    if not DATASET_PATH.exists():
        raise FileNotFoundError(f"找不到数据集文件：{DATASET_PATH}")

    with np.load(DATASET_PATH) as data:
        required_keys = {"X_train", "y_train", "X_val", "y_val"}
        missing_keys = required_keys.difference(data.files)

        if missing_keys:
            raise KeyError(f"NPZ 文件缺少必要字段：{sorted(missing_keys)}")

        X_train = data["X_train"].astype(np.float32)
        y_train = data["y_train"].astype(np.int64)
        X_val = data["X_val"].astype(np.float32)
        y_val = data["y_val"].astype(np.int64)

        class_names = (data["class_names"].tolist()
                       if "class_names" in data.files else
                       ["Idle", "Up", "Down", "Left", "Right"])

    # 检查数据形状。
    expected_input_shape = (200, 6)

    if X_train.ndim != 3 or X_train.shape[1:] != expected_input_shape:
        raise ValueError(f"训练集形状错误：{X_train.shape}，"
                         f"预期为 (样本数, 200, 6)")

    if X_val.ndim != 3 or X_val.shape[1:] != expected_input_shape:
        raise ValueError(f"验证集形状错误：{X_val.shape}，"
                         f"预期为 (样本数, 200, 6)")

    if len(X_train) != len(y_train):
        raise ValueError("训练集特征数量与标签数量不一致。")

    if len(X_val) != len(y_val):
        raise ValueError("验证集特征数量与标签数量不一致。")

    if len(class_names) != 5:
        raise ValueError(f"类别数量应为 5，当前为 {len(class_names)}。")

    if not np.isfinite(X_train).all() or not np.isfinite(X_val).all():
        raise ValueError("数据中存在 NaN 或 Inf，请检查预处理结果。")

    if y_train.min() < 0 or y_train.max() >= len(class_names):
        raise ValueError("训练集标签超出类别范围。")

    if y_val.min() < 0 or y_val.max() >= len(class_names):
        raise ValueError("验证集标签超出类别范围。")

    print("\n数据加载完成：")
    print(f"训练集特征：{X_train.shape}")
    print(f"训练集标签：{y_train.shape}")
    print(f"验证集特征：{X_val.shape}")
    print(f"验证集标签：{y_val.shape}")
    print(f"类别名称：{class_names}")

    return X_train, y_train, X_val, y_val, class_names


# ---------------------------------------------------------------------------
# 记录每个 Epoch 的学习率
# ---------------------------------------------------------------------------


class LearningRateLogger(tf.keras.callbacks.Callback):
    """将每个 Epoch 结束时的学习率写入训练日志。"""

    def on_epoch_end(self, epoch, logs=None):
        if logs is None:
            return

        learning_rate = self.model.optimizer.learning_rate
        learning_rate = tf.keras.backend.get_value(learning_rate)
        logs["learning_rate"] = float(learning_rate)


# ---------------------------------------------------------------------------
# 模型训练
# ---------------------------------------------------------------------------


def train():
    set_random_seed(RANDOM_SEED)
    configure_gpu()

    MODEL_DIR.mkdir(parents=True, exist_ok=True)

    X_train, y_train, X_val, y_val, class_names = load_training_data()

    print("\n构建 1D-CNN 模型……")
    model = build_model(
        input_shape=(200, 6),
        num_classes=len(class_names),
    )

    model.summary()

    # Sparse Categorical Crossentropy 直接使用整数类别标签。
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=LEARNING_RATE),
        loss=tf.keras.losses.SparseCategoricalCrossentropy(),
        metrics=[tf.keras.metrics.SparseCategoricalAccuracy(name="accuracy")],
    )

    callbacks = [
        # 保存验证集 Loss 最低时的完整模型。
        tf.keras.callbacks.ModelCheckpoint(
            filepath=str(BEST_MODEL_PATH),
            monitor="val_loss",
            mode="min",
            save_best_only=True,
            verbose=1,
        ),

        # 验证集 Loss 连续若干轮没有改善时，降低学习率。
        tf.keras.callbacks.ReduceLROnPlateau(
            monitor="val_loss",
            mode="min",
            factor=REDUCE_LR_FACTOR,
            patience=REDUCE_LR_PATIENCE,
            min_lr=MIN_LEARNING_RATE,
            verbose=1,
        ),

        # 验证集 Loss 长时间没有改善时停止训练，并恢复最佳权重。
        tf.keras.callbacks.EarlyStopping(
            monitor="val_loss",
            mode="min",
            patience=EARLY_STOPPING_PATIENCE,
            restore_best_weights=True,
            verbose=1,
        ),

        # 先把学习率写入 logs，再由 CSVLogger 保存。
        LearningRateLogger(),
        tf.keras.callbacks.CSVLogger(
            filename=str(HISTORY_PATH),
            append=False,
        ),
    ]

    print("\n开始训练：")
    print(f"Batch Size：{BATCH_SIZE}")
    print(f"最大 Epoch：{MAX_EPOCHS}")
    print(f"初始学习率：{LEARNING_RATE}")
    print(f"Early Stopping patience：{EARLY_STOPPING_PATIENCE}")
    print(f"ReduceLROnPlateau patience：{REDUCE_LR_PATIENCE}")
    print("\n注意：本次训练只使用训练集和验证集，不使用测试集。\n")

    history = model.fit(
        X_train,
        y_train,
        validation_data=(X_val, y_val),
        batch_size=BATCH_SIZE,
        epochs=MAX_EPOCHS,
        shuffle=True,
        callbacks=callbacks,
        verbose=1,
    )

    best_epoch = int(np.argmin(history.history["val_loss"]) + 1)
    best_val_loss = float(np.min(history.history["val_loss"]))

    best_val_accuracy = float(history.history["val_accuracy"][best_epoch - 1])

    print("\n训练完成。")
    print(f"实际训练 Epoch 数：{len(history.history['loss'])}")
    print(f"最佳 Epoch：{best_epoch}")
    print(f"最佳验证集 Loss：{best_val_loss:.6f}")
    print(f"最佳 Epoch 验证集 Accuracy：{best_val_accuracy:.4f}")
    print(f"最佳模型：{BEST_MODEL_PATH}")
    print(f"训练记录：{HISTORY_PATH}")


if __name__ == "__main__":
    train()
