# Лабораторная работа 3. Kubernetes

## Что сделано

- PostgreSQL: имя БД в ConfigMap, логин и пароль в Secret.
- Nextcloud: настройки в ConfigMap, пароль администратора в Secret.
- Init-контейнер ждёт PostgreSQL перед запуском Nextcloud.
- Liveness проверяет порт Apache, readiness — `/status.php`. Startup-проба даёт время на первую установку.
- Данные БД и Nextcloud хранятся в отдельных PVC.

`ALLOW_EMPTY_PASSWORD` из примера не используется официальным образом Nextcloud. Здесь оба пароля заданы явно.

## Запуск

Из корня репозитория:

```sh
minikube start -p lab3 --driver=docker --cpus=4 --memory=4096 --kubernetes-version=v1.37.0
kubectl --context lab3 apply -k lab3
kubectl --context lab3 -n lab3 rollout status deployment/postgres --timeout=300s
kubectl --context lab3 -n lab3 rollout status deployment/nextcloud --timeout=900s
kubectl --context lab3 -n lab3 get pods,svc,pvc
kubectl --context lab3 -n lab3 port-forward svc/nextcloud 8083:80
```

Открыть [localhost:8083](http://localhost:8083). Последняя команда работает, пока открыт терминал.

Учебный вход: `labadmin` / `Lab3Nextcloud2026!`.

Альтернатива через NodePort: `minikube -p lab3 service nextcloud -n lab3`.

## Проверка

```sh
python3 lab3/check.py
```

Скрипт проверяет установку, подключение к PostgreSQL, загрузку и скачивание файла. Затем масштабирует БД `1 -> 0 -> 1` и перезапускает Nextcloud: файл должен сохраниться. Проверка ненадолго прерывает работу сервиса.

Проверки прошли на minikube 1.39.0 и Kubernetes 1.37.0. [Результаты](verification.txt).

![Страница входа](screenshots/login.png)

![Файлы Nextcloud](screenshots/files.png)

## Ответы на вопросы

**Важен ли порядок манифестов?** Первым создается namespace. ConfigMap, Secret и PVC нам нужны до запуска контейнеров, так как в противном случае поды будут ждать пока они появятся. Deployment можно создать раньше, так как Kubernetes повторяет попытки запуска. Готовность БД здесь проверяет init-контейнер.

**Что будет после масштабирования PostgreSQL в 0 и обратно в 1?** Старый под удалится, затем появится новый. В примере без постоянного тома БД потеряет таблицы, и установленный Nextcloud перестанет нормально работать. В нашем же примере данные сохранятся, так как новый под подключает прежний PVC.

## Остановка

Приостановить кластер: `minikube stop -p lab3`.

Удалить лабораторную вместе с данными: `kubectl --context lab3 delete -k lab3`.
