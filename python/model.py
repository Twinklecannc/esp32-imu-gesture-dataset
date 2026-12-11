"""
IMU 手势识别模型定义

输入数据：
    (batch_size, 200, 6)
    200：每个 Trial 重采样后的时间点数
    6：加速度 XYZ + 角速度 XYZ

输出数据：
    (batch_size, 5)
    对应 Idle、Up、Down、Left、Right 五个类别的预测概率
"""

import tensorflow as tf
from tensorflow.keras import layers, models


def build_model(input_shape=(200, 6), num_classes=5):
    """构建用于 IMU 手势五分类的 1D-CNN 模型。"""

    model = models.Sequential(
        [
            layers.Input(shape=input_shape),

            # 第一层卷积：从连续 5 个时间点中提取局部时序特征。
            layers.Conv1D(
                filters=16,
                kernel_size=5,
                strides=1,
                padding="same",
                activation="relu",
                name="conv1",
            ),

            # 时间长度：200 -> 100。
            layers.MaxPooling1D(
                pool_size=2,
                strides=2,
                name="max_pool1",
            ),

            # 第二层卷积：组合第一层提取的特征。
            layers.Conv1D(
                filters=32,
                kernel_size=3,
                strides=1,
                padding="same",
                activation="relu",
                name="conv2",
            ),

            # 时间长度：100 -> 50。
            layers.MaxPooling1D(
                pool_size=2,
                strides=2,
                name="max_pool2",
            ),

            # 展平时序特征，保留压缩后的时间位置信息。
            layers.Flatten(name="flatten"),

            # 学习组合卷积层提取出的特征。
            layers.Dense(
                16,
                activation="relu",
                name="dense",
            ),

            # 训练时随机屏蔽部分神经元，降低过拟合风险。
            layers.Dropout(
                rate=0.2,
                name="dropout",
            ),

            # 五分类输出：Idle、Up、Down、Left、Right。
            layers.Dense(
                num_classes,
                activation="softmax",
                name="output",
            ),
        ],
        name="imu_gesture_cnn",
    )

    return model


if __name__ == "__main__":
    model = build_model()
    model.summary()
