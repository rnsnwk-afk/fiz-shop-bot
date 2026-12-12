<div align="center">

# Fiz Shop

**Telegram-магазин: каталог, покупка и выдача, баланс, рефералы**

![Python](https://img.shields.io/badge/Python%203.11+-3776AB?logo=python&logoColor=white)
![aiogram 3](https://img.shields.io/badge/aiogram%203-2CA5E0?logo=telegram&logoColor=white)
![Telethon](https://img.shields.io/badge/Telethon-26A5E4?logo=telegram&logoColor=white)
![aiohttp](https://img.shields.io/badge/aiohttp-2C5BB4?logo=aiohttp&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

</div>

<p align="center"><img src="main_menu_banner.png" width="720" alt="Fiz Shop"></p>

## О проекте

Telegram-магазин на Python. Проект содержит каталог товаров, сценарии покупки и выдачи, пополнение баланса, реферальные механики и административные инструменты.

## Интеграции

В коде предусмотрены Telegram Stars и внешние платёжные провайдеры. Для включения нужного способа оплаты добавьте его учётные данные в локальный `.env`. Пример переменных находится в [.env.example](.env.example).

## Запуск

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

## Данные и файлы

- `main.py` — логика бота.
- `main_menu_banner.png` — баннер, используемый интерфейсом.
- `requirements.txt` — зависимости Python.
- `privacy_policy_platega_draft.md` и `user_agreement_platega_draft.md` — черновики документов; их нужно адаптировать и проверить перед использованием.

Локальная база магазина, импортированные товары и настройки не входят в публикацию. `.gitignore` исключает `.env`, базы данных, сессии, логи и каталог `imports/`.

## Лицензия

Проект опубликован по лицензии **View and Reference License**. Код можно просматривать и изучать для личных некоммерческих образовательных целей. Лицензия не разрешает копировать, изменять, распространять или использовать код в коммерческих продуктах без письменного разрешения правообладателя. Полный текст условий — в файле [LICENSE](LICENSE).

---

<p align="center">Автор: <b>severom</b> · нужен похожий бот? Пишите в Telegram <a href="https://t.me/cunemu"><b>@cunemu</b></a></p>
