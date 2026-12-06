# Лабораторная работа 4. Kubernetes

В качестве приложения взяли ланировщик из lab2. Используется minikube из lab3, ресурсы находятся в отдельном namespace `lab4`.

## Что сделано

- Два Deployment: `planner` и `postgres`.
- Свой образ `study-planner:lab4` собирается из Dockerfile и загружается в minikube. `imagePullPolicy: Never` запрещает скачивать его из реестра.
- Init-контейнер `init-db` ждёт доступности БД и создаёт таблицы перед запуском приложения.
- PostgreSQL хранит данные в PVC `postgres-data`.
- Настройки находятся в ConfigMap, логин и пароль БД — в Secret с учебными значениями.
- Service `postgres-service` связывает приложение с БД, Service `planner` открывает доступ к приложению.
- Liveness проверяет `/health`, readiness — `/ready` с подключением к БД. Есть startup-проба.
- Kustomize добавляет ресурсам и подам labels `lab: lab4` и `app.kubernetes.io/part-of: study-planner`.

## Запуск

Из корня репозитория:

```sh
minikube start -p lab3 --driver=docker --cpus=4 --memory=4096 --kubernetes-version=v1.37.0
docker build -t study-planner:lab4 lab4
minikube -p lab3 image load study-planner:lab4
kubectl --context lab3 apply -k lab4
kubectl --context lab3 -n lab4 rollout status deployment/postgres --timeout=300s
kubectl --context lab3 -n lab4 rollout status deployment/planner --timeout=300s
kubectl --context lab3 -n lab4 get pods,svc,pvc
kubectl --context lab3 -n lab4 port-forward svc/planner 8084:8080
```

Открыть [localhost:8084](http://localhost:8084). Последняя команда работает, пока открыт терминал.

После изменения кода повторить сборку и загрузку образа, затем выполнить `kubectl --context lab3 -n lab4 rollout restart deployment/planner`.

## Проверка

```sh
python3 lab4/check.py
```

Скрипт проверяет init-контейнер, labels, веб-интерфейс и операции с задачами. Затем останавливает БД: `/health` должен вернуть 200, `/ready` — 503, а под приложения перейти в `NotReady`. После восстановления БД и перезапуска приложения задачи должны сохраниться. Проверка ненадолго прерывает работу сервиса.

[Результаты проверки](verification.txt).

![Планировщик в Kubernetes](screenshots/planner.png)

![Выполненная задача](screenshots/completed.png)

## Удаление

Удалить lab4 вместе с её данными: `kubectl --context lab3 delete -k lab4`.
