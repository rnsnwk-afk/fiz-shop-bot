<p align="center">
  <picture>
    <source media="(max-width: 576px)" srcset="docs/readme/compact.svg">
    <img src="docs/readme/cover.svg" width="100%" alt="Fiz Shop — Витрина товаров в Telegram">
  </picture>
</p>

<p align="center">
  <a href="#start"><img src="docs/readme/start-sky.svg" alt="Запуск" width="112"></a> &nbsp;
  <a href="https://github.com/rnsnwk-afk/fiz-shop-bot/archive/refs/heads/main.zip"><img src="docs/readme/zip.svg" alt="Скачать ZIP" width="147"></a>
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

[Портфолио severom](https://github.com/rnsnwk-afk) · [Лицензия](LICENSE)
