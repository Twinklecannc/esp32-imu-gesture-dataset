"""
IMU 手势识别模型评估脚本
"""

from pathlib import Path

import numpy as np
import tensorflow as tf
import matplotlib.pyplot as plt

from sklearn.metrics import accuracy_score, classification_report, confusion_matrix

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATASET_PATH = PROJECT_ROOT / "data" / "processed" / "dataset.npz"
MODEL_PATH = PROJECT_ROOT / "models" / "best_model.keras"
OUTPUT_DIR = PROJECT_ROOT / "models"


def load_model_and_test_data():
    """加载最佳模型和独立测试集。"""

    if not MODEL_PATH.exists():
        raise FileNotFoundError(f"找不到模型文件：{MODEL_PATH}")
    if not DATASET_PATH.exists():
        raise FileNotFoundError(f"找不到数据集文件：{DATASET_PATH}")

    print("正在加载最佳模型……")
    model = tf.keras.models.load_model(MODEL_PATH, compile=False)

    print("正在加载独立测试集……")
    with np.load(DATASET_PATH, allow_pickle=False) as data:
        required_keys = {"X_test", "y_test", "class_names"}
        missing_keys = required_keys - set(data.files)
        if missing_keys:
            raise KeyError(f"数据集缺少必要字段：{sorted(missing_keys)}")

        X_test = data["X_test"].astype(np.float32)
        y_test = data["y_test"].astype(np.int64)
        class_names = data["class_names"].tolist()

    expected_shape = tuple(model.input_shape[1:])
    if tuple(X_test.shape[1:]) != expected_shape:
        raise ValueError(f"测试集输入形状不匹配：模型需要 {expected_shape}，"
                         f"实际得到 {tuple(X_test.shape[1:])}")

    if len(X_test) != len(y_test):
        raise ValueError("测试集特征数量与标签数量不一致。")

    if len(class_names) != model.output_shape[-1]:
        raise ValueError("类别名称数量与模型输出数量不一致。")

    if not np.all(np.isfinite(X_test)):
        raise ValueError("测试集包含 NaN 或无穷大，请检查预处理结果。")

    if np.any(y_test < 0) or np.any(y_test >= len(class_names)):
        raise ValueError("测试集标签超出类别范围，请检查标签编码。")

    print("\n数据加载完成：")
    print(f"测试集特征：{X_test.shape}")
    print(f"测试集标签：{y_test.shape}")
    print(f"类别名称：{class_names}")
    print(f"模型输入形状：{expected_shape}")

    return model, X_test, y_test, class_names


def evaluate_model(model, X_test, y_test, class_names):
    """执行预测并计算评估指标。"""

    print("\n开始使用测试集进行预测……")
    probabilities = model.predict(X_test, verbose=1)
    y_pred = np.argmax(probabilities, axis=1)

    accuracy = accuracy_score(y_test, y_pred)
    labels = np.arange(len(class_names))
    matrix = confusion_matrix(y_test, y_pred, labels=labels)

    report = classification_report(
        y_test,
        y_pred,
        labels=labels,
        target_names=class_names,
        digits=4,
        zero_division=0,
    )

    print("\n========== 测试集评估结果 ==========")
    print(f"测试集样本数量：{len(y_test)}")
    print(f"测试集 Accuracy：{accuracy:.4f}（{accuracy * 100:.2f}%）")
    print("\n分类报告：")
    print(report)
    print("混淆矩阵（行是真实类别，列是预测类别）：")
    print("类别顺序：", class_names)
    print(matrix)

    return probabilities, y_pred, accuracy, matrix, report


def save_results(y_test, y_pred, probabilities, accuracy, matrix, class_names,
                 report):
    """保存预测明细、评估报告和混淆矩阵图片。"""

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    header_columns = [
        "true_label",
        "true_class",
        "predicted_label",
        "predicted_class",
        "correct",
    ] + [f"prob_{name}" for name in class_names]

    rows = []
    for index in range(len(y_test)):
        row = [
            str(int(y_test[index])),
            class_names[int(y_test[index])],
            str(int(y_pred[index])),
            class_names[int(y_pred[index])],
            str(int(y_test[index] == y_pred[index])),
        ]
        row.extend([f"{value:.6f}" for value in probabilities[index]])
        rows.append(row)

    predictions_path = OUTPUT_DIR / "test_predictions.csv"
    with open(predictions_path, "w", encoding="utf-8", newline="") as file:
        file.write(",".join(header_columns) + "\n")
        for row in rows:
            file.write(",".join(row) + "\n")

    # 绘制混淆矩阵
    fig, ax = plt.subplots(figsize=(8, 7))
    image = ax.imshow(matrix, interpolation="nearest")
    fig.colorbar(image, ax=ax)

    ax.set(
        xticks=np.arange(len(class_names)),
        yticks=np.arange(len(class_names)),
        xticklabels=class_names,
        yticklabels=class_names,
        xlabel="Predicted Label",
        ylabel="True Label",
        title=f"Confusion Matrix (Accuracy: {accuracy:.2%})",
    )

    plt.setp(ax.get_xticklabels(), rotation=30, ha="right")

    threshold = matrix.max() / 2 if matrix.size else 0

    for row in range(matrix.shape[0]):
        for column in range(matrix.shape[1]):
            ax.text(
                column,
                row,
                str(matrix[row, column]),
                ha="center",
                va="center",
                color="white" if matrix[row, column] > threshold else "black",
            )

    fig.tight_layout()

    confusion_matrix_path = OUTPUT_DIR / "confusion_matrix.png"
    fig.savefig(confusion_matrix_path, dpi=200)
    plt.close(fig)

    # 保存评估报告
    report_path = OUTPUT_DIR / "evaluation_report.txt"

    with open(report_path, "w", encoding="utf-8") as file:
        file.write("IMU 手势识别模型测试集评估报告\n")
        file.write("=" * 40 + "\n")
        file.write(f"测试集样本数量：{len(y_test)}\n")
        file.write(f"测试集 Accuracy：{accuracy:.4f}（{accuracy * 100:.2f}%）\n\n")
        file.write("分类报告：\n")
        file.write(report)
        file.write("\n混淆矩阵（行是真实类别，列是预测类别）：\n")
        file.write(f"类别顺序：{class_names}\n")
        file.write(np.array2string(matrix))

    print("\n评估文件已保存：")
    print(f"预测明细：{predictions_path}")
    print(f"混淆矩阵：{confusion_matrix_path}")
    print(f"评估报告：{report_path}")


def main():
    """评估流程入口。"""

    model, X_test, y_test, class_names = load_model_and_test_data()

    probabilities, y_pred, accuracy, matrix, report = evaluate_model(
        model, X_test, y_test, class_names)

    save_results(
        y_test,
        y_pred,
        probabilities,
        accuracy,
        matrix,
        class_names,
        report,
    )

    print("\n测试集评估完成。")
    print("注意：测试集结果用于最终评估，不要根据它反复调整模型参数。")


if __name__ == "__main__":
    main()
