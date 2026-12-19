<p align="center">
  <a id="top"></a>
  <picture>
    <source media="(max-width: 576px) and (prefers-color-scheme: light)" srcset="docs/readme/compact-light.svg">
    <source media="(max-width: 576px)" srcset="docs/readme/compact.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/readme/cover-light.svg">
    <img src="docs/readme/cover.svg" alt="Fiz Shop — Витрина товаров в Telegram" width="100%">
  </picture>
</p>

<p align="center">
  <a href="#start"><img src="docs/readme/start-sky.svg" alt="Запуск" width="112"></a> &nbsp;
  <a href="https://github.com/rnsnwk-afk/fiz-shop-bot/archive/refs/heads/main.zip"><img src="docs/readme/zip.svg" alt="Скачать ZIP" width="147"></a> &nbsp;
  <a href="https://rnsnwk-afk.github.io/fiz-shop-bot/"><img src="docs/showcase/site.svg" alt="Обзор" width="115"></a>
</p>

<p align="center"><strong>Telegram-магазин: каталог, покупка и выдача, баланс, рефералы</strong></p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/aiogram-3.x-2CA5E0?logo=telegram&logoColor=white" alt="aiogram 3">
  <img src="https://img.shields.io/badge/Telethon-26A5E4?logo=telegram&logoColor=white" alt="Telethon">
  <img src="https://img.shields.io/badge/aiohttp-2C5BB4?logo=aiohttp&logoColor=white" alt="aiohttp">
  <img src="https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white" alt="SQLite">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-View_and_Reference-lightgrey" alt="View and Reference License"></a>
</p>

<p align="center">
  <a href="#stats">Статистика</a> · <a href="https://github.com/rnsnwk-afk/fiz-shop-bot/discussions">Обсуждения</a> · <a href="https://github.com/rnsnwk-afk/fiz-shop-bot/releases">Релизы</a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/fiz-shop-bot/#flow"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/demo-light.svg"><img src="docs/showcase/demo.svg" alt="Каталог → Оплата → Выдача" width="100%"></picture></a>
</p>

## <a><img src="docs/readme/cart.svg" width="35" alt="" align="absmiddle"></a>О проекте

Telegram-магазин на Python. Проект содержит каталог товаров, сценарии покупки и выдачи, пополнение баланса, реферальные механики и административные инструменты.

## <a><img src="docs/readme/plug.svg" width="35" alt="" align="absmiddle"></a>Интеграции

В коде предусмотрены Telegram Stars и внешние платёжные провайдеры. Для включения нужного способа оплаты добавьте его учётные данные в локальный `.env`. Пример переменных находится в [.env.example](.env.example).

<a id="start"></a>

## <a><img src="docs/readme/terminal.svg" width="35" alt="" align="absmiddle"></a>Запуск

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

Заполните `BOT_TOKEN` и ID администратора (`ADMIN_ID` или список `ADMIN_IDS`). Платёжные ключи и настройки Telegram API добавляйте только для используемых интеграций. Затем запустите:

```bash
python main.py
```

Перед запуском проверьте настройки и заполните необходимые параметры в `.env`.

## <a><img src="docs/readme/folder.svg" width="35" alt="" align="absmiddle"></a>Данные и файлы

- `main.py` — логика бота.
- `main_menu_banner.png` — баннер, используемый интерфейсом.
- `requirements.txt` — зависимости Python.
- `privacy_policy_platega_draft.md` и `user_agreement_platega_draft.md` — черновики документов; их нужно адаптировать и проверить перед использованием.

Локальная база магазина, импортированные товары и настройки не входят в публикацию. `.gitignore` исключает `.env`, базы данных, сессии, логи и каталог `imports/`.

## <a><img src="docs/readme/scroll.svg" width="35" alt="" align="absmiddle"></a>Лицензия

Проект опубликован по лицензии **View and Reference License**. Код можно просматривать и изучать для личных некоммерческих образовательных целей. Лицензия не разрешает копировать, изменять, распространять или использовать код в коммерческих продуктах без письменного разрешения правообладателя. Полный текст условий — в файле [LICENSE](LICENSE).

<details>
<summary>Баннер проекта</summary>

<p align="center"><img src="main_menu_banner.png" width="720" alt="Fiz Shop"></p>

</details>

---

<p align="center">
  <a href="https://t.me/cunemu"><img src="docs/readme/dm-sky.svg" alt="Написать в Telegram" width="222"></a>
</p>

<p align="center">
  <img src="docs/showcase/line.svg" alt="" width="100%">
</p>

<a id="stats"></a>

<details>
<summary><strong>Статистика проекта · языки, коммиты и календарь</strong></summary>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/fiz-shop-bot/stargazers"><img src="https://img.shields.io/github/stars/rnsnwk-afk/fiz-shop-bot?style=flat&amp;label=%D0%B7%D0%B2%D1%91%D0%B7%D0%B4%D1%8B&amp;labelColor=202E3D&amp;color=68dbfa" alt="Звёзды GitHub"></a>
  <a href="https://github.com/rnsnwk-afk/fiz-shop-bot/forks"><img src="https://img.shields.io/github/forks/rnsnwk-afk/fiz-shop-bot?style=flat&amp;label=%D1%84%D0%BE%D1%80%D0%BA%D0%B8&amp;labelColor=202E3D&amp;color=68dbfa" alt="Форки GitHub"></a>
  <a href="https://github.com/rnsnwk-afk/fiz-shop-bot/commits/main/"><img src="https://img.shields.io/github/last-commit/rnsnwk-afk/fiz-shop-bot/main?style=flat&amp;label=%D0%BA%D0%BE%D0%BC%D0%BC%D0%B8%D1%82&amp;labelColor=202E3D&amp;color=68dbfa" alt="Последнее изменение в main"></a>
  <a href="https://github.com/rnsnwk-afk/fiz-shop-bot/tree/main"><img src="https://img.shields.io/github/repo-size/rnsnwk-afk/fiz-shop-bot?style=flat&amp;label=%D1%80%D0%B0%D0%B7%D0%BC%D0%B5%D1%80&amp;labelColor=202E3D&amp;color=68dbfa" alt="Размер репозитория"></a>
  <a href="https://github.com/rnsnwk-afk/fiz-shop-bot/releases"><img src="https://img.shields.io/github/downloads/rnsnwk-afk/fiz-shop-bot/total?style=flat&amp;label=%D0%B7%D0%B0%D0%B3%D1%80%D1%83%D0%B7%D0%BA%D0%B8&amp;labelColor=202E3D&amp;color=68dbfa" alt="Загрузки вложений релизов"></a>
  <a href="https://github.com/rnsnwk-afk/fiz-shop-bot/actions"><img src="https://github.com/rnsnwk-afk/fiz-shop-bot/actions/workflows/pages/pages-build-deployment/badge.svg" alt="Публикация сайта"></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/fiz-shop-bot/#stats"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/chart-light.svg"><img src="docs/showcase/chart.svg" alt="6 коммитов в main. Языки проекта — Python" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/fiz-shop-bot/#stats"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/grid-light.svg"><img src="docs/showcase/grid.svg" alt="Календарь активности. Активных дней — 2, рекорд подряд — 1" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/fiz-shop-bot/#stats"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/events-light.svg"><img src="docs/showcase/events.svg" alt="Коммиты за последние 30 дней — 6" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/fiz-shop-bot/tree/main"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/terminal-light.svg"><img src="docs/showcase/terminal.svg" alt="Клонировать fiz-shop-bot через Git" width="100%"></picture></a>
</p>

Данные на 19 декабря 2026 г. Учтены коммиты в [основной ветке](https://github.com/rnsnwk-afk/fiz-shop-bot/commits/main/). Доли языков рассчитаны по объёму кода в GitHub Linguist.

<p align="center">
  <a href="https://rnsnwk-afk.github.io/fiz-shop-bot/#stats">Статистика на сайте</a> · <a href="https://github.com/rnsnwk-afk/fiz-shop-bot/activity">Активность</a> · <a href="https://github.com/rnsnwk-afk/fiz-shop-bot/actions">Сборки</a> · <a href="https://github.com/rnsnwk-afk/fiz-shop-bot/releases">Релизы</a>
</p>

</details>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/rnsnwk-afk/"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/chase-light.svg"><img src="docs/showcase/chase.svg" alt="Все проекты severom" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/fiz-shop-bot/discussions"><img src="docs/showcase/discuss.svg" alt="Обсудить" width="133"></a> &nbsp; <a href="https://github.com/rnsnwk-afk/fiz-shop-bot/releases/tag/showcase-2026.12"><img src="docs/showcase/assets.svg" alt="Оформление" width="161"></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/rnsnwk-afk/">Портфолио</a> · <a href="https://github.com/rnsnwk-afk/fiz-shop-bot/releases">Релизы</a> · <a href="LICENSE">Лицензия</a> · <a href="docs/showcase/README.md">Об оформлении</a>
</p>

<p align="center">
  <a href="#top"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/footer-light.svg"><img src="docs/showcase/footer.svg" alt="Наверх" width="100%"></picture></a>
</p>
