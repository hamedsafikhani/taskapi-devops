

1. آماده‌سازی محیط
2. بازرسی کد قبل از داکرایز
3. داکرایز کردن اپلیکیشن (بهینه)
4. نوشتن docker-compose
5. امنیت و کیفیت ایمیج
6. عملیات روزمره DevOps
7. جمع‌بندی
#### phase 1
in hp laptop /home/mint/devopsLearning/exwithclaud/taskapi
```
sudo apt-get install -y \
  docker-ce \
  docker-ce-cli \
  containerd.io \
  docker-buildx-plugin \
  docker-compose-plugin
```

| نقش                                                                      | پکیج                    |
| ------------------------------------------------------------------------ | ----------------------- |
| دیمن (سرور) داکر                                                         | `docker-ce`             |
| خود دستور `docker`                                                       | `docker-ce-cli`         |
| ران‌تایم سطح پایین که کانتینرها رو واقعاً اجرا می‌کنه                    | `containerd.io`         |
| موتور build مدرن (BuildKit) — برای multi-stage و cache mount لازمش داریم | `docker-buildx-plugin`  |
| همون `docker compose` نسخه v2                                            | `docker-compose-plugin` |
### قدم ۱.۲ — بازرسی دستی (قبل از هر ابزاری)

اولین کاری که یه DevOps می‌کنه اینه که ساختار رو بفهمه. اول یه نگاه کلی:
`wc -l app/main.py requirements.txt config.ini`
حالا شکار دستی. اولین حربه، جست‌وجوی **کلمات کلیدی مشکوک** است:
`grep -rniE "password|passwd|secret|token|api[_-]?key|access[_-]?key|credential" .`
`-r` بازگشتی، `-n` شماره خط، `-i` بی‌توجه به بزرگی حروف، `-E` رجکس توسعه‌یافته.

بعد، شکار بر اساس **الگوی خود سکرت** نه اسمش — چون خیلی وقت‌ها متغیر اسم بی‌ربطی داره:
`grep -rnE "AKIA[0-9A-Z]{16}" .`
`grep -rnE "sk_(live|test)_[0-9a-zA-Z]{10,}" .`
`grep -rnE "postgres(ql)?://[^ \"']+" .`

اولی کلید AWS، دومی کلید Stripe، سومی connection string دیتابیس با پسورد داخلش.

`grep -rnE "['\"][A-Za-z0-9/+=_-]{32,}['\"]" .`


اگه چنان چه داده ای که نباید commit میشده ولی شده در تاریخچه گیت میمونه اگه push شده باشه که دیگه خیلی اوضاع خرابه باید بعد از حذف تاریخچه چیزی که لو رفته رو اکسپایر کنی

ابزاری که کمک میکنه اینارو ببینیم : 

`cd ~/devopsLearning/exwithclaud/taskapi`
`docker run --rm -v "$(pwd):/repo" zricethezav/gitleaks:latest detect --source /repo --verbose`
این حتی در تاریخچه های کامیت هم میگرده

همچنین به صورت دستی میشه با 
`git log --all -p | grep -nE "ghp_|SG\.|Pr0d_P@ss"`
`git log -p`
`git log --all --oneline --name-only --diff-filter=A | head -20`
`git show $(git log --all --format=%H -- .env | head -1):.env`
 دید.
 
 درس کلیدی: هیچ ابزاری صددرصد نیست. gitleaks چیزهایی رو می‌گیره که تو از دست می‌دی، و تو چیزهایی رو می‌گیری که اون از دست می‌ده. جفتش لازمه.

 ### خروجی ساختاریافته و کانفیگ سفارشی

اول خروجی JSON بگیر (این چیزیه که در CI به کارت میاد):
`docker run --rm -v "$(pwd):/repo" zricethezav/gitleaks:latest \`
  `detect --source /repo --report-format json --report-path /repo/gitleaks-report.json`

`echo "exit code: $?"`
`cat gitleaks-report.json | head -30`

به **exit code** دقت کن — اگر نشتی پیدا کنه `1` برمی‌گردونه. همینه که در پایپلاین CI باعث fail شدن build می‌شه.

ما میتونیم برای این gitleaks سفارشی شده قانون بنویسیم در .gitleaks.toml


الان می‌تونی سکرت پیدا کنی. ولی کار DevOps این نیست که هر بار دستی چک کنه — کارش اینه که **جلوی ورود سکرت جدید رو بگیره**.
خودکارسازی: pre-commit hook
```
mkdir -p .githooks

cat > .githooks/pre-commit << 'EOF'
#!/usr/bin/env bash
set -euo pipefail

echo "🔍 Scanning staged changes for secrets..."

docker run --rm \
  -v "$(pwd):/repo" \
  zricethezav/gitleaks:latest \
  protect --staged --source /repo --config /repo/.gitleaks.toml --verbose

echo "✅ No secrets detected."
EOF

chmod +x .githooks/pre-commit
git config core.hooksPath .githooks
```

د `protect` سریعه چون تاریخچه رو نمی‌خونه. `detect` کامله ولی روی مخزن بزرگ کند می‌شه.


`git commit -m "bypass test" --no-verify` دور زدن هوک ها

هوک کل ماجرا نیست `--no-verify` تمام هوک‌ها رو دور می‌زنه. یعنی **pre-commit hook هیچ‌وقت لایه‌ی امنیتی واقعی نیست** — فقط کمک به توسعه‌دهنده‌ی خوش‌نیته. لایه‌ی واقعی باید سمت سرور باشه: CI pipeline یا push rule در گیت‌لب.

# پاک‌سازی سکرت‌ها از کد

قدم اول ساخت .gitignore
```
cat > .gitignore << 'EOF'
Secrets & local config
.env
.env.*
!.env.example
.pem
*.key
config.ini

Python
pycache/
.pycod
.venv/
venv/
*.egg-info/

Reports
gitleaks-report.json

IDE
.idea/
.vscode/
EOF
```

همیشه با دستورات `git status` و `git log --oneline` باید چک کنیم داریم چیکار میکنیم
اگه چیزی بود که نباید کامیت میشد با `git reset --hard HEAD~1` باید به کامیت قبل برگردیم
کارایی که در کامیت های بعدی کردیم در این صورت پاک میشن و دوباره باید تست بگیریم

این دستور `git rm --cached config.ini` فایل رو از هارد پاک نمیکنه ولی از ایندکس چرا

الان کاری که می کنیم اینه که داده های مهم رو از حالت hardcode در میاریم یه فایل جدا میسازیم به اسم config.py که همه متغییرها منسجم یک جا باشن بعد یک .env.example که نمونه باشه و فایل requirement.txt  رو حتما چک میکنیم که همه کتابخونه ها دارای ورژن استاتیک باشن بعد اسکن مجدد میکنیم
docker run --rm -v "$(pwd):/repo" zricethezav/gitleaks:latest \
  detect --source /repo --config /repo/.gitleaks.toml --no-git --verbose
  
  فلگ جدید: `--no-git` یعنی «تاریخچه رو کاری نداشته باش، فقط **فایل‌های فعلی** روی دیسک رو اسکن کن». این دقیقاً چیزیه که الان می‌خوایم بدونیم
وقتی این دو دستور رو همزمان میزنیم 
```
echo "=== فایل‌های فعلی "
docker run --rm -v "$(pwd):/repo" zricethezav/gitleaks:latest \
  detect --source /repo --config /repo/.gitleaks.toml --no-git 2>&1 | tail -3

echo "=== کل تاریخچه "
docker run --rm -v "$(pwd):/repo" zricethezav/gitleaks:latest \
  detect --source /repo --config /repo/.gitleaks.toml 2>&1 | tail -3
```
  
  میبینیم که در کل تاریخچه یه جاهایی رو ریدیم. ولی حالت فعلی حالت درستیه
  اینجا باید پاکسازی تاریخچه داشته باشیم
  یا git-filter-repo
  یا رد شدن
  که همیشه اولی رو باید انجام داد
  **تاریخچه رو واقعاً بازنویسی کنیم.** یاد می‌گیری چطور در دنیای واقعی سکرت رو از مخزن پاک کنی. عوارضش: تمام hashها عوض می‌شن، `push --force` لازمه، و اگر کسی دیگه کلون کرده بود کارش می‌شکنه.
  بازنویسی تاریخچه **برگشت‌ناپذیره**. اول یه کپی کامل
  ### نصب git-filter-repo

طبق عادتی که گرفتیم، با داکر — بدون آلوده کردن سیستم. ولی این ابزار ایمیج رسمی نداره، پس یه ایمیج کوچک خودمون می‌سازیم:
```
cd ~/devopsLearning/exwithclaud/taskapi

cat > /tmp/Dockerfile.filter-repo << 'EOF'
FROM python:3.12-alpine
RUN apk add --no-cache git && pip install --no-cache-dir git-filter-repo2.47.0
WORKDIR /repo
ENTRYPOINT "git-filter-repo"
EOF

docker build -t local/git-filter-repo:2.47.0 -f /tmp/Dockerfile.filter-repo /tmp
```

بعد همه چیزایی که باید عوض شه مثلا
```
cat > /tmp/secrets-to-purge.txt << 'EOF'
SuperSecret123!==>***REMOVED***
django-insecure-----==>***REMOVED***
my-jwt-signing-key-2024==>***REMOVED***
----/---/---==>***REMOVED***
------==>***REMOVED***
Pr0d_P@ss_2024==>***REMOVED***
R3d1sP@ssw0rd==>***REMOVED***
ghp_--------==>***REMOVED***
P-----4==>***REMOVED***
---- ---- ---- ----==>***REMOVED***
EOF

cat /tmp/secrets-to-purge.txt
```



```
docker run --rm \
  -v "$(pwd):/repo" \
  -v /tmp/secrets-to-purge.txt:/tmp/purge.txt:ro \
  --user "(id -u):(id -g)" \
  -e HOME=/tmp \
  local/git-filter-repo:2.47.0 \
  --replace-text /tmp/purge.txt --dry-run
```

اینجا `--dry-run` تغییری نمی‌ده، فقط نتیجه رو در فایل‌های موقت می‌نویسه. 


اگه مشکلی نبود 
```
docker run --rm \
  -v "$(pwd):/repo" \
  -v /tmp/secrets-to-purge.txt:/tmp/purge.txt:ro \
  --user "$(id -u):$(id -g)" \
  -e HOME=/tmp \
  local/git-filter-repo:2.47.0 \
  --replace-text /tmp/purge.txt --dry-run **--force**
```
  
  خروجی رو اینجا میشه دید
```
diff .git/filter-repo/fast-export.original .git/filter-repo/fast-export.filtered
```
  
  
  ### اجرای واقعی

اگر diff قانعت کرد، `--dry-run` رو بردار
```
docker run --rm \
  -v "$(pwd):/repo" \
  -v /tmp/secrets-to-purge.txt:/tmp/purge.txt:ro \
  --user "$(id -u):$(id -g)" \
  -e HOME=/tmp \
  local/git-filter-repo:2.47.0 \
  --replace-text /tmp/purge.txt --force
```
  
  
  بعد 
```
  git log --oneline 
  git remote -v
```
  
  ⚠️ **پیش‌بینی:** `git remote -v` خالی برمی‌گرده. `filter-repo` عمداً remote رو حذف می‌کنه تا به‌طور تصادفی تاریخچه‌ی بازنویسی‌شده رو push نکنی. این feature است نه bug — و در قدم بعد دستی برش می‌گردونیم.
  
  
  تایید نهایی :
```
  docker run --rm -v "$(pwd):/repo" zricethezav/gitleaks:latest \
  detect --source /repo --config /repo/.gitleaks.toml --verbose 2>&1 | tail -20

git log --all -p | grep -cE "ghp_|sk_live_|SuperSecret123|P@ssw0rd2024|Pr0d_P" || echo "✅ CLEAN"
git log --all -p | grep -c "REMOVED"
```


اگه اینجا در چک کردن هوک خطا پیدا کرد مثلا Finding: DB_PASSWORD = "***REMOVED***" Secret: ***REMOVED***

باید یک allowlist بسازیم
```
cat >> .gitleaks.toml << 'EOF'

[allowlist]
description = "Ignore redaction placeholders left by history rewrite"
regexes = [
    '''\*\*\*REMOVED\*\*\*''',
    '''(?i)(changeme|placeholder|your[-_]?\w+[-_]?here|example|dummy|fake)''',
]
paths = [
    '''\.env\.example$''',
    '''\.gitleaks\.toml$''',
]
EOF

cat .gitleaks.toml
```

- — هر یافته‌ای که مقدارش این الگوها باشه نادیده گرفته می‌شه

  
  د **paths** — کل این فایل‌ها نادیده گرفته می‌شن (`.env.example` عمداً متغیرهای حساس رو نام می‌بره)
  
  

| نتیجه                                                                     | قدم              |
| ------------------------------------------------------------------------- | ---------------- |
| سریع، ولی نقطه‌ی کور دارد — و تاریخچه را نمی‌بیند                         | grep دستی        |
| ۳ یافته با الگوهای شناخته‌شده                                             | gitleaks پیش‌فرض |
| ۸ یافته — با دو دور اصلاح رجکس (capture group، greedy matching)           | قوانین سفارشی    |
| کمک است نه کنترل؛ `--no-verify` دورش می‌زند                               | pre-commit hook  |
| د `_required` بدون default، `__repr__` که پسورد را مخفی می‌کند، fail-fast | بازنویسی کد      |
| تاریخچه پاک شد، تمام hashها عوض شدند، remote حذف شد                       | git-filter-repo  |
| جلوگیری از false positive بعد از remediation                              | allowlist        |

#### phase 2 داکرایز کردن
اول همینجوری یه داکرفایل بد مینویسیم

```
FROM python:3.12
WORKDIR /app
COPY . .
RUN pip install -r requirements.txt
EXPOSE 8000
CMD uvicorn app.main:app --host 0.0.0.0 --port 8000
```

اما این فایل اشکالات زیادی داره.
حداقل ۶ اشتباه هست.
### شش مشکل Dockerfile.v1

بذار ببینیم چندتاش رو خودت دیدی:

**۱. `در FROM python:3.12` بدون تگ دقیق** — این ایمیج کامل دبیانه با gcc، make، و کلی ابزار build که در runtime لازم نیست. عامل اصلی اون ۱.۱۸ گیگ.

**۲. `در COPY . .` قبل از `pip install`** — قاتل کش. هر بار یک کاراکتر در `main.py` عوض کنی، لایه‌ی `COPY` باطل می‌شه و **تمام لایه‌های بعدی** از نو ساخته می‌شن؛ یعنی `pip install` کامل دوباره اجرا می‌شه.

**۳. بدون `.dockerignore`** — پوشه‌ی `.git` (که الان با تاریخچه‌اش چند مگابایته)، `.env` اگر باشه، `__pycache__` — همه وارد ایمیج می‌شن. یعنی **سکرت می‌تونه از این راه به ایمیج نشت کنه**، حتی اگر در گیت نباشه.

**۴. اجرا با root** — اگر مهاجم به اپ نفوذ کنه، داخل کانتینر root است.

**۵. `در CMD` به شکل shell** — اپ زیر `/bin/sh -c` اجرا می‌شه، پس PID 1 خود shell است نه uvicorn. سیگنال `SIGTERM` به uvicorn نمی‌رسه و موقع `docker stop` بعد از ۱۰ ثانیه با `SIGKILL` کشته می‌شه. یعنی **shutdown تمیز نداری** — کانکشن‌های باز قطع می‌شن.

**۶. بدون HEALTHCHECK** — داکر نمی‌فهمه اپ سالمه یا نه.

اولین کاری که همیشه میکنیم مثل .gitignore باید یه فایل درست کنیم به اسم .dockerignore که بسته به زبان برنامه نویسی متفاوت هست.
```
cat > .dockerignore << 'EOF'
Git
.git
.gitignore
.githooks

Secrets
.env
.env.*
!.env.example
.pem
*.key
config.ini

Python artifacts
pycache/
.pycod
*.egg-info/
.venv/
venv/
.pytest_cache/
.mypy_cache/

Docker
Dockerfile*
compose*.yaml
docker-compose*.yml
.dockerignore

Docs & tooling
README.md
docs/
notes/
.gitleaks.toml
gitleaks-report.json

IDE
.idea/
.vscode/
EOF
```

نکته‌ی مهم: `Dockerfile*` هم داخلشه. Dockerfile نیازی نیست داخل ایمیج باشه — build context جداست از محتوای ایمیج.
مرحله بعد ایجاد داکر فایل بهینه هست

```
cat > Dockerfile << 'EOF'
syntax=docker/dockerfile:1.7

---------- Stage 1: build dependencies ----------
FROM python:3.12-slim-bookworm AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

Only the dependency manifest — maximises layer cache hits
COPY requirements.txt .

RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --prefix=/install -r requirements.txt

---------- Stage 2: runtime ----------
FROM python:3.12-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/install/bin:$PATH" \
    PYTHONPATH="/install/lib/python3.12/site-packages"

curl is needed by HEALTHCHECK; libpq for psycopg2 runtime
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl libpq5 \
    && rm -rf /var/lib/apt/lists/*

Non-root user
RUN groupadd --gid 10001 appuser \
    && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin appuser

COPY --from=builder /install /install

WORKDIR /app
COPY --chown=10001:10001 app/ ./app/

USER 10001:10001

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD curl -fsS http://localhost:8000/health || exit 1

Exec form: uvicorn becomes PID 1 and receives SIGTERM directly
CMD "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"
EOF
```

**چرا `slim-bookworm` نه `alpine`؟** alpine کوچک‌تره ولی از musl libc به‌جای glibc استفاده می‌کنه. برای پکیج‌های پایتون که wheel کامپایل‌شده دارن (مثل `psycopg2-binary`)، معمولاً wheel آماده برای musl وجود نداره، پس pip مجبور می‌شه از سورس کامپایل کنه — build کندتر، ایمیج بزرگ‌تر، و گاهی مشکلات runtime عجیب. `slim` نقطه‌ی تعادل خوبیه.

**`د --mount=type=cache`** — کش pip بین buildها حفظ می‌شه ولی وارد لایه نمی‌شه. این نیاز به BuildKit داره؛ همون که با آپگرید داکر فعال شد.

**`د USER 10001:10001` با عدد نه اسم** — چون در Kubernetes و اسکن‌های امنیتی، عدد صریح قابل بررسیه. `USER appuser` هم کار می‌کنه ولی ابزارها نمی‌تونن تشخیص بدن root است یا نه.

**`د COPY --chown`** — بدون این، فایل‌ها مال root می‌شن و کاربر appuser فقط خواندنی دسترسی داره. اینجا مشکلی نیست ولی عادت خوبیه.

برنامه باید جوری نوشته بشه که fail-fast داشته باشه یعنی اگه مثلا متغییری نبود سریع اررور بده مثلا پسورد دیتابیس اگه نبود اررور بده نه اینکه بخواد بدون پسورد کانکت بشه
در ابتدا میتونیم با خود داکر متغیر هارو پاس بدیم تا از سلامت نرم افزارمون مطمین بشیم.
با این کامند docker run --rm taskapi:v2 id میتونیم شماره یوزری که داکر باهاش کار میکنه رو چک کنیم.


#### Phase 3 - Compose - معماری چند سرویسی

نرم افزار ما به دیتابیس و ردیس نیاز داره اینجا جایی هست که compose میاد تا همه چی رو با هم بیاره بالا.
اول باید فایل محیطی (env.) رو ایجاد کرد.
```
cat > .env << 'EOF'
POSTGRES_DB=taskdb
POSTGRES_USER=taskuser
POSTGRES_PASSWORD=dev_only_change_me

DB_HOST=db
DB_PORT=5432
DB_NAME=taskdb
DB_USER=taskuser
DB_PASSWORD=dev_only_change_me

REDIS_HOST=cache
REDIS_PORT=6379

DEBUG=true
CACHE_TTL=30
EOF

grep -n "^.env" .gitignore 
چک کردن که در gitignore هست
```

نوشتن فایل compose.yaml
```
cat > compose.yaml << 'EOF'
services:
  api:
    build:
      context: .
      dockerfile: Dockerfile
    image: taskapi:v2
    restart: unless-stopped
    env_file: .env
    ports:
      - "8000:8000"
    depends_on:
      db:
        condition: service_healthy
      cache:
        condition: service_healthy
    networks:
      - backend

  db:
    image: postgres:16-alpine
    restart: unless-stopped
    environment:
      POSTGRES_DB: ${POSTGRES_DB}
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER} -d ${POSTGRES_DB}"]
      interval: 5s
      timeout: 5s
      retries: 10
      start_period: 10s
    networks:
      - backend

  cache:
    image: redis:7-alpine
    restart: unless-stopped
    command: ["redis-server", "--save", "60", "1", "--appendonly", "no"]
    volumes:
      - redisdata:/data
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 3s
      retries: 5
    networks:
      - backend

volumes:
  pgdata:
  redisdata:

networks:
  backend:
    driver: bridge
EOF
```
نکات کلیدی که در فایل هست:

**`د depends_on` با `condition: service_healthy`** — این تفاوت اساسی با `depends_on` ساده‌ست. حالت ساده فقط منتظر **شروع** کانتینر می‌مونه، نه **آماده شدنش**. پستگرس چند ثانیه طول می‌کشه تا واقعاً کانکشن بپذیره. بدون این شرط، اپ زودتر بالا میاد و همون خطای `Connection refused` رو می‌گیره.

**نبود `ports` برای db و cache** — عمدیه. دیتابیس نباید روی هاست expose بشه؛ فقط سرویس‌های داخل شبکه‌ی `backend` بهش دسترسی دارن. این یه اصل امنیتی مهمه.

با docker compose config میتونی متغیرهارو جایگزین شده در فایل compose ببینی.
بعد با docker compose up -d میاریم بالا و با docker ps و docker compose logs چک میکنیم.
برای اینکه ببینیم ترتیب اجرا واقعا همونیه که ما خواستیم `docker compose logs --timestamps | sort -k2` رو بزنیم لاگ رو به ترتیب میبینیم.

الان دیتا با پایین اومدن سرویس docker compose down و دوباره با docker compose up -d  میمونه و دیتا persist هست. ولی اگه با docker compose down -v  بزنیم تمام volume هارو هم پاک میکنه.
برای دیدن volume ها از docker volume ls لاستفاده می کنیم.

آیا شبکه واقعاً ایزوله است؟
`curl -s --max-time 3 localhost:5432 ; echo "exit: $?"` 
باید خطا بده
ولی 
`docker compose exec api sh -c "getent hosts db cache"`
باید کار کنه.

#### pahse 4 - امنیت و سخت‌سازی
 ما میتونیم با trivy بریم داخل کانتینر و امینت رو بررسی کنیم. خودش اینکار رو می کنه. باید بعد از اینکه مشکلات پیدا شد بتوانیم حل کنیم. بعضی از آن ها قابل حل هست مثلا کتابخانه های پایتون با آپگرید کردنشان ممکن است مشکل حل شود. ولی بعضی ها مربوط به سیستم عامل هست. اگر بخش هایی از سیستم عامل مورد نیاز ما نبود را میتوانیم حذف کنیم. یا شاید از distroless استفاده کنیم. ولی ممکن هست distroless از حالت عادی مشکل های امنیتی بیشتری هم داشته باشد. باید با این ابزار مدام اسکن کرد. برای مثال curl خودش یک باگ امنیتی هست میتونیم این رو برداریم و در healthcheck از ابزارهای پایتونی استفاده کنیم بجای curl.
```
 docker run --rm \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v trivy-cache:/root/.cache \
  aquasec/trivy:latest image --severity HIGH,CRITICAL taskapi:v2
```
توضیح دو تا mount:

**`د /var/run/docker.sock`** — سوکت داکر رو داخل کانتینر می‌بره تا trivy بتونه ایمیج‌های محلی رو ببینه. ⚠️ این کار در واقع **دسترسی کامل به داکر هاست** می‌ده — کانتینری که این سوکت رو داره می‌تونه هر کانتینر دیگه‌ای بسازه، از جمله یکی با دسترسی root به کل فایل‌سیستم. فقط برای ابزارهایی که بهشون اعتماد داری.

**`د trivy-cache`** — دیتابیس آسیب‌پذیری‌ها چند صد مگابایته. با volume نگهش می‌داریم تا هر بار دانلود نشه.

```
docker run --rm \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v trivy-cache:/root/.cache \
  aquasec/trivy:latest image --severity HIGH,CRITICAL --scanners vuln \
  taskapi:v3 2>&1 | grep -A5 "Report Summary"
```
اون `--scanners vuln` سرعت رو زیاد می‌کنه (secret scanning رو خاموش می‌کنه)


###### کاهش آسیب‌پذیری‌های OS
**. حذف `curl`.** ما فقط برای HEALTHCHECK نصبش کردیم — و پنج تا از اون CVEها مال curl و libcurl4 هستن. پایتون خودش می‌تونه health check بزنه:
```
HEALTHCHECK CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/health').status==200 else 1)"
```
**۲. آپدیت پکیج‌های سیستم** در زمان build با `apt-get upgrade`.

**۳. تغییر base image** به چیزی با سطح حمله‌ی کمتر — مثل distroless که اصلاً shell و package manager نداره

###### کاهش سطح حمله‌ی OS
```
cat > Dockerfile.v4 << 'EOF'
syntax=docker/dockerfile:1.7

---------- Stage 1: build ----------
FROM python:3.12-slim-bookworm AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app
COPY requirements.txt .

RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --prefix=/install -r requirements.txt

---------- Stage 2: runtime ----------
FROM python:3.12-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/install/bin:$PATH" \
    PYTHONPATH="/install/lib/python3.12/site-packages"

Patch OS packages, install only libpq5 (no curl), then purge caches
RUN apt-get update \
    && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends libpq5 \
    && apt-get purge -y --auto-remove \
    && rm -rf /var/lib/apt/lists/* /var/cache/apt/* /usr/share/doc /usr/share/man

RUN groupadd --gid 10001 appuser \
    && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin appuser

COPY --from=builder /install /install

WORKDIR /app
COPY --chown=10001:10001 app/ ./app/

USER 10001:10001

EXPOSE 8000

No curl needed — Python stdlib does the probe
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD "python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status200 else 1)"

CMD "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"
EOF
```
سه تغییر کلیدی:

**`د apt-get upgrade -y`** — تمام پکیج‌های سیستم رو به آخرین نسخه‌ی موجود در مخزن دبیان می‌بره. این خیلی از CVEهایی رو که پچ دارن ولی در base image اعمال نشدن، حل می‌کنه.

**حذف `curl`** — پنج CVE مستقیماً به curl و libcurl4 مربوط بودن. HEALTHCHECK حالا با `urllib` از کتابخانه‌ی استاندارد پایتون کار می‌کنه. مزیت جانبی: یک باینری کمتر برای مهاجم که ازش برای دانلود payload استفاده کنه.

**حذف docs و man pages** — حجم کمتر، بدون تأثیر بر عملکرد.
```
time docker build --no-cache -t taskapi:v4 -f Dockerfile.v4 .
docker images taskapi

docker run --rm \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v trivy-cache:/root/.cache \
  aquasec/trivy:latest image --severity HIGH,CRITICAL --scanners vuln \
  taskapi:v4 2>&1 | grep -E "^(Python|Total|taskapi)"
```

###### قدم بعدی Distroless هست
اهرم سوم. distroless یعنی ایمیجی که **فقط runtime داره** — نه shell، نه package manager، نه ابزار سیستمی.
```
cat > Dockerfile.v5 << 'EOF'
syntax=docker/dockerfile:1.7

FROM python:3.12-slim-bookworm AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app
COPY requirements.txt .

RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --prefix=/install -r requirements.txt

---------- Runtime: distroless ----------
FROM gcr.io/distroless/python3-debian12:nonroot AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH="/install/lib/python3.12/site-packages"

COPY --from=builder /install /install

WORKDIR /app
COPY --chown=nonroot:nonroot app/ ./app/

USER nonroot

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD "python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status200 else 1)"

ENTRYPOINT "python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"
EOF
```
سه تفاوت مهم با نسخه‌های قبل:

**`د ENTRYPOINT` با `python -m`** نه `uvicorn` مستقیم — چون distroless اسکریپت‌های `/install/bin` رو در PATH نداره و اصلاً shell نداره که PATH رو resolve کنه.

**`د USER nonroot`** — این ایمیج از قبل کاربر `nonroot` (UID 65532) داره؛ نیازی به `groupadd` نیست (و ابزارش هم وجود نداره).

**بدون هیچ `RUN`** در stage دوم — چون shell نیست، `RUN` کار نمی‌کنه.

⚠️ پیش‌بینی: ممکنه `psycopg2-binary` مشکل پیدا کنه چون به `libpq` نیاز داره و distroless شاید نداشته باشدش.

در مثال ما با این کار حجم کم شد ولی آسیب پذیری بیشتر شد.


###### سخت‌سازی runtime
تا الان ایمیج را امن کردیم. حالا سؤال دوم: **کانتینر با چه اختیاراتی اجرا می‌شود؟**
خروجی 
```
docker compose exec api cat /proc/1/status
```
دو فیلد CapPrm|CapEff توانایی‌های کرنل است.
داکر به صورت پیش فرض ۱۴ تا capability میدهد. (که امکان packet sniffing و ARP spoofing می‌دهد).
اگر اپ ما به این capability ها نیاز نداشت بهتر است که آن را در compose فایل محدود کنیم.
اضافه کردن این خطوط باعث میشه که محدود کنیم.
**سخت‌سازی باید متناسب با نیاز واقعی هر سرویس باشد**
```
security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
    read_only: true
    tmpfs:
      - /tmp:size=64M,mode=1777
    deploy:
      resources:
        limits:
          cpus: "1.0"
          memory: 512M
        reservations:
          memory: 128M
```


| اثر                 | گزینه                                                                                            |
| ------------------- | ------------------------------------------------------------------------------------------------ |
| `no-new-privileges` | باینری setuid نمی‌تواند دسترسی بالا بگیرد — جلوی یک کلاس کامل از privilege escalation را می‌گیرد |
| `cap_drop: ALL`     | تمام توانایی‌های کرنل حذف می‌شوند                                                                |
| `read_only: true`   | فایل‌سیستم ریشه فقط‌خواندنی؛ مهاجم نمی‌تواند webshell بنویسد یا باینری جایگزین کند               |
| `tmpfs: /tmp`       | چون ریشه read-only شد، فضای نوشتنی موقت در RAM می‌دهیم                                           |
| `limits`            | سقف CPU و RAM — دفاع در برابر memory leak و DoS                                                  |
برای `db`:
```
security_opt:
      - no-new-privileges:true
    deploy:
      resources:
        limits:
          memory: 512M
```
برای cashe
```
security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
    deploy:
      resources:
        limits:
          memory: 256M
```
**چرا برای `db` مثل بقیه `cap_drop: ALL` و `read_only` نگذاشتیم؟** چون پستگرس در entrypoint خودش `chown` می‌زند (نیاز به `CAP_CHOWN`) و به دایرکتوری داده دسترسی نوشتن دارد. اگر همه را drop کنی، بالا نمی‌آید.

اما redis به - SETUID - SETGID نیاز داره پس باید یا در آن 
```
cap_drop:
      - ALL
    cap_add:
      - SETUID
      - SETGID
```
یا بهتره که
```
cache:
    image: redis:7-alpine
    
    user: "999:1000"
    
    restart: unless-stopped
    command: ["redis-server", "--save", "60", "1", "--appendonly", "no"]
    security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
    volumes:
      - redisdata:/data
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 3s
      retries: 5
    deploy:
      resources:
        limits:
          memory: 256M
    networks:
      - backend
```
باید اول `docker volume rm taskapi_redisdata` بزنیم چون با یوزر دیگری ساخته شده بود.


#### Phase 5 - عملیات
**بکاپ و restore پستگرس.** مهم‌ترین مهارت عملیاتی. بکاپ گرفتن ساده است؛ **تست کردن restore** آن چیزی است که اکثر تیم‌ها فراموش می‌کنند تا روزی که لازم شود.

**۵.۲ — دیباگ کانتینر.** لاگ‌گیری، `exec`، بررسی شبکه، و اینکه وقتی کانتینر بالا نمی‌آید چه کنی.

**۵.۳ — مدیریت لاگ و فضای دیسک.** لاگ داکر به‌صورت پیش‌فرض **بی‌نهایت رشد می‌کند** — یکی از رایج‌ترین دلایل پر شدن دیسک سرور.

**۵.۴ — تگ‌گذاری و push به registry.**


**بکاپ و restore پستگرس

```
mkdir -p backups

docker compose exec -T db pg_dump \
  -U taskuser -d taskdb --clean --if-exists \
  > backups/taskdb-$(date +%Y%m%d-%H%M%S).sql

ls -lh backups/
head -20 backups/*.sql
```
نکات:

`د -T` یعنی بدون TTY. بدون این، خروجی با کاراکترهای کنترلی آلوده می‌شود و فایل SQL خراب می‌شود — یک تله‌ی کلاسیک.

`د --clean --if-exists` باعث می‌شود اسکریپت restore ابتدا جداول موجود را حذف کند، پس روی دیتابیس غیرخالی هم قابل اجراست.

این دو فلگ کاری با خود عملیات دامپ ندارند — روی محتوای فایل SQL خروجی اثر می‌گذارند، برای زمانی که بخواهید آن را **restore** کنید.
خلاصه: `--clean` می‌گوید «قبلش پاک کن»، `--if-exists` می‌گوید «اگر نبود، شکایت نکن».

همیشه باید کارها رو به صورت اسکریپت در بیاریم 
```
cat > backup.sh << 'EOF'
#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./backups}"
STAMP="$(date +%Y%m%d-%H%M%S)"
TMP="$(mktemp)"
OUT="${BACKUP_DIR}/taskdb-${STAMP}.sql.gz"

mkdir -p "$BACKUP_DIR"
trap 'rm -f "$TMP"' EXIT

echo "Dumping database..."
docker compose exec -T db pg_dump \
  -U "${DB_USER:-taskuser}" -d "${DB_NAME:-taskdb}" \
  --clean --if-exists > "$TMP"

# A dump that produced nothing is a failure, not a backup
if [ ! -s "$TMP" ]; then
  echo "ERROR: dump is empty — aborting." >&2
  exit 1
fi

if ! grep -q "PostgreSQL database dump complete" "$TMP"; then
  echo "ERROR: dump appears truncated — aborting." >&2
  exit 1
fi

gzip -c "$TMP" > "$OUT"
echo "OK: $OUT ($(du -h "$OUT" | cut -f1))"
EOF

chmod +x backup.sh
./backup.sh
ls -lh backups/
```

همیشه باید حواسمون باشه backupها به گیت نروند
```
grep -n "backups" .gitignore || echo "backups/" >> .gitignore
grep -n "backups" .gitignore
```

همیشه باید بعد از بکاپ یک تست restore هم انجام بشه پس باید یه دیتابیس ساخته بشه صرفا برای تست restore
```
docker compose exec -T db psql -U taskuser -d postgres \
  -c "DROP DATABASE IF EXISTS restore_test;" \
  -c "CREATE DATABASE restore_test;"

zcat backups/*.sql.gz | docker compose exec -T db psql -U taskuser -d restore_test

docker compose exec -T db psql -U taskuser -d restore_test \
  -c "\dt" -c "SELECT * FROM tasks;"
```

بهتره که در پایان دیتابیس تست دیلیت شه
```
docker compose exec -T db psql -U taskuser -d postgres -c "DROP DATABASE restore_test;"
```


#### مدیریت لاگ و فضای دیسک
یکی از رایج‌ترین دلایل خوابیدن سرور

برای دیدن مسیر لاگ یک کانتینر 
`docker inspect taskapi-api-1 --format '{{.LogPath}}'`

برای دیدن حجم
```
sudo ls -lh $(docker inspect taskapi-api-1 --format '{{.LogPath}}')
```
برای دیدن کانفیگ های روی لاگ
```
`docker inspect taskapi-api-1 --format '{{json .HostConfig.LogConfig}}'`
```
آن `LogConfig` احتمالاً `{"Type":"json-file","Config":{}}` است — یعنی **بدون هیچ محدودیتی**


سطح ۱ — پیش‌فرض کل daemon:
```
sudo mkdir -p /etc/docker
cat /etc/docker/daemon.json 2>/dev/null || echo "(no daemon.json yet)"
```
در صورت نبودن فایل
```
sudo tee /etc/docker/daemon.json > /dev/null << 'EOF'
{
  "log-driver": "json-file",
  "log-opts": {
    "max-size": "10m",
    "max-file": "3"
  }
}
EOF

sudo systemctl restart docker
```

**سطح ۲ — صریح در compose** (که مستقل از تنظیم هاست کار می‌کند و بهتر است):
به هر سرویس :
```
logging:
      driver: json-file
      options:
        max-size: "10m"
        max-file: "3"
```

#### تگ‌گذاری و registry
تگ برای اینه که بگیم کدام کد داخل ایمیج قرار داره و روش قدیمی v1 v2 v3 ... کارایی چندانی نداره
برای همین از tag های گیت کمک میگیریم.
```
`git rev-parse --short HEAD`
`git status --porcelain`
```
دستور اول ۷ کاراکتر اول hash کامیت آخر رو بر میگردونه و دستور دوم `git status` معمولی برای انسان نوشته شده — با متن توضیحی و رنگ. `--porcelain` همان اطلاعات را در قالبی می‌دهد که **اسکریپت** بتواند بخواند: هر خط یک فایل، با دو کاراکتر وضعیت در ابتدا
نکته‌ی کلیدی: اگر working tree تمیز باشد، `--porcelain` **هیچ خروجی‌ای نمی‌دهد** (صفر خط). این دقیقاً چیزی است که در شرط `if` به کارش می‌بریم:
```
if [ -n "$(git status --porcelain)" ]; then
```
یعنی «رشته غیرخالی است». پس این شرط یعنی: «اگر تغییر ذخیره‌نشده وجود دارد».
اسکریپت بیلد با تگ
```
cat > build.sh << 'EOF'
#!/usr/bin/env bash
set -euo pipefail

VERSION="${VERSION:-1.0.0}"
IMAGE="${IMAGE:-taskapi}"
SHA="$(git rev-parse --short HEAD)"

# Refuse to tag a build made from uncommitted code
if [ -n "$(git status --porcelain)" ]; then
  echo "ERROR: working tree is dirty — commit before building a tagged image." >&2
  exit 1
fi

TAG="${VERSION}-${SHA}"

docker build \
  --label "org.opencontainers.image.revision=$(git rev-parse HEAD)" \
  --label "org.opencontainers.image.version=${VERSION}" \
  --label "org.opencontainers.image.created=$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
  -t "${IMAGE}:${TAG}" \
  -t "${IMAGE}:${VERSION}" \
  .

echo "Built ${IMAGE}:${TAG}"
docker images "${IMAGE}" | head -5
EOF

chmod +x build.sh
```

. چرا دو تگ همزمان؟
```
-t "${IMAGE}:${TAG}"      # 1.0.0-a6d855e — دقیق و تغییرناپذیر
-t "${IMAGE}:${VERSION}"  # 1.0.0 — متحرک، به آخرین build همان نسخه اشاره می‌کند
```
تگ اول برای تولید است: می‌دانی دقیقاً چه چیزی اجرا می‌شود و می‌توانی به هر نقطه‌ای برگردی. تگ دوم برای راحتی است — کسی که می‌خواهد «نسخه‌ی ۱.۰.۰» را بگیرد، لازم نیست هش را بداند.

**د labelهای OCI**
```
--label "org.opencontainers.image.revision=$(git rev-parse HEAD)"
```
این متادیتا **داخل خود ایمیج** ذخیره می‌شود. حتی اگر تگ گم شود یا تغییر کند، می‌توانی بپرسی:
```
docker inspect <image> --format '{{json .Config.Labels}}'
```
و بفهمی از کدام commit ساخته شده. استاندارد OCI است، پس ابزارهای دیگر (اسکنرها، registryها، Kubernetes) هم می‌فهمندش.

#### چرا این شرط مهم است

اگر با کد commit‌نشده ایمیج بسازی و تگش را `1.0.0-a3f9c21` بگذاری، تگ **دروغ می‌گوید**. می‌گوید محتوای این ایمیج برابر commit `a3f9c21` است، در حالی که تغییرات ذخیره‌نشده هم داخلش رفته‌اند.

سه ماه بعد که مشکل پیدا می‌شود، آن commit را checkout می‌کنی و می‌بینی کد با رفتار تولید جور درنمی‌آید — و ساعت‌ها دنبال چیزی می‌گردی که اصلاً در گیت نیست.
در دستور `git status --porcelain` دو کاراکتر ابتدای هر خط معنا دارند. ستون اول = وضعیت در **staging area**، ستون دوم = وضعیت در **working tree**
- `M` = Modified
- `D` = Deleted
- `??` = Untracked

برای بررسی این که چه چیزایی حذف شدن و دیدن لاگ ها 
```
git log --oneline -3
git show --stat HEAD
```

اگر مشکلی نبود commit
```
git status
git add -A
git status --porcelain
```
بعد از `git add -A`، ستون اول باید پر شود (`A`, `M`, `D`) و ستون دوم خالی.
```
git commit -m "feat: add compose stack, runtime hardening, backup script"
git status --porcelain
git rev-parse --short HEAD
```
بعد از commit، `--porcelain` باید **کاملاً خالی** باشد — همان شرطی که `build.sh` می‌خواهد.

دیدن label ها:
```
docker inspect taskapi:1.0.0-df7f4f7 --format '{{json .Config.Labels}}' | python3 -m json.tool
```

#### push to registry
راه های مختلفی هست که من اینجا به یه سرور gitlab لوکال قراره پوش کنم
در گیت لب باید 
**Edit profile** → **Access Tokens** → **Add new token**

- **Name:** `docker-registry`
- **Expiration:** یک تاریخ بگذار
- **Scopes:** `read_registry` و `write_registry` را تیک بزن

توکن رو کپی میکنیم 
```
read -rs GITLAB_TOKEN
```
بخاطر این که در هیستوری بش ذخیره نشه بعد
```
echo "$GITLAB_TOKEN" | docker login IP:5050 -u USER --password-stdin
```

اینجا باید لاگین بشه اگه به مشکل TLS نخوریم.
⚠️ نکته‌ی امنیتی بعد از login
`cat ~/.docker/config.json`
ببین چه چیزی ذخیره شد. داکر به‌صورت پیش‌فرض credentials را **base64 شده، نه رمزنگاری‌شده** در این فایل نگه می‌دارد.


تگ‌گذاری برای رجیستری و push
```
SHA=$(git rev-parse --short HEAD)
REG=192.168.2.1:5050/hamed/taskapi

docker tag taskapi:1.0.0-${SHA} ${REG}:1.0.0-${SHA}
docker tag taskapi:1.0.0        ${REG}:1.0.0

docker images | grep taskapi
```
بعد push:
```
docker push ${REG}:1.0.0-${SHA}
docker push ${REG}:1.0.0
```

بعد از این باید در گیت لب در بخش Container Registry آمده باشد.
تست pull
```
docker rmi ${REG}:1.0.0-${SHA} ${REG}:1.0.0
docker pull ${REG}:1.0.0-${SHA}
docker images | grep taskapi
```
بررسی labelها که آیا منتقل شده‌اند:
```
docker inspect ${REG}:1.0.0-${SHA} --format '{{json .Config.Labels}}' | python3 -m json.tool
```


نکته : **یک digest برای هر دو تگ:** `sha256:d6058f04...`. تگ فقط یک برچسب متحرک است؛ **digest** هویت واقعی و تغییرناپذیر ایمیج است. در تولید، بالاترین سطح اطمینان این است که با digest deploy کنی نه تگ

اهمیت این کار
**۱. ردیابی بین کد و ایمیج**  
وقتی ایمیج را با `CI_COMMIT_SHORT_SHA` تگ می‌زنی، دقیقاً می‌دانی ایمیجی که روی پروداکشن در حال اجراست از کدام کامیت ساخته شده. با `latest` این نگاشت گم می‌شود، چون `latest` یک اشاره‌گر متغیر است که هر بیلد جدید آن را بازنویسی می‌کند.

**۲. امکان رول‌بک**  
اگر نسخه جدید مشکل داشت، فقط کافی است تگ قبلی را دیپلوی کنی. بدون تگ‌گذاری، نسخه قبلی عملاً غیرقابل آدرس‌دهی است و باید دوباره بیلد بگیری (که ممکن است حتی نتیجه یکسانی ندهد).

**۳. جلوگیری از رفتار غیرقابل پیش‌بینی در Kubernetes**  
با تگ `latest`، پالیسی پیش‌فرض `imagePullPolicy` و کش نودها باعث می‌شود بعضی پادها نسخه قدیمی و بعضی نسخه جدید را اجرا کنند. تگ یکتا این ابهام را کاملاً حذف می‌کند.

**۴. جداسازی محیط‌ها**  
تگ‌های مبتنی بر برنچ یا تگ گیت به تو اجازه می‌دهد جریان staging و production را از هم جدا کنی — مثلاً فقط تگ‌های semver به پروداکشن بروند.

**۵. مدیریت فضای رجیستری**  
د Cleanup Policy در GitLab بر اساس regex روی نام تگ کار می‌کند. اگر همه چیز `latest` باشد، نه می‌توانی نگه‌داری هدفمند کنی نه پاک‌سازی.

#### phase 6 - Secret management
الان سکرت ها همه در .env به صورت plain text  روی هارد ذخیره شدن. بهتر از هارد کد هست ولی کافی نیست.
با این کامند تمام متغییر های مهم قابل دیدن هستن.

```
`docker inspect taskapi-api-1 --format '{{json .Config.Env}}' | python3 -m json.tool`
```
- هرکسی در گروه `docker` بدون sudo آن را می‌بیند
- در `docker compose config` هم ظاهر می‌شود
- در بکاپ‌های متادیتای کانتینر می‌ماند
- ابزارهای مانیتورینگ که کانتینرها را inspect می‌کنند، ممکن است لاگش کنند.

#### راه‌حل: Docker secrets
منطقش ساده است: به‌جای متغیر محیطی، سکرت به‌عنوان **فایل** داخل کانتینر mount می‌شود. مزیتش این است که در `inspect` نمی‌آید، و می‌توانی دسترسی فایل را کنترل کنی.

بیشتر ایمیج‌های رسمی از الگوی `_FILE` پشتیبانی می‌کنند — یعنی به‌جای `POSTGRES_PASSWORD`، متغیر `POSTGRES_PASSWORD_FILE` را می‌پذیرند.

**ساخت فایل‌های سکرت**
```
cd ~/devopsLearning/exwithclaud/taskapi
mkdir -p secrets

`openssl rand -hex 24 | tr -d '\n' > secrets/db_password.txt`

ls -l secrets/
cat secrets/db_password.txt; echo
```

آن `tr -d '\n'` مهم است — اگر newline در فایل بماند، بخشی از پسورد حساب می‌شود و اتصال شکست می‌خورد.

**مالکیت فایل**
```
sudo chown 10001:10001 secrets/db_password.txt
chmod 400 secrets/db_password.txt
```

**محافظت از گیت**
```
grep -q "^secrets/" .gitignore || printf "\n# Secrets\nsecrets/\n" >> .gitignore
tail -5 .gitignore
```
تأیید:
```
git status --porcelain
git check-ignore -v secrets/db_password.txt
```
دستور دوم می‌گوید کدام قانون در `.gitignore` این فایل را می‌گیرد. اگر خروجی نداد، یعنی **محافظت نشده** و باید درستش کنی.

 **ساختار compose**
 تعریف در سطح بالای فایل
```
 secrets:
  db_password:
    file: ./secrets/db_password.txt
```

در سرویس `db`:
```
environment:
      POSTGRES_DB: ${POSTGRES_DB}
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD_FILE: /run/secrets/db_password
    secrets:
      - db_password
```
در سرویس api:
```
environment:
      DB_PASSWORD_FILE: /run/secrets/db_password
    secrets:
      - db_password
```
**و `.env` را تمیز کن:** `DB_PASSWORD` و `POSTGRES_PASSWORD` را حذف کن، وگرنه به‌عنوان fallback باقی می‌مانند و ابهام ایجاد می‌کنند.

گام بعد تغییر در کد:
الگوی `_FILE` با اولویت بر متغیر مستقیم:
```
def _read_secret_file(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError as exc:
        raise ConfigError(f"Cannot read secret file {path}: {exc}") from exc


def _required(name: str) -> str:
    file_path = os.environ.get(f"{name}_FILE")
    if file_path:
        value = _read_secret_file(file_path)
        if not value:
            raise ConfigError(f"Secret file for {name} is empty: {file_path}")
        return value

    value = os.environ.get(name)
    if value is None or value.strip() == "":
        raise ConfigError(f"Missing required configuration: set {name} or {name}_FILE")
    return value
```


د `_FILE` اولویت دارد — اجازه می‌دهد در توسعه از env و در تولید از فایل استفاده کنی بدون تغییر کد.

**د Rotation پسورد در دیتابیس موجود**
```
NEW_PASS=$(cat secrets/db_password.txt)
docker compose exec -T -u postgres db psql -U taskuser -d taskdb \
  -c "ALTER USER taskuser WITH PASSWORD '$NEW_PASS';"
```

و در آخر میبینیم که پسورد به صورت مستقیم در ایمیج نیست
```
`docker inspect taskapi-api-1 --format '{{json .Config.Env}}' | python3 -m json.tool | grep -i pass`
```

#### Phase 7 - dev & prod

د `compose.yaml` فعلی برای هر دو محیط استفاده می‌شود، ولی نیازهایشان متضاد است:


|           | تولید                | توسعه                                  |
| --------- | -------------------- | -------------------------------------- |
| کد        | باید داخل ایمیج باشد | باید mount شود تا تغییر فوری اعمال شود |
| reload    | خطرناک               | لازم                                   |
| DEBUG     | false                | true                                   |
| پورت db   | بسته                 | باز، برای اتصال با ابزار گرافیکی       |
| read_only | ضروری                | مزاحم                                  |
| منابع     | محدود                | نامحدود                                |


**راه‌حل: مکانیزم override**
د Compose به‌صورت خودکار `compose.override.yaml` را روی `compose.yaml` سوار می‌کند. یعنی:
```
docker compose up          # = compose.yaml + compose.override.yaml
docker compose -f compose.yaml up   # فقط فایل پایه
```

در .env
```
sed -i 's/^DEBUG=true/DEBUG=false/' .env
grep DEBUG .env
```

بعد override برای توسعه
```
cat > compose.override.yaml << 'EOF'
# Development overrides — applied automatically by `docker compose up`.
# Production runs: docker compose -f compose.yaml up -d
services:
  api:
    build:
      target: runtime
    environment:
      DEBUG: "true"
    command:
      - uvicorn
      - app.main:app
      - --host
      - 0.0.0.0
      - --port
      - "8000"
      - --reload
      - --reload-dir
      - /app/app
    volumes:
      - ./app:/app/app:ro
    read_only: false
    deploy:
      resources:
        limits:
          cpus: "2.0"
          memory: 1G

  db:
    ports:
      - "127.0.0.1:5432:5432"

  cache:
    ports:
      - "127.0.0.1:6379:6379"
EOF
```

توضیح تصمیم‌ها:

**`د volumes: ./app:/app/app:ro`** — کد هاست روی کد ایمیج سوار می‌شود. `:ro` یعنی کانتینر نمی‌تواند فایل‌های تو را تغییر دهد؛ فقط می‌خواند.

**`د --reload` با `--reload-dir`** — بدون محدود کردن دایرکتوری، uvicorn کل فایل‌سیستم را watch می‌کند و CPU می‌خورد.

**`د read_only: false`** — چون `--reload` نیاز به نوشتن فایل‌های موقت دارد.

**`127.0.0.1:5432:5432`** — دقت کن به پیشوند IP. بدون آن، پورت روی **تمام رابط‌های شبکه** باز می‌شود و دیتابیست از شبکه‌ی محلی قابل دسترسی است. با `127.0.0.1` فقط از خود ماشین.

تست
```
docker compose config | grep -E "DEBUG|--reload|127.0.0.1" 
docker compose up -d
sleep 12
docker compose ps
curl -s localhost:8000/ready; echo
```

سپس تست hot-reload:
```
sed -i 's|return {"status": "ok"}|return {"status": "ok", "mode": "dev"}|' app/main.py
sleep 4
curl -s localhost:8000/health; echo
```

اگر `"mode":"dev"` دیدی، بدون rebuild کار کرد.
### تست حالت تولید

حالا ببین بدون override چه می‌شود:
```
docker compose -f compose.yaml config | grep -E "DEBUG|reload|5432"
```
نباید `--reload` یا پورت 5432 ببینی.
```
docker compose -f compose.yaml up -d
sleep 12
docker compose -f compose.yaml ps
curl -s localhost:8000/health; echo
```

**انتظار:** `{"status":"ok"}` بدون `mode` — چون کد از ایمیج می‌آید نه از هاست، و آن تغییر sed هنوز build نشده.

این تفاوت مهمی را نشان می‌دهد: در تولید، کد **داخل ایمیج** است و تغییر فایل روی سرور هیچ اثری ندارد. این عمدی است — deploy فقط از طریق ایمیج جدید انجام می‌شود.

اضافه کردن به گیت
```
git status --porcelain
git add -A
git commit -m "feat: docker secrets, dev/prod compose split"
git log --oneline -3
```

مسئله چه بود؟
یک `compose.yaml` داشتیم که هم روی لپ‌تاپ تو اجرا می‌شد، هم قرار بود روی سرور اجرا شود. ولی این دو محیط نیازهای **متضاد** دارند.

**روی لپ‌تاپ (توسعه):** می‌خواهی کد را عوض کنی و بلافاصله نتیجه را ببینی. اگر هر بار مجبور باشی `docker compose up --build` بزنی و ۳۰ ثانیه صبر کنی، کار کردن عذاب‌آور می‌شود.

**روی سرور (تولید):** می‌خواهی هیچ‌کس نتواند کد را عوض کند. کد باید دقیقاً همان چیزی باشد که در ایمیج تست شده. `DEBUG` باید خاموش باشد وگرنه جزئیات خطاها به کاربر نشان داده می‌شود.
 اگر فایلی به نام `compose.override.yaml` کنار `compose.yaml` باشد، **خودش آن را روی فایل اصلی سوار می‌کند**.ولی اگر صریحاً فایل را نام ببری، override نادیده گرفته می‌شود
 
```
 docker compose up
# پشت صحنه: compose.yaml + compose.override.yaml
```

```
docker compose -f compose.yaml up
# فقط فایل پایه
```
این یک تصمیم طراحی مهم است. دو انتخاب داشتیم:

**الف)** فایل پایه = dev، و یک `compose.prod.yaml` برای تولید  
**ب)** فایل پایه = prod، و `compose.override.yaml` برای dev  ✅ **حالت پیش‌فرض باید امن باشد**


### داخل override چه گذاشتیم؟

د mount کردن کد:
```
volumes:
  - ./app:/app/app:ro
```
پوشه‌ی `app` روی هاست، روی مسیر `/app/app` داخل کانتینر سوار می‌شود و **کد داخل ایمیج را می‌پوشاند**. یعنی کانتینر کد زنده‌ی تو را می‌بیند نه نسخه‌ی build شده. `:ro` یعنی کانتینر فقط بخواند، ننویسد.

**۲. `د --reload`:**  
د uvicorn فایل‌ها را watch می‌کند و با هر تغییر خودش را ری‌استارت می‌کند. `--reload-dir /app/app` محدودش می‌کند به همان پوشه، وگرنه کل فایل‌سیستم را می‌گردد و CPU می‌خورد.

**۳. `د read_only: false`:**  
در فاز ۴ فایل‌سیستم را read-only کردیم. ولی `--reload` نیاز به نوشتن دارد، پس در dev برش می‌داریم.

**۴. باز کردن پورت db:**
```
ports:
  - "127.0.0.1:5432:5432"
```
تا بتوانی با DBeaver یا pgAdmin مستقیم به دیتابیس وصل شوی.

پیشوند `127.0.0.1` حیاتی است. اگر فقط `"5432:5432"` بنویسی، پورت روی **تمام رابط‌های شبکه** باز می‌شود — یعنی هرکسی در شبکه‌ی محلی (کافه، دفتر، وای‌فای مشترک) می‌تواند به دیتابیست وصل شود. با `127.0.0.1` فقط از خود ماشین.
*تنها راه تغییر کد، ساختن ایمیج جدید و deploy کردن آن است. کسی نمی‌تواند روی سرور SSH بزند و یک فایل را دستکاری کند.*

آنچه سرور prod لازم دارد فقط سه چیز است:

1. `compose.yaml` (فایل پایه)
2. `.env` مخصوص تولید
3. `secrets/` مخصوص تولید

و ایمیج را از **رجیستری** می‌کشد، نه اینکه بسازد.
```
 سرور تولید          رجیستری          ماشین توسعه
─────────────        ─────────         ──────────
git commit
./build.sh
docker push    ───►  ایمیج ذخیره شد
		                          │
		                          └──►  docker compose pull
		                                docker compose up -d
```

روی سرور فقط دو دستور:
```
docker compose pull
docker compose up -d
```

### مسائلی که تازه ظاهر می‌شوند

**۱. سکرت‌ها چطور به سرور می‌رسند؟** الان `secrets/db_password.txt` روی لپ‌تاپ توست. نمی‌توانی در گیت بگذاری. راه‌های واقعی: مدیریت دستی روی سرور، ابزارهایی مثل Vault، یا سیستم سکرت خود CI که موقع deploy تزریق می‌کند.

**۲. مالکیت فایل سکرت.** یادت هست `chown 10001:10001` را روی هاست زدیم؟ روی سرور هم باید همان کار انجام شود. این یعنی اسکریپت deploy باید این را هم مدیریت کند.

**۳. مهاجرت دیتابیس.** وقتی اسکیما عوض می‌شود، چه کسی و چه زمانی migration را اجرا می‌کند؟ ما الان `CREATE TABLE IF NOT EXISTS` در کد داریم که برای تمرین کافی است ولی در تولید ناکافی است.

**۴. دسترسی سرور به رجیستری.** سرور باید `docker login` کرده باشد. با چه اعتبارنامه‌ای؟ معمولاً یک Deploy Token با دسترسی فقط‌خواندنی (`read_registry`) — نه توکن شخصی تو.

**۵.  د rollback.** چون تگ دقیق داری، برگشتن یعنی عوض کردن `IMAGE_TAG` و `up -d` دوباره. این تنها به این دلیل ممکن است که `latest` استفاده نکردیم.


#### مباحث لازم 
**CI pipeline در گیت‌لب**

برای اتوماتیک کردن کل فرایند از توسعه تا deploy
باید اول روی ماشین deploy یک runner  نصب کنیم.
معماری:
```
لپ‌تاپ (توسعه)  ──git push──►  گیت‌لب (192.168.2.1)
                                     │
                                     │ کار می‌دهد به
                                     ▼
                              GitLab Runner (روی mint)
                                     │
                                     │ اجرا می‌کند
                                     ▼
                              کانتینر job
```
د Runner یک پروسه است که مدام از گیت‌لب می‌پرسد «کاری برای من داری؟» و وقتی دارد، اجرایش می‌کند.

روی سرور تولید یک رانر نصب میشه . با توکن گیت لب به هم وصل میشن.
گرفتن توکن ثبت

در وب گیت‌لب، پروژه‌ی `taskapi-devops`:
```
Settings → CI/CD → بخش Runners را باز کن → New project runner
- Tags: docker بنویس (بعداً در .gitlab-ci.yml به کارش می‌بریم)
- Run untagged jobs را هم تیک بزن (ساده‌تر است)
- Create runner
```
راه‌اندازی runner با داکر:

```
mkdir -p ~/gitlab-runner/config

docker run -d --name gitlab-runner --restart always \
  -v ~/gitlab-runner/config:/etc/gitlab-runner \
  -v /var/run/docker.sock:/var/run/docker.sock \
  gitlab/gitlab-runner:latest

docker ps | grep runner
```
میشه روی سیستم عامل هم نصبش کرد.

`docker exec -it gitlab-runner gitlab-runner register`

 - GitLab instance URL=`http://GITLABIP:PORT`
 - Registration token=توکن `glrt-...`
 - Description=`a name`
 - Executor= `docker`
 - Default Docker image=`docker:27-cli`

چون این کانتینر به نوشتن فایل روی هارد نیاز داره. باید دسترسی به سوکت رو باز کنیم.
`cat ~/gitlab-runner/config/config.toml`
این خط ادیت شه
 volumes = ["/cache", "/var/run/docker.sock:/var/run/docker.sock"]
`docker restart gitlab-runner`

قراره که این استیج هارو در pipline بسازیم
`security → build → scan → publish`

```
cd ~/MyFolder/DevOpsLearning/practice/taskapi

cat > .gitlab-ci.yml << 'EOF'
stages:
  - security
  - build
  - scan
  - publish

variables:
  IMAGE: $CI_REGISTRY_IMAGE
  TAG: $CI_COMMIT_SHORT_SHA

# ---------- Stage 1: secret scanning ----------
gitleaks:
  stage: security
  image:
    name: zricethezav/gitleaks:latest
    entrypoint: [""]
  script:
    - gitleaks detect --source . --config .gitleaks.toml --verbose --redact
  allow_failure: false

# ---------- Stage 2: build ----------
build-image:
  stage: build
  image: docker:27-cli
  script:
    - docker build
        --label "org.opencontainers.image.revision=$CI_COMMIT_SHA"
        --label "org.opencontainers.image.source=$CI_PROJECT_URL"
        -t "$IMAGE:$TAG" .
    - docker images "$IMAGE"

# ---------- Stage 3: vulnerability scan ----------
trivy:
  stage: scan
  image:
    name: aquasec/trivy:latest
    entrypoint: [""]
  script:
    - trivy image --severity HIGH,CRITICAL --scanners vuln
        --exit-code 0 "$IMAGE:$TAG"
    - trivy image --severity CRITICAL --scanners vuln
        --exit-code 1 --ignore-unfixed "$IMAGE:$TAG"

# ---------- Stage 4: publish ----------
push-image:
  stage: publish
  image: docker:27-cli
  script:
    - echo "$CI_REGISTRY_PASSWORD" | docker login -u "$CI_REGISTRY_USER" --password-stdin "$CI_REGISTRY"
    - docker push "$IMAGE:$TAG"
  rules:
    - if: $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH
EOF
```

چند تصمیم که ارزش توضیح دارند:

**`د entrypoint: [""]`** — ایمیج‌های gitleaks و trivy entrypoint دارند که مستقیم ابزار را اجرا می‌کند. گیت‌لب می‌خواهد خودش shell را اجرا کند، پس entrypoint را خالی می‌کنیم.

**`د --redact` در gitleaks** — سکرت پیدا شده را در لاگ سانسور می‌کند. بدون این، اگر سکرتی پیدا شود، در لاگ CI ثبت می‌شود که خودش قابل دیدن برای اعضای پروژه است.

**دو اجرای trivy** — اولی با `--exit-code 0` فقط گزارش می‌دهد (همه‌ی HIGH و CRITICAL را می‌بینی). دومی با `--exit-code 1 --ignore-unfixed` فقط CRITICALهایی که **پچ دارند** را باعث شکست می‌کند. یادت هست ۶ تا CRITICAL داشتیم که همه `will_not_fix` بودند؟ اگر `--ignore-unfixed` نگذاریم، pipeline همیشه قرمز است و کسی جدی‌اش نمی‌گیرد.

**`د rules` در push** — فقط از برنچ اصلی push می‌شود، نه از هر برنچ آزمایشی.
**متغیرهای `CI_REGISTRY_*`** — گیت‌لب خودکار فراهمشان می‌کند؛ نیازی به توکن دستی نیست.

بعد push  میکنیم به سرور گیت و میبینیم که در حال انجام هست.


در آخر deploy


##### دیپلوی دستی
باید روی سرور deploy بسازیم

```
mkdir -p ~/deploy/taskapi/secrets
cd ~/deploy/taskapi
cp ~/devopsLearning/exwithclaud/taskapi/compose.yaml . 
cp ~/devopsLearning/exwithclaud/taskapi/.env .

```

در compose روی ماشین دیپلوی باید تغییراتی بدیم چون که ایمیج رو باید از سرور گیت pull کنه 
build:
      context: .
      dockerfile: Dockerfile
    image: taskapi:v4"""

این برای وقتی بود که داکر فایل داشتیم الان به جای این چند خط 
image: ${IMAGE_TAG}


بعد در .env
```
echo 'IMAGE_TAG=GITLABIP:PORT/hamed/taskapi-devops:<SHA>' >> .env

```

از container registry  بر میداره آن هش رو .
بعد ساخت دیتابیس و پسورد فایل و ...


```
docker login GITLABIP:PORT
```


```
docker compose -f compose.yaml config | grep -E "image:|build:"
docker compose -f compose.yaml pull
docker compose -f compose.yaml up -d
sleep 20
docker compose -f compose.yaml ps
curl -s localhost:8000/ready; echo
curl -s localhost:8000/health; echo
```

### Deploy از طریق SSH

### چرا اصلاً SSH؟

د Pipeline روی runner اجرا می‌شود. Runner یک کانتینر است که فقط کد پروژه را دارد. برای اینکه روی سرور تولید کاری انجام دهد، باید بتواند از راه دور دستور اجرا کند — و راه استانداردش SSH است.
```
runner (کانتینر)  ──SSH──►  کاربر deployer روی سرور  ──►  docker compose
```
**کاربر مخصوص deploy**

`sudo useradd -m -s /bin/bash deployer`
`sudo usermod -aG docker deployer`

عضویت در گروه `docker` لازم است تا بتواند compose اجرا کند.
صادقانه: گروه `docker` عملاً معادل root است، چون با داکر می‌شود کل فایل‌سیستم را mount کرد. پس این «کاربر محدود» در عمل چندان محدود نیست. راه بهتر `sudo` با فهرست دستورهای مشخص است.

**دایرکتوری deploy**
```
sudo mkdir -p /opt/taskapi
sudo chown -R deployer:deployer /opt/taskapi
```

سه فایل لازم دارد و بس: `compose.yaml`، `.env`، و `secrets/db_password.txt`
بعد 
```
sudo chown 10001:10001 /opt/taskapi/secrets/db_password.txt sudo chmod 400 /opt/taskapi/secrets/db_password.txt
```

**کلید SSH**
```
ssh-keygen -t ed25519 -f /tmp/ci_deploy_key -N "" -C "gitlab-ci-deploy"
```
سوویچ `-N ""` یعنی بدون passphrase — چون CI نمی‌تواند passphrase وارد کند.
بعد 
```
sudo mkdir -p /home/deployer/.ssh
sudo cp /tmp/ci_deploy_key.pub /home/deployer/.ssh/authorized_keys
sudo chown -R deployer:deployer /home/deployer/.ssh
sudo chmod 700 /home/deployer/.ssh
sudo chmod 600 /home/deployer/.ssh/authorized_keys
```

تست : مهم
```
ssh -i /tmp/ci_deploy_key -o IdentitiesOnly=yes deployer@<SERVER_IP> "whoami"
```

باید `deployer` بدهد. اگر اینجا کار نکند، در CI هم کار نمی‌کند.

**Deploy Token برای رجیستری**
سرور باید ایمیج را از رجیستری بکشد. برای این کار به اعتبارنامه نیاز دارد.

| مشکل                                         | گزینه                |
| -------------------------------------------- | -------------------- |
| دسترسی کامل به همه‌ی پروژه‌هایت              | توکن شخصی تو         |
| فقط داخل job معتبر است، روی سرور کار نمی‌کند | CI_REGISTRY_PASSWORD |
| ✅ محدود به یک پروژه، فقط خواندن              | **Deploy Token**     |
یک جفت نام‌کاربری/رمز است که گیت‌لب می‌سازد و می‌توانی دسترسی‌اش را دقیقاً تعیین کنی. برای این کار فقط `read_registry` لازم است
**settings** → **Repository** → **Deploy tokens**

لاگین با آن، **به‌عنوان کاربر deployer**:
`sudo -u deployer -H bash -c 'echo "<TOKEN>" | docker login 192.168.2.1:5050 -u "<USERNAME>" --password-stdin'`

آن `-H` یعنی `$HOME` را هم عوض کن. بدون آن، فایل اعتبارنامه در `/home/mint/.docker/` ذخیره می‌شود و `deployer` پیدایش نمی‌کند — که همان خطای `access forbidden` را می‌دهد.


**متغیرها در گیت‌لب**

**Settings → CI/CD → Variables**

| Type     | Value                       | Key               |
| -------- | --------------------------- | ----------------- |
| File     | محتوای `/tmp/ci_deploy_key` | `SSH_PRIVATE_KEY` |
| Variable | IP سرور                     | `DEPLOY_HOST`     |
| Variable | deployer                    | `DEPLOY_USER`     |
| Variable | `/opt/taskapi`              | DEPLOY_PATH       |

**Job**
```
deploy-production:
  stage: deploy
  image: alpine:3.20
  before_script:
    - apk add --no-cache openssh-client
    - mkdir -p ~/.ssh && chmod 700 ~/.ssh
    - cp "$SSH_PRIVATE_KEY" ~/.ssh/deploy_key
    - printf '\n' >> ~/.ssh/deploy_key
    - chmod 600 ~/.ssh/deploy_key
    - ssh-keyscan -H "$DEPLOY_HOST" >> ~/.ssh/known_hosts 2>/dev/null
```
**چرا کپی می‌کنیم؟** متغیر File در مسیری موقت قرار می‌گیرد. کپی می‌کنیم تا بتوانیم مجوز و محتوایش را کنترل کنیم.

**چرا `printf '\n'`؟** گیت‌لب newline انتهایی را حذف می‌کند، ولی OpenSSH بدون آن کلید را نمی‌پذیرد.

**چرا `ssh-keyscan`؟** SSH در حالت غیرتعاملی نمی‌تواند بپرسد «آیا این سرور را می‌شناسی؟» — پس از قبل host key را ثبت می‌کنیم.
```
script:
    - |
      ssh -i ~/.ssh/deploy_key -o IdentitiesOnly=yes -o BatchMode=yes \
          "$DEPLOY_USER@$DEPLOY_HOST" \
          "DEPLOY_PATH='$DEPLOY_PATH' NEW_IMAGE='$IMAGE:$TAG' bash -s" << 'ENDSSH'
      set -euo pipefail
      cd "$DEPLOY_PATH"
      sed -i "s|^IMAGE_TAG=.*|IMAGE_TAG=$NEW_IMAGE|" .env
      docker compose -f compose.yaml pull
      docker compose -f compose.yaml up -d
      ENDSSH
```
- متغیرهایی که **قبل از ارسال** باید تفسیر شوند: `$DEPLOY_USER`، `$DEPLOY_HOST`، `$IMAGE`، `$TAG` — این‌ها فقط در CI وجود دارند
- متغیرهایی که **روی سرور** باید تفسیر شوند: `$DEPLOY_PATH` و `$NEW_IMAGE` داخل اسکریپت

**راه‌حل:** `<< 'ENDSSH'` با کوتیشن یعنی «محتوای این بلوک را دست نزن، عیناً بفرست». و متغیرهای لازم را جداگانه به‌عنوان محیط دستور راه دور می‌فرستیم:
```
"DEPLOY_PATH='$DEPLOY_PATH' NEW_IMAGE='$IMAGE:$TAG' bash -s"
```
این رشته **در CI** تفسیر می‌شود (چون داخل کوتیشن معمولی است) و به این تبدیل می‌شود:

```
`"DEPLOY_PATH='/opt/taskapi' NEW_IMAGE='192.168.2.1:5050/...:a8ac0813' bash -s"`
```
سپس bash روی سرور آن‌ها را به‌عنوان متغیر محیطی می‌بیند و اسکریپت می‌تواند استفاده‌شان کند.
 **اجرای حلقه سلامت (اختیاری)**
 
چک کردن اینکه اپ سالم بالا میاد یا نه

عد از `up -d`، چند بار `/ready` را صدا بزن تا موفق شود. اگر تا مهلت مقرر جواب نداد، job را قرمز کن و لاگ را نشان بده.
```
cd ~/MyFolder/DevOpsLearning/practice/taskapi
nano .gitlab-ci.yml
```

```
      set -euo pipefail
      cd "$DEPLOY_PATH"

      sed -i "s|^IMAGE_TAG=.*|IMAGE_TAG=$NEW_IMAGE|" .env
      grep IMAGE_TAG .env

      docker compose -f compose.yaml pull
      docker compose -f compose.yaml up -d

      echo "Waiting for the app to become ready..."
      for i in $(seq 1 30); do
        if curl -fsS http://localhost:8000/ready > /dev/null 2>&1; then
          echo "Healthy after ${i} attempt(s)"
          exit 0
        fi
        sleep 2
      done

      echo "ERROR: app did not become ready within 60s" >&2
      docker compose -f compose.yaml ps
      docker compose -f compose.yaml logs api --tail 40
      exit 1
```
توضیح تصمیم‌ها:

**`د /ready` نه `/health`** — یادت هست تفکیکشان کردیم؟ `health` فقط می‌گوید پروسه زنده است؛ `ready` تأیید می‌کند که دیتابیس و ردیس هم واقعاً در دسترس‌اند. برای تأیید deploy، دومی معنادار است.

**`د -fsS` در curl** — `-f` یعنی روی کد ۴xx/5xx شکست بخور (بدون آن، حتی خطای ۵۰۳ موفق حساب می‌شود)، `-s` بی‌صدا، `-S` خطاها را نشان بده.

**۳۰ تلاش با فاصله‌ی ۲ ثانیه = ۶۰ ثانیه مهلت.** اگر اپ کند بالا می‌آید، افزایشش بده.

**چاپ لاگ در صورت شکست** — بدون این، فقط می‌فهمی که شکست خورد، نه چرا. این تفاوت بین یک deploy قابل دیباگ و یک معمای شبانه است.

**`د exit 1`** — باعث می‌شود کد خروجی SSH هم ۱ شود و job قرمز شود.


#### Nginx & Reverse Proxy
**د Forward proxy** — واسطه‌ای که جلوی **کاربر** می‌ایستد مثل VPN یا فیلترشکن. سرور مقصد نمی‌داند تو کی هستی؛ فقط proxy را می‌بیند.
ولی **Reverse proxy** — واسطه‌ای که جلوی **سرور** می‌ایستد کاربر نمی‌داند پشت صحنه چه خبر است؛ فقط proxy را می‌بیند.

چرا nginx ؟
۱. د uvicorn برای دنیای بیرون ساخته نشده.
۲.د TLS (همان HTTPS).
۳. یک در ورودی برای چند سرویس.
۴. کارهایی که اپ نباید انجام دهد.
۵. محدود کردن نرخ درخواست.

ساده‌ترین nginx ممکن:
روی سیستم توسعه
```
cd ~/MyFolder/DevOpsLearning/practice/taskapi
mkdir -p nginx

cat > nginx/nginx.conf << 'EOF'
events {}

http {
    server {
        listen 80;

        location / {
            proxy_pass http://api:8000;
        }
    }
}
EOF

cat nginx/nginx.conf
```

| events {}                   | د nginx اجباری می‌خواهد این بلوک باشد (تنظیمات مربوط به مدیریت اتصالات). خالی یعنی «پیش‌فرض‌ها خوبند». |
| --------------------------- | ------------------------------------------------------------------------------------------------------ |
| http { }                    | همه‌چیز مربوط به HTTP داخل این بلوک است. nginx می‌تواند TCP و mail هم proxy کند که بلوک‌های جدا دارند. |
| server { }                  | یک «سایت». می‌توانی چند تا داشته باشی، هر کدام برای یک دامنه.                                          |
| listen 80;                  | به پورت ۸۰ گوش بده. پورت استاندارد HTTP                                                                |
| location / { }              | قاعده‌ای برای مسیرها. `/` یعنی «هر مسیری».                                                             |
| proxy_pass http://api:8000; | قلب ماجرا: هر درخواستی که آمد، بفرست به `api:8000`.                                                    |

سرویس رو به compose.yaml اضافه می کنیم
```
proxy:
    image: nginx:1.27-alpine
    restart: unless-stopped
    ports:
      - "8080:80"
    volumes:
      - ./nginx/nginx.conf:/etc/nginx/nginx.conf:ro
    depends_on:
      - api
    networks:
      - backend
```
`docker compose config > /dev/null && echo "config OK"`

```
echo "--- مستقیم به uvicorn ---"
curl -s localhost:8000/health; echo

echo "--- از طریق nginx ---"
curl -s localhost:8080/health; echo
```



`curl → :8080 → nginx → (شبکه‌ی داکر) → api:8000 → uvicorn`

**انتقال اطلاعات کاربر واقعی**
همه‌ی درخواست‌ها از nginx می‌آیند. IP واقعی کاربر گم شده.

راه‌حل: nginx اطلاعات اصلی را در **هدرهای اضافه** بگذارد.
```
cd ~/MyFolder/DevOpsLearning/practice/taskapi

cat > nginx/nginx.conf << 'EOF'
events {}

http {
    server {
        listen 80;

        location / {
            proxy_pass http://api:8000;

            proxy_set_header Host              $host;
            proxy_set_header X-Real-IP         $remote_addr;
            proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
        }
    }
}
EOF
```

چهار هدر، هر کدام یک مسئله را حل می‌کند:

**`د Host $host`** — دامنه‌ای که کاربر تایپ کرده. بدون این، اپ فکر می‌کند دامنه‌اش `api` است (نام سرویس داخلی). اگر اپ لینکی بسازد یا redirect کند، آدرس غلط تولید می‌شود.

**`د X-Real-IP $remote_addr`** — IP کسی که به nginx وصل شده. ساده و مستقیم.

**`د X-Forwarded-For $proxy_add_x_forwarded_for`** — زنجیره‌ی کامل. اگر چند proxy پشت سر هم باشند (مثلاً Cloudflare → nginx تو)، این هدر همه را نگه می‌دارد و به هم می‌چسباند.

**`د X-Forwarded-Proto $scheme`** — کاربر با `http` آمده یا `https`؟ وقتی TLS را روی nginx بگذاریم، ارتباط داخلی nginx→api همچنان http است. بدون این هدر، اپ فکر می‌کند کاربر رمزنگاری‌نشده وصل شده.

**بستن دسترسی مستقیم به اپ**
حذف این دو خط
```
ports: 
     - "8000:8000"
```

**حالا nginx تنها راه ورود است.**


#### **سخت‌سازی nginx**
```
cd ~/MyFolder/DevOpsLearning/practice/taskapi

cat > nginx/nginx.conf << 'EOF'
events {
    worker_connections 1024;
}

http {
    # Do not advertise the nginx version in responses or error pages
    server_tokens off;

    # Rate limiting: 10 req/s per client IP, tracked in a 10MB shared zone
    limit_req_zone $binary_remote_addr zone=api_limit:10m rate=10r/s;

    # Reject request bodies larger than 1MB
    client_max_body_size 1m;

    # Defend against slow clients: drop connections that dawdle
    client_body_timeout 10s;
    client_header_timeout 10s;

    server {
        listen 80;

        add_header X-Content-Type-Options "nosniff" always;
        add_header X-Frame-Options "DENY" always;
        add_header Referrer-Policy "no-referrer" always;

        location / {
            limit_req zone=api_limit burst=20 nodelay;
            limit_req_status 429;

            proxy_pass http://api:8000;
            proxy_http_version 1.1;

            proxy_set_header Host              $host;
            proxy_set_header X-Real-IP         $remote_addr;
            proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;

            proxy_connect_timeout 5s;
            proxy_send_timeout    30s;
            proxy_read_timeout    30s;
        }
    }
}
EOF
```

توضیح لایه‌ها:

**`د server_tokens off`** — دیگر نسخه‌ی nginx را اعلام نمی‌کند.

**د Rate limiting** — `د rate=10r/s` یعنی هر IP حداکثر ۱۰ درخواست در ثانیه. `burst=20` یعنی تا ۲۰ درخواست اضافی در صف بماند، و `nodelay` یعنی صف را فوراً پردازش کن نه با تأخیر. `limit_req_status 429` کد استاندارد "Too Many Requests" را برمی‌گرداند.

**د Timeoutها** — دفاع مستقیم در برابر همان حمله‌ی Slowloris که اول صحبت کردیم. کلاینتی که ۱۰ ثانیه معطل کند، قطع می‌شود.

**هدرهای امنیتی** — `nosniff` جلوی حدس زدن نوع محتوا توسط مرورگر را می‌گیرد، `DENY` جلوی iframe شدن سایت (clickjacking).

`curl -sD - -o /dev/null localhost:8080/health | grep -i server`
 نسخه مخفی باید باشد.

#### بازسازی ساختار Compose
**آیا این بین محیط‌ها فرق می‌کند؟**
- نه → `compose.yaml`
- فقط در توسعه → `compose.dev.yaml`
- فقط در تولید → `compose.prod.yaml`
**در فایل پایه می‌ماند:**

- کدام سرویس‌ها وجود دارند
- `image` برای db و cache (نسخه‌ها باید یکسان باشند)
- `depends_on` و شرط‌های healthy
- `healthcheck` ها
- `environment` هایی که ساختاری‌اند (`DB_HOST: db`)
- تعریف volumeها، شبکه، و secrets
- `restart: unless-stopped`
- `logging`

**به dev می‌رود:**

- `build` (فقط توسعه build می‌کند)
- mount کردن کد
- `--reload`
- `DEBUG: true`
- پورت‌های db و cache برای اتصال با ابزار گرافیکی
- `read_only: false`
- منابع سخاوتمندانه‌تر

**به prod می‌رود:**

- `image: ${IMAGE_TAG}` (از رجیستری)
- `read_only: true` و `tmpfs`
- `cap_drop`, `security_opt`
- محدودیت‌های منابع تولیدی
- پورت nginx روی

```
cd ~/MyFolder/DevOpsLearning/practice/taskapi

cat > compose.yaml << 'EOF'
# Structural definition shared by every environment.
# Environment-specific settings live in compose.dev.yaml / compose.prod.yaml.
#
#   dev:  docker compose -f compose.yaml -f compose.dev.yaml up -d
#   prod: docker compose -f compose.yaml -f compose.prod.yaml up -d

x-logging: &default-logging
  driver: json-file
  options:
    max-size: "10m"
    max-file: "3"

services:
  api:
    restart: unless-stopped
    env_file: .env
    environment:
      DB_PASSWORD_FILE: /run/secrets/db_password
    secrets:
      - db_password
    depends_on:
      db:
        condition: service_healthy
      cache:
        condition: service_healthy
    networks:
      - backend
    security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
    logging: *default-logging

  db:
    image: postgres:16-alpine
    restart: unless-stopped
    environment:
      POSTGRES_DB: ${POSTGRES_DB}
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD_FILE: /run/secrets/db_password
    secrets:
      - db_password
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER} -d ${POSTGRES_DB}"]
      interval: 5s
      timeout: 5s
      retries: 10
      start_period: 10s
    networks:
      - backend
    security_opt:
      - no-new-privileges:true
    logging: *default-logging

  cache:
    image: redis:7-alpine
    user: "999:1000"
    restart: unless-stopped
    command: ["redis-server", "--save", "60", "1", "--appendonly", "no"]
    volumes:
      - redisdata:/data
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 3s
      retries: 5
    networks:
      - backend
    security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
    logging: *default-logging

  proxy:
    image: nginx:1.27-alpine
    restart: unless-stopped
    volumes:
      - ./nginx/nginx.conf:/etc/nginx/nginx.conf:ro
    depends_on:
      - api
    networks:
      - backend
    security_opt:
      - no-new-privileges:true
    logging: *default-logging

secrets:
  db_password:
    file: ./secrets/db_password.txt

volumes:
  pgdata:
  redisdata:

networks:
  backend:
    driver: bridge
EOF
```

دو چیز تازه:

**`د x-logging: &default-logging`** — این یک anchor در YAML است. بخش‌هایی که با `x-` شروع شوند را compose نادیده می‌گیرد، پس می‌توانی تعریف مشترک بگذاری و با `*default-logging` در چند جا استفاده کنی. چهار تکرار به یک تعریف تبدیل شد.

**`د api` دیگر `image` ندارد** — چون در dev از build می‌آید و در prod از رجیستری. هر محیط خودش تعیین می‌کند.
```
cat > compose.dev.yaml << 'EOF'
# Development overlay. Usage:
#   docker compose -f compose.yaml -f compose.dev.yaml up -d

services:
  api:
    build:
      context: .
      dockerfile: Dockerfile
    image: taskapi:dev
    environment:
      DEBUG: "true"
    command:
      - uvicorn
      - app.main:app
      - --host
      - 0.0.0.0
      - --port
      - "8000"
      - --proxy-headers
      - --forwarded-allow-ips
      - "*"
      - --reload
      - --reload-dir
      - /app/app
    volumes:
      - ./app:/app/app:ro
    read_only: false
    deploy:
      resources:
        limits:
          cpus: "2.0"
          memory: 1G

  db:
    ports:
      - "127.0.0.1:5432:5432"

  cache:
    ports:
      - "127.0.0.1:6379:6379"

  proxy:
    ports:
      - "8080:80"
EOF
```

```
cat > compose.prod.yaml << 'EOF'
# Production overlay. Usage:
#   docker compose -f compose.yaml -f compose.prod.yaml up -d
# IMAGE_TAG is written by the deploy pipeline — never edited by hand.

services:
  api:
    image: ${IMAGE_TAG}
    read_only: true
    tmpfs:
      - /tmp:size=64M,mode=1777
    deploy:
      resources:
        limits:
          cpus: "1.0"
          memory: 512M
        reservations:
          memory: 128M

  db:
    deploy:
      resources:
        limits:
          memory: 512M

  cache:
    deploy:
      resources:
        limits:
          memory: 256M

  proxy:
    ports:
      - "80:80"
EOF
```
از حالا هر دستور compose باید دو تا `-f` داشته باشد — حتی `logs` و `ps` و `down`. خسته‌کننده می‌شود و راحت فراموش می‌شود.
راه‌حل: متغیر محیطی `COMPOSE_FILE`:
```
grep -q "^COMPOSE_FILE=" .env || echo "COMPOSE_FILE=compose.yaml:compose.dev.yaml" >> .env
tail -2 .env
```
به‌روزرسانی سرور تولید
```
grep -q "^COMPOSE_FILE=" /opt/taskapi/.env || \
  echo "COMPOSE_FILE=compose.yaml:compose.prod.yaml" | sudo -u deployer tee -a /opt/taskapi/.env
```


```
developer               gitlab                    prod(depoly)
─────────────           ──────                    ────────────
git push        ──►    gitleaks
                       build
                       trivy
                       push به registry
                            │
                            └──►  runner ──SSH──► deployer
                                                    │
                                                    ├─ git checkout کانفیگ
                                                    ├─ pull ایمیج
                                                    └─ up -d + تأیید سلامت
```



تمام.

https://github.com/hamedsafikhani/taskapi-devops/tree/master
