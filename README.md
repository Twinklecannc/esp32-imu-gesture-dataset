# ESP32 IMU 手势识别 — 数据集构建与模型训练

基于 MPU6050 六轴惯性传感器的 IMU 手势识别 TinyML 项目。

本仓库负责训练数据采集、数据集管理、数据预处理、模型训练与量化。通过 ESP32 读取 MPU6050 的 IMU 数据，并通过 UART 发送至 PC，构建手势识别数据集，训练轻量级 1D-CNN 模型，最终生成适用于嵌入式端部署的 INT8 量化模型。

ESP32 端模型部署与推理功能位于独立仓库：[esp32-imu-gesture-inference](https://github.com/Twinklecannc/esp32-imu-gesture-inference)。

## 项目简介

使用 MPU6050 获取三轴加速度和三轴角速度数据，由 ESP32 读取传感器数据，并通过 UART 发送至 PC。

PC 端使用 Python 实现串口数据采集、数据集组织与预处理，并基于 1D-CNN 进行手势分类模型训练。训练完成后，对模型进行评估和 INT8 量化，生成 TensorFlow Lite 模型，供独立的 ESP32 固件工程使用。

## 手势类别

系统包含以下五种手势：

| 标签 | 手势 | 动作描述 |
|---|---|---|
| Idle | 静止 | 保持设备静止 |
| Up | 向上 | 垂直向上挥动 |
| Down | 向下 | 垂直向下挥动 |
| Left | 向左 | 从右向左进行弧形挥动 |
| Right | 向右 | 从左向右进行弧形挥动 |

## 数据处理流程

```text
ESP32 + MPU6050
       |
       v
  UART 数据发送
       |
       v
 Python 串口接收
       |
       v
   原始数据集
       |
       v
   数据预处理
       |
       v
  1D-CNN 模型训练
       |
       v
    模型评估
       |
       v
   INT8 模型量化
       |
       v
TensorFlow Lite 模型
```

## 数据采集方案

- **数据来源：** ESP32 + MPU6050。
- **数据维度：** 三轴加速度（Accelerometer）和三轴角速度（Gyroscope）。
- **通信方式：** UART。
- **数据频率：** 约 100 Hz。
- **单次录制时长：** 2 秒。
- **手势类别：** 5 类。
- **采集轮次：** 5 个 Session。
- **每类手势每轮采集：** 20 次。
- **总计：** 500 次动作，每次约 200 组 IMU 数据。

采用 Session 组织数据，便于按照不同采集轮次划分训练集、验证集和测试集，减少相邻采集数据之间的关联对评估结果造成的影响。

原始数据按照 Session 和手势类别分别保存为 CSV 文件。

## 数据格式

ESP32 通过 UART 发送 ASCII 格式的 IMU 数据帧：

```text
IMU,seq,timestamp_us,accel_x,accel_y,accel_z,gyro_x,gyro_y,gyro_z
```

数据集 CSV 包含以下字段：

| 字段 | 含义 |
|---|---|
| `session_id` | 数据采集轮次 |
| `trial_id` | 单次动作编号 |
| `label` | 手势类别 |
| `seq` | 数据序号 |
| `timestamp_us` | 时间戳，单位 μs |
| `accel_x/y/z` | 三轴加速度，单位 g |
| `gyro_x/y/z` | 三轴角速度，单位 °/s |

## 技术栈

| 类别 | 技术 |
|---|---|
| 数据来源 | ESP32、MPU6050 |
| 嵌入式开发 | ESP-IDF、FreeRTOS |
| 数据通信 | UART |
| 编程语言 | C++、Python |
| 串口通信 | PySerial |
| 数据处理 | NumPy、Pandas |
| 数据可视化 | Matplotlib |
| 深度学习模型 | 1D-CNN |
| 模型训练与转换 | TensorFlow、TensorFlow Lite |
| 模型量化 | INT8 Quantization |

## 第三方库说明

### mpu6050-esp-idf

本项目使用 [TNY-Robotics/mpu6050-esp-idf](https://github.com/TNY-Robotics/mpu6050-esp-idf) 作为 MPU6050 传感器的底层驱动基础。

该驱动集成在 ESP-IDF 工程的 `components/mpu6050-esp-idf/` 目录中，用于完成 MPU6050 的初始化、传感器配置以及加速度和角速度数据读取，为上层 IMU 数据采集模块提供驱动支持。

在原有驱动基础上，针对本项目进行了以下调整：

- **C++ 化改造：** 将原有驱动实现调整为 C++，适配项目的 C++ 开发结构。
- **陀螺仪零偏校准：** 增加陀螺仪零偏校准功能，采集设备静止状态下的角速度数据，计算零偏并进行补偿，降低静态测量误差。

在本项目中的调用关系：

```text
IMU 应用层
    |
    v
MPU6050 驱动
    |
    v
I2C 通信
    |
    v
MPU6050 传感器
```

原始驱动采用 MIT License。项目保留原仓库的 LICENSE 文件及版权声明。

## 关联仓库

**ESP32 端固件与模型推理：**

[esp32-imu-gesture-inference](https://github.com/Twinklecannc/esp32-imu-gesture-inference)

该仓库负责 MPU6050 数据采集、输入预处理、模型端侧推理及 BLE 无线通信。