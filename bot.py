from config import TOKEN, ADMIN_ID
from telebot import types
import threading
from db import *
import telebot
import time


bot = telebot.TeleBot(TOKEN)


@bot.message_handler(commands=['start'])
def send_welcome(message):

	user_id = message.from_user.id

	tgidregister(user_id)

	wlcMsg = f'<b>👋 Привет!</b>\n\n'

	bot.send_message(
		user_id,
		wlcMsg,
		parse_mode="html",
		disable_web_page_preview=True
	)


@bot.message_handler(commands=['broadcast'])
def broadcast_panel(message):
	broadcasts = get_all_broadcasts()

	markup = types.InlineKeyboardMarkup()
	markup.add(
		types.InlineKeyboardButton(
			text="Создать рассылку",
			callback_data="nl_create"
		)
	)

	# добавляем кнопки для существующих рассылок
	for nl in broadcasts:
		text = f"{nl['title']} — {nl['status']}"
		markup.add(
			types.InlineKeyboardButton(
				text=text,
				callback_data=f"nl_view:{nl['id']}"
			)
		)

	bot.send_message(
		message.chat.id,
		"Панель управления рассылками",
		reply_markup=markup
	)


@bot.callback_query_handler(func=lambda c: c.data == "nl_create")
def create_broadcast(call):
	broadcast_id = create_broadcast_draft(call.from_user.id)

	bot.send_message(call.message.chat.id, "Введите название рассылки")


@bot.message_handler(func=lambda m: get_step(m.from_user.id) == 'title')
def get_title(message):
	broadcast_id = get_broadcast_id(message.from_user.id)

	set_broadcast_title(broadcast_id, message.text)

	markup = types.InlineKeyboardMarkup()
	markup.add(
		types.InlineKeyboardButton("Текст", callback_data="nl_type_text"),
		types.InlineKeyboardButton("Фото + подпись", callback_data="nl_type_photo")
	)

	bot.send_message(message.chat.id, "Выберите тип рассылки", reply_markup=markup)


@bot.callback_query_handler(func=lambda c: c.data.startswith("nl_type"))
def choose_type(call):
	broadcast_id = get_broadcast_id(call.from_user.id)

	nl_type = "text" if "text" in call.data else "photo"

	set_broadcast_type(call.from_user.id, broadcast_id, nl_type)

	if nl_type == "text":
		bot.send_message(call.message.chat.id, "Введите текст рассылки")
	else:
		bot.send_message(call.message.chat.id, "Отправьте фото с подписью")


@bot.message_handler(content_types=['text', 'photo'])
def get_content(message):
	step = get_step(message.from_user.id)
	if step != 'content':
		return

	broadcast_id = get_broadcast_id(message.from_user.id)

	if message.content_type == 'text':
		finalize_broadcast(message.from_user.id, broadcast_id, text=message.text)
	else:
		finalize_broadcast(message.from_user.id, broadcast_id, text=message.caption, photo_id=message.photo[-1].file_id)

	markup = types.InlineKeyboardMarkup()
	markup.add(
		types.InlineKeyboardButton(
			"Начать рассылку",
			callback_data=f"nl_start:{broadcast_id}"
		)
	)

	bot.send_message(
		message.chat.id,
		"Рассылка сохранена. Начать отправку?",
		reply_markup=markup
	)


@bot.callback_query_handler(func=lambda c: c.data.startswith("nl_start"))
def start_broadcast(call):
	broadcast_id = int(call.data.split(":")[1])

	set_broadcast_status(broadcast_id, 'sending')

	threading.Thread(
		target=send_broadcast,
		args=(broadcast_id,)
	).start()

	bot.send_message(call.message.chat.id, "Рассылка запущена")


def send_broadcast(broadcast_id):
	nl = get_broadcast(broadcast_id)
	users = get_active_users()

	success = 0
	errors = 0

	for user_id in users:
		try:
			if nl['type'] == 'text':
				bot.send_message(user_id, nl['text'])
			else:
				bot.send_photo(
					user_id,
					nl['photo_file_id'],
					caption=nl['text']
				)

			success += 1
			log_status(broadcast_id, user_id, "success", None)

			time.sleep(0.05)  # антифлуд

		except Exception as e:
			errors += 1
			log_status(broadcast_id, user_id, "error", str(e))

	set_broadcast_status(broadcast_id, 'finished')

	bot.send_message(
		ADMIN_ID,
		f"Рассылка #{broadcast_id} завершена\n"
		f"Успешно: {success}\n"
		f"Ошибок: {errors}"
	)


@bot.callback_query_handler(func=lambda c: c.data.startswith("nl_view"))
def view_broadcast(call):
	broadcast_id = int(call.data.split(":")[1])
	nl = get_broadcast(broadcast_id)
	success, errors = get_broadcast_stats(broadcast_id)

	msg = f"<b>{nl['title']}</b>\n"
	msg += f"Статус: {nl['status']}\n"
	if nl['type'] == 'text':
		msg += f"Текст: {nl['text']}\n"
	else:
		msg += f"Фото: {nl['photo_file_id']}\n"
		msg += f"Подпись: {nl['text']}\n"
	msg += f"Успешно: {success}, Ошибок: {errors}"

	markup = types.InlineKeyboardMarkup()
	if nl['status'] == 'waiting':
		markup.add(
			types.InlineKeyboardButton(
				"Начать рассылку",
				callback_data=f"nl_start:{broadcast_id}"
			)
		)

	bot.send_message(call.message.chat.id, msg, parse_mode="html", reply_markup=markup)



bot.infinity_polling(interval=0)