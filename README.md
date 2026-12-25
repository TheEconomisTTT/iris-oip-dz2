# Iris в Kubernetes

Автор — aristarkhov · [TheEconomisTTT](https://github.com/TheEconomisTTT)

HTTP-сервис на FastAPI определяет вид ириса по четырём измерениям цветка. Модель ONNX возвращает вероятности трёх классов. API работает по стандарту Open Inference Protocol на порту `8080`.

## Структура проекта

```text
├── .github/workflows/publish.yml   # Сборка и публикация образов в GHCR
├── examples/
│   ├── infer.json                 # Запрос с четырьмя измерениями
│   └── features.json              # Запрос с признаками из Redis
├── k8s/
│   ├── 01-config.yaml             # Имя модели и путь к файлу
│   ├── 02-pvc.yaml                # Общий том для модели
│   ├── 03-job.yaml                # Копирование модели из образа на том
│   ├── 04-secret.yaml             # Тестовый пароль Redis
│   ├── 05-redis.yaml              # Redis и начальные значения признаков
│   ├── 06-deployment.yaml         # Две реплики сервиса и пробы
│   ├── 07-service.yaml            # ClusterIP Service на порту 8080
│   └── 08-hpa.yaml                # Масштабирование по CPU от 2 до 3 реплик
├── main.py                        # HTTP API и получение признаков из Redis
├── model.py                       # Загрузка модели и расчёт вероятностей
├── iris.onnx                      # Веса модели
├── MODEL-LICENSE.txt              # Источник и лицензия модели
├── requirements.txt               # Зависимости Python
├── Dockerfile                     # Сборка образа приложения
└── check.yaml                     # Параметры API и примеров запросов
```

## Архитектура

Job `model-download` копирует модель на PVC `inference-data`. Реплики `inference` подключают том только для чтения. ConfigMap `inference-config` задаёт имя модели и путь к файлу. После загрузки модели сервис принимает запросы на порту `8080`.

Вход модели — четыре измерения в сантиметрах. Для запроса с `feature_id` сервис получает длину и ширину лепестка из Redis. В ответе модель возвращает вероятности классов Setosa, Versicolor и Virginica.

HPA поддерживает от двух до трёх реплик. Целевая средняя загрузка CPU составляет 60% от запроса 250m на реплику.
