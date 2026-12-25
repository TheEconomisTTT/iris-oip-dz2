# Iris в Kubernetes
 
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
 
## Локальный запуск в PowerShell
 
Понадобятся Git, Docker Desktop в режиме Linux-контейнеров, Minikube и kubectl. Запустите Docker Desktop. Для Minikube выделите 4 CPU и 6 ГБ памяти.
 
### 1. Скачайте проект
 
```powershell
git clone https://github.com/TheEconomisTTT/iris-oip-dz2.git
cd iris-oip-dz2
```
 
Манифесты используют образы из GitHub Container Registry. Если образы ещё не опубликованы, запустите [Publish HW2](https://github.com/TheEconomisTTT/iris-oip-dz2/actions/workflows/publish.yml) для ветки `main`, откройте публичный доступ к пакету `iris-oip-dz2` и выполните `git pull --ff-only`.
 
### 2. Создайте кластер и разверните сервис
 
```powershell
minikube start -p iris-dz2 --driver=docker --cpus=4 --memory=6144 --keep-context
minikube -p iris-dz2 addons enable metrics-server
kubectl --context iris-dz2 create namespace iris
kubectl --context iris-dz2 -n iris apply -f k8s/
kubectl --context iris-dz2 -n iris wait --for=condition=complete job/model-download --timeout=300s
kubectl --context iris-dz2 -n iris rollout status deployment/features --timeout=300s
kubectl --context iris-dz2 -n iris rollout status deployment/inference --timeout=300s
```
 
Job копирует модель на том. Обе реплики подключают его только для чтения и начинают принимать запросы после загрузки модели.
 
### 3. Откройте локальный доступ к API
 
```powershell
kubectl --context iris-dz2 -n iris port-forward svc/inference 18080:8080
```
 
Оставьте это окно открытым. Во втором окне PowerShell перейдите в каталог проекта и запросите метаданные модели.
 
```powershell
$url = "http://127.0.0.1:18080/v2/models/iris"
Invoke-RestMethod -Uri $url
```
 
Для предсказания по четырём измерениям выполните команду в том же окне.
 
```powershell
Invoke-RestMethod -Uri "$url/infer" -Method Post -ContentType "application/json" -InFile .\examples\infer.json | ConvertTo-Json -Depth 10
```
 
Чтобы получить длину и ширину лепестка из Redis, используйте второй пример.
 
```powershell
Invoke-RestMethod -Uri "$url/infer" -Method Post -ContentType "application/json" -InFile .\examples\features.json | ConvertTo-Json -Depth 10
```
 
В поле `outputs[0].data` находятся вероятности классов Setosa, Versicolor и Virginica в указанном порядке.
 
### 4. Остановите сервис
 
Нажмите `Ctrl+C` в окне с `port-forward`. Чтобы остановить кластер и сохранить развёртывание, выполните команду ниже.
 
```powershell
minikube stop -p iris-dz2
```
 
Для повторного запуска выполните `minikube start -p iris-dz2 --keep-context` и снова откройте локальный доступ к API по инструкции из шага 3.
