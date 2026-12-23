import os
from html import escape

import httpx

from common.api import origin


def template(event):
    kind = event["kind"]
    url = origin + "/orders"
    if kind == "identity.email_verification_requested.v1":
        title = "Подтвердите почту"
        text = f"Ваш код для регистрации в Гекторе — {event['code']}. Введите его в течение 5 минут. Если вы не регистрировались, проигнорируйте письмо."
        url = origin + "/verify"
    elif kind == "identity.password_reset_requested.v1":
        title = "Восстановление пароля"
        text = "Задайте новый пароль по ссылке в течение 15 минут. Если вы не запрашивали восстановление, проигнорируйте это письмо."
        url = origin + "/reset#" + event["token"]
    elif kind == "identity.password_changed.v1":
        title = "Пароль изменён"
        text = "Все предыдущие сеансы завершены. Если вы не меняли пароль, восстановите доступ к аккаунту."
        url = origin + "/forgot"
    elif kind == "orders.status_changed.v1":
        title = "Изменился этап заявки №" + event["number"]
        text = "Новый этап — " + event["status"] + ". Откройте кабинет, чтобы проверить изменения."
    elif kind == "orders.invoice_available.v1":
        title = "Доступен счёт по заявке №" + event["number"]
        text = "Скачайте учебный счёт в кабинете. Документ не предназначен для оплаты."
    else:
        raise ValueError("unknown event")
    html = f"""<!doctype html><html lang="ru"><meta name="viewport" content="width=device-width, initial-scale=1"><body style="margin:0;padding:24px 12px;background:#f4f6fa;font:16px/1.6 Arial;color:#152541">
    <div style="max-width:520px;margin:auto;padding:28px;background:white;border-radius:14px"><strong style="color:#1954d6">ГЕКТОР</strong>
    <h1 style="font-size:23px">{escape(title)}</h1><p>{escape(text)}</p>
    <a style="display:inline-block;padding:12px 20px;background:#1954d6;color:white;text-decoration:none;border-radius:8px" href="{escape(url)}">Перейти в кабинет</a>
    <p style="color:#52627b;font-size:13px">Не сообщайте коды и ссылки другим людям.</p></div></body></html>"""
    return {"subject": title, "text": text + "\n" + url, "html": html}


async def send(event, email, identifier):
    async with httpx.AsyncClient(timeout=8, trust_env=False) as client:
        response = await client.post(
            "https://api.resend.com/emails",
            headers={
                "Authorization": "Bearer " + os.environ["RESEND_API_KEY"],
                "Idempotency-Key": identifier,
            },
            json={"from": os.environ["RESEND_FROM_EMAIL"], "to": [email], **template(event)},
        )
        response.raise_for_status()
        return response.json()["id"]
