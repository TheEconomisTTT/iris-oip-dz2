# ДЗ2 · Iris в Kubernetes

HTTP, порт `8080`, модель `iris`. Манифесты находятся в `k8s/`. Все объекты создаются в namespace, который выбирает проверяющий. В корне есть `check.yaml` и два тела запроса в `examples/`.

- `inference` — Deployment с двумя репликами, ClusterIP Service и HPA от 2 до 3 реплик.
- `inference-config` задаёт `MODEL_NAME` и `MODEL_PATH`. Имя определяет метаданные и URL.
- Job `model-download` переносит [файл ONNX с Hugging Face](https://huggingface.co/Ritual-Net/iris-classification/tree/273d867c65e8e5fa5c64c23dcf19738282452beb) из образа на PVC `inference-data`. Сначала записывает временный файл, затем переименовывает его. Кластеру не нужен доступ к Hugging Face. Правила использования и SHA-256 находятся в `MODEL-LICENSE.txt`.
- Init-контейнер каждой реплики ждёт появления файла. Прикладной процесс открывает только путь из ConfigMap. Uvicorn начинает слушать порт после загрузки ONNX. Ошибка загрузки не позволит реплике стать Ready. Обе реплики монтируют `/models` только для чтения.
- Redis `features` хранит два признака. Пароль Redis и клиента поступает из одного Secret `inference-db`. Обычный запрос работает без обращения к базе. Тестовые данные Redis создаются при запуске и сбрасываются при пересоздании Redis. Значение пароля в исходниках предназначено только для одноразового учебного окружения. Не используйте здесь реальные пароли.

## 1. Как подготовить репозиторий для проверки

Нужны Git, Docker и kubectl. Команды рассчитаны на Bash, например в Linux, macOS или Windows с WSL. Для сборки на GitHub достаточно Git и браузера. Пример использует Linux/amd64.

Репозиторий [TheEconomisTTT/iris-oip-dz2](https://github.com/TheEconomisTTT/iris-oip-dz2). Для проверки скачайте main после публикации образов. Если ссылки уже содержат @sha256, повторная сборка не нужна. Команды ниже предназначены для Bash.

1. Откройте **Actions → Publish HW2 → Run workflow**, выберите `main`. Запуск ручной. Workflow использует встроенный токен GitHub, публикует две версии в GHCR и добавляет коммит в выбранную ветку. В нём локальные ссылки в Job, Deployment и `check.yaml` заменяются на `ghcr.io/владелец/репозиторий:версия@sha256:…`. Требуются права Actions на запись в Packages и выбранную ветку. Для защищённой ветки запустите workflow на отдельной ветке с разрешённой записью, затем объедините изменения через Pull Request.
2. В **Packages → iris-oip-dz2 → Package settings → Change visibility** установите **Public**. Видимость пакета и репозитория настраивается отдельно.
3. После завершения выполните `git pull --ff-only`. Для отправки берите коммит с адресами GHCR. Убедитесь, что чужой компьютер может скачать обе версии без входа. На Linux или macOS можно проверить так.

```bash
IMAGE1=$(awk '$1=="image:" && $2 ~ /:1[.]0[.]0/ {print $2}' k8s/06-deployment.yaml)
IMAGE2=$(awk '$1=="image:" {print $2}' check.yaml)
docker --config "$(mktemp -d)" pull "$IMAGE1"
docker --config "$(mktemp -d)" pull "$IMAGE2"
```

**Преподавателю** передайте ссылку на этот коммит либо архив его содержимого. Временный namespace задаётся снаружи через `kubectl -n`. Скрипту курса нужны права администратора в выбранном контексте. Само приложение не требует cluster-admin. Kubeconfig, токены и пароли от аккаунтов передавать не нужно.

## 2. Где запустить

Если кластер преподавателя уже есть и образы опубликованы, переходите к разделу 3. Для локального запуска можно использовать Minikube с Docker. Пример для компьютера с доступными четырьмя CPU и 6 ГиБ памяти.

```bash
minikube start --driver=docker --cpus=4 --memory=6144
minikube addons enable metrics-server
```

## 3. Развёртывание

Проверьте контекст и полномочия. Команда `auth can-i` должна вернуть `yes`. Если получен `no`, выберите свой локальный кластер или обратитесь к администратору учебного кластера.

```bash
kubectl config current-context
kubectl auth can-i '*' '*' --all-namespaces
kubectl get nodes
kubectl get storageclass
kubectl top nodes
```

Нужен StorageClass по умолчанию с динамическим созданием томов и поддержкой ReadWriteOnce. Для HPA нужен Metrics Server, первые метрики могут появиться через минуту. ReadWriteOnce допускает несколько Pod на одном узле. Поэтому для модели настроено совместное размещение Pod на одном узле. На нём должно быть место для трёх реплик и временной реплики при обновлении. На реплику запрашивается 500m CPU и 160 MiB памяти, лимиты — 1 CPU и 384 MiB.

Выполняйте из корня проекта в свежем namespace. Если его создаёт скрипт курса, используйте его имя и пропустите создание. Переменную NS нужно задать в каждом терминале.

```bash
export NS=iris-hw2
kubectl create namespace "$NS"
kubectl -n "$NS" apply -f k8s/
kubectl -n "$NS" wait --for=condition=complete job/model-download --timeout=300s
kubectl -n "$NS" rollout status deployment/inference --timeout=300s
kubectl -n "$NS" rollout status deployment/features --timeout=180s
kubectl -n "$NS" get deployment,pods,svc,pvc,job,hpa
```

Ожидаются `2/2` у inference до нагрузки, `Bound` у PVC, `Complete` у Job. При повторном развертывании другой сборки создайте свежий namespace, так как шаблон Pod уже созданной Job неизменяем.

## 4. Доступ через DNS и с компьютера

Один клиентский Pod используется для ручной проверки, в манифестах его нет.

```bash
kubectl -n "$NS" run client --image=busybox:1.37.0 --restart=Never --command -- sleep 3600
kubectl -n "$NS" wait --for=condition=Ready pod/client --timeout=120s
kubectl -n "$NS" exec client -- wget -qO- http://inference:8080/v2/models/iris
kubectl -n "$NS" exec client -- wget -qO- --header="Content-Type: application/json" \
  --post-data="$(cat examples/infer.json)" http://inference:8080/v2/models/iris/infer
```

В отдельном терминале оставьте работающим port-forward. Если изменили namespace, подставьте своё имя.

```bash
kubectl -n iris-hw2 port-forward svc/inference 18080:8080
```

В основном терминале выполните

```bash
curl -fsS http://127.0.0.1:18080/v2
curl -fsS http://127.0.0.1:18080/v2/models/iris
curl -fsS -H 'Content-Type: application/json' --data-binary @examples/infer.json \
  http://127.0.0.1:18080/v2/models/iris/infer
```

Вход FP32 `[1, 4]` — длина и ширина чашелистика, длина и ширина лепестка в сантиметрах. Выход FP32 `[1, 3]` — вероятности setosa, versicolor, virginica. В примере ожидается примерно `[0.991632, 0.006145, 0.002223]`. При замене Pod port-forward может завершиться. Тогда запустите его повторно. Дальнейшие команды используют клиентский Pod.

## 5. Проверки по критериям

### Изменение имени и возврат к iris

```bash
kubectl -n "$NS" patch configmap inference-config --type merge -p '{"data":{"MODEL_NAME":"iris-renamed"}}'
kubectl -n "$NS" rollout restart deployment/inference
kubectl -n "$NS" rollout status deployment/inference --timeout=300s
kubectl -n "$NS" exec client -- wget -qO- http://inference:8080/v2/models/iris-renamed

kubectl -n "$NS" apply -f k8s/01-config.yaml
kubectl -n "$NS" rollout restart deployment/inference
kubectl -n "$NS" rollout status deployment/inference --timeout=300s
```

Переменные окружения считываются при запуске. Поэтому после изменения ConfigMap требуется перезапуск. При смене пути новая модель должна существовать на PVC по новому пути.

### Проверка тома и восстановления Pod

```bash
kubectl -n "$NS" get job model-download -o 'custom-columns=UID:.metadata.uid,DONE:.status.completionTime'
kubectl -n "$NS" get pods -l app=inference
POD=$(kubectl -n "$NS" get pod -l app=inference -o jsonpath='{.items[0].metadata.name}')
kubectl -n "$NS" delete pod "$POD"
kubectl -n "$NS" rollout status deployment/inference --timeout=300s
kubectl -n "$NS" wait --for=condition=Ready pod -l app=inference --timeout=180s
kubectl -n "$NS" get job model-download -o 'custom-columns=UID:.metadata.uid,DONE:.status.completionTime'

for pod in $(kubectl -n "$NS" get pods -l app=inference -o name); do
  echo "$pod"
  kubectl -n "$NS" exec "$pod" -c inference -- sh -c 'sha256sum "$MODEL_PATH" && grep " /models " /proc/mounts'
  kubectl -n "$NS" exec "$pod" -c inference -- python -c \
    'import urllib.request as u, sys; print(u.urlopen(u.Request("http://127.0.0.1:8080/v2/models/iris/infer", sys.argv[1].encode(), {"Content-Type":"application/json"})).read().decode())' \
    "$(cat examples/infer.json)"
done
```

В состоянии покоя снова должны быть готовы две реплики. У нового Pod другое имя, у Job сохраняются UID и время завершения. Обе реплики видят одинаковый SHA-256, для `/models` указано `ro`, обе возвращают вероятности.

### Обновление и откат

```bash
IMAGE2=$(awk '$1=="image:" {print $2}' check.yaml)
kubectl -n "$NS" exec client -- wget -qO- http://inference:8080/v2
kubectl -n "$NS" set image deployment/inference inference="$IMAGE2"
kubectl -n "$NS" rollout status deployment/inference --timeout=300s
kubectl -n "$NS" exec client -- wget -qO- http://inference:8080/v2
kubectl -n "$NS" rollout undo deployment/inference
kubectl -n "$NS" rollout status deployment/inference --timeout=300s
kubectl -n "$NS" exec client -- wget -qO- http://inference:8080/v2
```

Поле `version` последовательно равно `1.0.0`, `2.0.0`, `1.0.0`. В метаданных модели меняется `versions`, в ответе inference — `model_version`. Обе сборки используют одни веса.

### Признаки из базы

При `parameters.feature_id = "demo"` приложение запрашивает в Redis поля `length` и `width` ключа `iris:demo`. Они заменяют два последних элемента входа. Первые два измерения берутся из запроса. Для запросов с признаками используется клиент redis-py.

```bash
predict_from_redis() {
  kubectl -n "$NS" exec client -- wget -qO- --header="Content-Type: application/json" \
    --post-data="$(cat examples/features.json)" http://inference:8080/v2/models/iris/infer
  echo
}
predict_from_redis
kubectl -n "$NS" exec deploy/features -- redis-cli HSET iris:demo length 6.0 width 2.5
predict_from_redis
kubectl -n "$NS" exec deploy/features -- redis-cli HSET iris:demo length 1.4 width 0.2
```

При неизменном JSON наиболее вероятный класс меняется с setosa на virginica. Ответ `0` команды HSET означает, что поля уже существовали и обновлены. Клиент redis-cli читает пароль из `REDISCLI_AUTH` внутри Pod.

Если проверяющий выдаёт отдельный временный пароль, задайте его в ключе `password` Secret `inference-db`. Для уже запущенного сервиса после изменения Secret перезапустите оба Deployment. Новую версию пароля в репозиторий не добавляйте.

```bash
kubectl -n "$NS" rollout restart deployment/features deployment/inference
kubectl -n "$NS" rollout status deployment/features --timeout=180s
kubectl -n "$NS" rollout status deployment/inference --timeout=300s
```

### Автомасштабирование по CPU

Убедитесь, что HPA получает числовые метрики. Если долго видно `<unknown>`, сначала проверьте Metrics Server через `kubectl top pods -n "$NS"`. Порог 60% от CPU request соответствует 300m на реплику. В отдельном терминале наблюдайте за изменением числа реплик.

```bash
kubectl -n iris-hw2 get hpa inference -w
```

В основном терминале запустите 90-секундную нагрузку через ClusterIP. Загружается отдельный клиент Fortio. Команда выполняется однократно для данного имени Pod.

```bash
kubectl -n "$NS" run load --image=fortio/fortio:1.76.1 --restart=Never -- \
  load -qps 0 -c 12 -t 90s -content-type application/json \
  -payload "$(cat examples/infer.json)" http://inference:8080/v2/models/iris/infer
kubectl -n "$NS" get deployment inference -w
```

Ожидается переход с двух готовых реплик на три и обратно. Сбор метрик и стабилизация при уменьшении числа реплик занимают время. Наблюдайте ещё 1–2 минуты после завершения нагрузки, затем нажмите Ctrl+C. Не выполняйте повторный apply Deployment во время измерения, так как он снова задаст `replicas: 2`.

### Завершение

Остановите port-forward клавишами Ctrl+C. Если сами создали отдельный namespace только для эксперимента, его можно удалить вместе со всем содержимым, включая PVC.

```bash
kubectl delete namespace iris-hw2
```

## Формат сдачи

Храните файлы в корне репозитория в том же виде, что в этом проекте. Сдавайте ссылку на коммит с опубликованными образами, если курс принимает GitHub, либо его ZIP, если система принимает архивы. Команда для скрипта развёртывания — `kubectl -n "$NS" apply -f k8s/`. Сам `check.yaml` — параметры проверяющей программы, его не передают в kubectl.

Поля `transport`, `port`, `request_file` и секции `update`, `hpa`, `database` составлены по описанию ДЗ2. Если у курса появится строгая схема, сопоставьте названия ключей с ней. В проекте нет отдельного тестового раннера или манифестов с правами администратора.
