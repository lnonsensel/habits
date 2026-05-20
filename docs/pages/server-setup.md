# Настройка сервера для CD

Bootstrap-инструкция: от пустого VPS до состояния, когда `git push` автоматически деплоит новую версию в кластер.

---

## Обзор процесса

```
VPS (Linux)
    │
    ├── k3s (Kubernetes)
    │     ├── Nginx Ingress Controller
    │     ├── Sealed Secrets Controller
    │     ├── cert-manager
    │     └── ArgoCD
    │           └── следит за git → habit-pet-staging namespace
    │
    └── DNS: ваш-домен.com → IP сервера
```

**Порядок обязателен.** Каждый компонент зависит от предыдущего:
Ingress → DNS → Sealed Secrets → cert-manager → ArgoCD → первый деплой.

---

## Требования

### Минимальные характеристики сервера

| Параметр | Минимум (staging) | Рекомендуется |
|---|---|---|
| CPU | 2 ядра | 4 ядра |
| RAM | 4 GB | 8 GB |
| Диск | 20 GB SSD | 40 GB SSD |
| ОС | Ubuntu 22.04 LTS | Ubuntu 24.04 LTS |
| Публичный IP | ✅ обязательно | — |

!!! tip "Подходящие VPS-провайдеры"
    Hetzner CX22 (2 vCPU, 4 GB, ~4€/мес), DigitalOcean Droplet Basic (2 vCPU, 4 GB, $18/мес),
    Yandex Cloud (e2-micro 2 vCPU, 4 GB). Для первого деплоя вполне достаточно минимума.

### Инструменты на локальной машине

| Инструмент | Зачем | Установка |
|---|---|---|
| `kubectl` | Управление кластером | [kubectl install](https://kubernetes.io/docs/tasks/tools/) |
| `kubeseal` | Шифрование секретов | [releases](https://github.com/bitnami-labs/sealed-secrets/releases) |
| `kustomize` | Просмотр манифестов | `brew install kustomize` / binary |
| `argocd` CLI | Управление ArgoCD | [argocd install](https://argo-cd.readthedocs.io/en/stable/cli_installation/) |

---

## Шаг 1 — Установить Kubernetes на сервер

Рекомендуется **k3s** — лёгкий production-ready дистрибутив K8s, идеальный для одного сервера.

```bash
# На сервере (через SSH)
curl -sfL https://get.k3s.io | sh -s - \
    --disable=traefik \
    --write-kubeconfig-mode=644
```

!!! warning "--disable=traefik"
    k3s по умолчанию устанавливает Traefik как Ingress Controller. Его нужно отключить, 
    потому что манифесты проекта рассчитаны на `ingressClassName: nginx`.

Дождаться готовности кластера:

```bash
sudo k3s kubectl get nodes
# NAME   STATUS   ROLES                  AGE   VERSION
# vps    Ready    control-plane,master   60s   v1.32.x+k3s1
```

### Настроить kubeconfig на локальной машине

```bash
# На сервере — скопировать kubeconfig
sudo cat /etc/rancher/k3s/k3s.yaml
```

Скопировать содержимое на локальную машину в `~/.kube/config`. Заменить `127.0.0.1` на публичный IP сервера:

```yaml
clusters:
- cluster:
    server: https://<ПУБЛИЧНЫЙ_IP>:6443   # ← заменить 127.0.0.1
```

Проверить подключение с локальной машины:

```bash
kubectl get nodes
# NAME   STATUS   Ready
```

---

## Шаг 2 — Установить Nginx Ingress Controller

```bash
kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/controller-v1.12.0/deploy/static/provider/baremetal/deploy.yaml

# Дождаться готовности
kubectl wait --namespace ingress-nginx \
  --for=condition=ready pod \
  --selector=app.kubernetes.io/component=controller \
  --timeout=120s
```

Получить NodePort для HTTPS (понадобится для DNS):

```bash
kubectl get svc -n ingress-nginx ingress-nginx-controller
# TYPE       CLUSTER-IP     EXTERNAL-IP   PORT(S)
# NodePort   10.43.x.x      <none>        80:3XXXX/TCP,443:3XXXX/TCP
```

!!! note "Baremetal vs Cloud"
    На облачных провайдерах (DigitalOcean, GKE, EKS) Ingress Controller получает `EXTERNAL-IP`
    автоматически через LoadBalancer. На VPS/baremetal используется `NodePort` и IP самого сервера.

    Для k3s с одним узлом можно вместо NodePort настроить HostNetwork:
    ```bash
    kubectl patch svc ingress-nginx-controller -n ingress-nginx \
      -p '{"spec":{"externalIPs":["<ПУБЛИЧНЫЙ_IP>"]}}'
    ```
    После этого Ingress будет доступен напрямую на портах 80/443.

---

## Шаг 3 — Настроить DNS

В панели управления вашего DNS-провайдера добавьте A-запись:

```
habit-pet.staging.example.com  →  <ПУБЛИЧНЫЙ_IP_СЕРВЕРА>
```

Проверить пропагацию DNS:

```bash
dig habit-pet.staging.example.com +short
# должен вернуть IP сервера
```

!!! tip "Используйте staging домен сначала"
    Прежде чем переключить аннотацию на `letsencrypt-prod`, протестируйте с `letsencrypt-staging`
    (не расходует лимиты Let's Encrypt). Переключение: одна строка в `ingress.yaml`.

---

## Шаг 4 — Обновить плейсхолдеры в репозитории

Перед деплоем нужно заменить шаблонные значения на реальные.

### 4.1. Домен в Ingress

Файл `k8s/base/ingress.yaml` — заменить `habit-pet.staging.example.com`:

```yaml
spec:
  tls:
    - hosts:
        - your-domain.com           # ← ваш домен
      secretName: habit-pet-tls
  rules:
    - host: your-domain.com         # ← ваш домен
```

### 4.2. Email в cert-manager

Файлы `k8s/base/cert-manager/cluster-issuer-staging.yaml` и `cluster-issuer-prod.yaml`:

```yaml
spec:
  acme:
    email: your@email.com           # ← ваш email (уведомления об истечении cert)
```

### 4.3. Репозиторий в ArgoCD Application

Файл `k8s/argocd/application.yaml`:

```yaml
spec:
  source:
    repoURL: https://github.com/YOUR_ORG/habit-pet.git  # ← URL вашего репозитория
```

### 4.4. Docker Hub username в kustomization

Файл `k8s/overlays/staging/kustomization.yaml` — добавить `newName`:

```yaml
images:
  - name: habit-pet/backend
    newName: your-dockerhub-username/habit-pet-backend   # ← ваш username
    newTag: latest
  - name: habit-pet/frontend
    newName: your-dockerhub-username/habit-pet-frontend  # ← ваш username
    newTag: latest
```

!!! info "CI обновляет newTag автоматически"
    После первого `git push` GitHub Actions выполнит `kustomize edit set image` и обновит `newTag`
    на актуальную CalVer-версию. `newName` остаётся постоянным — его CI не трогает.

Закоммитьте все изменения:

```bash
git add k8s/
git commit -m "chore: configure domain, email, docker registry for staging"
git push origin main
```

---

## Шаг 5 — Настроить GitHub Secrets

Settings → Secrets and variables → Actions → New repository secret:

| Secret | Где взять |
|---|---|
| `DOCKERHUB_USERNAME` | Логин на [hub.docker.com](https://hub.docker.com) |
| `DOCKERHUB_TOKEN` | [Account Settings → Security → New Access Token](https://hub.docker.com/settings/security) |

`GITHUB_TOKEN` добавлять не нужно — он генерируется GitHub автоматически для каждого pipeline-запуска.

Убедиться, что pipeline имеет права на запись (нужно для коммита kustomization.yaml):

**Settings → Actions → General → Workflow permissions → Read and write permissions** ✅

---

## Шаг 6 — Подготовить секреты приложения

### 6.1. Заполнить `.secrets`

```bash
cp .secrets.example .secrets
```

Открыть `.secrets` и заполнить значения:

```dotenv
POSTGRES_USER=habit_user
POSTGRES_PASSWORD=<strong_password>
POSTGRES_DB=habitsdb
REDIS_PASSWORD=<strong_redis_password>
ADMIN_USERNAME=admin
ADMIN_PASSWORD=<strong_admin_password>
```

!!! danger ".secrets никогда не коммитить"
    Файл уже добавлен в `.gitignore`. Не убирайте его оттуда.

### 6.2. Установить Sealed Secrets Controller

```bash
make install-sealed-secrets
# Устанавливает controller версии v0.27.3 в namespace kube-system
# Ждёт готовности (~30 сек)
```

Убедиться что controller готов:

```bash
kubectl get pods -n kube-system | grep sealed-secrets
# sealed-secrets-controller-xxx   1/1   Running
```

### 6.3. Зашифровать секреты

```bash
make seal-secrets
# → k8s/base/sealed-secret.yaml обновлён
```

Проверить содержимое — ключи должны быть зашифрованы (не пустые строки):

```bash
grep -A3 "encryptedData" k8s/base/sealed-secret.yaml
# POSTGRES_USER: AgB...длинная_строка...
```

Закоммитить:

```bash
git add k8s/base/sealed-secret.yaml
git commit -m "secrets: seal initial credentials"
git push origin main
```

!!! danger "Резервная копия ключа контроллера"
    Немедленно сохраните master-ключ контроллера в безопасном месте.
    При пересоздании кластера без этого ключа зашифрованные секреты нельзя будет расшифровать.

    ```bash
    kubectl get secret -n kube-system \
      -l sealedsecrets.bitnami.com/sealed-secrets-key \
      -o yaml > sealed-secrets-master-key.yaml
    # Сохранить в Vault / зашифрованный S3 / 1Password — НЕ в git
    ```

---

## Шаг 7 — Установить cert-manager

```bash
make install-cert-manager
# Устанавливает cert-manager v1.16.2
# Создаёт ClusterIssuer letsencrypt-staging и letsencrypt-prod
# Ждёт готовности cert-manager + webhook
```

Проверить:

```bash
kubectl get clusterissuer
# NAME                    READY   AGE
# letsencrypt-staging     True    30s
# letsencrypt-prod        True    30s
```

!!! tip "Тестировать с letsencrypt-staging"
    Пока система не настроена и не проверена — используйте `letsencrypt-staging`.
    Staging-сертификат не доверенный, но зато Let's Encrypt имеет строгие лимиты на production (50 cert/домен/неделю).

    Переключить в `k8s/base/ingress.yaml`:
    ```yaml
    cert-manager.io/cluster-issuer: letsencrypt-staging   # для теста
    # cert-manager.io/cluster-issuer: letsencrypt-prod    # для production
    ```

---

## Шаг 8 — Установить ArgoCD

```bash
# Создать namespace и установить ArgoCD
kubectl create namespace argocd
kubectl apply -n argocd \
  -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml

# Дождаться готовности
kubectl wait --for=condition=available deployment/argocd-server \
  -n argocd --timeout=180s
```

Получить начальный пароль admin:

```bash
kubectl -n argocd get secret argocd-initial-admin-secret \
  -o jsonpath="{.data.password}" | base64 -d && echo
```

Проверить доступность через port-forward:

```bash
kubectl port-forward svc/argocd-server -n argocd 8080:443
# → https://localhost:8080  (игнорировать предупреждение о self-signed cert)
# Логин: admin / <пароль из шага выше>
```

Сменить пароль после первого входа:
**Settings → Account → Update Password**

---

## Шаг 9 — Зарегистрировать Application в ArgoCD

```bash
kubectl apply -f k8s/argocd/application.yaml
```

ArgoCD начнёт следить за `k8s/overlays/staging` в вашем репозитории. В первый раз приложение будет в статусе **OutOfSync** — это нормально, так как поды ещё не запущены.

Принудительный первый sync:

```bash
kubectl patch application habit-pet-staging -n argocd \
  --type merge -p '{"operation":{"sync":{}}}'

# Или через argocd CLI
argocd login localhost:8080 --username admin --password <пароль> --insecure
argocd app sync habit-pet-staging
```

Следить за состоянием:

```bash
kubectl get application habit-pet-staging -n argocd -w
# SYNC_STATUS   HEALTH_STATUS
# Syncing       Progressing  ← ArgoCD применяет манифесты
# Synced        Progressing  ← поды стартуют
# Synced        Healthy      ← всё запущено ✅
```

---

## Шаг 10 — Запустить CI/CD pipeline

Сделайте любой коммит в `main` (или запустите pipeline вручную):

```bash
gh workflow run ci-cd.yml --ref main -f reason="first deploy"
gh run watch
```

Pipeline (~8–12 минут):
1. Тесты backend + frontend
2. CalVer-тег: `v2026.05.20-abc1234`
3. Сборка Docker-образов → Docker Hub
4. Trivy security scan
5. Обновление `kustomization.yaml` с новым тегом
6. ArgoCD обнаруживает изменение → rolling update (~3 мин)

---

## Шаг 11 — Проверить деплой

```bash
# Статус подов
kubectl get pods -n habit-pet-staging
# NAME                             READY   STATUS    RESTARTS
# backend-xxxxxxxxx-xxxxx          1/1     Running   0
# frontend-xxxxxxxxx-xxxxx         1/1     Running   0
# postgres-0                       1/1     Running   0
# redis-xxxxxxxxx-xxxxx            1/1     Running   0
# celery-worker-xxxxxxxxx-xxxxx    1/1     Running   0
# celery-beat-xxxxxxxxx-xxxxx      1/1     Running   0

# TLS-сертификат
kubectl get certificate -n habit-pet-staging
# NAME           READY   SECRET          AGE
# habit-pet-tls  True    habit-pet-tls   2m  ← True = cert выдан

# Smoke-test
STAGING_URL=https://your-domain.com bash scripts/smoke-test.sh
```

Проверить через браузер:

| URL | Ожидаемый результат |
|---|---|
| `https://your-domain.com` | Страница входа приложения |
| `https://your-domain.com/docs` | Swagger UI |
| `https://your-domain.com/health` | `{"status":"ok"}` |

---

## Итоговая схема после настройки

```
git push → main
    │
    ├── GitHub Actions (~8–12 мин)
    │     test → version → build → security-scan → update-manifests
    │                                                      │
    │                          commit kustomization.yaml ←┘
    │
    ▼
ArgoCD polling (≤3 мин)
    │
    ├── обнаружил diff в kustomization.yaml
    ├── kubectl apply -k k8s/overlays/staging
    │
    ▼
Kubernetes (habit-pet-staging namespace)
    ├── backend          → rolling update
    ├── frontend         → rolling update
    ├── celery-worker    → rolling update
    ├── celery-beat      → recreate (1 реплика)
    ├── postgres         → StatefulSet (PVC сохранён)
    └── redis            → recreate (PVC сохранён)

Общее время от push до Healthy: ~10–15 минут
```

---

## Добавление мониторинга

Мониторинг деплоится в отдельный namespace `habitpet` — он уже включён в `k8s/base/kustomization.yaml`.

После первого sync ArgoCD автоматически поднимет:
- Prometheus `:9090`
- Grafana `:3000` (внутри кластера)
- Loki `:3100`
- Jaeger `:16686`

!!! danger "Сменить пароль Grafana"
    `k8s/base/monitoring/grafana.yaml` содержит дефолтный пароль `changeme`.
    Перед первым деплоем найдите и замените его:

    ```bash
    grep -n "changeme" k8s/base/monitoring/grafana.yaml
    # stringData:
    #   admin-password: "changeme"   ← заменить
    ```

    Либо используйте Sealed Secrets для пароля Grafana.

Доступ к Grafana через port-forward:

```bash
kubectl port-forward svc/grafana 3001:3000 -n habitpet
# → http://localhost:3001  (admin / ваш_пароль)
```

---

## Полный чеклист

```
Сервер
  [ ] VPS с публичным IP, Ubuntu 22.04+
  [ ] k3s установлен (--disable=traefik)
  [ ] kubeconfig настроен локально

Networking
  [ ] Nginx Ingress Controller установлен
  [ ] A-запись DNS → IP сервера
  [ ] dig показывает правильный IP

Конфигурация репозитория
  [ ] ingress.yaml: ваш домен
  [ ] cluster-issuer-*.yaml: ваш email
  [ ] argocd/application.yaml: ваш repoURL
  [ ] kustomization.yaml: newName с вашим Docker Hub username

GitHub
  [ ] DOCKERHUB_USERNAME secret добавлен
  [ ] DOCKERHUB_TOKEN secret добавлен
  [ ] Workflow permissions: Read and write

Секреты кластера
  [ ] .secrets заполнен (не пустой!)
  [ ] Sealed Secrets Controller установлен
  [ ] make seal-secrets выполнен
  [ ] sealed-secret.yaml закоммичен
  [ ] Master-ключ сохранён в безопасном месте

Кластерные компоненты
  [ ] cert-manager установлен
  [ ] ClusterIssuer: READY=True
  [ ] ArgoCD установлен
  [ ] argocd/application.yaml применён

Деплой
  [ ] CI pipeline зелёный
  [ ] Все поды в habit-pet-staging: Running
  [ ] Certificate: READY=True
  [ ] https://your-domain.com доступен
  [ ] Smoke-test пройден
  [ ] Grafana пароль сменён
```

---

## Решение типичных проблем

### Поды не стартуют: `ImagePullBackOff`

```bash
kubectl describe pod <pod-name> -n habit-pet-staging | grep -A5 "Events"
# Error: ErrImagePull — image "habit-pet/backend:staging" not found
```

**Причина:** `kustomization.yaml` не содержит `newName` с вашим Docker Hub username.
**Решение:** Добавить `newName` (Шаг 4.4) и запустить pipeline.

---

### cert-manager не выдаёт сертификат

```bash
kubectl describe certificate habit-pet-tls -n habit-pet-staging
kubectl describe challenge -n habit-pet-staging
```

Частые причины:
- DNS ещё не распространился (подождать до 24 часов, обычно 5–15 мин)
- Порт 80 заблокирован firewall'ом (Let's Encrypt HTTP-01 challenge требует порт 80)
- Неверный домен в `ingress.yaml`

---

### ArgoCD показывает OutOfSync после sync

```bash
kubectl get application habit-pet-staging -n argocd -o yaml | grep -A10 "conditions"
```

Если статус `Synced` но `Degraded` — проблема в самих подах (не в ArgoCD). Проверить:

```bash
kubectl get pods -n habit-pet-staging
kubectl logs -n habit-pet-staging deploy/backend --tail=30
```

---

### Sealed Secrets: `no key could decrypt secret`

Контроллер не может расшифровать — скорее всего, `sealed-secret.yaml` зашифрован под другой кластер. Нужно повторно запечатать под текущий кластер:

```bash
make seal-secrets
git add k8s/base/sealed-secret.yaml && git commit -m "secrets: reseal for new cluster"
git push
```
