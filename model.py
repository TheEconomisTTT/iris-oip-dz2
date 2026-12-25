import os

import numpy as np
from onnx.reference import ReferenceEvaluator

NAME = os.environ["MODEL_NAME"]
MODEL_PATH = os.environ["MODEL_PATH"]
VERSION = os.environ["APP_VERSION"]
INPUT = {"name": "input", "datatype": "FP32", "shape": [1, 4]}
OUTPUT = {"name": "output", "datatype": "FP32", "shape": [1, 3]}

# Средние и стандартные отклонения четырёх столбцов UCI iris.data (см).
MEAN = np.array([5.8433333333, 3.054, 3.7586666667, 1.1986666667])
STD = np.array([0.8253012918, 0.4321465801, 1.7585291834, 0.7606126186])

# Если на томе нет модели, приложение не начинает принимать запросы.
model = ReferenceEvaluator(MODEL_PATH)


def predict(values: list) -> list[float]:
    features = np.array([values], dtype=np.float32)
    # Стандартизация и промежуточные расчёты в FP64 во избежание переполнения.
    normalized = (features - MEAN) / STD
    probabilities = model.run(None, {"input": normalized})[0]
    return probabilities[0].astype(np.float32).tolist()
